from dataclasses import replace
from pathlib import Path

import pytest

from roadmaps_mvp.drive_catalog import read_drive_catalog
from roadmaps_mvp.drive_topics import MIN_TOPIC_FIT, TOPICS, TopicMatcher
from roadmaps_mvp.drive_roadmap import ElectiveOffering, plan_drive_roadmap, prepare_catalog


@pytest.fixture(scope="module")
def catalog():
    return prepare_catalog(read_drive_catalog(Path(__file__).resolve().parents[1] / "data_drive"))


def plan(catalog, year=2, semester=1, **options):
    return plan_drive_roadmap(catalog, specialty="123", department=None, year=year, semester=semester,
                              topic="embedded", **options)


def test_past_electives_scoped_by_year_and_term(catalog):
    second_year = [r for r in catalog.records if r.specialty is None and r.year == 2]
    selected = [r.id for r in second_year[:7]]
    history = {3: selected[:3], 4: selected[3:]}
    profile = plan(catalog, 3, completed_by_term=history)["profile"]
    assert set(profile["history"]) == set(selected)
    assert len(profile["top_skills"]) == 5
    assert all(s["semester"] < 5 for k in profile["top_skills"] for s in k["sources"])
    for sid, sources in profile["baseline_sources"].items():
        assert profile["baseline"][sid] == max(x["level"] for x in sources)
        for src in sources:
            if src["kind"] == "completed_elective":
                assert src["course_id"] in history[src["semester"]]
    with pytest.raises(ValueError):
        plan(catalog, 2, 2, completed_by_term=history)
    with pytest.raises(ValueError):
        plan(catalog, 3, completed_by_term={3: selected[:4]})
    with pytest.raises(ValueError):
        plan(catalog, 3, completed_by_term={3: selected[:1], 4: selected[:1]})
    with pytest.raises(ValueError):
        plan(catalog, 3, completed_by_term={3: [next(r.id for r in catalog.records if r.year == 3 and not r.specialty)]})


