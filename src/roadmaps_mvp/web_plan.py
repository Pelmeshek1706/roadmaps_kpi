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
INVALID_SETTINGS = "Перевірте спеціальність, курс, семестр і список пройдених дисциплін."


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
    translations = json.loads((ASSETS / "uk_descriptions.json").read_text(encoding="utf-8"))
    cards = {}
    for row in records:
        profile = row.payload.get("course_profile")
        summary = profile.get("one_sentence_summary") if isinstance(profile, dict) else None
        original = summary.strip() if isinstance(summary, str) and CYRILLIC.search(summary) else None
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


def make_roadmap_response(
    catalog, offerings, *, dense_factory=None, semantic_index: Path | None = None
):
    cards = course_cards(catalog.records)
    course_titles = {identifier: card["titles"] for identifier, card in cards.items()}
    elective_options = sorted(
        (
            {
                "id": row.id,
                "title": row.title,
                "titles": course_titles[row.id],
                "group": row.group,
                "year": row.year,
            }
            for row in catalog.records
            if row.specialty is None
        ),
        key=lambda item: (item["title"].casefold(), item["group"] or ""),
    )

    lock = RLock()
    graph = None
    dense = None
    dense_error = None
    semantic_source = "graph-only"

    def data_science_response(request: RoadmapRequest) -> dict:
        nonlocal graph, dense, dense_error, semantic_source
        # The static worker and native API share this planning path. Native model
        # initialization and ranking are serialized across concurrent HTTP requests.
        with lock:
            if graph is None:
                graph = KnowledgeGraph(catalog)
                if dense_factory is not None:
                    dense, dense_error = dense_factory(graph)
                    if dense is not None:
                        semantic_source = "local-model"
                elif semantic_index is not None and semantic_index.is_file():
                    try:
                        dense = CosineTable.load(graph, semantic_index)
                        semantic_source = "precomputed-index"
                    except (OSError, ValueError, TypeError, AttributeError) as error:
                        dense_error = f"Semantic index unavailable: {error}"
                else:
                    dense_error = "Semantic index/model is unavailable in this build"
            history, inferred = resolved_history(catalog, request)
            plan = plan_data_science(
                graph,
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
                dense=dense,
                fallback_reason=dense_error,
            )
            plan["planner"] = "data-science-v1"
            plan["semantic_source"] = semantic_source
            plan["courses"] = cards
            plan["course_titles"] = course_titles
            plan["elective_options"] = elective_options
            plan["target_competencies"] = [
                {"id": c.id, "title": c.title, "kind": c.kind, "priority": c.priority}
                for c in TARGET
            ]
            plan["catalog"] = {
                "count": len(catalog.records),
                "elective_count": len(elective_options),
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
                plan["course_graph"][i] = {
                    "outcomes": [
                        asdict(graph.outputs[i].best(s))
                        for s in sorted(graph.levels[i])
                    ],
                    "requirements": [
                        {**asdict(r), "verified": r.verified}
                        for r in graph.requirements[i]
                    ],
                    "issues": graph.records[i].issues,
                }
            return plan

    def roadmap_response(request: RoadmapRequest) -> dict:
        if request.topic == "data-science":
            return data_science_response(request)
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
