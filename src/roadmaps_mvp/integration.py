"""Versioned, compact view of the shared Data Science planner for FICE Space."""

import json
import re
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from typing import Literal

from pydantic import Field

from roadmaps_mvp.drive_catalog import key
from roadmaps_mvp.drive_roadmap import CURRICULUM_VARIANTS, ElectiveOffering
from roadmaps_mvp.ds_planner import TARGET, TARGET_VERSION
from roadmaps_mvp.ds_planner.graph import Kind
from roadmaps_mvp.ds_planner.graph import coverage as competency_coverage
from roadmaps_mvp.ds_planner.skill_normalization import (
    catalog_fingerprint,
    fingerprint_json,
    normalization_fingerprint,
    reviewed_label,
)
from roadmaps_mvp.web_plan import ASSETS, DataSciencePlanner, RoadmapRequest

PROGRAMMES = (
    ("121-ipi", "121", "іпі", None, "121 · ІПІ · ІПЗІС"),
    ("121-ot", "121", "от", None, "121 · ОТ · ІПЗКС"),
    ("123", "123", None, None, "123 · Комп’ютерна інженерія"),
    ("126-f601", "126", None, "F6.01", "126 · Інтегровані інформаційні системи"),
    (
        "126-f602",
        "126",
        None,
        "F6.02",
        "126 · Інформаційне забезпечення робототехнічних систем",
    ),
    (
        "126-f603",
        "126",
        None,
        "F6.03",
        "126 · Інформаційні управляючі системи та технології",
    ),
)

TARGET_LABELS = {
    "python": "Python і програмування",
    "linear_algebra": "Лінійна алгебра",
    "calculus": "Математичний аналіз та оптимізація",
    "probability": "Теорія ймовірностей",
    "statistics": "Статистика",
    "sql": "SQL та отримання даних",
    "preparation": "Підготовка даних",
    "eda": "Розвідувальний аналіз і візуалізація",
    "ml": "Машинне навчання",
    "evaluation": "Оцінювання моделей",
    "reproducibility": "Відтворюваність",
    "project": "Практичний проєкт",
    "specialization": "Спеціалізація",
    "engineering": "Інженерне застосування",
}


class IntegrationRequest(RoadmapRequest):
    topic: Literal["data-science"] = "data-science"
    offerings: list[ElectiveOffering] = Field(default_factory=list, max_length=2000)
    expected_version: str | None = None


def course_key(identifier: str) -> str:
    return sha256(identifier.encode()).hexdigest()[:32]


def programme_matches(row, programme) -> bool:
    _, specialty, department, variant, _ = programme
    return (row.specialty, row.department) == (specialty, department or "default") and (
        not variant
        or all(
            name not in key(row.id) or code == variant
            for code, name in CURRICULUM_VARIANTS.items()
        )
    )


def pick(value: dict, *fields: str) -> dict:
    return {field: value[field] for field in fields if field in value}


def preparation_needed(task: dict) -> bool:
    # Inferred requirements are catalog uncertainty, not work assigned to the student.
    return task["verified_requirement"] and task["current_level"] < task["level"]


def student_status(card: dict, start: int) -> str:
    if card["entry_term"] < start:
        return "ongoing"
    if any(preparation_needed(task) for task in card["preparation"]):
        return "preparation"
    if card["unknown"] and (
        f"verify-course:{card['course_id']}" in card["conditions"]
        or any(
            r["importance"] == "required" and not r["verified"] and r["gap"] > 0
            for r in card["requirements"]
        )
    ):
        return "unknown"
    if any(
        r["importance"] == "required" and r["support"] and r["support"]["term"] >= start
        for r in card["requirements"]
    ):
        return "conditional"
    return "ready"


