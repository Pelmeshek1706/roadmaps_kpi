"""Plan a student's route from Drive records and confirmed elective offerings."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import fsum
from operator import itemgetter
from typing import Literal
import unicodedata

from pydantic import Field

from roadmaps_mvp.drive_keywords import course_keywords, profile_keywords
from roadmaps_mvp.drive_catalog import DEPARTMENTS, DriveCourse, key
from roadmaps_mvp.drive_topics import MIN_TOPIC_FIT, TOPICS, TopicMatcher, tokens
from roadmaps_mvp.models import CanonicalCourse, OutputSkillRef, StrictModel
from roadmaps_mvp.normalize import SkillResolver, build_skill_taxonomy
from roadmaps_mvp.course_profiles import build_canonical_course, build_quality_snapshot
from roadmaps_mvp.scoring import clamp, evidence_score, output_weight, prerequisite_fit
from roadmaps_mvp.student_skills import normalize_manual_student_skills

MAX_RECOMMENDATIONS = 4
CURRICULUM_VARIANTS = {
    "F6.01": "інтегровані інформаційні системи",
    "F6.02": "інформаційне забезпечення робототехнічних систем",
    "F6.03": "інформаційні управляючі системи та технології",
}
WEIGHTS = {"topic": 0.60, "new_skills": 0.25, "readiness": 0.10, "evidence": 0.05}
SKILL_EQUIVALENTS = {
    "python_basics": {"python_programming_basics"},
    "database_basics": {"database_fundamentals", "databases_basics"},
    "algorithms_and_data_structures": {"data_structures_algorithms"},
}
RELATED_FOUNDATIONS = {
    "programming_fundamentals": {"c_programming_basics", "structured_programming", "javascript_basics"},
    "algorithms_and_data_structures": {"sorting_algorithms", "searching_algorithms", "algorithm_complexity_analysis"},
    "discrete_mathematics": {"set_theory", "binary_relations", "boolean_algebra"},
}


# Directional coverage reviewed against the course outcomes. Each set must be
# documented by one course. The cap applies to the target skill only.
SKILL_COVERAGE = {
    "probability_theory": [(2, ("probability_computation", "probability_distribution_analysis"))],
    "discrete_mathematics": [(2, ("set_operations", "binary_relations_analysis", "combinatorial_generation"))],
    "os_command_line_basics": [(2, ("linux_cli", "operating_systems_fundamentals")),
                               (2, ("linux_command_line", "linux_process_management"))],
    "linux_basics": [(2, ("linux_cli", "linux_process_management", "bash_scripting"))],
    "boolean_logic": [(2, ("boolean_function_minimization",))],
    "digital_logic_design": [(2, ("digital_circuit_synthesis", "digital_circuit_simulation")),
                             (2, ("digital_circuit_design",))],
    "digital_electronics_fundamentals": [(2, ("digital_circuit_synthesis", "digital_circuit_simulation")),
                                         (2, ("digital_circuit_design",))],
    "computer_architecture_basics": [(2, ("processor_architecture_analysis",))],
    "database_basics": [(2, ("database_design", "sql_dml"))],
}


class ElectiveOffering(StrictModel):
    course_id: str
    specialty: Literal["121", "123", "126"]
    department: str | None = None
    semester: int = Field(ge=1, le=8)
    curriculum_variant: Literal["F6.01", "F6.02", "F6.03"] | None = None


@dataclass(frozen=True)
class RoadmapCatalog:
    records: list[DriveCourse]
    courses: dict[str, CanonicalCourse]
    resolver: SkillResolver
    keywords: dict[str, list[dict]]
    learning: dict[str, list[dict]]


def prepare_catalog(records: list[DriveCourse]) -> RoadmapCatalog:
    taxonomy = build_skill_taxonomy([row.raw for row in records if row.raw is not None])
    by_id = {entry.skill_id: entry for entry in taxonomy.skills}
    for primary, alternates in SKILL_EQUIVALENTS.items():
        existing = [by_id[skill_id] for skill_id in sorted({primary, *alternates}) if skill_id in by_id]
        if not existing:
            continue
        preferred = by_id.get(primary, existing[0])
        labels = {alias for entry in existing for alias in [entry.canonical_label, *entry.aliases]}
        by_id[primary] = preferred.model_copy(update={
            "skill_id": primary, "aliases": sorted(alternates | labels),
        })
        for alternate in alternates:
            by_id.pop(alternate, None)
    resolver = SkillResolver(taxonomy.model_copy(update={"skills": list(by_id.values())}))
    courses = {
        row.id: build_canonical_course(row.raw, row.id, row.path, resolver)
        for row in records if row.raw is not None
    }
    return RoadmapCatalog(
        records, courses, resolver, {r.id: course_keywords(r, resolver) for r in records},
        {identifier: learning_evidence(course) for identifier, course in courses.items()},
    )


def distinct_outputs(course: CanonicalCourse) -> dict[str, OutputSkillRef]:
    outputs = {}
    for output in course.output_skill_refs:
        existing = outputs.get(output.canonical_skill_id)
        if existing is None or (output.result_level, output_weight(output)) > (
            existing.result_level, output_weight(existing)
        ):
            outputs[output.canonical_skill_id] = output
    return outputs


def learning_evidence(course: CanonicalCourse) -> list[dict]:
    outputs = distinct_outputs(course)
    skills = [
        {"skill_id": skill_id, "level": output.result_level, "matched_outcomes": []}
        for skill_id, output in outputs.items() if output.result_level > 0
    ]
    documented = {identifier: skill for identifier, skill in outputs.items()
                  if skill.confidence != "low" and skill.evidence and skill.result_level > 0}
    for target, rules in SKILL_COVERAGE.items():
        for ceiling, required in rules:
            if all(identifier in documented for identifier in required):
                matches = [documented[identifier] for identifier in required]
                skills.append({"skill_id": target, "level": min(ceiling, *(x.result_level for x in matches)),
                               "matched_outcomes": [x.skill_label for x in matches]})
    return skills


def merge_outputs(
    bank: dict[str, int], sources: dict[str, list[dict]], course: CanonicalCourse, learning: list[dict],
    semester: int | None, kind: str, conditional: bool = False,
) -> None:
    for skill in learning:
        identifier, level = skill["skill_id"], skill["level"]
        if not conditional:
            bank[identifier] = max(bank.get(identifier, 0), level)
        sources[identifier].append({
            "course_id": course.course_id, "title": course.course_name, "semester": semester,
            "level": level, "kind": kind, "matched_outcomes": skill["matched_outcomes"], "conditional": conditional,
        })


def offering_index(
    records: list[DriveCourse],
    offerings: list[ElectiveOffering],
    specialty: str,
    department: str,
    curriculum_variant: str | None = None,
) -> dict[str, set[int]]:
    elective_ids = {row.id for row in records if row.specialty is None}
    index = defaultdict(set)
    for offering in offerings:
        identifier = unicodedata.normalize("NFC", offering.course_id)
        scope = key(offering.department) if offering.department is not None else None
        if identifier not in elective_ids:
            raise ValueError(f"Unknown elective in the schedule: {offering.course_id}")
        if scope is not None and scope not in DEPARTMENTS[offering.specialty]:
            raise ValueError(f"Unknown department in the schedule: {offering.department}")
        if offering.curriculum_variant is not None and offering.specialty != "126":
            raise ValueError("An offering variant requires specialty 126")
        if (
            offering.specialty == specialty
            and scope in (None, department)
            and offering.curriculum_variant in (None, curriculum_variant)
        ):
            index[identifier].add(offering.semester)
    return dict(index)


def future_skill_courses(
    curriculum: list[DriveCourse], catalog: RoadmapCatalog,
) -> dict[str, list[dict]]:
    sources = defaultdict(list)
    for row in curriculum:
        course = catalog.courses.get(row.id)
        if not (course and row.semesters):
            continue
        for skill in catalog.learning[row.id]:
            sources[skill["skill_id"]].append({
                "course_id": row.id, "title": row.title, "semester": row.semesters[-1],
                "level": skill["level"], "matched_outcomes": skill["matched_outcomes"],
            })
    return sources


def possible_matches(skill_id: str, bank: dict[str, int]) -> list[dict]:
    required = set(tokens(skill_id))
    related = []
    for existing, level in bank.items():
        if existing == skill_id:
            continue
        known = set(tokens(existing))
        shared = required & known
        if existing in RELATED_FOUNDATIONS.get(skill_id, ()) or (
            len(shared) >= 2 and len(shared) / len(required | known) >= 0.5
        ):
            related.append({"skill_id": existing, "level": level})
    return sorted(related, key=itemgetter("skill_id"))[:3]


def score_candidate(
    row: DriveCourse,
    course: CanonicalCourse | None,
    thematic: dict,
    bank: dict[str, int],
    baseline: dict[str, int],
    sources: dict[str, list[dict]],
    later_mandatory: dict[str, list[dict]],
    topic_courses: dict[str, list[dict]],
    matcher: TopicMatcher,
    semester: int,
    keywords: list[dict], known_keywords: set[str],
) -> dict:
    components = {"topic": thematic["score"], "new_skills": 0.0, "readiness": 0.0,
                  "evidence": 0.0}
    preparation, gained, outcomes, requirements = [], [], [], []
    if course is not None:
        components["readiness"], _ = prerequisite_fit(course, bank)
        assert row.raw is not None
        components["evidence"] = evidence_score(build_quality_snapshot(row.raw, row.id, row.path))
        weight_sum = increase = 0.0
        for output in distinct_outputs(course).values():
            existing = bank.get(output.canonical_skill_id, 0)
            relevance = matcher.skill_weight(output.skill_label, output.canonical_skill_id)
            weight = output_weight(output) * relevance
            if output.result_level <= 0:
                continue
            outcomes.append({"skill_id": output.canonical_skill_id, "skill": output.skill_label,
                             "level": output.result_level, "starting_level": baseline.get(output.canonical_skill_id),
                             "level_before_course": bank.get(output.canonical_skill_id), "importance": output.importance,
                             "topic_related": bool(relevance)})
            weight_sum += weight
            ratio = min(1.0, existing / output.result_level)
            certainty = 1.0 if output.canonical_skill_id in bank else 0.5
            increase += weight * (1 - ratio) * certainty
            if existing < output.result_level:
                gained.append({"skill": output.skill_label, "from": existing, "to": output.result_level,
                               "topic_related": bool(relevance)})
        if weight_sum:
            components["new_skills"] = increase / weight_sum
        for skill in course.input_skill_refs:
            identifier = skill.canonical_skill_id
            level = bank.get(identifier)
            meets = (level or 0) >= skill.min_level_required
            skill_sources = sources.get(identifier, [])
            contingent = [source for source in skill_sources if source.get("conditional")
                          and source["level"] >= skill.min_level_required]
            if baseline.get(identifier, 0) >= skill.min_level_required:
                status = "starting"
            elif meets:
                status = "projected"
            else:
                status = "conditional" if contingent else "missing"
            providers = [
                source for source in later_mandatory.get(identifier, [])
                if source["semester"] >= semester and source["level"] >= skill.min_level_required
                and source["course_id"] != row.id
            ]
            providers.sort(key=itemgetter("semester", "title"))
            related = [] if meets else possible_matches(identifier, bank)
            inferred = {}
            if not meets:
                for concept in sorted(matcher.concepts(skill.skill_label) | matcher.concepts(identifier)):
                    for candidate in topic_courses.get(concept, []):
                        if candidate["course_id"] != row.id:
                            inferred[candidate["course_id"]] = candidate
            possible_courses = sorted(inferred.values(), key=lambda item: (
                item["semester"] >= semester, -item["strength"], item["semester"], item["title"]
            ))[:3]
            requirement = {
                "skill_id": identifier, "skill": skill.skill_label, "importance": skill.importance,
                "required_level": skill.min_level_required, "starting_level": baseline.get(identifier),
                "profile_level": level, "meets": meets, "status": status,
                "sources": skill_sources.copy(),
                "next_step": "mandatory_course" if providers else "verify_or_study",
                "provider": providers[0] if providers else None,
                "possible_matches": [
                    {**candidate, "sources": sources.get(candidate["skill_id"], []).copy()} for candidate in related
                ],
                "possible_courses": possible_courses,
            }
            requirements.append(requirement)
            if skill.importance == "required" and not meets:
                preparation.append(requirement)
    topical_keywords = [k for k in keywords if matcher.skill_weight(k["label"], k["id"])]
    if topical_keywords:
        total = sum(k["strength"] for k in topical_keywords)
        fresh = sum(k["strength"] for k in topical_keywords if k["id"] not in known_keywords)
        # Keyword coverage complements measured level gains and never establishes readiness.
        components["new_skills"] = 0.6 * components["new_skills"] + 0.4 * fresh / total
    contributions = {name: WEIGHTS[name] * value for name, value in components.items()}
    return {
        "course_id": row.id, "title": row.title, "kind": "mandatory" if row.specialty else "elective",
        "year": row.year, "group": row.group, "score": round(clamp(fsum(contributions.values())), 4),
        "components": {name: round(value, 4) for name, value in components.items()},
        "weighted_contributions": {name: round(value, 4) for name, value in contributions.items()},
        "matched_concepts": thematic["matched_concepts"], "topic_role": thematic["role"],
        "topic_signals": thematic["signals"], "skills_gained": gained, "preparation": preparation,
        "top_keywords": keywords[:5], "outcomes": outcomes, "requirements": requirements, "has_skill_profile": course is not None,
        "comparison_semester": semester, "topic_relevant": thematic["score"] >= MIN_TOPIC_FIT,
        "readiness_status": (
            "unknown" if course is None or not course.input_skill_refs
            else "preparation" if preparation else "ready"
        ),
        "catalog_issues": list(row.issues),
    }


def plan_drive_roadmap(
    catalog: RoadmapCatalog, *, specialty: str, department: str | None, year: int,
    semester: int = 1, topic: str, manual_skills: list[str] | None = None,
    unfinished: set[str] | None = None, offerings: list[ElectiveOffering] | None = None,
    choices: dict[int, list[str]] | None = None, completed_electives: list[str] | None = None,
    completed_by_term: dict[int, list[str]] | None = None, curriculum_variant: str | None = None,
) -> dict:
    if specialty not in DEPARTMENTS or year not in range(1, 5) or semester not in (1, 2):
        raise ValueError("Choose specialty 121, 123 or 126, year 1–4 and semester within the year 1 or 2")
    department = key(department) if department else ("default" if specialty != "121" else "")
    if department not in DEPARTMENTS[specialty]:
        raise ValueError(f"Choose a department for {specialty}: {', '.join(DEPARTMENTS[specialty])}")
    if topic not in TOPICS:
        raise ValueError(f"Choose a topic: {', '.join(TOPICS)}")

    start = (year - 1) * 2 + semester
    excluded = {unicodedata.normalize("NFC", value) for value in (unfinished or set())}
    curriculum = [row for row in catalog.records if (row.specialty, row.department) == (specialty, department)]
    if specialty == "126" and curriculum_variant is None:
        curriculum_variant = "F6.01"
    if curriculum_variant is not None:
        if specialty != "126" or curriculum_variant not in CURRICULUM_VARIANTS:
            raise ValueError("Unknown curriculum variant for this programme.")
        curriculum = [row for row in curriculum if all(
            name not in key(row.id) or code == curriculum_variant for code, name in CURRICULUM_VARIANTS.items()
        )]
    if not curriculum:
        raise ValueError(f"No curriculum records for {specialty}/{department}")
    electives = [row for row in catalog.records if row.specialty is None]
    history = elective_history(electives, start, completed_by_term, completed_electives)
    prior_elective_ids = set(history)
    schedule = offering_index(catalog.records, offerings or [], specialty, department, curriculum_variant)
    current_subjects = [row for row in curriculum if row.semesters and row.semesters[-1] < start]
    valid_exclusions = {row.id for row in current_subjects}
    if excluded - valid_exclusions:
        raise ValueError("Unfinished course IDs must belong to earlier semesters of the selected curriculum")
    bank, used, gaps = {}, [], []
    sources = defaultdict(list)
    for row in current_subjects:
        if row.id in excluded:
            continue
        model = catalog.courses.get(row.id)
        if model is not None:
            merge_outputs(bank, sources, model, catalog.learning[row.id], row.semesters[-1], "prior_course")
            used.append(row.title)
        else:
            gaps.append(row.title)
    for row in electives:
        if row.id not in prior_elective_ids:
            continue
        model = catalog.courses.get(row.id)
        if model is not None:
            merge_outputs(bank, sources, model, catalog.learning[row.id], history[row.id], "completed_elective")
            used.append(row.title)
        else:
            gaps.append(row.title)
    manual, unknown = normalize_manual_student_skills(manual_skills or [], catalog.resolver)
    for skill in manual:
        bank[skill.skill_id] = max(bank.get(skill.skill_id, 0), skill.level)
        sources[skill.skill_id].append({"title": "Self-reported", "level": skill.level, "kind": "manual"})
    baseline = dict(sorted(bank.items()))
    baseline_sources = {identifier: items.copy() for identifier, items in sources.items()}

    completed = [(row, row.semesters[-1]) for row in current_subjects if row.id not in excluded]
    completed.extend((row, history[row.id]) for row in electives if row.id in history)
    keyword_profile = profile_keywords(completed, catalog.keywords)
    known_keywords = {item["id"] for item in keyword_profile} | set(baseline)
    matcher = TopicMatcher(topic)
    match_by_course = {row.id: matcher.match(row) for row in curriculum + electives}
    relevant = {course_id for course_id, match in match_by_course.items() if match["score"] >= MIN_TOPIC_FIT}
    providers = future_skill_courses(curriculum, catalog)
    topic_courses = defaultdict(list)
    for row in curriculum:
        if not row.semesters:
            continue
        for signal in match_by_course[row.id]["signals"]:
            if signal["strength"] >= 0.35 and (
                {"title", "domain_scores"}.intersection(signal["fields"]) or match_by_course[row.id]["score"] >= 0.50
            ):
                topic_courses[signal["concept"]].append({
                    "course_id": row.id, "title": row.title, "semester": row.semesters[-1],
                    "strength": signal["strength"],
                })
    terms, selected, unscheduled = [], prior_elective_ids.copy(), {}
    scheduled_ids = {unicodedata.normalize("NFC", o.course_id) for o in (offerings or [])}
    pending = [
        row for row in electives if row.id not in scheduled_ids and row.id not in prior_elective_ids and row.id in relevant
        and (row.year is None or row.year >= year)
    ]
    normalized_choices = {
        term: {unicodedata.normalize("NFC", identifier) for identifier in ids}
        for term, ids in (choices or {}).items()
    }
    for term, ids in normalized_choices.items():
        if term not in range(start, 9) or any(term not in schedule.get(identifier, ()) for identifier in ids):
            raise ValueError(f"Selected electives need a confirmed offering in semester {term}")

    def ranked(row: DriveCourse, term: int) -> dict:
        return score_candidate(
            row, catalog.courses.get(row.id), match_by_course[row.id], bank, baseline, sources, providers,
            topic_courses, matcher, term, catalog.keywords[row.id], known_keywords,
        )

    for term in range(start, 9):
        mandatory = [row for row in curriculum if term in row.semesters]
        confirmed = [row for row in electives if term in schedule.get(row.id, ()) and row.id not in selected]
        choices_here = normalized_choices.get(term, set())
        if choices_here & selected:
            raise ValueError("An elective can only be selected once")
        mandatory_cards = [ranked(row, term) for row in mandatory]
        confirmed_cards = [ranked(row, term) for row in confirmed if row.id in relevant or row.id in choices_here]
        comparison_year = (term + 1) // 2
        pending_cards = [{**ranked(row, term), "availability": "unconfirmed"}
                         for row in pending if row.year == comparison_year]
        pending_cards.sort(key=lambda item: (-item["score"], item["title"].casefold(), item["course_id"]))
        if term == start:
            for row in pending:
                if row.year is None:
                    unscheduled[row.id] = {**ranked(row, term), "availability": "unconfirmed"}
        candidates = [
            item for row, item in zip(mandatory, mandatory_cards)
            if item["topic_relevant"] and row.semesters[0] == term
        ] + confirmed_cards
        candidates.sort(key=lambda item: (-item["score"], item["title"].casefold(), item["course_id"]))
        ready = [item for item in candidates if item["readiness_status"] == "ready" and item["course_id"] in relevant]
        accepted = [item for item in candidates if item["course_id"] in choices_here and item["readiness_status"] == "ready"]
        terms.append({
            "semester": term, "year": (term + 1) // 2, "semester_within_year": 1 + (term - 1) % 2,
            "mandatory": mandatory_cards, "scheduled_candidates": candidates,
            "recommendations": ready[:MAX_RECOMMENDATIONS],
            "other_ready": ready[MAX_RECOMMENDATIONS:],
            "after_preparation": [item for item in candidates if item["readiness_status"] != "ready"],
            "elective_candidates": pending_cards,
            "selected_electives": accepted,
        })
        for row, card in zip(mandatory, mandatory_cards):
            if row.semesters[-1] != term or row.id not in catalog.courses:
                continue
            conditional = card["readiness_status"] != "ready"
            merge_outputs(bank, sources, catalog.courses[row.id], catalog.learning[row.id], term,
                          "projected_course", conditional=conditional)
            if not conditional:
                known_keywords.update(x["id"] for x in catalog.keywords[row.id])
        for item in accepted:
            identifier = item["course_id"]
            selected.add(identifier)
            known_keywords.update(x["id"] for x in catalog.keywords[identifier])
            merge_outputs(bank, sources, catalog.courses[identifier], catalog.learning[identifier],
                          term, "projected_elective")

    place_flexible_electives(terms, catalog.keywords)
    for term in terms:
        for entry in term["elective_candidates"]:
            if entry["comparison_semester"] == entry["preferred_semester"]:
                unscheduled[entry["course_id"]] = entry
    for term in terms:
        for entry in term["suggested_path"]:
            if entry["availability"] == "suggested":
                unscheduled[entry["course_id"]] = entry

    options = sorted(unscheduled.values(), key=lambda item: (item["year"] or 9, -item["score"], item["title"].casefold()))
    return {
        "profile": {"specialty": specialty, "department": department, "current_year": year, "current_semester": start,
                    "topic": topic, "used_courses": used, "missing_course_profiles": gaps,
                    "unfinished": sorted(excluded), "baseline": baseline, "baseline_sources": baseline_sources,
                    "completed_electives": sorted(prior_elective_ids), "curriculum_variant": curriculum_variant,
                    "top_skills": keyword_profile[:5],
                    "keyword_count": len(keyword_profile), "history": history,
                    "unknown_manual_skills": unknown},
        "catalog": {"count": len(catalog.records), "usable_skill_profiles": len(catalog.courses),
                    "elective_count": len(electives),
                    "issues": dict(Counter(issue for row in catalog.records for issue in row.issues)),
                    "curriculum_last_recorded_semester": max(
                        (row.semesters[-1] for row in curriculum if row.semesters), default=None
                    )},
        "weights": WEIGHTS.copy(), "topic_threshold": MIN_TOPIC_FIT, "terms": terms,
        "unscheduled_electives": options,
    }


def elective_history(electives, start, history, legacy_ids):
    by_id = {row.id: row for row in electives}
    completed = {}
    counts = Counter()
    for term, identifiers in (history or {}).items():
        if term not in range(3, start):
            raise ValueError("Choose electives only from completed semesters, starting in Year 2.")
        for raw_id in identifiers:
            identifier = unicodedata.normalize("NFC", raw_id)
            row = by_id.get(identifier)
            if row is None or row.year != (term + 1) // 2:
                raise ValueError("Choose an elective from that academic year's catalog.")
            if identifier in completed:
                raise ValueError("A completed elective can be counted only once.")
            counts[term] += 1
            if counts[term] > (3 if term % 2 else 4):
                raise ValueError(f"Too many completed electives for Semester {term}.")
            completed[identifier] = term
    # Older callers supplied the completed courses without term information.
    for raw_id in legacy_ids or []:
        identifier = unicodedata.normalize("NFC", raw_id)
        row = by_id.get(identifier)
        if row is None or not row.year or row.year * 2 - 1 >= start:
            raise ValueError("Completed electives must belong to an earlier term of the catalog year.")
        if identifier in completed:
            continue
        terms = range(row.year * 2 - 1, min(row.year * 2 + 1, start))
        slot = next((t for t in terms if counts[t] < (3 if t % 2 else 4)), None)
        if slot is None:
            raise ValueError("Too many completed electives for this academic year.")
        counts[slot] += 1
        completed[identifier] = None
    return completed


def term_comparison(entry):
    gaps = entry["preparation"]
    return {
        "semester": entry["comparison_semester"],
        "required_count": sum(skill["importance"] == "required" for skill in entry["requirements"]),
        "readiness": entry["components"]["readiness"],
        "readiness_status": entry["readiness_status"],
        "missing": [gap["skill"] for gap in gaps if gap["status"] == "missing"],
        "conditional": [gap["skill"] for gap in gaps if gap["status"] == "conditional"],
        "concurrent": [{"skill": gap["skill"], "title": gap["provider"]["title"],
                        "course_id": gap["provider"]["course_id"]}
                       for gap in gaps if gap["provider"] and gap["provider"]["semester"] == entry["comparison_semester"]],
    }


def term_fit(comparison):
    # Prefer entry coverage. A concurrent provider breaks a tie between two
    # incomplete terms, while the prerequisite still remains open at entry.
    return (len(comparison["missing"]), len(comparison["conditional"]), -comparison["readiness"],
            -len(comparison["concurrent"]))


def place_flexible_electives(terms, keyword_index):
    by_course = defaultdict(list)
    for term in terms:
        for entry in term["elective_candidates"]:
            by_course[entry["course_id"]].append(entry)
    for entries in by_course.values():
        comparisons = [term_comparison(entry) for entry in entries]
        best = min(comparisons, key=lambda fit: (term_fit(fit), fit["semester"]))
        for entry, comparison in zip(entries, comparisons):
            entry.update(semester_comparison=comparisons, preferred_semester=best["semester"],
                         preferred_fit=term_fit(comparison) == term_fit(best))

    seen, covered = set(), set()
    for term in terms:
        candidates = [{**item, "availability": "scheduled"} for item in term.pop("scheduled_candidates")
                      if item["topic_relevant"]]
        candidates.extend({**item, "availability": "suggested"} for item in term["elective_candidates"]
                          if item["preferred_fit"])
        # If both terms have the same fit, a course that did not make the
        # first term's shortlist can still compete for a seat in the second.
        term["suggested_path"] = suggest_path([item for item in candidates if item["course_id"] not in seen],
                                              keyword_index, covered, 3 if term["semester"] % 2 else 4)
        for item in term["suggested_path"]:
            seen.add(item["course_id"])
            covered.update(x["id"] for x in keyword_index[item["course_id"]][:5])


def suggest_path(candidates, keyword_index, earlier, limit):
    """Select a term's slate greedily by relevance, gaps and keyword overlap."""
    selected = []
    covered = set(earlier)
    electives = 0
    while candidates and len(selected) < MAX_RECOMMENDATIONS:
        scored = []
        for item in candidates:
            if item["kind"] == "elective" and electives >= limit:
                continue
            terms = {x["id"] for x in keyword_index[item["course_id"]][:5]}
            overlap = len(terms & covered) / max(1, len(terms))
            overlap_penalty = .10 * overlap
            required = sum(skill["importance"] == "required" for skill in item["requirements"])
            open_gaps = sum(0.5 if gap["status"] == "conditional" else 1 for gap in item["preparation"])
            gap_penalty = .15 * open_gaps / max(1, required)
            if item["readiness_status"] == "unknown":
                gap_penalty = .10
            priority = round(item["score"] - overlap_penalty - gap_penalty, 4)
            scored.append((priority, item, terms, overlap_penalty, gap_penalty))
        if not scored:
            break
        priority, item, terms, overlap, gaps = min(
            scored, key=lambda x: (-x[0], -x[1]["components"]["topic"], x[1]["course_id"])
        )
        candidates.remove(item)
        selected.append({**item, "path_priority": priority, "placement_penalty": round(overlap, 4),
                         "readiness_penalty": round(gaps, 4)})
        covered.update(terms)
        electives += item["kind"] == "elective"

    return selected
