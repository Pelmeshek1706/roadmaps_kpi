"""Independent, hash-joined evaluation. This module is never imported by the planner."""

from __future__ import annotations

import csv
import unicodedata
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from itertools import groupby
from math import log2
from pathlib import Path
from time import perf_counter

from .graph import TARGET, KnowledgeGraph, goal_value
from .planner import PlanRequest, capacity, plan_data_science
from .retrieval import retrieve

PROFILES = {
    "121-IPI": PlanRequest(),
    "121-OT": PlanRequest(department="от"),
    "123": PlanRequest(specialty="123", department=None),
    **{
        f"126-{v}": PlanRequest(specialty="126", department=None, curriculum_variant=v)
        for v in ("F6.01", "F6.02", "F6.03")
    },
    "123-skills": PlanRequest(
        specialty="123",
        department=None,
        manual_skills=("python_basics", "probability_theory"),
    ),
}
METHODS = (
    "dictionary",
    "domain",
    "graph",
    "graph_optimized",
    "graph_only",
    "hybrid_graph",
)


def load_reference(graph: KnowledgeGraph, path: Path):
    grades, unmatched, changed, unknown = {}, [], [], []
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            i = unicodedata.normalize("NFC", row["course_id"])
            if i in seen:
                raise ValueError(f"Duplicate reference course ID: {i}")
            seen.add(i)
            if i not in graph.records:
                unmatched.append(i)
            elif (
                sha256(graph.records[i].path.read_bytes()).hexdigest() != row["sha256"]
            ):
                changed.append(i)
            elif not row["grade"]:
                unknown.append(i)
            else:
                grades[i] = int(row["grade"])
    return grades, dict(
        assessed=len(grades),
        unmatched=unmatched,
        modified=changed,
        unknown=unknown,
        unlabeled=sorted(graph.records.keys() - seen),
    )


def metrics(scores, selected, grades, budget):
    ids = set(scores) & grades.keys()
    selection = set(selected) & ids
    relevant = {i for i in ids if grades[i] >= 2}
    core = {i for i in ids if grades[i] == 3}
    tp = len(selection & relevant)
    ranking = sorted(ids, key=lambda i: (-scores[i], i))
    gains, positive = [], []
    for _, group in groupby(ranking, key=lambda i: scores[i]):
        block = list(group)
        gains.extend([sum(2 ** grades[i] - 1 for i in block) / len(block)] * len(block))
        positive.extend([len(relevant.intersection(block)) / len(block)] * len(block))

    def dcg(values):
        return sum(v / log2(r + 2) for r, v in enumerate(values[:20]))

    ideal = dcg(sorted((2 ** grades[i] - 1 for i in ids), reverse=True))
    return dict(
        assessed=len(ids),
        selected=len(selection),
        tp=tp,
        fp=len(selection - relevant),
        fn=len(relevant - selection),
        core=len(selection & core),
        precision=tp / len(selection) if selection else 0,
        recall=tp / len(relevant) if relevant else 0,
        f1=2 * tp / (len(selection) + len(relevant)) if selection or relevant else 0,
        ndcg20=dcg(gains) / ideal if ideal else 0,
        relevant_at_equal_budget=sum(positive[:budget]),
        budget=budget,
        missed_core=sorted(core - selection),
        false_negatives=sorted(relevant - selection),
        false_positives=sorted(selection - relevant),
    )


def retrieval_benchmark(graph, grades, dense=None):
    rows = retrieve(graph, {}, dense)
    budget = sum(graph.dictionary[i] >= 0.15 for i in grades)
    values = {
        "dictionary": graph.dictionary,
        "domain": graph.domain,
        "graph": graph.graph_scores,
        "graph_only": {i: r.graph for i, r in rows.items()},
    }
    if dense is not None:
        values["dense"] = {i: r.dense or 0 for i, r in rows.items()}
        values["hybrid_graph"] = {i: r.rrf for i, r in rows.items()}
    result = []
    for mode, scores in values.items():
        if mode in ("graph_only", "hybrid_graph"):
            selected = {i for i, r in rows.items() if r.eligible}
        elif mode == "dense":
            selected = set(sorted(grades, key=lambda i: (-scores[i], i))[:budget])
        else:
            selected = {i for i, v in scores.items() if v >= 0.15}
        result.append(dict(method=mode, **metrics(scores, selected, grades, budget)))
    return result