def direction_courses(plan: dict, graph) -> dict[str, dict]:
    """Show academic courses that actually contribute to the Data Science route."""
    cards = {
        card["course_id"]: card
        for term in reversed(plan["terms"])
        for card in term["mandatory"] + term["electives"]
    }
    selected = {
        card["course_id"] for term in plan["terms"] for card in term["electives"]
    }
    # Keep the entire academic curriculum in the calculation. The student-facing
    # route highlights relevant past courses and mandatory courses in scope.
    scope = (
        set(plan["profile"]["completed"])
        | set(plan["profile"]["unfinished"])
        | (cards.keys() - selected)
    )
    relevant = {}
    for identifier in sorted(scope):
        levels = graph.levels[identifier]
        competencies = [
            skill for skill, value in competency_coverage(levels).items() if value > 0
        ]
        # The same strong-domain threshold is used by the prerequisite graph.
        foundation = bool(levels) and graph.domain[identifier] >= 0.5
        if competencies or foundation:
            relevant[identifier] = {
                "competencies": competencies,
                "foundation": foundation,
                "prerequisite_for": set(),
            }

    # Include other courses only if a verified requirement of this particular
    # route actually uses their documented outcomes from an earlier semester.
    pending = set(relevant) | selected
    visited = set()
    while pending:
        identifier = pending.pop()
        if identifier in visited:
            continue
        visited.add(identifier)
        card = cards.get(identifier)
        if card is None:
            continue
        for requirement in card["requirements"]:
            support = requirement["support"]
            if (
                requirement["importance"] != "required"
                or not requirement["verified"]
                or not support
                or support["term"] >= card["entry_term"]
            ):
                continue
            for source in support["courses"]:
                if source not in scope or source == identifier:
                    continue
                relevance = relevant.setdefault(
                    source,
                    {
                        "competencies": [],
                        "foundation": False,
                        "prerequisite_for": set(),
                    },
                )
                relevance["prerequisite_for"].add(identifier)
                if source not in visited:
                    pending.add(source)

    return {
        identifier: {
            **item,
            "prerequisite_for": sorted(item["prerequisite_for"]),
        }
        for identifier, item in sorted(relevant.items())
    }


def choice_view(card: dict, start: int) -> dict:
    return {
        **pick(
            card,
            "course_id",
            "title",
            "group",
            "semester",
            "entry_term",
            "end_term",
            "availability",
            "status",
            "missing",
            "unknown",
            "readiness",
        ),
        "key": course_key(card["course_id"]),
        "fixed": card.get("annual_review", {}).get("reason") == "student choice",
        "student_status": student_status(card, start),
    }


def candidate_view(candidate: dict) -> dict:
    return {
        **pick(
            candidate,
            "course_id",
            "title",
            "dates",
            "assigned",
            "reason",
            "score",
            "readiness_by_date",
            "factors",
            "unlocks",
        ),
        "key": course_key(candidate["course_id"]),
    }


def step_view(step: dict) -> dict:
    return {
        **pick(
            step,
            "course_id",
            "step",
            "semester",
            "reason",
            "previous_course_id",
            "parallel_with",
        ),
        "key": course_key(step["course_id"]),
        "dependencies": [
            pick(
                dependency,
                "course_id",
                "skill",
                "required_level",
                "term",
                "kind",
                "credit",
            )
            for dependency in step["dependencies"]
        ],
    }


def preparation_view(task: dict) -> dict:
    return {
        **pick(
            task,
            "skill",
            "level",
            "deadline",
            "current_level",
            "dependent_course_id",
            "dependent_title",
            "verified_requirement",
        ),
        "providers": [
            pick(provider, "course_id", "term", "timely")
            for provider in task.get("providers", [])
        ],
    }


def weighted_coverage(coverage: dict[str, float]) -> float:
    return sum(c.priority * coverage[c.id] for c in TARGET) / sum(
        c.priority for c in TARGET
    )


THESIS_IDEAS = (
    (
        "Прогнозування попиту за історичними даними",
        "Порівняйте просту базову модель із моделлю часових рядів. Для вимірювання похибки розділіть дані за часом.",
        r"forecast|time.series|regression|прогноз|часов",
    ),
    (
        "Порівняння моделей класифікації зображень",
        "Навчіть базову модель і нейронну мережу та проаналізуйте їхні помилки на окремій тестовій вибірці.",
        r"image|computer vision|neural|зображен|нейрон",
    ),
    (
        "Класифікація українськомовних текстів",
        "Підготуйте розмічену вибірку, порівняйте способи представлення тексту та визначте точність і повноту для кожного класу.",
        r"text|nlp|natural.language|текст",
    ),
)


def thesis_ideas(plan: dict) -> list[dict]:
    selected = [c for term in plan["terms"] for c in term["electives"]]
    ideas = []

    def score(course, pattern):
        values = [course["title"], *(o["skill"] for o in course["outcomes"])]
        return sum(bool(re.search(pattern, value, re.IGNORECASE)) for value in values)

    for title, description, pattern in THESIS_IDEAS:
        ranked = [(score(course, pattern), course) for course in selected]
        candidates = [(match, course) for match, course in ranked if match]
        best = max(
            candidates,
            key=lambda item: (item[0], item[1].get("term_utility", {}).get("score", 0)),
            default=(0, None),
        )[1]
        ideas.append(
            {
                "title": title,
                "description": description,
                "course_id": best["course_id"] if best else None,
                "key": course_key(best["course_id"]) if best else None,
                "semester": best["semester"] if best else None,
            }
        )
    return ideas


