"""Personalized annual selection and exact intra-year elective allocation."""

from __future__ import annotations

import unicodedata
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from itertools import permutations, product
from pathlib import Path
from typing import Literal, TypedDict

from roadmaps_mvp.drive_catalog import DEPARTMENTS, key
from roadmaps_mvp.drive_roadmap import (
    CURRICULUM_VARIANTS,
    ElectiveOffering,
    elective_history,
    offering_index,
)
from roadmaps_mvp.student_skills import normalize_manual_student_skills

from .graph import (
    FOUNDATION_SKILLS,
    TARGET_VERSION,
    Fact,
    Kind,
    KnowledgeGraph,
    Node,
    SkillBank,
    canonical,
    coverage,
    gaps,
    goal_value,
)
from .retrieval import DenseRanker, E5Retriever, Retrieval, merge_levels, retrieve

Mode = Literal[
    "dictionary", "domain", "graph", "graph_optimized", "hybrid_graph", "graph_only"
]
WEIGHTS = {
    "coverage": 0.35,
    "theme": 0.20,
    "unlocks": 0.20,
    "readiness": 0.15,
    "evidence": 0.10,
}
BEAM_WIDTH = 32
MIN_UTILITY = 0.29


def nfc(value: str) -> str:
    return unicodedata.normalize("NFC", value)


@dataclass(frozen=True)
class PlanRequest:
    specialty: str = "121"
    department: str | None = "іпі"
    year: int = 2
    semester: int = 1
    curriculum_variant: str | None = None
    manual_skills: tuple[str, ...] = ()
    manual_levels: dict[str, int] = field(default_factory=dict)
    completed_by_term: dict[int, list[str]] = field(default_factory=dict)
    unfinished: frozenset[str] = frozenset()
    offerings: tuple[ElectiveOffering, ...] = ()
    choices: dict[int, list[str]] = field(default_factory=dict)
    excluded_electives: frozenset[str] = frozenset()
    mode: Mode = "hybrid_graph"


class PlanResult(TypedDict):
    mode: str
    requested_mode: str
    fallback_reason: str | None
    target_version: str
    profile: dict
    terms: list[dict]
    years: list[dict]
    final: dict
    excluded: list[dict]
    retrieval: dict


def capacity(term: int) -> int:
    return 3 if term % 2 else 4


def legal_splits(ids: tuple[str, ...], availability: dict[str, tuple[int, ...]]):
    for semesters in product(*(availability[i] for i in ids)):
        counts = Counter(semesters)
        if all(n <= capacity(t) for t, n in counts.items()):
            yield dict(zip(ids, semesters))


def feasible(ids: tuple[str, ...], availability: dict[str, tuple[int, ...]]) -> bool:
    # With two terms, Hall's conditions reduce to total capacity and single-term capacity.
    terms = {t for i in ids for t in availability[i]}
    return len(ids) <= sum(capacity(t) for t in terms) and all(
        sum(availability[i] == (t,) for i in ids) <= capacity(t) for t in terms
    )


def add_course(
    graph: KnowledgeGraph,
    bank: SkillBank,
    i: str,
    term: int,
    conditions: tuple[str, ...] = (),
) -> None:
    for facts in graph.outputs[i].facts.values():
        for f in facts:
            bank.add(
                Fact(
                    f.skill,
                    f.level,
                    f.courses,
                    f.raw_ids,
                    f.evidence,
                    term,
                    conditions,
                    f.rules,
                    f.source_levels,
                )
            )


PREPARATION_TASKS = {
    "python_basics": "Implement a small Python script using functions, collections and reading a file.",
    "python_programming": "Implement and debug a Python program with functions, collections and input/output.",
    "programming_fundamentals": "Implement a small algorithm using variables, branches, loops and functions.",
    "probability_theory": "Solve conditional-probability, Bayes and discrete/continuous distribution exercises.",
    "probability_statistics": "Calculate probabilities, descriptive statistics and a basic statistical test on sample data.",
    "linear_algebra": "Practice matrix operations, vectors and solving systems of linear equations.",
    "calculus": "Compute derivatives and integrals and interpret a gradient.",
    "mathematical_analysis": "Solve single- and multivariable differentiation and integration exercises.",
    "higher_mathematics": "Practice matrix/vector operations and differentiation/integration problems.",
    "basic_sql_querying": "Write SELECT, WHERE and ORDER BY queries against a small relational dataset.",
    "database_basics": "Design a small relational schema and query it with SQL.",
    "algorithms_and_data_structures": "Implement and compare sorting, searching and common data structures.",
    "machine_learning_basics": "Train a small supervised model and interpret its validation metrics.",
}


