"""Build the roadmap response shared by the local API and browser worker."""

import json
import re
from dataclasses import asdict
from pathlib import Path
from threading import RLock

from pydantic import Field, TypeAdapter

from roadmaps_mvp.drive_catalog import read_drive_catalog
from roadmaps_mvp.drive_roadmap import (
    ElectiveOffering,
    elective_history,
    plan_drive_roadmap,
    prepare_catalog,
)
from roadmaps_mvp.ds_planner import (
    TARGET,
    KnowledgeGraph,
    PlanRequest,
    plan_data_science,
)
from roadmaps_mvp.ds_planner.planner import capacity
from roadmaps_mvp.ds_planner.retrieval import INDEX_FILENAME, CosineTable
from roadmaps_mvp.models import StrictModel

ASSETS = Path(__file__).with_name("roadmap_web")
CYRILLIC = re.compile(r"[А-Яа-яІіЇїҐґЄє]")
INVALID_SETTINGS = (
    "Перевірте спеціальність, курс, семестр і список пройдених дисциплін."
)


def roadmap_error(message: str) -> dict[str, str]:
    return {"error": message, "error_uk": INVALID_SETTINGS}


class RoadmapRequest(StrictModel):
    specialty: str
    department: str | None = None
    year: int = Field(ge=1, le=4)
    semester: int = Field(ge=1, le=2)
    topic: str
    manual_skills: list[str] = Field(default_factory=list, max_length=50)
    completed_by_term: dict[int, list[str]] = Field(default_factory=dict)
    curriculum_variant: str | None = None
    completed_electives: list[str] = Field(default_factory=list)
    excluded_electives: list[str] = Field(default_factory=list)
    unfinished: list[str] = Field(default_factory=list)
    choices: dict[int, list[str]] = Field(default_factory=dict)


def course_cards(records) -> dict[str, dict]:
    translations = json.loads(
        (ASSETS / "uk_descriptions.json").read_text(encoding="utf-8")
    )
    cards = {}
    for row in records:
        profile = row.payload.get("course_profile")
        summary = (
            profile.get("one_sentence_summary") if isinstance(profile, dict) else None
        )
        original = (
            summary.strip()
            if isinstance(summary, str) and CYRILLIC.search(summary)
            else None
        )
        description = original or translations.get(row.id)
        if description:
            description = re.sub(r"\s*\[cite[^\]]*\]", "", description).strip()
        cards[row.id] = {
            "title": row.title,
            "titles": localized_titles(row),
            "description": description,
            "group": row.group,
            "revision": row.payload.get("modified"),
        }
    return cards


def localized_titles(row) -> dict[str, str]:
    names = row.payload.get("course_names")
    if not isinstance(names, dict):
        names = {}
    return {
        language: value.strip()
        if isinstance(value := names.get(language), str) and value.strip()
        else row.title
        for language in ("uk", "en")
    }


def resolved_history(catalog, request):
    start = 2 * (request.year - 1) + request.semester
    electives = [r for r in catalog.records if r.specialty is None]
    history = elective_history(
        electives, start, request.completed_by_term, request.completed_electives
    )
    terms = {}
    inferred = []
    for i, term in history.items():
        if term is not None:
            terms.setdefault(term, []).append(i)
    by_id = {r.id: r for r in electives}
    for i, term in history.items():
        if term is None:
            first = (by_id[i].year - 1) * 2 + 1
            term = next(
                t
                for t in range(first, min(first + 2, start))
                if len(terms.get(t, [])) < capacity(t)
            )
            terms.setdefault(term, []).append(i)
            inferred.append(i)
    return terms, inferred


def elective_cards(catalog, titles):
    return sorted(
        (
            {
                "id": row.id,
                "title": row.title,
                "titles": titles[row.id],
                "group": row.group,
                "year": row.year,
            }
            for row in catalog.records
            if row.specialty is None
        ),
        key=lambda item: (item["title"].casefold(), item["group"] or ""),
    )