class IntegrationPlanner:
    def __init__(self, planner: DataSciencePlanner, semantic_index: Path | None):
        self.planner = planner
        planner.load()
        graph = planner.graph
        package = Path(__file__).parent
        algorithm_files = (
            sorted(package.glob("*.py"))
            + sorted((package / "ds_planner").glob("*.py"))
            + sorted((package / "ds_planner").glob("*.json"))
            + [ASSETS / "uk_labels.json", ASSETS / "uk_descriptions.json"]
        )
        semantic_version = (
            sha256(semantic_index.read_bytes()).hexdigest()
            if planner.semantic_source == "precomputed-index" and semantic_index
            else "graph-only"
        )
        self.metadata = {
            "api_version": 1,
            "algorithm_version": fingerprint_json(
                [
                    (
                        p.relative_to(package).as_posix(),
                        sha256(p.read_bytes()).hexdigest(),
                    )
                    for p in algorithm_files
                ]
            ),
            "catalog_version": catalog_fingerprint(graph.records),
            "normalization_version": graph.normalization_version,
            "normalization_sha256": normalization_fingerprint(),
            "target_version": TARGET_VERSION,
            "target_sha256": fingerprint_json([asdict(c) for c in TARGET]),
            "semantic_version": semantic_version,
            "semantic_source": planner.semantic_source,
            "mode": "hybrid_graph" if planner.dense is not None else "graph_only",
            "fallback_reason": planner.dense_error,
        }
        self.metadata["version"] = fingerprint_json(self.metadata)
        self.direction = {
            "key": TARGET_VERSION,
            "title": "Data Science",
            "competencies": [
                {**asdict(c), "title_uk": TARGET_LABELS[c.id]} for c in TARGET
            ],
        }
        self.catalog = self._catalog()

    def _catalog(self) -> dict:
        records = self.planner.catalog.records
        programmes = []
        for programme in PROGRAMMES:
            programme_key, specialty, department, variant, title = programme
            semesters = {
                term
                for row in records
                if programme_matches(row, programme)
                for term in row.semesters
            }
            programmes.append(
                {
                    "key": programme_key,
                    "specialty": specialty,
                    "department": department,
                    "curriculum_variant": variant,
                    "title": title,
                    "missing_semesters": [
                        term for term in range(1, 9) if term not in semesters
                    ],
                }
            )
        courses = [
            {
                "id": row.id,
                "key": course_key(row.id),
                "title": row.title,
                "titles": self.planner.course_titles[row.id],
                "kind": "mandatory" if row.specialty else "elective",
                "programme_keys": [
                    p[0]
                    for p in PROGRAMMES
                    if not row.specialty or programme_matches(row, p)
                ],
                "year": row.year,
                "semesters": list(row.semesters),
                "group": row.group,
                "has_profile": row.raw is not None,
            }
            for row in records
        ]
        if len({c["key"] for c in courses}) != len(courses):
            raise ValueError("Catalog course keys are ambiguous")
        labels = json.loads((ASSETS / "uk_labels.json").read_text(encoding="utf-8"))
        skills = []
        for identifier in sorted(
            {node.id for node in self.planner.graph.nodes if node.kind == Kind.SKILL}
        ):
            label = reviewed_label(
                identifier, "en"
            ) or self.planner.catalog.resolver.canonical_label(identifier)
            label_uk = (
                reviewed_label(identifier)
                or labels.get(identifier.replace("_", " "))
                or labels.get(label.lower())
                or label
            )
            skills.append({"id": identifier, "label": label, "label_uk": label_uk})
        return {
            "metadata": self.metadata,
            "programmes": programmes,
            "courses": courses,
            "skills": skills,
            "direction": self.direction,
        }

    def calculate(self, request: IntegrationRequest) -> dict:
        plan = self.planner.plan(request, request.offerings)
        profile = plan["profile"]
        final = plan["final"]
        graph = self.planner.graph
        relevance = direction_courses(plan, graph)
        route_ids = set(relevance) | {
            card["course_id"] for term in plan["terms"] for card in term["electives"]
        }
        route_skills = {s for c in TARGET for track in c.tracks for s, _ in track}
        for identifier in route_ids:
            route_skills.update(graph.levels[identifier])
            route_skills.update(
                r.skill for r in graph.requirements[identifier] if r.verified
            )
        details = {}
        candidates = {
            card["course_id"]: candidate_view(card)
            for year in plan["years"]
            for card in year["candidates"]
        }
        identifiers = (
            set(profile["completed"]) | set(profile["unfinished"]) | set(candidates)
        )
        identifiers.update(row["course_id"] for row in plan["excluded"])
        for facts in profile["sources"].values():
            identifiers.update(i for fact in facts for i in fact["courses"])
        for term in plan["terms"]:
            identifiers.update(
                row["course_id"] for row in term["mandatory"] + term["electives"]
            )
        for identifier in sorted(identifiers):
            details[course_key(identifier)] = {
                "course_id": identifier,
                "course": self.planner.cards[identifier],
                "documented": plan["course_graph"].get(identifier)
                or self.planner.documented_course(identifier),
                "candidate": candidates.get(identifier),
                "occurrences": [],
            }
        terms = []
        for term in plan["terms"]:
            for card in term["mandatory"] + term["electives"]:
                details[course_key(card["course_id"])]["occurrences"].append(
                    {
                        **pick(
                            card,
                            "course_id",
                            "title",
                            "semester",
                            "entry_term",
                            "end_term",
                            "availability",
                            "status",
                            "missing",
                            "strict_missing",
                            "unknown",
                            "readiness",
                            "requirements",
                            "outcomes",
                            "conditions",
                            "learning_step",
                        ),
                        "preparation": [
                            preparation_view(task)
                            for task in card["preparation"]
                            if card["course_id"] in route_ids
                            and card["entry_term"] >= profile["start"]
                            and preparation_needed(task)
                        ],
                        "student_status": student_status(card, profile["start"]),
                        "fixed": card.get("annual_review", {}).get("reason")
                        == "student choice",
                        "utility": pick(
                            card.get("term_utility", {}), "score", "factors", "unlocks"
                        ),
                    }
                )
            terms.append(
                {
                    "semester": term["semester"],
                    "mandatory": [
                        choice_view(c, profile["start"])
                        for c in term["mandatory"]
                        if c["course_id"] in relevance
                    ],
                    "electives": [
                        choice_view(c, profile["start"]) for c in term["electives"]
                    ],
                    "entry": pick(
                        term["entry"], "strict_coverage", "scenario_coverage"
                    ),
                    "exit": pick(term["exit"], "strict_coverage", "scenario_coverage"),
                    "empty_reason": term["empty_reason"],
                }
            )
        coverage = {}
        for label, values in (
            ("starting", profile["strict_coverage"]),
            ("strict", final["strict_coverage"]),
            ("scenario", final["scenario_coverage"]),
        ):
            coverage[label] = {"values": values, "total": weighted_coverage(values)}
        summary = {
            "metadata": self.metadata,
            "profile": pick(
                profile,
                "specialty",
                "department",
                "variant",
                "start",
                "completed",
                "completed_electives",
                "unfinished",
                "unknown_manual",
                "missing_profiles",
                "unscheduled_curriculum",
                "inferred_elective_dates",
            ),
            "coverage": coverage,
            "years": [
                {
                    "year": year["year"],
                    "sequence": [step_view(s) for s in year["sequence"]],
                }
                for year in plan["years"]
            ],
            "terms": terms,
            "course_relevance": relevance,
            "preparation": [
                preparation_view(task)
                for task in profile["preparation_before_start"]
                + [
                    item
                    for term in plan["terms"]
                    for item in term["preparation_before_next"]
                ]
                if task["dependent_course_id"] in route_ids
                and task["deadline"] >= profile["start"] - 1
                and preparation_needed(task)
            ],
            "alternatives": [
                pick(row, "course_id", "title", "dates", "assigned", "reason", "key")
                for row in candidates.values()
            ],
            "excluded": [
                {**row, "key": course_key(row["course_id"])} for row in plan["excluded"]
            ],
            "thesis_ideas": thesis_ideas(plan),
            "skills": [
                {
                    "id": skill,
                    "level": level,
                    "source_keys": sorted(
                        {
                            course_key(i)
                            for fact in profile["sources"][skill]
                            for i in fact["courses"]
                        }
                    ),
                    "self_reported": any(
                        not fact["courses"] for fact in profile["sources"][skill]
                    ),
                }
                for skill, level in profile["strict"].items()
                if skill in route_skills
            ],
        }
        return {
            "summary": summary,
            "course_details": details,
            "skill_sources": profile["sources"],
        }
