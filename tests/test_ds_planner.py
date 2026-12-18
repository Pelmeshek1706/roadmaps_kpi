from dataclasses import replace
from pathlib import Path

import pytest

from roadmaps_mvp.drive_catalog import read_drive_catalog
from roadmaps_mvp.drive_roadmap import ElectiveOffering, prepare_catalog
from roadmaps_mvp.ds_planner import KnowledgeGraph, PlanRequest, plan_data_science
from roadmaps_mvp.ds_planner.evaluation import load_reference
from roadmaps_mvp.ds_planner.graph import CoverageRule, Fact, SkillBank, canonical
from roadmaps_mvp.ds_planner.planner import assess, capacity

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def graph():
    return KnowledgeGraph(prepare_catalog(read_drive_catalog(ROOT / "data_drive")))


def elective(graph, title):
    return next(
        i for i, r in graph.records.items() if not r.specialty and title in r.title
    )


def card(plan, i):
    return next(c for t in plan["terms"] for c in t["electives"] if c["course_id"] == i)


def request(**kw):
    return replace(PlanRequest(mode="graph_only"), **kw)


def test_catalog_scope_and_determinism(graph):
    p = plan_data_science(graph, request())
    q = plan_data_science(graph, request())
    assert p == q
    chosen = [c["course_id"] for t in p["terms"] for c in t["electives"]]
    assert len(chosen) == len(set(chosen))
    assert all(len(t["electives"]) <= capacity(t["semester"]) for t in p["terms"])
    assert all(
        graph.records[c["course_id"]].year == (t["semester"] + 1) // 2
        for t in p["terms"]
        for c in t["electives"]
    )
    assert all(y["split_count"] <= 35 for y in p["years"])
    assert all(
        set(y["chosen"]) == set(y["before"]) == set(y["after"]) for y in p["years"]
    )
    assert any(not t["electives"] and t["empty_reason"] for t in p["terms"])
    assert len({c["course_id"] for y in p["years"] for c in y["candidates"]}) == 61
    assert p["final"]["strict"].keys() <= p["final"]["scenario"].keys()
    assert all(
        p["final"]["strict"][s] <= p["final"]["scenario"][s]
        for s in p["final"]["strict"]
    )


def test_python_exclusion_removes_conditional_dependency(graph):
    python = elective(graph, "мовою програмування Python")
    analysis = elective(graph, "Data Analysis using Python")
    p = plan_data_science(graph, request())
    q = plan_data_science(graph, request(excluded_electives=frozenset({python})))
    assert card(p, python)["semester"] == 3
    output = next(
        o for o in card(p, python)["outcomes"] if o["skill"] == "python_programming"
    )
    assert output["credited_this_term"] and output["conditional"]
    assert output["documented_level"] == 3 and output["scenario_after"] == 3
    assert output["strict_after"] == 0 and output["evidence"]
    req = next(
        r for r in card(p, analysis)["requirements"] if r["skill"] == "python_basics"
    )
    assert req["strict_level"] == 0 and req["current_level"] == 2
    assert python in req["support"]["courses"] and req["support"]["conditions"]
    diff = next(
        r for r in card(q, analysis)["requirements"] if r["skill"] == "python_basics"
    )
    assert diff["current_level"] == 0 and diff["gap"] == 2
    assert any(
        a["skill"] == "python_basics" and a["deadline"] < card(q, analysis)["semester"]
        for a in card(q, analysis)["preparation"]
    )
    assert any(not t["electives"] and t["preparation_before_next"] for t in q["terms"])


def test_same_term_and_fixed_offerings(graph):
    python = elective(graph, "мовою програмування Python")
    ml = elective(graph, "Прикладні задачі машинного навчання")
    offering = ElectiveOffering(
        course_id=ml, specialty="121", department="іпі", semester=3
    )
    p = plan_data_science(
        graph, request(offerings=(offering,), choices={3: [ml, python]})
    )
    assert card(p, ml)["semester"] == 3 and card(p, ml)["availability"] == "confirmed"
    assert (
        card(p, python)["semester"] == 3
        and card(p, python)["availability"] == "suggested"
    )
    assert graph.records[ml].group == graph.records[python].group
    probability = next(
        x for x in card(p, ml)["requirements"] if x["skill"] == "probability_theory"
    )
    assert probability["gap"] > 0 and probability["support"] is None
    assert any(
        not x["timely"] and x["term"] == 3
        for a in card(p, ml)["preparation"]
        for x in a["providers"]
    )
    with pytest.raises(ValueError):
        plan_data_science(graph, request(offerings=(offering,), choices={4: [ml]}))
    with pytest.raises(ValueError):
        plan_data_science(
            graph, request(offerings=(replace_offering(offering, semester=5),))
        )
    other = plan_data_science(
        graph, request(specialty="123", department=None, offerings=(offering,))
    )
    assert any(
        x["course_id"] == ml and "scoped" in x["reason"] for x in other["excluded"]
    )


