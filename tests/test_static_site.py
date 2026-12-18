import json
from pathlib import Path
from zipfile import ZipFile

from roadmaps_mvp.drive_catalog import read_drive_catalog
from roadmaps_mvp.drive_roadmap import ElectiveOffering, prepare_catalog
from roadmaps_mvp.static_site import write_planner_bundle
from roadmaps_mvp.web_plan import RoadmapRequest, make_browser_planner, make_roadmap_response


def test_browser_bundle_round_trips_catalog_and_roadmap(tmp_path):
    data_dir = Path(__file__).resolve().parents[1] / "data_drive"
    records = read_drive_catalog(data_dir)
    assert all(set(record.payload["course_names"]) == {"uk", "en"} for record in records)
    elective = next(record for record in records if record.title == "Технології програмування C/Embedded")
    offering = ElectiveOffering(course_id=elective.id, specialty="123", semester=6)
    schedule = tmp_path / "schedule.json"
    schedule.write_text(json.dumps([offering.model_dump()]), encoding="utf-8")
    bundle = tmp_path / "studypath.zip"
    write_planner_bundle(bundle, data_dir, schedule)

    with ZipFile(bundle) as archive:
        assert "roadmaps_mvp/drive_vocabulary.py" in archive.namelist()
        catalog_paths = [name for name in archive.namelist() if name.startswith("data_drive/")]
        assert len(catalog_paths) == len(records)
        assert all(name.endswith(".json") for name in catalog_paths)
        archive.extractall(tmp_path)

    profile = RoadmapRequest(specialty="123", year=2, semester=1, topic="embedded")
    native = make_roadmap_response(prepare_catalog(records), [offering])
    browser = make_browser_planner(tmp_path)
    plan = json.loads(browser(profile.model_dump_json()))
    assert plan == json.loads(json.dumps(native(profile)))
    assert plan["course_titles"][elective.id] == {
        "uk": "Технології програмування C/Embedded",
        "en": "C/Embedded Programming Technologies",
    }
    assert plan["courses"][elective.id]["titles"] == plan["course_titles"][elective.id]
    assert next(option["titles"] for option in plan["elective_options"] if option["id"] == elective.id) == plan["course_titles"][elective.id]
    sixth_term = next(term for term in plan["terms"] if term["semester"] == 6)
    assert any(course["course_id"] == elective.id and course["availability"] == "scheduled"
               for course in sixth_term["suggested_path"])
    assert "error" in json.loads(browser('{"year":0}'))
