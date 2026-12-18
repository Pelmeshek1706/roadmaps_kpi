"""Serve the local JavaScript roadmap and reuse the notebook's planner."""

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import ValidationError

from roadmaps_mvp.drive_catalog import read_drive_catalog
from roadmaps_mvp.drive_roadmap import prepare_catalog
from roadmaps_mvp.web_plan import ASSETS, RoadmapRequest, load_offerings, make_roadmap_response, roadmap_error

ROUTES = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/roadmap-client.js": ("roadmap-client.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/uk_labels.json": ("uk_labels.json", "application/json"),
}



def make_handler(catalog, offerings):
    roadmap_response = make_roadmap_response(catalog, offerings)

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
                plan = roadmap_response(request)
            except ValidationError:
                self.json_response(HTTPStatus.BAD_REQUEST, roadmap_error("Check the programme and semester settings."))
                return
            except ValueError as error:
                self.json_response(HTTPStatus.BAD_REQUEST, roadmap_error(str(error)))
                return
            self.json_response(HTTPStatus.OK, plan)

    return Handler


def main() -> None:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--port", type=int, default=8765)
    arguments.add_argument("--data-dir", type=Path, default=Path.cwd() / "data_drive")
    arguments.add_argument("--schedule", type=Path, help="JSON array of confirmed elective offerings")
    options = arguments.parse_args()
    catalog = prepare_catalog(read_drive_catalog(options.data_dir))
    offerings = load_offerings(options.schedule)
    with ThreadingHTTPServer(("127.0.0.1", options.port), make_handler(catalog, offerings)) as server:
        print(f"Roadmap planner: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
