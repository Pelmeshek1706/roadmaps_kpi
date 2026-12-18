"""Recognize self-reported skills from the catalog taxonomy."""

from roadmaps_mvp.models import ManualSkillRecognition, StudentSkill
from roadmaps_mvp.normalize import SkillResolver

DEFAULT_MANUAL_SKILL_LEVEL = 2
LEVEL_LABELS = {0: "none", 1: "basic", 2: "medium", 3: "advanced", 4: "expert"}


def _level_label(level: int) -> str:
    return LEVEL_LABELS[max(0, min(4, level))]


def _manual_skill_from_input(
    raw_input: str,
    resolver: SkillResolver,
    default_level: int = DEFAULT_MANUAL_SKILL_LEVEL,
) -> tuple[StudentSkill | None, ManualSkillRecognition]:
    candidate = raw_input.strip()
    resolved = resolver.resolve(candidate)
    if resolved.normalization_status == "unmapped":
        return (
            None,
            ManualSkillRecognition(
                raw_input=candidate,
                normalized_skill=None,
                recognized=False,
            ),
        )

    skill = StudentSkill(
        skill_id=resolved.canonical_skill_id,
        skill_label=resolver.canonical_label(candidate),
        level=default_level,
        level_label=_level_label(default_level),
        source="student_manual",
        normalization_status=resolved.normalization_status,
        taxonomy_category=resolver.category_for(candidate),
        evidence_course_ids=[],
        raw_inputs=[candidate],
    )
    return (
        skill,
        ManualSkillRecognition(
            raw_input=candidate,
            normalized_skill=skill,
            recognized=True,
        ),
    )


def normalize_manual_student_skills(
    manual_skill_inputs: list[str],
    resolver: SkillResolver,
    default_level: int = DEFAULT_MANUAL_SKILL_LEVEL,
) -> tuple[list[StudentSkill], list[str]]:
    aggregated: dict[str, StudentSkill] = {}
    unrecognized: list[str] = []
    for raw_input in manual_skill_inputs:
        candidate = raw_input.strip()
        if not candidate or candidate.lower() == "none":
            continue
        normalized_skill, recognition = _manual_skill_from_input(candidate, resolver, default_level=default_level)
        if not recognition.recognized:
            unrecognized.append(candidate)
            continue
        assert normalized_skill is not None
        existing = aggregated.get(normalized_skill.skill_id)
        if existing is None:
            aggregated[normalized_skill.skill_id] = normalized_skill
            continue
        merged_level = max(existing.level, normalized_skill.level)
        aggregated[normalized_skill.skill_id] = existing.model_copy(
            update={
                "level": merged_level,
                "level_label": _level_label(merged_level),
                "raw_inputs": sorted(set([*existing.raw_inputs, *normalized_skill.raw_inputs])),
            }
        )
    return sorted(aggregated.values(), key=lambda item: item.skill_id), sorted(set(unrecognized))