def replace_offering(offering, **changes):
    return offering.model_copy(update=changes)


def test_midyear_history_manual_and_unfinished(graph):
    python = elective(graph, "мовою програмування Python")
    p = plan_data_science(
        graph,
        request(
            semester=2,
            completed_by_term={3: [python]},
            manual_levels={"probability_theory_basics": 3},
            manual_skills=("unrecognized nonsense",),
        ),
    )
    assert p["terms"][0]["semester"] == 4
    assert p["profile"]["scenario"]["python_basics"] == 2
    assert p["profile"]["scenario"]["probability_theory"] == 3
    assert p["profile"]["unknown_manual"] == ["unrecognized nonsense"]
    assert python not in {i for y in p["years"] for i in y["chosen"]}
    prereq = next(
        i
        for i in p["profile"]["completed"]
        if "Основи_програмування" in i and "/1 семестр/" in i
    )
    q = plan_data_science(graph, request(semester=2, unfinished=frozenset({prereq})))
    assert prereq not in q["profile"]["completed"]
    assert all(
        prereq not in f["courses"]
        for fs in q["profile"]["sources"].values()
        for f in fs
    )
    with pytest.raises(ValueError):
        plan_data_science(graph, request(completed_by_term={3: [python]}))
    with pytest.raises(ValueError):
        plan_data_science(graph, request(manual_levels={"probability_theory": 5}))


def test_compound_rule_and_provenance():
    assert canonical("linear_algebra_basics") == "linear_algebra"
    assert canonical("ols_regression_modeling") == "ols_regression"

    def fact(skill, course, level=3, conditions=()):
        return Fact(
            skill,
            level,
            (course,) if course else (),
            (skill,),
            ("evidence",),
            2,
            conditions,
        )

    rule = CoverageRule("target", ("a", "b"))
    bank = SkillBank([fact("a", "course-1"), fact("b", "course-2", 1)])
    bank.close((rule,))
    assert bank.best("target") is None
    bank.close((replace(rule, cross_course=True),))
    result = bank.best("target")
    assert result.level == 1 and result.courses == ("course-1", "course-2")
    same = SkillBank([fact("a", "course-1"), fact("b", "course-1", 4, ("pass",))])
    same.close((rule,))
    assert same.best("target").level == 2 and same.best("target").conditions == (
        "pass",
    )
    assert same.best("target", strict=True) is None
    manual = SkillBank([fact("a", ""), fact("b", "")])
    manual.close((rule, replace(rule, cross_course=True)))
    assert manual.best("target") is None


def test_unknown_inputs_and_model_fallback(graph):
    for i in graph.records:
        if not graph.requirements[i]:
            assert assess(graph, i, SkillBank(), 3)["status"] == "unknown"
    p = plan_data_science(graph, PlanRequest(), fallback_reason="test missing model")
    assert p["mode"] == "graph_only" and p["fallback_reason"] == "test missing model"
    assert p["profile"]["preparation_before_start"]
    assert all(
        x["deadline_label"] == "before start"
        for x in p["profile"]["preparation_before_start"]
    )
    for t in p["terms"]:
        assert all(x["deadline"] == t["semester"] for x in t["preparation_before_next"])


def test_graph_fixed_set_comparison_and_variants(graph):
    for v in ("F6.01", "F6.02", "F6.03"):
        base = request(
            specialty="126", department=None, curriculum_variant=v, mode="graph"
        )
        a = plan_data_science(graph, base)
        b = plan_data_science(graph, replace(base, mode="graph_optimized"))
        assert [x["chosen"] for x in a["years"]] == [x["chosen"] for x in b["years"]]
        assert all(x["after_objective"] <= x["before_objective"] for x in b["years"])
        assert all(
            graph.records[c["course_id"]].specialty == "126"
            for t in b["terms"]
            for c in t["mandatory"]
        )
        assert all(
            not any(
                other in c["course_id"]
                for other in ("F6.01", "F6.02", "F6.03")
                if other != v
            )
            for t in b["terms"]
            for c in t["mandatory"]
        )


def test_reference_hash_join(graph):
    grades, audit = load_reference(graph, ROOT / "benchmark/ds_mvp/reference.csv")
    assert len(grades) == 193 and len(audit["unknown"]) == 6
    assert not audit["unmatched"] and not audit["modified"] and not audit["unlabeled"]
    assert sum(v >= 2 for v in grades.values()) == 70


