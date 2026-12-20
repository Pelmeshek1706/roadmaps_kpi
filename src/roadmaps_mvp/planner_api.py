"""Private HTTP API for integrating the Data Science planner."""

import argparse
import logging
import os
from contextlib import asynccontextmanager
from hmac import compare_digest
from pathlib import Path
from threading import BoundedSemaphore
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from roadmaps_mvp.drive_catalog import read_drive_catalog
from roadmaps_mvp.drive_roadmap import prepare_catalog
from roadmaps_mvp.integration import IntegrationPlanner, IntegrationRequest
from roadmaps_mvp.web_plan import DataSciencePlanner

log = logging.getLogger("studypath")


def create_app(
    *,
    data_dir: Path | None = None,
    semantic_index: Path | None = None,
    token: str | None = None,
) -> FastAPI:
    data_dir = data_dir or Path(os.environ.get("STUDYPATH_DATA_DIR", "data_drive"))
    semantic_index = semantic_index or Path(
        os.environ.get("STUDYPATH_INDEX", "integration/ds-e5-index.json")
    )
    token = token or os.environ.get("STUDYPATH_API_TOKEN")
    planner: IntegrationPlanner
    slots = BoundedSemaphore(2)

    @asynccontextmanager
    async def lifespan(app):
        nonlocal planner
        if not token:
            raise RuntimeError(
                "Set STUDYPATH_API_TOKEN before starting the private planner"
            )
        catalog = prepare_catalog(read_drive_catalog(data_dir))
        planner = IntegrationPlanner(
            DataSciencePlanner(catalog, semantic_index=semantic_index), semantic_index
        )
        log.info(
            "Planner ready: %s (%s)",
            planner.metadata["version"],
            planner.metadata["mode"],
        )
        yield

    app = FastAPI(
        title="StudyPath Data Science",
        version="1",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    def authorized(authorization: Annotated[str | None, Header()] = None):
        expected = f"Bearer {token}"
        if (
            not token
            or not authorization
            or not compare_digest(authorization.encode(), expected.encode())
        ):
            raise HTTPException(status_code=401, detail={"code": "unauthorized"})

    @app.middleware("http")
    async def private_responses(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, error):
        # Do not echo the original profile in a validation error.
        return JSONResponse(
            status_code=422,
            content={
                "code": "invalid_profile",
                "message": "Некоректні параметри навчального плану.",
                "fields": [
                    {"path": list(item["loc"]), "type": item["type"]}
                    for item in error.errors()
                ],
            },
        )

    @app.get("/health")
    def health():
        return {"status": "ready", **planner.metadata}

    @app.get("/v1/catalog", dependencies=[Depends(authorized)])
    def catalog():
        return planner.catalog

    @app.get("/v1/directions/data-science", dependencies=[Depends(authorized)])
    def direction():
        return planner.direction

    @app.post("/v1/data-science/plan", dependencies=[Depends(authorized)])
    def plan(request: IntegrationRequest):
        if (
            request.expected_version
            and request.expected_version != planner.metadata["version"]
        ):
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "catalog_changed",
                    "message": "Каталог навчального плану оновився.",
                },
            )
        if not slots.acquire(blocking=False):
            raise HTTPException(status_code=503, detail={"code": "planner_busy"})
        try:
            return planner.calculate(request)
        except ValueError as error:
            raise HTTPException(
                status_code=422,
                detail={"code": "invalid_profile", "message": str(error)},
            ) from error
        finally:
            slots.release()

    return app


def main():
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    uvicorn.run(
        "roadmaps_mvp.planner_api:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        workers=args.workers,
        access_log=False,
    )


if __name__ == "__main__":
    main()
