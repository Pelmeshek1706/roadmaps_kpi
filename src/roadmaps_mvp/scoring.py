"""Readiness and evidence weights for the study roadmap."""

from roadmaps_mvp.models import CanonicalCourse, InputSkillRef, OutputSkillRef, QualitySnapshot


INPUT_IMPORTANCE_WEIGHTS = {"required": 1.0, "recommended": 0.6, "optional": 0.25}
OUTPUT_IMPORTANCE_WEIGHTS = {"core": 1.0, "secondary": 0.6, "incidental": 0.25}
CONFIDENCE_WEIGHTS = {"high": 1.0, "medium": 0.75, "low": 0.5}


def clamp(value: float, lower: float = 0.0, upper: float = 1.0) -> float:
    return max(lower, min(upper, value))


def input_weight(skill: InputSkillRef) -> float:
    return INPUT_IMPORTANCE_WEIGHTS[skill.importance] * CONFIDENCE_WEIGHTS[skill.confidence]


def output_weight(skill: OutputSkillRef) -> float:
    return OUTPUT_IMPORTANCE_WEIGHTS[skill.importance] * CONFIDENCE_WEIGHTS[skill.confidence]



def prerequisite_fit(course: CanonicalCourse, skill_bank: dict[str, int]) -> tuple[float, list[str]]:
    if not course.input_skill_refs:
        return 1.0, []

    weighted_total = 0.0
    weighted_score = 0.0
    missing: list[str] = []
    for skill in course.input_skill_refs:
        weight = input_weight(skill)
        current_level = skill_bank.get(skill.canonical_skill_id, 0)
        fit = clamp(current_level / skill.min_level_required) if skill.min_level_required else 1.0
        weighted_total += weight
        weighted_score += weight * fit
        if current_level < skill.min_level_required:
            missing.append(skill.canonical_skill_id)

    return (weighted_score / weighted_total if weighted_total else 1.0), sorted(set(missing))


def evidence_score(snapshot: QualitySnapshot | None) -> float:
    if snapshot is None:
        return 0.0
    confidence_component = CONFIDENCE_WEIGHTS[snapshot.extraction_confidence]
    coverage = snapshot.source_coverage
    source_depth = 0.0
    if coverage.syllabus_used:
        source_depth += 0.25
    source_depth += min(coverage.lab_works_used_count, 10) / 20
    source_depth += min(coverage.lectures_used_count, 10) / 20
    source_depth += min(coverage.extra_materials_used_count, 10) / 20
    if coverage.single_document_used:
        source_depth *= 0.9
    return clamp(0.6 * confidence_component + 0.4 * clamp(source_depth))
