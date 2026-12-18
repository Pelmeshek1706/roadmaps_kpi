import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from roadmaps_mvp.drive_catalog import read_drive_catalog
from roadmaps_mvp.drive_roadmap import ElectiveOffering, prepare_catalog
from roadmaps_mvp.ds_planner import (
    KnowledgeGraph,
    PlanRequest,
    load_dense,
    plan_data_science,
)
from roadmaps_mvp.ds_planner.retrieval import INDEX_FILENAME, CosineTable
from roadmaps_mvp.static_site import write_planner_bundle
from roadmaps_mvp.web_plan import (
    RoadmapRequest,
    make_browser_planner,
    make_roadmap_response,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = RoadmapRequest(
    specialty="121", department="іпі", year=2, semester=1, topic="data-science"
)


@pytest.fixture(scope="module")
def catalog():
    return prepare_catalog(read_drive_catalog(ROOT / "data_drive"))


@pytest.fixture(scope="module")
def graph(catalog):
    return KnowledgeGraph(catalog)


def assert_plan_matches(result, expected):
    for key in ("mode", "profile", "terms", "years", "final", "excluded", "retrieval"):
        value = result[key]
        if key == "profile":
            value = {k: v for k, v in value.items() if k in expected[key]}
        assert json.loads(json.dumps(value)) == json.loads(json.dumps(expected[key]))


def test_ds_graph_only_dispatch_exclusion_and_legacy(catalog, graph, tmp_path):
    native = make_roadmap_response(catalog, [])
    legacy = native(DEFAULT.model_copy(update={"topic": "embedded"}))
    assert legacy["profile"]["topic"] == "embedded" and "planner" not in legacy
    bundle = tmp_path / "studypath.zip"
    write_planner_bundle(bundle, ROOT / "data_drive")
    with ZipFile(bundle) as archive:
        assert "roadmaps_mvp/ds_planner/planner.py" in archive.namelist()
        assert INDEX_FILENAME not in archive.namelist()
        archive.extractall(tmp_path)
    browser = make_browser_planner(tmp_path)
    result = native(DEFAULT)
    assert result["planner"] == "data-science-v1" and result["mode"] == "graph_only"
    assert result["fallback_reason"] and result["semantic_source"] == "graph-only"
    assert_plan_matches(result, plan_data_science(graph, PlanRequest()))
    assert json.loads(browser(DEFAULT.model_dump_json())) == json.loads(
        json.dumps(result)
    )
    python = next(
        i
        for i, row in graph.records.items()
        if row.year == 2
        and row.specialty is None
        and "мовою програмування Python" in row.title
    )
    req = DEFAULT.model_copy(update={"excluded_electives": [python]})
    replanned = native(req)
    assert_plan_matches(
        replanned,
        plan_data_science(graph, PlanRequest(excluded_electives=frozenset({python}))),
    )
    assert json.loads(browser(req.model_dump_json())) == json.loads(
        json.dumps(replanned)
    )
    assert any(
        r["course_id"] == python and r["reason"] == "excluded by student"
        for r in replanned["excluded"]
    )
    assert replanned["course_graph"][python]["outcomes"]
    assert python not in {
        c["course_id"] for t in replanned["terms"] for c in t["electives"]
    }
    for topic in ("web-development", "embedded"):
        req = DEFAULT.model_copy(update={"topic": topic})
        assert json.loads(browser(req.model_dump_json())) == json.loads(
            json.dumps(native(req))
        )


def test_history_schedule_and_variants(catalog, graph):
    python = next(
        i
        for i, row in graph.records.items()
        if row.year == 2
        and row.specialty is None
        and "мовою програмування Python" in row.title
    )
    native = make_roadmap_response(
        catalog, [ElectiveOffering(course_id=python, specialty="123", semester=4)]
    )
    r = native(
        DEFAULT.model_copy(
            update={"specialty": "123", "department": None, "choices": {4: [python]}}
        )
    )
    card = next(
        c for t in r["terms"] for c in t["electives"] if c["course_id"] == python
    )
    assert card["semester"] == 4 and card["availability"] == "confirmed"
    for v in ("F6.01", "F6.02", "F6.03"):
        req = DEFAULT.model_copy(
            update={
                "specialty": "126",
                "department": None,
                "curriculum_variant": v,
                "semester": 2,
                "completed_electives": [python],
            }
        )
        r = native(req)
        assert (
            r["profile"]["variant"] == v
            and python in r["profile"]["completed_electives"]
        )
        assert python in r["profile"]["inferred_elective_dates"]
        assert r["terms"][0]["semester"] == 4
        assert all(
            graph.records[c["course_id"]].specialty == "126"
            for t in r["terms"]
            for c in t["mandatory"]
        )


def test_real_e5_precomputed_native_browser_parity(catalog, graph, tmp_path):
    dense, error = load_dense(graph, ROOT / ".studypath-cache/e5")
    if dense is None:
        pytest.skip(f"Optional local E5 unavailable: {error}")
    data = dense.export_index(graph)
    path = tmp_path / INDEX_FILENAME
    path.write_bytes(data)
    precomputed = CosineTable.load(graph, path)
    assert dense.rank({}) == precomputed.rank({})
    bundle = tmp_path / "studypath.zip"
    write_planner_bundle(bundle, ROOT / "data_drive", semantic_index=data)
    with ZipFile(bundle) as archive:
        assert INDEX_FILENAME in archive.namelist()
        archive.extractall(tmp_path)
    browser = make_browser_planner(tmp_path)
    calls = []

    def factory(g):
        calls.append(g)
        return dense, None

    native = make_roadmap_response(catalog, [], dense_factory=factory)
    python = next(
        i
        for i, row in graph.records.items()
        if row.year == 2
        and row.specialty is None
        and "мовою програмування Python" in row.title
    )
    for req, expected in [
        (DEFAULT, PlanRequest()),
        (
            DEFAULT.model_copy(update={"excluded_electives": [python]}),
            PlanRequest(excluded_electives=frozenset({python})),
        ),
        (
            DEFAULT.model_copy(update={"specialty": "123", "department": None}),
            PlanRequest(specialty="123", department=None),
        ),
        (
            DEFAULT.model_copy(
                update={
                    "specialty": "126",
                    "department": None,
                    "curriculum_variant": "F6.02",
                }
            ),
            PlanRequest(specialty="126", department=None, curriculum_variant="F6.02"),
        ),
    ]:
        a = native(req)
        b = json.loads(browser(req.model_dump_json()))
        assert a["mode"] == b["mode"] == "hybrid_graph"
        assert (
            a["semantic_source"] == "local-model"
            and b["semantic_source"] == "precomputed-index"
        )
        assert_plan_matches(a, plan_data_science(graph, expected, dense=dense))
        assert_plan_matches(b, a)
    assert len(calls) == 1
    corrupted = json.loads(data)
    corrupted["catalog_sha256"] = "bad"
    path.write_text(json.dumps(corrupted))
    with pytest.raises(ValueError):
        CosineTable.load(graph, path)
    fallback = json.loads(make_browser_planner(tmp_path)(DEFAULT.model_dump_json()))
    assert (
        fallback["mode"] == "graph_only" and "mismatch" in fallback["fallback_reason"]
    )