def assess(graph: KnowledgeGraph, i: str, bank: SkillBank, term: int) -> dict:
    requirements, conditions, preparation = [], set(), []
    missing = unknown = strict_missing = 0
    for req in graph.requirements[i]:
        if req.level <= 0:
            continue
        fact = bank.support(req.skill, req.level)
        strict_fact = bank.support(req.skill, req.level, strict=True)
        current = bank.best(req.skill)
        strict_current = bank.best(req.skill, strict=True)
        detail = {
            **asdict(req),
            "verified": req.verified,
            "current_level": current.level if current else 0,
            "strict_level": strict_current.level if strict_current else 0,
            "support": asdict(fact) if fact else None,
            "gap": max(0, req.level - (current.level if current else 0)),
        }
        if not fact:
            candidates = []
            for proposal in graph.review_candidates.get(req.skill, ()):
                candidate = canonical(proposal["skill_id"])
                if candidate == req.skill:
                    continue
                known = bank.best(candidate)
                candidates.append(
                    {
                        **proposal,
                        "skill_id": candidate,
                        "available_before_term": known is not None,
                        "support": asdict(known) if known else None,
                    }
                )
            detail["review_candidates"] = sorted(
                candidates,
                key=lambda p: (
                    not p["available_before_term"],
                    -p["similarity"],
                    p["skill_id"],
                ),
            )[:3]
        requirements.append(detail)
        if req.importance != "required":
            continue
        if not req.verified:
            unknown += 1
            conditions.add(f"verify:{i}:{req.raw_id}")
        if not strict_fact:
            strict_missing += 1
        if fact:
            conditions.update(fact.conditions)
        else:
            missing += 1
            conditions.add(f"prepare:{i}:{req.skill}:{req.level}:before-S{term}")
            preparation.append(
                {
                    "skill": req.skill,
                    "level": req.level,
                    "deadline": term - 1,
                    "before_term": term,
                    "action": PREPARATION_TASKS.get(
                        req.skill,
                        f"Demonstrate {req.skill.replace('_', ' ')} at level {req.level}/4 in a relevant exercise or verify existing knowledge.",
                    ),
                    "requirement_evidence": req.evidence,
                    "verified_requirement": req.verified,
                    "current_level": detail["current_level"],
                    "strict_level": detail["strict_level"],
                }
            )
    if (
        graph.records[i].raw is None
        or graph.records[i].raw.confidence == "low"
        or not graph.requirements[i]
    ):
        unknown += 1
        conditions.add(f"verify-course:{i}")
    hard = sum(
        req.importance == "required" and req.level > 0 for req in graph.requirements[i]
    )
    readiness = (
        "unknown"
        if unknown
        else "preparation"
        if missing
        else "conditional"
        if conditions
        else "ready"
    )
    return dict(
        status=readiness,
        missing=missing,
        strict_missing=strict_missing,
        unknown=unknown,
        requirements=requirements,
        preparation=preparation,
        conditions=tuple(sorted(conditions)),
        readiness=0.0
        if unknown
        else max(0.0, 1 - (missing + 0.4 * (strict_missing - missing)) / max(1, hard)),
    )


def profile_snapshot(bank: SkillBank) -> dict:
    strict, scenario = bank.levels(True), bank.levels()
    return dict(
        strict=strict,
        scenario=scenario,
        strict_coverage=coverage(strict),
        scenario_coverage=coverage(scenario),
        gaps=gaps(scenario),
    )


def simulate(
    graph: KnowledgeGraph,
    bank: SkillBank,
    curriculum: list[str],
    assignment: dict[str, int],
    terms: tuple[int, ...],
    previous_entries: dict[str, dict],
    confirmed: set[str],
    starting_term: int,
):
    bank = bank.copy()
    entries = previous_entries.copy()
    all_cards, term_results = [], []
    for term in terms:
        before = profile_snapshot(bank)
        entry_bank = bank.copy()
        mandatory = [i for i in curriculum if term in graph.records[i].semesters]
        elective = sorted(i for i, t in assignment.items() if t == term)
        cards = []
        for i in mandatory + elective:
            row = graph.records[i]
            entry_term = row.semesters[0] if i in mandatory else term
            # A course that started before the current planning window has unknown entry readiness.
            if i not in entries:
                entry = assess(graph, i, bank, entry_term)
                if entry_term < starting_term:
                    entry["conditions"] = tuple(
                        sorted(set(entry["conditions"]) | {f"confirm-in-progress:{i}"})
                    )
                    entry["status"] = "unknown"
                    entry["unknown"] += 1
                entries[i] = entry
            entry = entries[i]
            card = dict(
                course_id=i,
                title=row.title,
                group=row.group,
                semester=term,
                entry_term=entry_term,
                end_term=row.semesters[-1] if i in mandatory else term,
                availability="mandatory"
                if i in mandatory
                else "confirmed"
                if i in confirmed
                else "suggested",
                **entry,
            )
            cards.append(card)
            if entry_term == term or term == starting_term:
                all_cards.append(card)
        # Freeze the entry snapshot for every course before crediting any outcomes.
        for card in cards:
            if card["end_term"] != term:
                continue
            i = card["course_id"]
            conditions = set(card["conditions"])
            if i in elective:
                conditions.add(f"complete-elective:{i}:S{term}")
            if graph.records[i].raw is not None:
                add_course(graph, bank, i, term, tuple(sorted(conditions)))
        bank.close()
        term_results.append(
            dict(
                semester=term,
                mandatory=[c for c in cards if c["availability"] == "mandatory"],
                electives=[c for c in cards if c["availability"] != "mandatory"],
                entry=before,
                exit=profile_snapshot(bank),
                _entry_bank=entry_bank,
            )
        )
    return bank, entries, term_results, all_cards