def test_reference_rejects_changed_hash_and_normalizes_nfc(graph, tmp_path):
    import csv
    import hashlib
    import unicodedata

    records = list(graph.records.values())
    valid, changed, unknown = records[:3]
    path = tmp_path / "reference.csv"
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["course_id", "sha256", "grade"])
        writer.writerow(
            [
                unicodedata.normalize("NFD", valid.id),
                hashlib.sha256(valid.path.read_bytes()).hexdigest(),
                2,
            ]
        )
        writer.writerow([changed.id, "bad-hash", 3])
        writer.writerow(
            [unknown.id, hashlib.sha256(unknown.path.read_bytes()).hexdigest(), ""]
        )
        writer.writerow(["missing.json", "bad-hash", 3])
    grades, audit = load_reference(graph, path)
    assert grades == {valid.id: 2}
    assert audit["modified"] == [changed.id] and audit["unknown"] == [unknown.id]
    assert audit["unmatched"] == ["missing.json"]
    assert len(audit["unlabeled"]) == 196


def test_malformed_domain_metadata_stays_unknown(graph):
    row = next(r for r in graph.records.values() if r.raw is None)
    malformed = replace(
        row,
        payload={
            **row.payload,
            "domain_scores": [None, {"domain_id": "data_science", "score": "unknown"}],
        },
    )
    catalog = replace(
        graph.catalog,
        records=[malformed if r.id == row.id else r for r in graph.catalog.records],
    )
    rebuilt = KnowledgeGraph(catalog)
    assert rebuilt.domain[row.id] == 0 and not rebuilt.levels[row.id]
    assert assess(rebuilt, row.id, SkillBank(), 3)["status"] == "unknown"


def test_learning_orders_exact_and_academic_constraints():
    from math import factorial

    from roadmaps_mvp.ds_planner.planner import ordered_splits

    for n in (2, 3, 5, 7):
        ids = tuple(str(i) for i in range(n))
        orders = list(ordered_splits(ids, {i: (3, 4) for i in ids}))
        assert len(orders) == factorial(n)
        for order, keys in orders:
            for key in keys:
                dates = dict(zip(ids, key))
                assert [dates[i] for i in order] == sorted(dates.values())
                assert key.count(3) <= 3 and key.count(4) <= 4
    ids = ("a", "b")
    assert {order for order, _ in ordered_splits(ids, {"a": (3,), "b": (4,)})} == {
        ("a", "b")
    }
    assert {order for order, _ in ordered_splits(ids, {"a": (4,), "b": (3,)})} == {
        ("b", "a")
    }
    assert len(list(ordered_splits(ids, {"a": (4,), "b": (4,)}))) == 2


def test_ai_algorithms_canonical_and_scoped_source(graph):
    from roadmaps_mvp.ds_planner.graph import canonical

    skill = "algorithms_and_computation_methods"
    assert all(
        canonical(value) == skill
        for value in (
            "algorithms_and_computation",
            "algorithms_computation_methods",
            "algorithms_and_computation_methods",
            "Алгоритми та методи обчислень",
        )
    )
    ai = elective(graph, "Методи і технології штучного інтелекту")
    p = plan_data_science(graph, request())
    req = next(r for r in card(p, ai)["requirements"] if r["skill"] == skill)
    assert (
        req["raw_id"] == "algorithms_and_computation"
        and req["level"] == req["strict_level"] == 2
    )
    fact = req["support"]
    assert fact["term"] == 1 and not fact["conditions"]
    assert all(i.startswith("121/іпі/") for i in fact["courses"])
    assert sorted((raw, l) for _, raw, l in fact["source_levels"]) == [
        ("algorithm_complexity_analysis", 2),
        ("fundamental_algorithm_structures", 3),
        ("iterative_approximate_algorithms", 2),
    ]
    assert "algorithms_and_computation_methods" in fact["rules"][0]
    unfinished = frozenset(fact["courses"])
    q = plan_data_science(graph, request(unfinished=unfinished, choices={5: [ai]}))
    missing = next(r for r in card(q, ai)["requirements"] if r["skill"] == skill)
    assert missing["gap"] == 2 and missing["support"] is None
    # 123's distinct numerical algorithms course is completed only at the end of S4.
    a = plan_data_science(graph, request(specialty="123", department=None))
    s4 = next(t for t in a["terms"] if t["semester"] == 4)
    assert s4["entry"]["scenario"].get(skill, 0) == 0
    assert s4["exit"]["scenario"][skill] == 2
    source = next(f for f in a["final"]["sources"][skill] if f["term"] == 4)
    assert all(i.startswith("123/") for i in source["courses"])