def test_topic_based_placement_and_official_override(catalog):
    roadmap = plan(catalog)
    terms = roadmap["terms"]
    linux = next(i for i in terms[0]["mandatory"] if "linux" in i["title"].lower())
    assert linux["topic_relevant"]
    electives = [i for t in terms for i in t["suggested_path"] if i["kind"] == "elective"]
    assert electives and all(len(t["suggested_path"]) <= 4 for t in terms)
    assert len({i["course_id"] for i in electives}) == len(electives)
    assert all(i["year"] == (i["comparison_semester"] + 1) // 2 for i in electives)
    anchor = next(i for i in electives if "embedded" in i["title"].lower())
    offering = ElectiveOffering(course_id=anchor["course_id"], specialty="123", semester=6)
    dated = plan(catalog, offerings=[offering])
    assert not any(i["course_id"] == anchor["course_id"] for t in dated["terms"] if t["semester"] != 6
                   for i in t["suggested_path"])
    for t in dated["terms"]:
        for i in t["suggested_path"]:
            if i["course_id"] == anchor["course_id"]:
                assert i["availability"] == "scheduled"


def test_course_resources_cannot_grant_keywords(catalog):
    row = next(r for r in catalog.records if not r.specialty and r.title == "Вступ до розробки програмного забезпечення")
    assert "Docker" in row.payload["technology_tags"]["technologies_mentioned_in_resources_only"]
    assert not any(k["label"].lower() == "docker" for k in catalog.keywords[row.id])


def test_teaching_tags_need_instructional_evidence(catalog):
    course = replace(catalog.records[0], title="Seminar", payload={"topic_tags": {"core_concepts": ["neural networks"]}})
    matcher = TopicMatcher("data-science")
    # Keep metadata visible, but a tag alone no longer qualifies a course.
    metadata = matcher.match(course)
    assert metadata["matched_concepts"] == {"machine learning": ["topic_tags.core_concepts"]}
    assert metadata["score"] == 0.06 < MIN_TOPIC_FIT
    taught = replace(course, payload={**course.payload, "practical_components": {"implementation_tasks": ["Train neural networks"]}})
    assert matcher.match(taught)["score"] >= MIN_TOPIC_FIT
    incidental = replace(course, payload={"topic_tags": {"application_domains": ["Embedded systems"]}})
    assert TopicMatcher("embedded").match(incidental)["score"] < MIN_TOPIC_FIT


def test_126_curricula_do_not_pool_different_database_courses(catalog):
    for variant in ["F6.01", "F6.02", "F6.03"]:
        roadmap = plan_drive_roadmap(catalog, specialty="126", department=None, year=2,
                                    topic="data-science", curriculum_variant=variant)
        term = roadmap["terms"][0]
        assert all(variant in row["course_id"] for row in term["mandatory"])
        assert sum("Бази даних" in row["course_id"] for row in term["mandatory"]) == 1


def test_ml_same_term_probability_does_not_count_as_entry_skill(catalog):
    options = dict(specialty="123", department=None, year=2, topic="data-science")
    roadmap = plan_drive_roadmap(catalog, **options)
    autumn, spring = roadmap["terms"][:2]
    title = "Прикладні задачі машинного навчання"
    assert all(course["title"] != title for course in autumn["suggested_path"])
    placed = next(course for course in spring["suggested_path"] if course["title"] == title)
    early, late = placed["semester_comparison"]
    assert (early["semester"], late["semester"], placed["preferred_semester"]) == (3, 4, 4)
    assert early["readiness"] == late["readiness"] == 0.5
    assert not early["concurrent"] and late["concurrent"]
    gap, = placed["preparation"]
    assert gap["skill_id"] == "probability_theory" and gap["status"] == "missing"
    assert gap["provider"]["semester"] == 4 and len(gap["provider"]["matched_outcomes"]) == 2

    prepared = plan_drive_roadmap(catalog, **options, manual_skills=["probability_theory"])
    first = next(course for course in prepared["terms"][0]["suggested_path"] if course["title"] == title)
    assert first["preferred_semester"] == 3 and first["readiness_status"] == "ready"


def test_embedded_defers_until_architecture_projection_and_keeps_it_conditional(catalog):
    roadmap = plan(catalog)
    autumn, spring = roadmap["terms"][2:4]
    assert all(course["title"] != "Технології програмування C/Embedded" for course in autumn["suggested_path"])
    course = next(course for course in spring["suggested_path"] if course["title"] == "Технології програмування C/Embedded")
    early, late = course["semester_comparison"]
    assert early["missing"] == late["conditional"] == ["Computer Architecture Basics"]
    assert not late["missing"]
    requirements = {item["skill_id"]: item for item in course["requirements"]}
    assert requirements["os_command_line_basics"]["status"] == "projected"
    assert requirements["digital_electronics_fundamentals"]["status"] == "starting"
    architecture = requirements["computer_architecture_basics"]
    assert architecture["status"] == "conditional" and architecture["profile_level"] == 1
    assert any(src["level"] == 2 and src["conditional"] and src["semester"] == 5 for src in architecture["sources"])

    after_architecture = plan(catalog, year=3, semester=2)
    course = next(course for course in after_architecture["terms"][0]["suggested_path"]
                  if course["title"] == "Технології програмування C/Embedded")
    assert course["readiness_status"] == "ready"
    assert all(item["status"] == "starting" for item in course["requirements"])


def test_reviewed_vocabulary_and_catalog_coverage(catalog):
    expected = {"data-science": (19, 213, 42), "web-development": (10, 127, 53), "embedded": (15, 168, 39)}
    assert TOPICS.keys() == expected.keys()
    for topic, (concepts, aliases, relevant) in expected.items():
        matcher = TopicMatcher(topic)
        assert (len(matcher.roles), len(matcher.aliases)) == (concepts, aliases)
        assert sum(matcher.match(r)["score"] >= MIN_TOPIC_FIT for r in catalog.records) == relevant


@pytest.mark.parametrize("topic, incidental, taught", [
    ("data-science", "Inspect TCP/IP connection statistics", "Test models using descriptive statistics"),
    ("data-science", "Select a time series database", "Forecast time series with ARIMA"),
    ("data-science", "Data visualization description", "Data visualization with pandas"),
    ("data-science", "MCTS selection and backpropagation", "Neural network backpropagation"),
    ("web-development", "Express an idea", "Create Express.js middleware"),
    ("web-development", "Angular velocity", "Angular components with HTML"),
    ("embedded", "Embedded objects", "Embedded Linux"),
    ("embedded", "Electronics product compliance", "Analog circuit analysis"),
])
def test_teaching_context(catalog, topic, incidental, taught):
    matcher = TopicMatcher(topic)

    def score(text):
        payload = {"practical_components": {"implementation_tasks": [text]}}
        course = replace(catalog.records[0], title="Seminar", payload=payload)
        return matcher.match(course)["score"]

    assert score(incidental) < MIN_TOPIC_FIT <= score(taught)


def test_incomplete_profiles_and_resources_cannot_establish_relevance(catalog):
    course = replace(catalog.records[0], title="Machine Learning", raw=None, payload={
        "technology_tags": {"technologies_mentioned_in_resources_only": ["pandas"]},
        "input_skills_normalized": [{"skill_id": "linear_algebra"}],
        "output_skills_normalized": [None, {"skill_label": []}],
        "course_profile": {"one_sentence_summary": None},
        "learning_outcomes": None,
        "practical_components": {"implementation_tasks": None},
        "domain_scores": [None, {"domain_id": "data_science", "score": 9}],
    })
    result = TopicMatcher("data-science").match(course)
    assert result["score"] == 0.10 < MIN_TOPIC_FIT
    assert result["matched_concepts"] == {"machine learning": ["title"]}


def test_skill_weights_use_the_same_reviewed_roles():
    data = TopicMatcher("data-science")
    assert data.skill_weight("машинного навчання") == 1
    assert data.skill_weight("sql_window_functions") == 0.65
    assert data.skill_weight("python_basics") == 0.40
    assert data.skill_weight("connection_statistics") == 0
    assert TopicMatcher("web-development").concepts("SQL Server Express") == {"relational databases"}
    assert TopicMatcher("embedded").skill_weight("C++ programming", "C# programming") == 0