def evaluate_assignment(
    graph, bank, curriculum, assignment, terms, previous_entries, confirmed, start
):
    result = simulate(
        graph, bank, curriculum, assignment, terms, previous_entries, confirmed, start
    )
    projected, _, _, cards = result
    timing = {**{i: graph.records[i].semesters[-1] for i in curriculum}, **assignment}
    earlier = {**{i: graph.records[i].semesters[0] for i in curriculum}, **assignment}
    late = sum(
        any(
            p != c["course_id"] and timing.get(p, 0) >= c["entry_term"] and p in timing
            for p in graph.providers.get((r["skill"], r["level"]), ())
        )
        for c in cards
        for r in c["requirements"]
        if r["importance"] == "required" and r["gap"] > 0
    )
    applicable = {
        j
        for i, j in graph.pedagogy
        if i in timing
        and j in earlier
        and (i in assignment or j in assignment)
        and earlier[j] in terms
    }
    pedagogic = (
        sum(
            not any(
                timing[i] < earlier[j]
                for i, k in graph.pedagogy
                if k == j and i in timing
            )
            for j in applicable
        )
        if not bank.levels().keys() & FOUNDATION_SKILLS
        else 0
    )
    elective_cards = [c for c in cards if c["course_id"] in assignment]
    # Avoid assuming additional unknown input requirements are feasible, then minimize entry gaps.
    key_ = (
        sum(c["unknown"] for c in elective_cards),
        sum(c["missing"] for c in cards),
        late,
        pedagogic,
        -sum(c["status"] == "ready" for c in elective_cards),
        -goal_value(projected.levels()),
        tuple(sorted(assignment.items())),
    )
    return key_, result


def ordered_splits(selected: tuple[str, ...], availability: dict[str, tuple[int, ...]]):
    """Enumerate feasible learning orders and their chronological academic placements.

    Courses within a term are ordered as learning steps; the semester snapshot still
    credits their outcomes only at the end of the term. The assignment key is shared
    across permutations so a semester simulation can be cached exactly once.
    """
    splits = {
        tuple(a[i] for i in selected): a for a in legal_splits(selected, availability)
    }
    if not selected:
        yield (), ((),)
        return
    terms = sorted({t for i in selected for t in availability[i]})
    for order in permutations(selected):
        positions = {i: p for p, i in enumerate(order)}
        if len(terms) == 1:
            keys = (tuple(terms[0] for _ in selected),)
        else:
            keys = tuple(
                key
                for cut in range(len(selected) + 1)
                if (
                    key := tuple(
                        terms[0] if positions[i] < cut else terms[-1] for i in selected
                    )
                )
                in splits
            )
        if keys:
            yield order, keys


FOUNDATIONAL_COMPETENCIES = {
    "python",
    "linear_algebra",
    "calculus",
    "probability",
    "statistics",
    "sql",
    "preparation",
    "eda",
}
SPECIALIZED_COMPETENCIES = {
    "ml",
    "evaluation",
    "specialization",
    "engineering",
    "project",
}


def learning_preferences(graph, selected, bank):
    """Prerequisite relations and pedagogical preferences derived from the actual selected set."""
    levels = bank.levels()
    initial = coverage(levels)
    foundational, specialized = {}, {}
    for i in selected:
        values = coverage(merge_levels(levels, graph.levels[i]))
        own = coverage(graph.levels[i])
        foundational[i] = sum(
            values[c] - initial[c] for c in sorted(FOUNDATIONAL_COMPETENCIES)
        )
        specialized[i] = sum(own[c] for c in sorted(SPECIALIZED_COMPETENCIES))
    # Prefer a missing foundation before a specialist. Comparing the share of
    # foundations prevents reciprocal preferences for similarly mixed courses.
    foundation_pairs = set()
    for i in selected:
        for j in selected:
            if i == j or foundational[i] <= 0 or specialized[j] <= 0:
                continue
            if foundational[i] / (foundational[i] + specialized[i]) > foundational[
                j
            ] / (foundational[j] + specialized[j]):
                foundation_pairs.add((i, j))
    selected_set = set(selected)
    pedagogic_pairs = {
        (i, j)
        for i, j in graph.pedagogy
        if i in selected_set
        and j in selected_set
        and any(graph.levels[i].get(s, 0) > levels.get(s, 0) for s in FOUNDATION_SKILLS)
    }
    return foundation_pairs, pedagogic_pairs