def test_algorithm_data_structures_foundation_and_sequence(graph):
    p = plan_data_science(graph, request())
    assert p["profile"]["strict"]["algorithms_and_data_structures"] == 2
    for dept in ("іпі", "от"):
        course = next(
            i
            for i, r in graph.records.items()
            if r.specialty == "121"
            and r.department == dept
            and r.semesters == (1,)
            and "Алгоритми та структури даних" in r.title
        )
        assert 1 <= graph.levels[course]["algorithms_and_data_structures"] <= 2
    theory = next(
        i for i, r in graph.records.items() if r.title == "Theory of Algorithms"
    )
    assert graph.levels[theory]["algorithms_and_data_structures"] == 2
    python = elective(graph, "мовою програмування Python")
    ml = elective(graph, "Прикладні задачі машинного навчання")
    year = p["years"][0]
    assert (
        year["order_count"] == 2
        and year["split_count"] == 4
        and year["order"] == (python, ml)
    )
    assert year["after"] == {python: 3, ml: 4}
    assert any(
        d["skill"] == "probability_theory"
        and d["term"] == 3
        and d["credit"] == "strict"
        for d in year["sequence"][1]["dependencies"]
        if d["kind"] == "prerequisite"
    )
    assert all(
        s["step"] == n
        for n, s in enumerate([s for y in p["years"] for s in y["sequence"]], 1)
    )
    fixed = plan_data_science(graph, request(choices={3: [ml], 4: [python]}))
    assert (
        fixed["years"][0]["order"] == (ml, python)
        and fixed["years"][0]["order_count"] == 1
    )
    both = plan_data_science(graph, request(choices={3: [ml, python]}))
    assert both["years"][0]["order_count"] == 2
    prob = next(
        r for r in card(both, ml)["requirements"] if r["skill"] == "probability_theory"
    )
    assert prob["gap"] > 0 and prob["support"] is None


def test_confirmed_offering_constrains_learning_order(graph):
    python = elective(graph, "мовою програмування Python")
    ml = elective(graph, "Прикладні задачі машинного навчання")
    plan = plan_data_science(
        graph,
        request(
            offerings=(
                ElectiveOffering(
                    course_id=ml, specialty="121", department="іпі", semester=3
                ),
                ElectiveOffering(
                    course_id=python, specialty="121", department="іпі", semester=4
                ),
            )
        ),
    )
    year = plan["years"][0]
    assert year["order"] == (ml, python) and year["order_count"] == 1
    assert all(
        c["availability"] == "confirmed"
        for t in plan["terms"][:2]
        for c in t["electives"]
    )
    assert (
        next(
            r
            for r in card(plan, ml)["requirements"]
            if r["skill"] == "probability_theory"
        )["gap"]
        > 0
    )


def test_normalized_duplicate_requirements_keep_max_level_and_evidence(graph):
    from roadmaps_mvp.ds_planner.graph import Fact, SkillBank, grouped_requirements

    row = next(
        r
        for r in graph.records.values()
        if r.title == "Методи і технології штучного інтелекту"
    )
    original = next(
        r
        for r in row.raw.input_skills_normalized
        if r.skill_id == "algorithms_and_computation"
    )
    aliases = [
        original.model_copy(update={"min_level_required": 1}),
        original.model_copy(
            update={
                "skill_id": "algorithms_computation_methods",
                "min_level_required": 2,
                "source": "inferred",
                "evidence": ["unchecked level 2"],
            }
        ),
        original.model_copy(
            update={
                "skill_id": "algorithms_and_computation_methods",
                "min_level_required": 4,
                "importance": "recommended",
                "evidence": ["higher recommended level"],
            }
        ),
    ]
    result = list(grouped_requirements(aliases))
    assert (
        len(result) == 1 and result[0].level == 2 and result[0].importance == "required"
    )
    assert len(result[0].source_records) == 3 and not result[0].verified
    assert "higher recommended level" in result[0].evidence
    bank = SkillBank(
        [
            Fact(
                "algorithms_and_computation", 1, ("course",), ("a",), ("evidence 1",), 1
            ),
            Fact(
                "algorithms_computation_methods",
                2,
                ("course",),
                ("b",),
                ("evidence 2",),
                1,
            ),
            Fact(
                "algorithms_and_computation_methods",
                2,
                ("course",),
                ("c",),
                ("evidence 3",),
                1,
            ),
        ]
    )
    fact = bank.best("algorithms_and_computation_methods")
    assert (
        fact.level == 2
        and fact.raw_ids == ("b", "c")
        and len(bank.facts[fact.skill]) == 2
    )