class DataSciencePlanner:
    """One graph and ranker per process, shared by web, browser and integration API."""

    def __init__(
        self, catalog, *, dense_factory=None, semantic_index: Path | None = None
    ):
        self.catalog = catalog
        self.cards = course_cards(catalog.records)
        self.course_titles = {i: card["titles"] for i, card in self.cards.items()}
        self.elective_options = elective_cards(catalog, self.course_titles)
        self._lock = RLock()
        self.graph = None
        self.dense = None
        self.dense_error = None
        self.semantic_source = "graph-only"
        self._dense_factory = dense_factory
        self._semantic_index = semantic_index

    def load(self):
        with self._lock:
            if self.graph is not None:
                return
            self.graph = KnowledgeGraph(self.catalog)
            if self._dense_factory is not None:
                self.dense, self.dense_error = self._dense_factory(self.graph)
                if self.dense is not None:
                    self.semantic_source = "local-model"
            elif self._semantic_index is not None and self._semantic_index.is_file():
                try:
                    self.dense = CosineTable.load(self.graph, self._semantic_index)
                    self.semantic_source = "precomputed-index"
                except (OSError, ValueError, TypeError, AttributeError) as error:
                    self.dense_error = f"Semantic index unavailable: {error}"
            else:
                self.dense_error = "Semantic index/model is unavailable in this build"

    def documented_course(self, identifier):
        self.load()
        return {
            "outcomes": [
                asdict(self.graph.outputs[identifier].best(skill))
                for skill in sorted(self.graph.levels[identifier])
            ],
            "requirements": [
                {**asdict(requirement), "verified": requirement.verified}
                for requirement in self.graph.requirements[identifier]
            ],
            "issues": self.graph.records[identifier].issues,
        }

    def plan(self, request: RoadmapRequest, offerings) -> dict:
        # The local E5 rank cache is shared. Each independent server process has
        # its own graph and computes one route at a time.
        with self._lock:
            self.load()
            history, inferred = resolved_history(self.catalog, request)
            plan = plan_data_science(
                self.graph,
                PlanRequest(
                    specialty=request.specialty,
                    department=request.department,
                    year=request.year,
                    semester=request.semester,
                    curriculum_variant=request.curriculum_variant,
                    manual_skills=tuple(request.manual_skills),
                    completed_by_term=history,
                    unfinished=frozenset(request.unfinished),
                    choices=request.choices,
                    excluded_electives=frozenset(request.excluded_electives),
                    offerings=tuple(offerings),
                ),
                dense=self.dense,
                fallback_reason=self.dense_error,
            )
            plan["planner"] = "data-science-v1"
            plan["semantic_source"] = self.semantic_source
            plan["courses"] = self.cards
            plan["course_titles"] = self.course_titles
            plan["elective_options"] = self.elective_options
            plan["target_competencies"] = [
                {"id": c.id, "title": c.title, "kind": c.kind, "priority": c.priority}
                for c in TARGET
            ]
            plan["catalog"] = {
                "count": len(self.catalog.records),
                "elective_count": len(self.elective_options),
            }
            plan["profile"]["completed_electives"] = [
                i for ids in history.values() for i in ids
            ]
            plan["profile"]["inferred_elective_dates"] = inferred
            plan["course_graph"] = {}
            # Unselected alternatives get documented facts, without claiming their outcomes in the forecast.
            alternatives = {
                r["course_id"] for y in plan["years"] for r in y["candidates"]
            }
            alternatives.update(
                r["course_id"]
                for r in plan["excluded"]
                if r["reason"] == "excluded by student"
            )
            for i in sorted(alternatives):
                plan["course_graph"][i] = self.documented_course(i)
            return plan


def make_roadmap_response(
    catalog, offerings, *, dense_factory=None, semantic_index: Path | None = None
):
    ds = DataSciencePlanner(
        catalog, dense_factory=dense_factory, semantic_index=semantic_index
    )
    cards, course_titles, elective_options = (
        ds.cards,
        ds.course_titles,
        ds.elective_options,
    )

    def roadmap_response(request: RoadmapRequest) -> dict:
        if request.topic == "data-science":
            return ds.plan(request, offerings)
        plan = plan_drive_roadmap(
            catalog,
            **request.model_dump(exclude={"excluded_electives"}),
            offerings=offerings,
        )
        visible = {
            item["course_id"]
            for term in plan["terms"]
            for field in (
                "mandatory",
                "recommendations",
                "other_ready",
                "after_preparation",
                "elective_candidates",
            )
            for item in term[field]
        }
        visible.update(item["course_id"] for item in plan["unscheduled_electives"])
        plan["courses"] = {identifier: cards[identifier] for identifier in visible}
        plan["course_titles"] = course_titles
        plan["elective_options"] = elective_options
        plan["baseline_skills"] = [
            {
                "label": catalog.resolver.canonical_label(identifier),
                "level": level,
                "sources": plan["profile"]["baseline_sources"].get(identifier, []),
            }
            for identifier, level in plan["profile"]["baseline"].items()
        ]
        return plan

    return roadmap_response


def load_offerings(path: Path | None) -> list[ElectiveOffering]:
    return (
        TypeAdapter(list[ElectiveOffering]).validate_json(path.read_bytes())
        if path
        else []
    )


def make_browser_planner(root: Path):
    """Load the static bundle and return a callable that exchanges JSON with JS."""
    catalog = prepare_catalog(read_drive_catalog(root / "data_drive"))
    schedule = root / "offerings.json"
    roadmap_response = make_roadmap_response(
        catalog,
        load_offerings(schedule if schedule.is_file() else None),
        semantic_index=root / INDEX_FILENAME,
    )

    def calculate(request_json: str) -> str:
        try:
            request = RoadmapRequest.model_validate_json(request_json)
        except ValueError:
            return json.dumps(
                roadmap_error("Check the programme and semester settings."),
                ensure_ascii=False,
            )
        try:
            result = roadmap_response(request)
        except ValueError as error:
            return json.dumps(roadmap_error(str(error)), ensure_ascii=False)
        return json.dumps(result, ensure_ascii=False)

    return calculate
