from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


LevelConfidence = Literal["high", "medium", "low"]


InputImportance = Literal["required", "recommended", "optional"]


OutputImportance = Literal["core", "secondary", "incidental"]


SkillSource = Literal["explicit", "inferred"]


ReviewStatus = Literal["unreviewed", "reviewed", "placeholder"]


StudentSkillSource = Literal["curriculum_program", "curriculum_current", "student_manual"]


SkillLevelLabel = Literal["none", "basic", "medium", "advanced", "expert"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DomainScore(StrictModel):
    domain_id: str
    domain_label: str
    score: float = Field(ge=0.0, le=1.0)


class CourseNature(StrictModel):
    theory_level: str
    implementation_level: str
    research_orientation: str
    software_engineering_orientation: str


class CourseProfile(StrictModel):
    one_sentence_summary: str
    short_summary: str
    discipline_positioning: list[str]
    course_nature: CourseNature


class SourceCoverage(StrictModel):
    analysis_mode: str
    single_document_used: bool
    syllabus_used: bool
    lab_works_used_count: int = Field(ge=0)
    lectures_used_count: int = Field(ge=0)
    extra_materials_used_count: int = Field(ge=0)
    coverage_comment: str


class EvidenceItem(StrictModel):
    claim: str
    source_type: str
    source_title: str
    evidence_text: str


class LearningOutcomes(StrictModel):
    theoretical_understanding: list[str]
    practical_implementation: list[str]
    analysis_validation: list[str]
    architecture_design: list[str]
    research_and_prototyping: list[str]


class StudentTakeaway(StrictModel):
    what_student_can_understand: list[str]
    what_student_can_build: list[str]
    what_student_can_apply: list[str]


class TopicTags(StrictModel):
    core_concepts: list[str]
    methods_models: list[str]
    data_modalities: list[str]
    problem_types: list[str]
    application_domains: list[str]
    engineering_aspects: list[str]


class TechnologyTags(StrictModel):
    programming_languages: list[str]
    libraries_frameworks_tools_explicit: list[str]
    systems_platforms_explicit: list[str]
    technologies_inferred_strong: list[str]
    technologies_mentioned_in_resources_only: list[str]


class PracticalComponents(StrictModel):
    lab_formats: list[str]
    expected_artifacts: list[str]
    implementation_tasks: list[str]
    engineering_practices: list[str]


class RawInputSkill(StrictModel):
    skill_id: str
    skill_label: str
    min_level_required: int = Field(ge=0, le=4)
    importance: InputImportance
    source: SkillSource
    confidence: LevelConfidence
    raw_mentions: list[str]
    evidence: list[str]


class RawOutputSkill(StrictModel):
    skill_id: str
    skill_label: str
    result_level: int = Field(ge=0, le=4)
    importance: OutputImportance
    source: SkillSource
    confidence: LevelConfidence
    raw_mentions: list[str]
    evidence: list[str]


class RawCurricularRelation(StrictModel):
    from_id: str
    to_id: str
    from_label: str
    to_label: str
    relation: str
    reason: str


class CourseNames(StrictModel):
    uk: str = Field(min_length=1)
    en: str = Field(min_length=1)


class RawCourse(StrictModel):
    course: int | None = Field(default=None, ge=1, le=4)
    semester: int | None = Field(default=None, ge=1, le=2)
    discipline_kind: Literal["mandatory", "elective"] = "mandatory"
    status: str
    course_name: str
    course_names: CourseNames | None = None
    course_profile: CourseProfile
    domain_scores: list[DomainScore]
    source_coverage: SourceCoverage
    discipline_tags: list[str]
    topic_tags: TopicTags
    technology_tags: TechnologyTags
    input_skills_normalized: list[RawInputSkill]
    output_skills_normalized: list[RawOutputSkill]
    curricular_relations: list[RawCurricularRelation]
    practical_components: PracticalComponents
    learning_outcomes: LearningOutcomes
    student_takeaway: StudentTakeaway
    evidence: list[EvidenceItem]
    confidence: LevelConfidence


class SkillLevelScale(StrictModel):
    min: int = Field(ge=0, le=4)
    max: int = Field(ge=0, le=4)

    @field_validator("max")
    @classmethod
    def validate_bounds(cls, value: int, info) -> int:
        lower_bound = info.data.get("min", 0)
        if value < lower_bound:
            raise ValueError("max must be >= min")
        return value


class SkillTaxonomyEntry(StrictModel):
    skill_id: str
    canonical_label: str
    aliases: list[str] = Field(default_factory=list)
    category: str = "general"
    level_scale: SkillLevelScale = Field(default_factory=lambda: SkillLevelScale(min=0, max=4))
    status: str = "active"


class SkillTaxonomy(StrictModel):
    taxonomy_id: str
    version: str
    skills: list[SkillTaxonomyEntry]


class InputSkillRef(StrictModel):
    canonical_skill_id: str
    source_skill_id: str
    skill_label: str
    min_level_required: int = Field(ge=0, le=4)
    importance: InputImportance
    source: SkillSource
    confidence: LevelConfidence
    raw_mentions: list[str]
    evidence: list[str]
    normalization_status: str


class OutputSkillRef(StrictModel):
    canonical_skill_id: str
    source_skill_id: str
    skill_label: str
    result_level: int = Field(ge=0, le=4)
    importance: OutputImportance
    source: SkillSource
    confidence: LevelConfidence
    raw_mentions: list[str]
    evidence: list[str]
    normalization_status: str


class IntraCourseRelation(StrictModel):
    from_skill_id: str
    to_skill_id: str
    from_canonical_skill_id: str
    to_canonical_skill_id: str
    from_label: str
    to_label: str
    relation: str
    reason: str


class CanonicalCourse(StrictModel):
    course_id: str
    course_name: str
    version: str
    raw_source_file: str
    course_profile: CourseProfile
    domain_scores: list[DomainScore]
    discipline_tags: list[str]
    topic_tags: TopicTags
    technology_tags: TechnologyTags
    learning_outcomes: LearningOutcomes
    student_takeaway: StudentTakeaway
    input_skill_refs: list[InputSkillRef]
    output_skill_refs: list[OutputSkillRef]
    practical_profile: PracticalComponents
    intra_course_relations: list[IntraCourseRelation]
    quality_ref: str


class QualitySnapshot(StrictModel):
    entity_id: str
    entity_type: str
    raw_source_file: str
    extraction_confidence: LevelConfidence
    source_coverage: SourceCoverage
    review_status: ReviewStatus
    evidence_count: int = Field(ge=0)
    quality_score_placeholder: float = Field(ge=0.0, le=1.0)


class StudentSkill(StrictModel):
    skill_id: str
    skill_label: str
    level: int = Field(ge=0, le=4)
    level_label: SkillLevelLabel | None = None
    source: StudentSkillSource
    normalization_status: str
    taxonomy_category: str | None = None
    evidence_course_ids: list[str] = Field(default_factory=list)
    raw_inputs: list[str] = Field(default_factory=list)


class ManualSkillRecognition(StrictModel):
    raw_input: str
    normalized_skill: StudentSkill | None = None
    recognized: bool