def order_for_year(
    graph,
    bank,
    curriculum,
    selected,
    annual,
    terms,
    entries,
    confirmed,
    start,
    ranking,
    traces,
    optimize,
):
    """Exact order search. Simulate each unique legal academic assignment once."""
    splits = list(legal_splits(selected, annual))
    cache = {
        tuple(a[i] for i in selected): (
            evaluate_assignment(
                graph, bank, curriculum, a, terms, entries, confirmed, start
            ),
            a,
        )
        for a in splits
    }
    pre = min(splits, key=lambda a: tuple(a[i] for i in ranking))
    pre_order = tuple(sorted(selected, key=lambda i: (pre[i], ranking.index(i))))
    pre_key = tuple(pre[i] for i in selected)
    foundation_pairs, pedagogic_pairs = learning_preferences(graph, selected, bank)
    formal_by_split = {}
    for split_key, ((_, (_, _, _, cards)), assignment) in cache.items():
        # Only missing verified prerequisites with a selected provider create an
        # additional order preference. A provider in the same semester never
        # satisfies the entry profile, even if it is the earlier learning step.
        formal_by_split[split_key] = [
            (
                card["course_id"],
                tuple(
                    p
                    for p in selected
                    if p != card["course_id"]
                    and graph.levels[p].get(req["skill"], 0) >= req["level"]
                ),
            )
            for card in cards
            if card["course_id"] in assignment
            for req in card["requirements"]
            if req["verified"] and req["importance"] == "required" and req["gap"] > 0
        ]
    count = 0
    best = None
    for order, keys in ordered_splits(selected, annual):
        count += 1
        if not optimize:
            continue
        positions = {i: p for p, i in enumerate(order)}
        foundation = sum(positions[i] > positions[j] for i, j in foundation_pairs)
        pedagogic = sum(positions[i] > positions[j] for i, j in pedagogic_pairs)
        utility_order = tuple(-traces[i]["score"] for i in order)
        for split_key in keys:
            ((academic, _), assignment) = cache[split_key]
            formal = sum(
                bool(providers) and all(positions[p] > positions[i] for p in providers)
                for i, providers in formal_by_split[split_key]
            )
            objective = (
                *academic[:3],
                formal,
                foundation,
                pedagogic,
                *academic[3:-1],
                utility_order,
                tuple(assignment[i] for i in order),
                order,
            )
            if best is None or objective < best[0]:
                best = (objective, split_key, order)
    chosen_key, order = (best[1], best[2]) if best else (pre_key, pre_order)
    final_eval, assignment = cache[chosen_key]
    return dict(
        pre=pre,
        pre_order=pre_order,
        assignment=assignment,
        order=order,
        order_count=count,
        split_count=len(splits),
        before_objective=cache[pre_key][0][0][:-1],
        after_objective=final_eval[0][:-1],
        order_objective=best[0][3:6] if best else None,
        result=final_eval[1],
        foundation_pairs=foundation_pairs,
        pedagogic_pairs=pedagogic_pairs,
    )


def learning_sequence(
    graph,
    order_result,
    terms,
    start_step,
    previous_id=None,
    fixed_year=(),
    known_placements=None,
):
    order = order_result["order"]
    assignment = order_result["assignment"]
    known_placements = known_placements or {}
    cards = {c["course_id"]: c for t in terms for c in t["electives"]}
    positions = {i: p for p, i in enumerate(order)}
    pairs = order_result["foundation_pairs"] | order_result["pedagogic_pairs"]
    formal_pairs = set()
    for i, card in cards.items():
        for r in card["requirements"]:
            if r["importance"] == "required" and r["verified"]:
                for provider in order:
                    if (
                        provider != i
                        and graph.levels[provider].get(r["skill"], 0) >= r["level"]
                    ):
                        if r["gap"] > 0 or (
                            r["support"] and provider in r["support"]["courses"]
                        ):
                            formal_pairs.add((provider, i))
    sequence = []
    for pos, i in enumerate(order):
        card = cards[i]
        term = assignment[i]
        dependencies = []
        for r in card["requirements"]:
            if r["importance"] != "required" or not r["verified"]:
                continue
            fact = r["support"]
            if fact:
                for provider in fact["courses"]:
                    row = graph.records[provider]
                    source_term = assignment.get(
                        provider,
                        known_placements.get(
                            provider,
                            row.semesters[-1] if row.semesters else fact["term"],
                        ),
                    )
                    dependencies.append(
                        dict(
                            course_id=provider,
                            title=row.title,
                            skill=r["skill"],
                            required_level=r["level"],
                            provider_level=graph.levels[provider].get(r["skill"]),
                            fact_level=fact["level"],
                            source_levels=tuple(
                                x for x in fact["source_levels"] if x[0] == provider
                            ),
                            term=source_term,
                            kind="prerequisite",
                            credit="conditional" if fact["conditions"] else "strict",
                            rules=fact["rules"],
                        )
                    )
            elif r["gap"]:
                for provider, target in sorted(formal_pairs):
                    if (
                        target == i
                        and graph.levels[provider].get(r["skill"], 0) >= r["level"]
                        and positions[provider] < pos
                        and assignment[provider] == term
                    ):
                        dependencies.append(
                            dict(
                                course_id=provider,
                                title=graph.records[provider].title,
                                skill=r["skill"],
                                required_level=r["level"],
                                provider_level=graph.levels[provider][r["skill"]],
                                fact_level=None,
                                source_levels=graph.outputs[provider]
                                .best(r["skill"])
                                .source_levels,
                                term=term,
                                kind="prerequisite",
                                credit="same_term_no_credit",
                                rules=graph.outputs[provider].best(r["skill"]).rules,
                            )
                        )
        for j in order[:pos]:
            if (j, i) in pairs:
                dependencies.append(
                    dict(
                        course_id=j,
                        title=graph.records[j].title,
                        term=assignment[j],
                        kind="foundation"
                        if (j, i) in order_result["foundation_pairs"]
                        else "pedagogic",
                        credit="learning_preference",
                    )
                )
        peers = [
            j
            for j in order
            if j != i
            and assignment[j] == term
            and (j, i) not in pairs
            and (i, j) not in pairs
            and (j, i) not in formal_pairs
            and (i, j) not in formal_pairs
        ]
        explanation = (
            "prior_documented_provider"
            if any(
                d["kind"] == "prerequisite"
                and d["credit"] != "same_term_no_credit"
                and d["term"] >= terms[0]["semester"]
                for d in dependencies
            )
            else "foundation_before_specialization"
            if any(d["kind"] in ("foundation", "pedagogic") for d in dependencies)
            else "independent_by_utility"
        )
        if card["availability"] == "confirmed":
            explanation = "confirmed_offering"
        if i in fixed_year:
            explanation = "student_choice"
        step = dict(
            course_id=i,
            title=card["title"],
            step=start_step + pos,
            year_step=pos + 1,
            semester=term,
            previous_course_id=order[pos - 1] if pos else previous_id,
            parallel_with=peers,
            dependencies=dependencies,
            reason=explanation,
        )
        card["learning_step"] = step
        sequence.append(step)
    return sequence


