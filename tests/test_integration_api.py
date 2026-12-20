import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from roadmaps_mvp.drive_catalog import read_drive_catalog
from roadmaps_mvp.drive_roadmap import prepare_catalog
from roadmaps_mvp.planner_api import create_app
from roadmaps_mvp.web_plan import RoadmapRequest, make_roadmap_response

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "integration-test-token"
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
INDEX = ROOT / "integration/ds-e5-index.json"
DEFAULT = {"specialty": "121", "department": "іпі", "year": 2, "semester": 1}


@pytest.fixture(scope="module")
def client():
    with TestClient(
        create_app(data_dir=ROOT / "data_drive", semantic_index=INDEX, token=TOKEN)
    ) as client:
        yield client


@pytest.fixture(scope="module")
def catalog():
    return prepare_catalog(read_drive_catalog(ROOT / "data_drive"))


def test_private_catalog_health_and_error(client):
    assert client.get("/v1/catalog").status_code == 401
    assert client.post("/v1/data-science/plan", json=DEFAULT).status_code == 401
    health = client.get("/health").json()
    assert health["status"] == "ready" and health["mode"] == "hybrid_graph"
    manifest = client.get("/v1/catalog", headers=HEADERS).json()
    assert health["version"] == manifest["metadata"]["version"]
    assert len(manifest["programmes"]) == 6
    assert len(manifest["courses"]) == 199
    assert len({c["key"] for c in manifest["courses"]}) == len(manifest["courses"])
    assert (
        len(
            client.get("/v1/directions/data-science", headers=HEADERS).json()[
                "competencies"
            ]
        )
        == 14
    )
    assert (
        client.post(
            "/v1/data-science/plan",
            headers=HEADERS,
            json={**DEFAULT, "expected_version": "old"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/v1/data-science/plan",
            headers=HEADERS,
            json={**DEFAULT, "topic": "embedded"},
        ).status_code
        == 422
    )


@pytest.mark.parametrize(
    "profile",
    [
        DEFAULT,
        {**DEFAULT, "department": "от"},
        {**DEFAULT, "specialty": "123", "department": None},
        {
            **DEFAULT,
            "specialty": "126",
            "department": None,
            "curriculum_variant": "F6.01",
        },
        {
            **DEFAULT,
            "specialty": "126",
            "department": None,
            "curriculum_variant": "F6.02",
        },
        {
            **DEFAULT,
            "specialty": "126",
            "department": None,
            "curriculum_variant": "F6.03",
        },
    ],
)
def test_integration_matches_shared_planner(client, catalog, profile):
    result = client.post("/v1/data-science/plan", headers=HEADERS, json=profile)
    assert result.status_code == 200
    view = result.json()
    summary = view["summary"]
    reference = make_roadmap_response(catalog, [], semantic_index=INDEX)(
        RoadmapRequest(topic="data-science", **profile)
    )
    assert [
        (t["semester"], [c["course_id"] for c in t["electives"]])
        for t in summary["terms"]
    ] == [
        (t["semester"], [c["course_id"] for c in t["electives"]])
        for t in reference["terms"]
    ]
    assert [s["course_id"] for y in summary["years"] for s in y["sequence"]] == [
        s["course_id"] for y in reference["years"] for s in y["sequence"]
    ]
    assert (
        summary["coverage"]["starting"]["values"]
        == reference["profile"]["strict_coverage"]
    )
    assert (
        summary["coverage"]["scenario"]["values"]
        == reference["final"]["scenario_coverage"]
    )
    route_ids = {
        card["course_id"]
        for term in summary["terms"]
        for card in term["mandatory"] + term["electives"]
    }
    assert all(
        card["course_id"] in summary["course_relevance"]
        for term in summary["terms"]
        for card in term["mandatory"]
    )
    assert all(
        task["dependent_course_id"] in route_ids
        and task["verified_requirement"]
        and task["current_level"] < task["level"]
        and task["deadline"] >= summary["profile"]["start"] - 1
        and "action" not in task
        for task in summary["preparation"]
    )
    for term in summary["terms"]:
        for card in term["electives"]:
            detailed = view["course_details"][card["key"]]["occurrences"][0]
            original = next(
                c
                for t in reference["terms"]
                for c in t["electives"]
                if c["course_id"] == card["course_id"]
            )
            assert detailed["requirements"] == json.loads(
                json.dumps(original["requirements"])
            )
            assert detailed["status"] == original["status"]
    assert (
        len(json.dumps(summary, ensure_ascii=False, separators=(",", ":")).encode())
        < 150_000
    )


def test_student_route_contains_relevant_curriculum_and_real_skill_gaps(
    client, catalog
):
    python_id = next(
        r.id
        for r in catalog.records
        if r.year == 2
        and r.specialty is None
        and "мовою програмування Python" in r.title
    )
    payload = {
        **DEFAULT,
        "manual_skills": ["probability_theory"],
        "choices": {"3": [python_id]},
        "offerings": [
            {
                "course_id": python_id,
                "specialty": "121",
                "department": "іпі",
                "semester": 3,
            }
        ],
    }
    response = client.post("/v1/data-science/plan", headers=HEADERS, json=payload)
    assert response.status_code == 200
    result = response.json()
    summary = result["summary"]
    first = summary["terms"][0]
    assert {card["title"] for card in first["mandatory"]} == {
        "Бази даних",
        "Проєктування алгоритмів",
        "Теорія ймовірностей",
    }
    # Web development and requirements modeling remain in the academic catalog,
    # but their entry requirements are not part of this Data Science plan.
    assert any(
        "Програмування веб-застосувань" in item["course"]["title"]
        for item in result["course_details"].values()
    )
    assert not any(task["deadline"] < 3 for task in summary["preparation"])
    assert any(
        task["deadline"] == 3 and task["skill"] == "probability_statistics"
        for task in summary["preparation"]
    )
    python_card = next(
        card for card in first["electives"] if card["course_id"] == python_id
    )
    python_detail = result["course_details"][python_card["key"]]["occurrences"][0]
    requirement = next(
        r
        for r in python_detail["requirements"]
        if r["skill"] == "programming_fundamentals"
    )
    assert requirement["gap"] == 0
    assert requirement["support"]["courses"]
    assert not requirement["support"]["conditions"]
    assert python_card["student_status"] == "ready"
    assert not any(
        task["skill"] == "programming_fundamentals"
        for task in python_detail["preparation"]
    )


def test_offering_variant_and_choices(client, catalog):
    python_id = next(
        r.id
        for r in catalog.records
        if r.year == 2
        and r.specialty is None
        and "мовою програмування Python" in r.title
    )
    offering = {
        "course_id": python_id,
        "specialty": "126",
        "curriculum_variant": "F6.02",
        "semester": 4,
    }
    payload = {
        **DEFAULT,
        "specialty": "126",
        "department": None,
        "curriculum_variant": "F6.02",
        "choices": {"4": [python_id]},
        "offerings": [offering],
    }
    result = client.post("/v1/data-science/plan", headers=HEADERS, json=payload).json()
    card = next(
        c
        for t in result["summary"]["terms"]
        for c in t["electives"]
        if c["course_id"] == python_id
    )
    assert (
        card["fixed"] and card["semester"] == 4 and card["availability"] == "confirmed"
    )
    assert (
        client.post(
            "/v1/data-science/plan",
            headers=HEADERS,
            json={**payload, "curriculum_variant": "F6.01"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/v1/data-science/plan",
            headers=HEADERS,
            json={**payload, "excluded_electives": [python_id]},
        ).status_code
        == 422
    )


def test_graph_only_fallback(tmp_path):
    with TestClient(
        create_app(
            data_dir=ROOT / "data_drive",
            semantic_index=tmp_path / "missing.json",
            token=TOKEN,
        )
    ) as client:
        assert client.get("/health").json()["mode"] == "graph_only"
        res = client.post("/v1/data-science/plan", headers=HEADERS, json=DEFAULT)
        assert (
            res.status_code == 200
            and res.json()["summary"]["metadata"]["mode"] == "graph_only"
        )
