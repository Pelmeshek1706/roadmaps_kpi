"""Read the Drive folder hierarchy without changing its source files."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import unicodedata

from roadmaps_mvp.models import RawCourse
from roadmaps_mvp.validate import validate_raw_course_dict

DEPARTMENTS = {"121": ("іпі", "от"), "123": ("default",), "126": ("default",)}
ELECTIVE_FOLDER = "вибіркові"


def key(value: str) -> str:
    return unicodedata.normalize("NFC", value).strip().casefold()


@dataclass(frozen=True)
class DriveCourse:
    id: str
    path: Path
    title: str
    specialty: str | None
    department: str | None
    year: int | None
    semesters: tuple[int, ...]
    group: str | None
    payload: dict
    raw: RawCourse | None
    issues: tuple[str, ...]


def course_timing(folders: tuple[str, ...], mandatory: bool) -> tuple[int | None, tuple[int, ...]]:
    year = next((int(m[1]) for part in folders if (m := re.fullmatch(r"([1-4])(?:-?й)? курс", key(part)))), None)
    if year is None or not mandatory:
        return year, ()
    first = year * 2 - 1
    for part in folders:
        span = re.search(r"\b([1-8])\s*[-–]\s*([1-8])\s*сем", key(part))
        if span and (int(span[1]), int(span[2])) == (first, first + 1):
            return year, (first, first + 1)
    for part in folders:
        if key(part) == "на 2 семестри":
            return year, (first, first + 1)
        match = re.fullmatch(r"([1-8]) семестр(?:а)?", key(part))
        if match:
            number = int(match[1])
            absolute = first + number - 1 if number <= 2 else number
            if first <= absolute <= first + 1:
                return year, (absolute,)
    return year, ()


def read_payload(path: Path) -> tuple[dict, list[str]]:
    try:
        text = path.read_text(encoding="utf-8-sig")
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            fenced = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", text, flags=re.IGNORECASE | re.DOTALL)
            if not fenced:
                raise
            payload = json.loads(fenced[1])
            if isinstance(payload, dict):
                return payload, ["markdown_fence_removed"]
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}, ["unreadable_json"]
    if not isinstance(payload, dict):
        return {}, ["expected_json_object"]
    return payload, []


def read_drive_catalog(root: Path) -> list[DriveCourse]:
    if not root.is_dir():
        raise ValueError(f"Drive catalog directory does not exist: {root}")
    courses = []
    ids = set()
    for path in sorted(root.rglob("*.json")):
        relative = path.relative_to(root)
        top = key(relative.parts[0])
        if top not in DEPARTMENTS and top != ELECTIVE_FOLDER:
            continue
        mandatory = top in DEPARTMENTS
        department = (key(relative.parts[1]) if len(relative.parts) > 2 else None) if top == "121" else "default"
        specialty = top if mandatory else None
        year, semesters = course_timing(relative.parts[1:-1], mandatory)
        group = next((part.strip().upper() for part in relative.parts[1:-1] if re.fullmatch(r"\d+ф", key(part))), None)
        payload, issues = read_payload(path)
        raw = None
        if payload.get("status") == "need_access":
            issues.append("extraction_unavailable")
        elif payload and "input_skills_normalized" not in payload:
            issues.append("legacy_or_incomplete")
        elif payload:
            raw, problems = validate_raw_course_dict(payload, str(relative))
            issues.extend(sorted({issue.code for issue in problems}))
            errors = {issue.code for issue in problems if issue.severity == "error"}
            if raw is not None and errors and errors <= {"missing_relation_from_skill", "missing_relation_to_skill"}:
                # Broken graph edges do not invalidate otherwise verified input and output skills.
                known = {skill.skill_id for skill in raw.input_skills_normalized + raw.output_skills_normalized}
                raw = raw.model_copy(update={"curricular_relations": [
                    relation for relation in raw.curricular_relations
                    if relation.from_id in known and relation.to_id in known
                ]})
            elif errors:
                raw = None
        if mandatory and department not in DEPARTMENTS[top]:
            issues.append("unknown_department")
        if mandatory and not semesters:
            issues.append("unknown_mandatory_semester")
        title = payload.get("course_name")
        identifier = unicodedata.normalize("NFC", relative.as_posix())
        if identifier in ids:
            raise ValueError(f"Duplicate course identifier: {identifier}")
        ids.add(identifier)
        courses.append(DriveCourse(
            identifier, path, title.strip() if isinstance(title, str) and title.strip() else path.parent.name,
            specialty, department if mandatory else None, year, semesters, group, payload, raw, tuple(issues),
        ))
    if not courses:
        raise ValueError(f"No course JSON records found in {root}")
    return courses