def utility(
    graph, i, bank_levels, candidate: Retrieval, relevant_future, mode, readiness
):
    levels = graph.levels[i]
    merged = merge_levels(bank_levels, levels)
    gain = goal_value(merged) - goal_value(bank_levels)
    deltas = {
        s: (bank_levels.get(s, 0), l)
        for s, l in levels.items()
        if l > bank_levels.get(s, 0)
    }
    unlock = [
        (j, req.skill, req.level)
        for j, req in graph.unlocked[i]
        if j in relevant_future and bank_levels.get(req.skill, 0) < req.level
    ]
    unique_unlocks = set(j for j, _, _ in unlock)
    theme = max(candidate.dictionary, candidate.domain)
    if mode == "hybrid_graph":
        theme = 0.6 * theme + 0.4 * (candidate.rrf * 61 / max(1, len(candidate.ranks)))
    elif mode == "graph_only":
        theme = max(theme, candidate.graph)
    factors = {
        "coverage": min(1.0, gain / 1.4),
        "theme": min(1.0, theme),
        "unlocks": min(1.0, len(unique_unlocks) / 3),
        "readiness": readiness,
        "evidence": graph.quality[i],
    }
    value = sum(WEIGHTS[k] * v for k, v in factors.items())
    # Core, well-grounded domain courses can add new documented specialized skills
    # even if the single specialization target is already reached.
    core_novelty = (
        candidate.domain >= 0.65
        and bool(deltas)
        and candidate.eligible
        and (len(deltas) >= 3)
    )
    useful = candidate.eligible and (gain > 0.001 or bool(unlock) or core_novelty)
    return dict(
        score=value,
        factors=factors,
        weighted={k: WEIGHTS[k] * v for k, v in factors.items()},
        goal_gain=gain,
        skill_deltas=deltas,
        unlocks=sorted(set(unlock)),
        useful=useful,
    )


def select_annual(
    graph, bank, retrieval, availability, fixed, future, mode, entry_banks
):
    ids = sorted(availability)
    bank_levels = bank.levels()
    readiness_by_date = {
        i: {t: assess(graph, i, entry_banks[t], t) for t in availability[i]}
        for i in ids
    }
    readiness = {
        i: max(x["readiness"] for x in readiness_by_date[i].values()) for i in ids
    }
    traces = {
        i: {
            **utility(graph, i, bank_levels, retrieval[i], future, mode, readiness[i]),
            "readiness_by_date": {
                t: {
                    "status": a["status"],
                    "missing": a["missing"],
                    "unknown": a["unknown"],
                }
                for t, a in readiness_by_date[i].items()
            },
        }
        for i in ids
    }
    baseline = mode in ("dictionary", "domain", "graph", "graph_optimized")
    if baseline:
        values = (
            graph.graph_scores
            if mode in ("graph", "graph_optimized")
            else getattr(graph, mode)
        )
        rank = sorted(ids, key=lambda i: (-values[i], i))
        selected = tuple(sorted(fixed))
        for i in rank:
            if (
                i not in selected
                and graph.records[i].raw is not None
                and values[i] >= 0.15
            ):
                child = tuple(sorted((*selected, i)))
                if feasible(child, availability):
                    selected = child
        return selected, traces
    # Each beam state carries its union of predicted outcomes solely for marginal utility.
    initial = bank_levels.copy()
    for i in fixed:
        initial = merge_levels(initial, graph.levels[i])
    beam = {tuple(sorted(fixed)): (0.0, initial)}
    best = (tuple(sorted(fixed)), 0.0)
    for _ in range(7 - len(fixed)):
        next_beam = {}
        for chosen, (total, levels) in beam.items():
            for i in ids:
                if i in chosen:
                    continue
                child = tuple(sorted((*chosen, i)))
                if not feasible(child, availability):
                    continue
                trial = utility(
                    graph, i, levels, retrieval[i], future, mode, readiness[i]
                )
                if (
                    not trial["useful"]
                    or trial["score"] < MIN_UTILITY
                    or not graph.requirements[i]
                ):
                    continue
                value = total + trial["score"] - MIN_UTILITY
                if child not in next_beam or value > next_beam[child][0]:
                    next_beam[child] = (value, merge_levels(levels, graph.levels[i]))
        if not next_beam:
            break
        beam = dict(
            sorted(next_beam.items(), key=lambda x: (-x[1][0], x[0]))[:BEAM_WIDTH]
        )
        top, (score, _) = next(iter(beam.items()))
        if score > best[1]:
            best = top, score
    return best[0], traces


