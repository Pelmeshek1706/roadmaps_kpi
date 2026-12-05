"""Serve the local JavaScript roadmap and reuse the notebook's planner."""

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from pydantic import Field, TypeAdapter, ValidationError

from roadmaps_mvp.drive_catalog import read_drive_catalog
from roadmaps_mvp.drive_roadmap import ElectiveOffering, plan_drive_roadmap, prepare_catalog
from roadmaps_mvp.models import StrictModel

ASSETS = Path(__file__).with_name("roadmap_web")
ROUTES = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}
CYRILLIC = re.compile(r"[А-Яа-яІіЇїҐґЄє]")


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
            "description": description,
            "group": row.group,
            "revision": row.payload.get("modified"),
        }
    return cards


def make_handler(catalog, offerings):
    cards = course_cards(catalog.records)
    elective_options = sorted(
        ({"id": row.id, "title": row.title, "group": row.group, "year": row.year} for row in catalog.records if row.specialty is None),
        key=lambda item: (item["title"].casefold(), item["group"] or ""),
    )

    class Handler(BaseHTTPRequestHandler):
        def send(self, status: HTTPStatus, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def json_response(self, status: HTTPStatus, payload: dict) -> None:
            self.send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")

        def do_GET(self) -> None:
            asset = ROUTES.get(urlsplit(self.path).path)
            if asset is None:
                self.json_response(HTTPStatus.NOT_FOUND, {"error": "Page not found."})
                return
            name, content_type = asset
            self.send(HTTPStatus.OK, (ASSETS / name).read_bytes(), content_type)

        def do_POST(self) -> None:
            if urlsplit(self.path).path != "/api/roadmap":
                self.json_response(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 32_768:
                    raise ValueError("Provide a roadmap request under 32 KB.")
                request = RoadmapRequest.model_validate_json(self.rfile.read(length))
                plan = plan_drive_roadmap(catalog, **request.model_dump(), offerings=offerings)
            except ValidationError:
                self.json_response(HTTPStatus.BAD_REQUEST, {"error": "Check the programme and semester settings."})
                return
            except ValueError as error:
                self.json_response(HTTPStatus.BAD_REQUEST, {"error": str(error)})
                return
            visible = {item["course_id"] for term in plan["terms"] for field in (
                "mandatory", "recommendations", "other_ready", "after_preparation", "elective_candidates",
            ) for item in term[field]}
            visible.update(item["course_id"] for item in plan["unscheduled_electives"])
            plan["courses"] = {identifier: cards[identifier] for identifier in visible}
            plan["elective_options"] = elective_options
            plan["baseline_skills"] = [
                {"label": catalog.resolver.canonical_label(identifier), "level": level,
                 "sources": plan["profile"]["baseline_sources"].get(identifier, [])}
                for identifier, level in plan["profile"]["baseline"].items()
            ]
            self.json_response(HTTPStatus.OK, plan)

    return Handler


def main() -> None:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--port", type=int, default=8765)
    arguments.add_argument("--data-dir", type=Path, default=Path.cwd() / "data_drive")
    arguments.add_argument("--schedule", type=Path, help="JSON array of confirmed elective offerings")
    options = arguments.parse_args()
    catalog = prepare_catalog(read_drive_catalog(options.data_dir))
    offerings = TypeAdapter(list[ElectiveOffering]).validate_json(options.schedule.read_bytes()) if options.schedule else []
    with ThreadingHTTPServer(("127.0.0.1", options.port), make_handler(catalog, offerings)) as server:
        print(f"Roadmap planner: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
