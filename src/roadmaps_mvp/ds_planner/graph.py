"""Typed, in-memory evidence graph for the first Data Science target profile."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import StrEnum
from itertools import product
from math import exp, sqrt

from roadmaps_mvp.course_profiles import quality_score_placeholder
from roadmaps_mvp.drive_roadmap import RoadmapCatalog
from roadmaps_mvp.drive_topics import TopicMatcher

from .skill_normalization import (
    NORMALIZATION_VERSION,
    load_review_candidates,
    normalization_origin,
    reviewed_label,
)
from .skill_normalization import RULES as RULES
from .skill_normalization import CoverageRule as CoverageRule
from .skill_normalization import canonical as canonical


class Kind(StrEnum):
    COURSE = "Course"
    SKILL = "Skill"
    DOMAIN = "Domain"
    GOAL = "CareerGoal"
    COMPETENCY = "Competency"


class Relation(StrEnum):
    TEACHES = "TEACHES"
    REQUIRES = "REQUIRES"
    BELONGS_TO = "BELONGS_TO"
    COVERS = "COVERS"
    PREPARES_FOR = "PREPARES_FOR"
    TARGETS = "TARGETS"
    PREFER_BEFORE = "PREFER_BEFORE"


@dataclass(frozen=True, order=True)
class Node:
    kind: Kind
    id: str


@dataclass(frozen=True)
class Edge:
    source: Node
    relation: Relation
    target: Node
    level: int | None = None
    confidence: str | None = None
    importance: str | None = None
    raw_ids: tuple[str, ...] = ()
    evidence: tuple[str, ...] = ()
    course_id: str | None = None
    rule_id: str | None = None
    weight: float | None = None
    source_kind: str | None = None


@dataclass(frozen=True)
class Fact:
    skill: str
    level: int
    courses: tuple[str, ...]
    raw_ids: tuple[str, ...]
    evidence: tuple[str, ...]
    term: int
    conditions: tuple[str, ...] = ()
    rules: tuple[str, ...] = ()
    source_levels: tuple[tuple[str, str, int], ...] = ()


class SkillBank:
    """Keep alternative provenance, including lower-level unconditional facts."""

    def __init__(self, facts: Iterable[Fact] = ()):
        self.facts: dict[str, list[Fact]] = defaultdict(list)
        for fact in facts:
            self.add(fact)

    def copy(self) -> SkillBank:
        return SkillBank(f for values in self.facts.values() for f in values)

    def add(self, fact: Fact) -> bool:
        skill = canonical(fact.skill)
        if skill != fact.skill:
            fact = replace(fact, skill=skill)
        facts = self.facts[skill]
        if fact in facts:
            return False
        for index, existing in enumerate(facts):
            if (
                existing.level,
                existing.courses,
                existing.term,
                existing.conditions,
                existing.rules,
            ) == (fact.level, fact.courses, fact.term, fact.conditions, fact.rules):
                combined = replace(
                    existing,
                    raw_ids=tuple(sorted(set(existing.raw_ids) | set(fact.raw_ids))),
                    evidence=tuple(sorted(set(existing.evidence) | set(fact.evidence))),
                    source_levels=tuple(
                        sorted(set(existing.source_levels) | set(fact.source_levels))
                    ),
                )
                if combined == existing:
                    return False
                facts[index] = combined
                return True
        facts.append(fact)
        return True

    def best(self, skill: str, *, strict: bool = False) -> Fact | None:
        return self.support(skill, 0, strict=strict)

    def support(self, skill: str, level: int, *, strict: bool = False) -> Fact | None:
        facts = [
            f
            for f in self.facts.get(canonical(skill), ())
            if f.level >= level and (not strict or not f.conditions)
        ]
        if level:
            return min(
                facts,
                key=lambda f: (len(f.conditions), -f.level, f.term, f.courses),
                default=None,
            )
        return min(
            facts,
            key=lambda f: (-f.level, len(f.conditions), f.term, f.courses),
            default=None,
        )

    def levels(self, strict: bool = False) -> dict[str, int]:
        return {
            s: fact.level
            for s in sorted(self.facts)
            if (fact := self.best(s, strict=strict))
        }

    def close(self, rules: Iterable[CoverageRule] = RULES) -> None:
        # Same-course rules cannot combine independent courses or self-report.
        rules = tuple(rules)
        for _ in range(len(rules) + 1):
            changed = False
            for rule in rules:
                sources = [self.facts.get(s, []) for s in rule.sources]
                if not all(sources):
                    continue
                if len(rule.sources) == 1:
                    groups = [[[f]] for f in sources[0]]
                elif rule.cross_course:
                    groups = [[[f for f in values if f.courses] for values in sources]]
                else:
                    shared = set.intersection(
                        *(
                            set(
                                c
                                for f in facts
                                for c in f.courses
                                if len(f.courses) == 1
                            )
                            for facts in sources
                        )
                    )
                    groups = [
                        [[f for f in facts if f.courses == (c,)] for facts in sources]
                        for c in sorted(shared)
                    ]
                for group in groups:
                    for strict in (True, False):
                        matches = [
                            max(
                                (f for f in fs if not strict or not f.conditions),
                                key=lambda f: (f.level, -len(f.conditions)),
                                default=None,
                            )
                            for fs in group
                        ]
                        if not all(matches):
                            continue
                        level = min(rule.cap, *(f.level for f in matches))
                        fact = Fact(
                            rule.target,
                            level,
                            tuple(sorted({c for f in matches for c in f.courses})),
                            tuple(sorted({r for f in matches for r in f.raw_ids})),
                            tuple(sorted({e for f in matches for e in f.evidence})),
                            max(f.term for f in matches),
                            tuple(sorted({c for f in matches for c in f.conditions})),
                            tuple(
                                sorted(
                                    {rule.id, *(r for f in matches for r in f.rules)}
                                )
                            ),
                            tuple(
                                sorted(
                                    {
                                        source
                                        for f in matches
                                        for source in f.source_levels
                                    }
                                )
                            ),
                        )
                        changed |= self.add(fact)
            if not changed:
                break


@dataclass(frozen=True)
class Requirement:
    skill: str
    level: int
    importance: str
    confidence: str
    source: str
    evidence: tuple[str, ...]
    raw_id: str
    raw_ids: tuple[str, ...] = ()
    raw_labels: tuple[str, ...] = ()
    source_records: tuple[dict, ...] = ()
    label_uk: str | None = None
    label_en: str | None = None
    normalization_notes: tuple[str, ...] = ()

    @property
    def verified(self) -> bool:
        if self.source_records:
            return any(
                r["source"] == "explicit"
                and r["confidence"] != "low"
                and bool(r["evidence"])
                for r in self.source_records
                if r["level"] == self.level and r["importance"] == self.importance
            )
        return (
            self.source == "explicit"
            and self.confidence != "low"
            and bool(self.evidence)
        )


def grouped_requirements(raw_skills):
    groups = defaultdict(list)
    importance_order = {"required": 0, "recommended": 1, "optional": 2}
    for raw in raw_skills:
        groups[canonical(raw.skill_id)].append(raw)
    for skill, raws in groups.items():
        importance = min((r.importance for r in raws), key=importance_order.__getitem__)
        level = max(r.min_level_required for r in raws if r.importance == importance)
        candidates = [
            r
            for r in raws
            if r.importance == importance and r.min_level_required == level
        ]
        representative = max(
            candidates,
            key=lambda r: (
                r.source == "explicit" and r.confidence != "low" and bool(r.evidence),
                r.confidence == "high",
                r.confidence == "medium",
            ),
        )
        source_records = tuple(
            dict(
                raw_id=r.skill_id,
                label=r.skill_label,
                level=r.min_level_required,
                importance=r.importance,
                source=r.source,
                confidence=r.confidence,
                evidence=tuple(r.evidence),
                raw_mentions=tuple(r.raw_mentions),
            )
            for r in raws
        )
        yield Requirement(
            skill,
            level,
            importance,
            representative.confidence,
            representative.source,
            tuple(sorted({e for r in raws for e in r.evidence})),
            representative.skill_id,
            tuple(sorted({r.skill_id for r in raws})),
            tuple(sorted({r.skill_label for r in raws})),
            source_records,
            reviewed_label(skill),
            reviewed_label(skill, "en"),
            tuple(
                sorted(
                    {note for r in raws if (note := normalization_origin(r.skill_id))}
                )
            ),
        )


@dataclass(frozen=True)
class Competency:
    id: str
    title: str
    priority: float
    # Each tuple is one alternative track; all requirements in a track count.
    tracks: tuple[tuple[tuple[str, int], ...], ...]
    kind: str = "required"


def competency(
    id: str, name: str, skills: str, level: int, priority: float = 1
) -> Competency:
    # Alternatives are local to each competency requirement, never prerequisite aliases.
    groups = [part.split("|") for part in skills.split()]
    tracks = tuple(tuple((s, level) for s in track) for track in product(*groups))
    return Competency(id, name, priority, tracks)


TARGET_VERSION = "data-science-v1"
TARGET = (
    competency(
        "python",
        "Python and programming",
        "python_programming data_structures_manipulation file_io_operations",
        3,
        1.3,
    ),
    competency("linear_algebra", "Linear algebra", "linear_algebra", 2),
    competency(
        "calculus",
        "Calculus and optimization",
        "calculus gradient_based_optimization|gradient_descent_methods",
        2,
    ),
    competency(
        "probability",
        "Probability",
        "probability_theory random_variables_and_distributions",
        2,
    ),
    competency(
        "statistics",
        "Statistics and inference",
        "descriptive_statistics_and_sampling|empirical_distributions_and_descriptive_statistics statistical_hypothesis_testing regression_modeling|ols_simple_linear_regression|correlation_and_linear_regression_analysis",
        2,
        1.2,
    ),
    competency(
        "sql",
        "SQL and data acquisition",
        "basic_sql_querying|sql_queries|sql_querying_basic sql_joins_and_aggregation",
        2,
    ),
    competency(
        "preparation",
        "Data preparation",
        "data_cleaning data_preprocessing tabular_data_processing|data_manipulation_pandas",
        3,
        1.3,
    ),
    competency(
        "eda",
        "Exploratory analysis and visualization",
        "data_visualization|data_visualization_matplotlib exploratory_data_analysis",
        3,
        1.2,
    ),
    competency(
        "ml",
        "Classical machine learning",
        "machine_learning_algorithms|machine_learning_fundamentals|supervised_machine_learning classification_modeling|classification_algorithms clustering_algorithms|clustering regression_modeling|ols_simple_linear_regression",
        3,
        1.3,
    ),
    competency(
        "evaluation",
        "Model evaluation",
        "model_evaluation|computer_vision_evaluation_metrics|rl_experiment_evaluation_and_reproducibility model_hyperparameter_tuning",
        3,
        1.2,
    ),
    competency(
        "reproducibility",
        "Reproducible experiments",
        "git_basics reproducible_experiment_configuration|rl_experiment_evaluation_and_reproducibility",
        2,
    ),
    competency(
        "project",
        "End-to-end data-science project",
        "end_to_end_data_science_project",
        2,
    ),
    Competency(
        "specialization",
        "One specialization",
        0.7,
        (
            (("deep_learning_implementation", 2),),
            (("deep_learning_basics_pytorch", 2),),
            (("transformer_nlp_applications", 2),),
            (("image_segmentation", 2),),
            (("time_series_forecasting", 2),),
        ),
        "choice",
    ),
    Competency(
        "engineering",
        "Engineering application",
        0.5,
        ((("model_persistence_deployment", 2),),),
        "desirable",
    ),
)


def coverage(
    bank: dict[str, int], target: tuple[Competency, ...] = TARGET
) -> dict[str, float]:
    return {
        c.id: max(
            sum(min(bank.get(s, 0), l) / l for s, l in t) / len(t) for t in c.tracks
        )
        for c in target
    }


def goal_value(bank: dict[str, int]) -> float:
    values = coverage(bank)
    return sum(c.priority * values[c.id] for c in TARGET)


def gaps(bank: dict[str, int]) -> list[dict]:
    rows = []
    for c in TARGET:
        best_track = max(
            c.tracks,
            key=lambda t: sum(min(bank.get(s, 0), l) / l for s, l in t) / len(t),
        )
        for s, l in sorted({item for track in c.tracks for item in track}):
            rows.append(
                dict(
                    competency=c.id,
                    title=c.title,
                    kind=c.kind,
                    skill=s,
                    target=l,
                    current=bank.get(s, 0),
                    gap=max(0, l - bank.get(s, 0)),
                    active=(s, l) in best_track,
                )
            )
    return rows


CORE = set(
    "data_science machine_learning data_analysis data_analytics natural_language_processing deep_learning computer_vision data_mining".split()
)
FOUND = set(
    "data_science_foundations probability_statistics probability_and_statistics probability_theory statistics mathematical_statistics data_engineering business_intelligence linear_algebra optimization mathematical_analysis calculus numerical_analysis numerical_computing databases algorithms_and_data_structures data_structures_and_algorithms discrete_mathematics programming_fundamentals".split()
)
FOUNDATION_SKILLS = set(
    "data_manipulation_pandas tabular_data_processing data_preprocessing".split()
)
SPECIAL_SKILLS = set(
    "cnn_training_transfer_learning ann_training neural_network_design deep_learning_implementation text_preprocessing image_segmentation machine_vision_implementation transformer_nlp_applications".split()
)


class KnowledgeGraph:
    def __init__(self, catalog: RoadmapCatalog):
        self.catalog = catalog
        self.records = {r.id: r for r in catalog.records}
        self.normalization_version = NORMALIZATION_VERSION
        self.review_candidates = load_review_candidates(self.records)
        self.nodes: set[Node] = set()
        self.edges: list[Edge] = []
        self.outputs: dict[str, SkillBank] = {}
        self.requirements: dict[str, tuple[Requirement, ...]] = {}
        self.domain: dict[str, float] = {}
        self.dictionary: dict[str, float] = {}
        self.topic_matches: dict[str, dict] = {}
        self.quality: dict[str, float] = {}
        matcher = TopicMatcher("data-science")
        for r in catalog.records:
            course = Node(Kind.COURSE, r.id)
            self.nodes.add(course)
            match = matcher.match(r)
            self.topic_matches[r.id] = match
            self.dictionary[r.id] = match["score"]
            domain_records = r.payload.get("domain_scores")
            self.domain[r.id] = max(
                (
                    d["score"] * (1 if d["domain_id"] in CORE else 0.52)
                    for d in (
                        domain_records if isinstance(domain_records, list) else []
                    )
                    if isinstance(d, dict)
                    and isinstance(d.get("domain_id"), str)
                    and d["domain_id"] in CORE | FOUND
                    and isinstance(d.get("score"), (int, float))
                    and 0 <= d["score"] <= 1
                ),
                default=0,
            )
            bank = SkillBank()
            self.outputs[r.id] = bank
            self.requirements[r.id] = ()
            self.quality[r.id] = 0
            if r.raw is None:
                continue
            self.quality[r.id] = quality_score_placeholder(r.raw)
            for d in r.raw.domain_scores:
                self.link(
                    Edge(
                        course,
                        Relation.BELONGS_TO,
                        Node(Kind.DOMAIN, d.domain_id),
                        weight=d.score,
                        course_id=r.id,
                    )
                )
            for s in r.raw.output_skills_normalized:
                skill = canonical(s.skill_id)
                self.link(
                    Edge(
                        course,
                        Relation.TEACHES,
                        Node(Kind.SKILL, skill),
                        s.result_level,
                        s.confidence,
                        s.importance,
                        (s.skill_id,),
                        tuple(s.evidence),
                        r.id,
                        source_kind=s.source,
                    )
                )
                if (
                    r.raw.confidence != "low"
                    and s.source == "explicit"
                    and s.confidence != "low"
                    and s.evidence
                    and s.result_level > 0
                    and s.importance != "incidental"
                ):
                    bank.add(
                        Fact(
                            skill,
                            s.result_level,
                            (r.id,),
                            (s.skill_id,),
                            tuple(s.evidence),
                            0,
                            source_levels=((r.id, s.skill_id, s.result_level),),
                        )
                    )
            # The catalog has no normalized EDA output ID, but some explicit expected
            # artifacts document EDA practice. Credit this named target conservatively.
            eda_evidence = tuple(
                x
                for x in r.raw.practical_components.expected_artifacts
                if "EDA" in x
                or "розвідувального аналізу" in x.casefold()
                or "exploratory data analysis" in x.casefold()
            )
            anchors = [
                f
                for skill in (
                    "data_preprocessing",
                    "data_visualization",
                    "data_visualization_matplotlib",
                )
                for f in bank.facts.get(skill, ())
            ]
            if eda_evidence and anchors:
                anchor = max(anchors, key=lambda f: f.level)
                bank.add(
                    Fact(
                        "exploratory_data_analysis",
                        min(2, anchor.level),
                        (r.id,),
                        anchor.raw_ids,
                        anchor.evidence + eda_evidence,
                        0,
                        rules=("documented-eda-artifact",),
                        source_levels=anchor.source_levels,
                    )
                )
                self.link(
                    Edge(
                        course,
                        Relation.TEACHES,
                        Node(Kind.SKILL, "exploratory_data_analysis"),
                        min(2, anchor.level),
                        "medium",
                        "core",
                        anchor.raw_ids,
                        anchor.evidence + eda_evidence,
                        r.id,
                        rule_id="documented-eda-artifact",
                        source_kind="explicit",
                    )
                )
            bank.close()
            self.requirements[r.id] = tuple(
                grouped_requirements(r.raw.input_skills_normalized)
            )
            for req in self.requirements[r.id]:
                self.link(
                    Edge(
                        course,
                        Relation.REQUIRES,
                        Node(Kind.SKILL, req.skill),
                        req.level,
                        req.confidence,
                        req.importance,
                        req.raw_ids or (req.raw_id,),
                        req.evidence,
                        r.id,
                        source_kind=req.source,
                    )
                )
        self.levels = {i: bank.levels() for i, bank in self.outputs.items()}
        self.providers: dict[tuple[str, int], tuple[str, ...]] = {}
        self.unlocked: dict[str, list[tuple[str, Requirement]]] = defaultdict(list)
        for i, requirements in self.requirements.items():
            for req in requirements:
                if req.importance != "required" or not req.verified:
                    continue
                key = (req.skill, req.level)
                if key not in self.providers:
                    self.providers[key] = tuple(
                        sorted(
                            c
                            for c, skills in self.levels.items()
                            if skills.get(req.skill, 0) >= req.level
                        )
                    )
                for provider in self.providers[key]:
                    if provider != i:
                        self.unlocked[provider].append((i, req))
                        supplied = self.outputs[provider].support(req.skill, req.level)
                        self.link(
                            Edge(
                                Node(Kind.COURSE, provider),
                                Relation.PREPARES_FOR,
                                Node(Kind.COURSE, i),
                                req.level,
                                confidence=req.confidence,
                                importance=req.importance,
                                raw_ids=(*req.raw_ids, *supplied.raw_ids),
                                evidence=tuple(
                                    f"Requirement: {x}" for x in req.evidence
                                )
                                + tuple(f"Provider: {x}" for x in supplied.evidence),
                                course_id=provider,
                                rule_id=",".join(supplied.rules) or None,
                                source_kind="explicit",
                            )
                        )
        for rule in RULES:
            for s in rule.sources:
                self.link(
                    Edge(
                        Node(Kind.SKILL, s),
                        Relation.COVERS,
                        Node(Kind.SKILL, rule.target),
                        rule.cap,
                        rule_id=rule.id,
                        raw_ids=rule.sources,
                    )
                )
        goal = Node(Kind.GOAL, TARGET_VERSION)
        for c in TARGET:
            node = Node(Kind.COMPETENCY, c.id)
            self.link(Edge(goal, Relation.TARGETS, node, weight=c.priority))
            for track in c.tracks:
                for s, level in track:
                    self.link(
                        Edge(
                            node,
                            Relation.REQUIRES,
                            Node(Kind.SKILL, s),
                            level,
                            importance=c.kind,
                            raw_ids=tuple(k for k, _ in track),
                        )
                    )
        self.pedagogy = {
            (i, j)
            for i in self.records
            if self.levels[i].keys() & FOUNDATION_SKILLS
            for j in self.records
            if i != j and self.levels[j].keys() & SPECIAL_SKILLS
        }
        for i, j in sorted(self.pedagogy):
            self.link(
                Edge(
                    Node(Kind.COURSE, i),
                    Relation.PREFER_BEFORE,
                    Node(Kind.COURSE, j),
                    raw_ids=tuple(
                        sorted(
                            (self.levels[i].keys() & FOUNDATION_SKILLS)
                            | (self.levels[j].keys() & SPECIAL_SKILLS)
                        )
                    ),
                    evidence=(
                        "Pedagogical preference: documented data preparation before specialization.",
                    ),
                    source_kind="pedagogical",
                )
            )
        self.graph_scores = {
            i: self.domain[i] + 0.5 * (1 - self.domain[i]) * self.support_score(i)
            for i in self.records
        }

    def link(self, edge: Edge) -> None:
        self.nodes.update((edge.source, edge.target))
        self.edges.append(edge)

    def support_score(self, i: str) -> float:
        weights = {}
        for j, req in self.unlocked[i]:
            if self.domain[j] >= 0.5:
                weights[j] = max(
                    weights.get(j, 0),
                    self.domain[j] / sqrt(len(self.providers[(req.skill, req.level)])),
                )
        return 1 - exp(-0.6 * sum(weights.values()))

    def subgraph(self, course_id: str) -> list[Edge]:
        node = Node(Kind.COURSE, course_id)
        return [e for e in self.edges if node in (e.source, e.target)]
