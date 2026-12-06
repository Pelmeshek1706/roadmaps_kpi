"""Build the roadmap response shared by the local API and browser worker."""

import json
from pathlib import Path
import re

from pydantic import Field, TypeAdapter

from roadmaps_mvp.drive_catalog import read_drive_catalog
from roadmaps_mvp.drive_roadmap import ElectiveOffering, plan_drive_roadmap, prepare_catalog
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
        language: value.strip() if isinstance(value := names.get(language), str) and value.strip() else row.title
        for language in ("uk", "en")
    }


def make_roadmap_response(catalog, offerings):
    cards = course_cards(catalog.records)
    course_titles = {identifier: card["titles"] for identifier, card in cards.items()}
    elective_options = sorted(
        ({"id": row.id, "title": row.title, "titles": course_titles[row.id], "group": row.group, "year": row.year}
         for row in catalog.records if row.specialty is None),
        key=lambda item: (item["title"].casefold(), item["group"] or ""),
    )

    def roadmap_response(request: RoadmapRequest) -> dict:
        plan = plan_drive_roadmap(catalog, **request.model_dump(), offerings=offerings)
        visible = {item["course_id"] for term in plan["terms"] for field in (
            "mandatory", "recommendations", "other_ready", "after_preparation", "elective_candidates",
        ) for item in term[field]}
        visible.update(item["course_id"] for item in plan["unscheduled_electives"])
        plan["courses"] = {identifier: cards[identifier] for identifier in visible}
        plan["course_titles"] = course_titles
        plan["elective_options"] = elective_options
        plan["baseline_skills"] = [
            {"label": catalog.resolver.canonical_label(identifier), "level": level,
             "sources": plan["profile"]["baseline_sources"].get(identifier, [])}
            for identifier, level in plan["profile"]["baseline"].items()
        ]
        return plan

    return roadmap_response


def load_offerings(path: Path | None) -> list[ElectiveOffering]:
    return TypeAdapter(list[ElectiveOffering]).validate_json(path.read_bytes()) if path else []


def make_browser_planner(root: Path):
    """Load the static bundle and return a callable that exchanges JSON with JS."""
    catalog = prepare_catalog(read_drive_catalog(root / "data_drive"))
    schedule = root / "offerings.json"
    roadmap_response = make_roadmap_response(catalog, load_offerings(schedule if schedule.is_file() else None))

    def calculate(request_json: str) -> str:
        try:
            request = RoadmapRequest.model_validate_json(request_json)
        except ValueError:
            return json.dumps(roadmap_error("Check the programme and semester settings."), ensure_ascii=False)
        try:
            result = roadmap_response(request)
        except ValueError as error:
            return json.dumps(roadmap_error(str(error)), ensure_ascii=False)
        return json.dumps(result, ensure_ascii=False)

    return calculate
