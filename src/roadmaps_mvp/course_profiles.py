"""Normalize course skills and summarize the source evidence."""

from pathlib import Path

from roadmaps_mvp.models import CanonicalCourse, InputSkillRef, IntraCourseRelation, OutputSkillRef, QualitySnapshot, RawCourse
from roadmaps_mvp.normalize import ResolvedSkill, SkillResolver


def quality_ref_for(course_id: str) -> str:
    return f"course:{course_id}"


def quality_score_placeholder(raw_course: RawCourse) -> float:
    confidence_weight = {"high": 1.0, "medium": 0.75, "low": 0.5}[raw_course.confidence]
    source = raw_course.source_coverage
    source_score = 0.0
    if source.syllabus_used:
        source_score += 0.3
    source_score += min(source.lab_works_used_count, 10) / 25
    source_score += min(source.lectures_used_count, 10) / 25
    source_score += min(source.extra_materials_used_count, 10) / 25
    if source.single_document_used:
        source_score *= 0.9
    return round(min(1.0, 0.6 * confidence_weight + 0.4 * min(1.0, source_score)), 4)


def build_quality_snapshot(raw_course: RawCourse, course_id: str, raw_path: Path) -> QualitySnapshot:
    return QualitySnapshot(
        entity_id=quality_ref_for(course_id),
        entity_type="course",
        raw_source_file=str(raw_path),
        extraction_confidence=raw_course.confidence,
        source_coverage=raw_course.source_coverage,
        review_status="placeholder",
        evidence_count=len(raw_course.evidence),
        quality_score_placeholder=quality_score_placeholder(raw_course),
    )


def _resolve_input_skill(skill, resolver: SkillResolver) -> InputSkillRef:
    resolved: ResolvedSkill = resolver.resolve(skill.skill_id)
    return InputSkillRef(
        canonical_skill_id=resolved.canonical_skill_id,
        source_skill_id=skill.skill_id,
        skill_label=resolver.canonical_label(skill.skill_id, fallback=skill.skill_label),
        min_level_required=skill.min_level_required,
        importance=skill.importance,
        source=skill.source,
        confidence=skill.confidence,
        raw_mentions=skill.raw_mentions,
        evidence=skill.evidence,
        normalization_status=resolved.normalization_status,
    )


def _resolve_output_skill(skill, resolver: SkillResolver) -> OutputSkillRef:
    resolved: ResolvedSkill = resolver.resolve(skill.skill_id)
    return OutputSkillRef(
        canonical_skill_id=resolved.canonical_skill_id,
        source_skill_id=skill.skill_id,
        skill_label=resolver.canonical_label(skill.skill_id, fallback=skill.skill_label),
        result_level=skill.result_level,
        importance=skill.importance,
        source=skill.source,
        confidence=skill.confidence,
        raw_mentions=skill.raw_mentions,
        evidence=skill.evidence,
        normalization_status=resolved.normalization_status,
    )


def build_canonical_course(raw_course: RawCourse, course_id: str, raw_path: Path, resolver: SkillResolver) -> CanonicalCourse:
    quality_ref = quality_ref_for(course_id)
    return CanonicalCourse(
        course_id=course_id,
        course_name=raw_course.course_name,
        version="v1",
        raw_source_file=str(raw_path),
        course_profile=raw_course.course_profile,
        domain_scores=raw_course.domain_scores,
        discipline_tags=raw_course.discipline_tags,
        topic_tags=raw_course.topic_tags,
        technology_tags=raw_course.technology_tags,
        learning_outcomes=raw_course.learning_outcomes,
        student_takeaway=raw_course.student_takeaway,
        input_skill_refs=[_resolve_input_skill(skill, resolver) for skill in raw_course.input_skills_normalized],
        output_skill_refs=[_resolve_output_skill(skill, resolver) for skill in raw_course.output_skills_normalized],
        practical_profile=raw_course.practical_components,
        intra_course_relations=[
            IntraCourseRelation(
                from_skill_id=relation.from_id,
                to_skill_id=relation.to_id,
                from_canonical_skill_id=resolver.resolve(relation.from_id).canonical_skill_id,
                to_canonical_skill_id=resolver.resolve(relation.to_id).canonical_skill_id,
                from_label=relation.from_label,
                to_label=relation.to_label,
                relation=relation.relation,
                reason=relation.reason,
            )
            for relation in raw_course.curricular_relations
        ],
        quality_ref=quality_ref,
    )