def plan_data_science(
    graph: KnowledgeGraph,
    request: PlanRequest,
    *,
    dense: DenseRanker | None = None,
    fallback_reason: str | None = None,
) -> PlanResult:
    """New additive planner. A missing dense model explicitly switches to graph-only."""
    department = (
        key(request.department)
        if request.department
        else ("default" if request.specialty != "121" else "")
    )
    if (
        request.specialty not in DEPARTMENTS
        or department not in DEPARTMENTS[request.specialty]
        or request.year not in range(1, 5)
        or request.semester not in (1, 2)
    ):
        raise ValueError("Invalid programme, year or semester")
    variant = request.curriculum_variant or (
        "F6.01" if request.specialty == "126" else None
    )
    if variant and (request.specialty != "126" or variant not in CURRICULUM_VARIANTS):
        raise ValueError("Invalid curriculum variant")
    if request.mode not in (
        "hybrid_graph",
        "graph_only",
        "dictionary",
        "domain",
        "graph",
        "graph_optimized",
    ):
        raise ValueError("Invalid planner mode")
    start = request.year * 2 - 2 + request.semester
    scoped_curriculum = sorted(
        i
        for i, r in graph.records.items()
        if (r.specialty, r.department) == (request.specialty, department)
        and (
            not variant
            or all(
                name not in key(i) or code == variant
                for code, name in CURRICULUM_VARIANTS.items()
            )
        )
    )
    curriculum = [i for i in scoped_curriculum if graph.records[i].semesters]
    if not scoped_curriculum:
        raise ValueError("No curriculum records for the selected programme")
    electives = [r for r in graph.records.values() if r.specialty is None]
    history = elective_history(electives, start, request.completed_by_term, None)
    prior = {i for i in curriculum if graph.records[i].semesters[-1] < start}
    unfinished = set(map(nfc, request.unfinished))
    if unfinished - prior:
        raise ValueError("Unfinished courses must be prior curriculum courses")
    excluded = set(map(nfc, request.excluded_electives))
    if excluded - {r.id for r in electives} or excluded & history.keys():
        raise ValueError("Exclusions must be electives not already completed")
    schedule = offering_index(
        graph.catalog.records, list(request.offerings), request.specialty, department, variant
    )
    all_offered = {nfc(o.course_id) for o in request.offerings}
    # Offerings outside the catalog year are invalid, including for other programmes.
    for o in request.offerings:
        if (
            graph.records[nfc(o.course_id)].year != (o.semester + 1) // 2
            or o.semester < 3
        ):
            raise ValueError("Confirmed offering must be in the elective catalog year")
    availability = {}
    exclusions = []
    for row in electives:
        terms = tuple(
            t
            for t in range(max(start, 3), 9)
            if (t + 1) // 2 == row.year
            and (row.id not in all_offered or t in schedule.get(row.id, ()))
        )
        reason = (
            "completed"
            if row.id in history
            else "excluded by student"
            if row.id in excluded
            else "no remaining scoped semester"
            if not terms
            else None
        )
        if reason:
            exclusions.append(dict(course_id=row.id, title=row.title, reason=reason))
        else:
            availability[row.id] = terms
    fixed = {}
    for t, ids in request.choices.items():
        for identifier in ids:
            i = nfc(identifier)
            if i in fixed or i not in availability or t not in availability[i]:
                raise ValueError(
                    "Choice is duplicated, excluded or unavailable in its assigned term"
                )
            fixed[i] = t
            availability[i] = (t,)
    if any(n > capacity(t) for t, n in Counter(fixed.values()).items()):
        raise ValueError("Too many fixed choices in one semester")
    bank = SkillBank()
    missing_profiles = []
    for i, t in sorted(
        {
            **{i: graph.records[i].semesters[-1] for i in prior - unfinished},
            **history,
        }.items()
    ):
        if graph.records[i].raw is None:
            missing_profiles.append(i)
        add_course(graph, bank, i, t)
    manual_inputs = list(request.manual_skills) + list(request.manual_levels)
    unknown = []
    for raw in manual_inputs:
        level = request.manual_levels.get(raw, 2)
        if type(level) is not int or not 1 <= level <= 4:
            raise ValueError("Manual skill level must be 1–4")
        if not raw.strip() or raw.strip().casefold() == "none":
            continue
        exact = canonical(raw)
        if Node(Kind.SKILL, exact) in graph.nodes and (
            any(exact in levels for levels in graph.levels.values())
            or any(
                exact == r.skill for reqs in graph.requirements.values() for r in reqs
            )
        ):
            skill_id = exact
        else:
            normalized, _ = normalize_manual_student_skills(
                [raw], graph.catalog.resolver
            )
            if not normalized:
                unknown.append(raw)
                continue
            skill_id = canonical(normalized[0].skill_id)
        bank.add(
            Fact(
                skill_id,
                level,
                (),
                (raw,),
                ("self-reported",),
                start - 1,
                source_levels=(("", raw, level),),
            )
        )
    bank.close()
    profile = {
        **profile_snapshot(bank),
        "specialty": request.specialty,
        "department": department,
        "variant": variant,
        "start": start,
        "normalization_version": graph.normalization_version,
        "completed": sorted(prior - unfinished | history.keys()),
        "unfinished": sorted(unfinished),
        "unknown_manual": sorted(set(unknown)),
        "missing_profiles": missing_profiles,
        "unscheduled_curriculum": [
            {
                "course_id": i,
                "title": graph.records[i].title,
                "issues": graph.records[i].issues,
            }
            for i in scoped_curriculum
            if not graph.records[i].semesters
        ],
        "sources": {s: [asdict(f) for f in fs] for s, fs in bank.facts.items()},
    }
    effective_mode = (
        request.mode
        if request.mode != "hybrid_graph" or dense is not None
        else "graph_only"
    )
    years, results, entries = [], [], {}
    initial_retrieval = retrieve(
        graph, bank.levels(), dense if effective_mode == "hybrid_graph" else None
    )
    for y in range(request.year, 5):
        terms = tuple(t for t in (2 * y - 1, 2 * y) if t >= start)
        annual = {i: ts for i, ts in availability.items() if (ts[0] + 1) // 2 == y}
        fixed_year = {i for i in fixed if i in annual}
        future = {
            i
            for i, ts in availability.items()
            if ts[-1] >= terms[0] and graph.domain[i] >= 0.30
        }
        future.update(
            i
            for i in curriculum
            if graph.records[i].semesters[0] >= terms[0] and graph.domain[i] >= 0.30
        )
        retrieval = (
            retrieve(
                graph,
                bank.levels(),
                dense if effective_mode == "hybrid_graph" else None,
                set(annual),
            )
            if annual
            else {}
        )
        _, _, mandatory_only, _ = simulate(
            graph, bank, curriculum, {}, terms, entries, set(schedule), start
        )
        entry_banks = {t["semester"]: t["_entry_bank"] for t in mandatory_only}
        selected, traces = select_annual(
            graph,
            bank,
            retrieval,
            annual,
            fixed_year,
            future,
            effective_mode,
            entry_banks,
        )
        # Retrieval rank provides the unoptimized starting order; exact search
        # then considers every feasible learning order of this same set.
        values = (
            graph.graph_scores
            if effective_mode in ("graph", "graph_optimized")
            else getattr(graph, effective_mode, None)
        )
        ranked = sorted(
            selected,
            key=lambda i: (
                -(values[i] if isinstance(values, dict) else retrieval[i].rrf),
                i,
            ),
        )
        ordering = order_for_year(
            graph,
            bank,
            curriculum,
            selected,
            annual,
            terms,
            entries,
            set(schedule),
            start,
            ranked,
            traces,
            optimize=effective_mode
            in ("graph_optimized", "graph_only", "hybrid_graph"),
        )
        assignment = ordering["assignment"]
        bank, entries, term_results, _ = ordering["result"]
        previous = next(
            (y["sequence"][-1]["course_id"] for y in reversed(years) if y["sequence"]),
            None,
        )
        known_placements = {
            **history,
            **{i: t for y in years for i, t in y["after"].items()},
        }
        sequence = learning_sequence(
            graph,
            ordering,
            term_results,
            1 + sum(len(y["sequence"]) for y in years),
            previous,
            fixed_year,
            known_placements,
        )
        for term in term_results:
            term["electives"].sort(key=lambda c: c["learning_step"]["step"])
            term["learning_order"] = [c["course_id"] for c in term["electives"]]
        review = []
        annual_entry = term_results[0]["entry"]["scenario"]
        selected_union = annual_entry.copy()
        for chosen in selected:
            selected_union = merge_levels(selected_union, graph.levels[chosen])
        for i in sorted(annual, key=lambda i: (-traces[i]["score"], i)):
            t = assignment.get(i)
            marginal = utility(
                graph,
                i,
                selected_union,
                retrieval[i],
                future,
                effective_mode,
                traces[i]["factors"]["readiness"],
            )
            reason = (
                "student choice"
                if i in fixed_year
                else "selected"
                if t
                else retrieval[i].gate_reason
                if not retrieval[i].eligible
                else "input profile is missing"
                if not graph.requirements[i]
                else "no additional goal or scoped provider contribution"
                if not marginal["useful"]
                else "below marginal utility threshold"
                if marginal["score"] < MIN_UTILITY
                else "annual capacity or lower utility than chosen set"
            )
            review.append(
                dict(
                    course_id=i,
                    title=graph.records[i].title,
                    dates=annual[i],
                    assigned=t,
                    reason=reason,
                    retrieval=asdict(retrieval[i]),
                    marginal_after_set=marginal,
                    **traces[i],
                )
            )
        review_by_id = {r["course_id"]: r for r in review}
        for term in term_results:
            t = term["semester"]
            entry_levels = term["entry"]["scenario"]
            remaining = {
                i for i in annual if t in annual[i] and assignment.get(i, t) >= t
            }
            refreshed = (
                retrieve(
                    graph,
                    entry_levels,
                    dense if effective_mode == "hybrid_graph" else None,
                    remaining,
                )
                if remaining
                else {}
            )
            entry_bank = term.pop("_entry_bank")
            term["candidate_scores"] = {}
            for i in sorted(remaining):
                entry_assessment = assess(graph, i, entry_bank, t)
                term["candidate_scores"][i] = {
                    **utility(
                        graph,
                        i,
                        entry_levels,
                        refreshed[i],
                        future,
                        effective_mode,
                        entry_assessment["readiness"],
                    ),
                    "retrieval": asdict(refreshed[i]),
                    "status": entry_assessment["status"],
                }
            for card in term["electives"]:
                i = card["course_id"]
                card["annual_review"] = review_by_id[i]
                card["term_utility"] = term["candidate_scores"][i]
            for card in term["mandatory"] + term["electives"]:
                i = card["course_id"]
                conditions = set(card["conditions"])
                if card["availability"] != "mandatory":
                    conditions.add(f"complete-elective:{i}:S{t}")
                credited = card["end_term"] == t
                card["outcomes"] = []
                for skill in sorted(graph.levels[i]):
                    fact = graph.outputs[i].best(skill)
                    card["outcomes"].append(
                        {
                            "skill": skill,
                            "documented_level": fact.level,
                            "strict_before": term["entry"]["strict"].get(skill, 0),
                            "scenario_before": term["entry"]["scenario"].get(skill, 0),
                            "strict_after": term["exit"]["strict"].get(skill, 0),
                            "scenario_after": term["exit"]["scenario"].get(skill, 0),
                            "credited_this_term": credited,
                            "conditional": bool(conditions),
                            "conditions": tuple(sorted(conditions)),
                            "raw_ids": fact.raw_ids,
                            "evidence": fact.evidence,
                            "rules": fact.rules,
                            "source_levels": fact.source_levels,
                        }
                    )
            term["empty_reason"] = (
                None
                if term["electives"]
                else (
                    "No useful eligible elective assigned; inspect annual reviews."
                    if annual
                    else "No remaining electives in the catalog for this term."
                )
            )
            results.append(term)
        years.append(
            dict(
                year=y,
                chosen=list(selected),
                before=ordering["pre"],
                after=assignment,
                before_order=ordering["pre_order"],
                order=ordering["order"],
                sequence=sequence,
                order_count=ordering["order_count"],
                split_count=ordering["split_count"],
                before_objective=ordering["before_objective"],
                after_objective=ordering["after_objective"],
                order_objective=ordering["order_objective"],
                candidates=review,
            )
        )
    # Enrich prep with scoped future providers and actual placement; no concurrent credit.
    placements = {
        c["course_id"]: c["end_term"]
        for t in results
        for c in t["mandatory"] + t["electives"]
    }
    for t in results:
        for card in t["mandatory"] + t["electives"]:
            for p in card["preparation"]:
                p["providers"] = [
                    dict(
                        course_id=i,
                        title=graph.records[i].title,
                        term=placements[i],
                        timely=placements[i] <= p["deadline"],
                    )
                    for i in graph.providers.get((p["skill"], p["level"]), ())
                    if i in placements and i != card["course_id"]
                ]
    prep_by_deadline = defaultdict(list)
    for t in results:
        for card in t["mandatory"] + t["electives"]:
            if card["entry_term"] != t["semester"] and t["semester"] != start:
                continue
            for prep in card["preparation"]:
                item = {
                    **prep,
                    "dependent_course_id": card["course_id"],
                    "dependent_title": card["title"],
                    "deadline_label": "before start"
                    if prep["deadline"] < start
                    else f"end of S{prep['deadline']}",
                }
                prep_by_deadline[prep["deadline"]].append(item)
    profile["preparation_before_start"] = [
        p for d, items in sorted(prep_by_deadline.items()) if d < start for p in items
    ]
    for t in results:
        t["preparation_before_next"] = prep_by_deadline[t["semester"]]
    final = {
        **profile_snapshot(bank),
        "sources": {s: [asdict(f) for f in fs] for s, fs in bank.facts.items()},
    }
    return dict(
        mode=effective_mode,
        requested_mode=request.mode,
        fallback_reason=(fallback_reason or "Dense model not supplied")
        if effective_mode != request.mode
        else None,
        target_version=TARGET_VERSION,
        profile=profile,
        terms=results,
        years=years,
        final=final,
        excluded=exclusions,
        retrieval={i: asdict(r) for i, r in initial_retrieval.items()},
    )


def load_dense(
    graph: KnowledgeGraph,
    cache_dir: Path,
    *,
    offline: bool = True,
    device: str | None = None,
):
    """Explicit optional dependency/model fallback. Errors remain visible in the result."""
    try:
        return E5Retriever(graph, cache_dir, device=device, offline=offline), None
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        return None, f"{type(error).__name__}: {error}"