def summarize(graph, plan, grades):
    cards = [c for t in plan["terms"] for c in t["electives"]]
    chosen = {c["course_id"] for c in cards}
    assessed = chosen & grades.keys()
    relevant = {i for i in assessed if grades[i] >= 2}
    available = {r["course_id"] for y in plan["years"] for r in y["candidates"]}
    eligible_core = {i for i in available if grades.get(i) == 3}
    eligible_relevant = {i for i in available if grades.get(i, -1) >= 2}
    timing = {
        c["course_id"]: c["end_term"]
        for t in plan["terms"]
        for c in t["mandatory"] + t["electives"]
    }
    entries = {
        c["course_id"]: c["entry_term"]
        for t in plan["terms"]
        for c in t["mandatory"] + t["electives"]
    }
    statuses = Counter(c["status"] for c in cards)
    late = same = 0
    for c in cards:
        for req in c["requirements"]:
            if req["importance"] != "required" or not req["gap"]:
                continue
            dates = [
                timing[i]
                for i in graph.providers.get((req["skill"], req["level"]), ())
                if i in timing and i != c["course_id"]
            ]
            same += c["entry_term"] in dates
            late += any(t > c["entry_term"] for t in dates)
    pairs = [
        (i, j)
        for i, j in graph.pedagogy
        if i in timing and j in entries and (i in chosen or j in chosen)
    ]
    special = {j for i, j in pairs}
    foundations_first = sum(
        any(timing[i] < entries[j] for i, k in pairs if k == j) for j in special
    )
    counts = Counter(s for c in cards for s in graph.levels[c["course_id"]])
    weights = sum(c.priority for c in TARGET)
    return dict(
        selected=len(cards),
        assessed=len(assessed),
        relevant=len(relevant),
        core=sum(grades.get(i) == 3 for i in chosen),
        unknown_grade=len(chosen - assessed),
        precision=len(relevant) / len(assessed) if assessed else 0,
        recall=len(relevant) / len(eligible_relevant) if eligible_relevant else 0,
        f1=2 * len(relevant) / (len(assessed) + len(eligible_relevant))
        if assessed or eligible_relevant
        else 0,
        omitted_core=sorted(eligible_core - chosen),
        ready=statuses["ready"],
        conditional=statuses["conditional"],
        preparation=statuses["preparation"],
        unknown=statuses["unknown"],
        missing=sum(c["missing"] for c in cards),
        strict_gaps=sum(c["strict_missing"] for c in cards),
        same_term=same,
        late=late,
        foundation_first=foundations_first,
        specializations=len(special),
        strict_goal=goal_value(plan["final"]["strict"]) / weights,
        scenario_goal=goal_value(plan["final"]["scenario"]) / weights,
        starting_goal=goal_value(plan["profile"]["scenario"]) / weights,
        duplicate_skill_mentions=sum(n - 1 for n in counts.values()),
        distinct_outcomes=len(counts),
        empty_terms=sum(not t["electives"] for t in plan["terms"]),
        scope_ok=all(
            graph.records[c["course_id"]].year == (t["semester"] + 1) // 2
            for t in plan["terms"]
            for c in t["electives"]
        ),
        slots_ok=all(
            len(t["electives"]) <= capacity(t["semester"]) for t in plan["terms"]
        ),
        unique_ok=len(chosen) == len(cards),
        learning_steps=sum(len(y["sequence"]) for y in plan["years"]),
        feasible_orders=sum(y["order_count"] for y in plan["years"]),
        maximum_order_count=max((y["order_count"] for y in plan["years"]), default=0),
        parallel_steps=sum(
            bool(s["parallel_with"]) for y in plan["years"] for s in y["sequence"]
        ),
        sequence_ok=all(
            list(y["order"]) == [s["course_id"] for s in y["sequence"]]
            and set(y["before_order"]) == set(y["order"])
            and all(
                a["semester"] <= b["semester"]
                for a, b in zip(y["sequence"], y["sequence"][1:])
            )
            for y in plan["years"]
        ),
        ordered_titles=[s["title"] for y in plan["years"] for s in y["sequence"]],
        titles=[c["title"] for c in cards],
    )


def compare_profiles(graph, grades, dense=None, profiles=None, methods=METHODS):
    summaries, plans = [], {}
    for name, request in (profiles or PROFILES).items():
        plans[name] = {}
        for mode in methods:
            if mode == "hybrid_graph" and dense is None:
                continue
            start = perf_counter()
            plan = plan_data_science(
                graph,
                replace(request, mode=mode),
                dense=dense if mode == "hybrid_graph" else None,
            )
            elapsed = perf_counter() - start
            plans[name][mode] = plan
            summaries.append(
                dict(
                    profile=name,
                    method=mode,
                    seconds=elapsed,
                    **summarize(graph, plan, grades),
                )
            )
    # Match the smallest selected count within each profile and academic year.
    # Subselect by each method's own pre-judgment rank, never by the reference grade.
    for row in summaries:
        profile_plans = plans[row["profile"]]
        plan = profile_plans[row["method"]]
        matched = []
        for year in plan["years"]:
            y = year["year"]
            budget = min(
                len(next(x["chosen"] for x in p["years"] if x["year"] == y))
                for p in profile_plans.values()
            )
            selected = [
                r for r in year["candidates"] if r["course_id"] in year["chosen"]
            ]
            method = row["method"]
            if method in ("graph", "graph_optimized"):
                scores = graph.graph_scores
            elif method in ("dictionary", "domain"):
                scores = getattr(graph, method)
            else:
                scores = {r["course_id"]: r["score"] for r in selected}
            matched.extend(
                r["course_id"]
                for r in sorted(
                    selected, key=lambda r: (-scores[r["course_id"]], r["course_id"])
                )[:budget]
            )
        row["matched_budget"] = len(matched)
        row["matched_assessed"] = sum(i in grades for i in matched)
        row["matched_relevant"] = sum(grades.get(i, -1) >= 2 for i in matched)
    return summaries, plans
