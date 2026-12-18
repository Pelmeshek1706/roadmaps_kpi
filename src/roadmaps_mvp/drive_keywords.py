"""Estimate what a course covers using keyword evidence in its teaching fields."""

from collections import defaultdict
import re

from roadmaps_mvp.drive_catalog import DriveCourse
from roadmaps_mvp.drive_topics import tokens
from roadmaps_mvp.normalize import SkillResolver

CITATION = re.compile(r"\s*\[cite[^\]]*\]", re.I)


def strings(values):
    if isinstance(values, dict):
        for items in values.values():
            yield from strings(items)
    elif isinstance(values, list):
        yield from (CITATION.sub("", item).strip() for item in values if isinstance(item, str))


def course_keywords(row: DriveCourse, resolver: SkillResolver) -> list[dict]:
    payload = row.payload
    if payload.get("status") != "ok":
        return []
    evidence = {}

    def record(label, field, strength, identifier=None, level=None):
        label = CITATION.sub("", label).strip()
        phrase = tokens(label)
        if not phrase:
            return
        identifier = identifier or resolver.resolve("_".join(phrase)).canonical_skill_id
        item = evidence.setdefault(identifier, {"id": identifier, "label": label, "weights": {}, "level": None,
                                                "phrases": set()})
        item["phrases"].add(phrase)
        item["weights"][field] = max(strength, item["weights"].get(field, 0))
        if level is not None:
            item["level"] = max(level, item["level"] or 0)

    # Outputs are the only field which can supply an attained level.
    for skill in row.payload.get("output_skills_normalized", []):
        if not isinstance(skill, dict) or not isinstance(skill.get("skill_id"), str):
            continue
        level = skill.get("result_level")
        if type(level) is not int or level not in range(1, 5):
            continue
        identifier = resolver.resolve(skill["skill_id"]).canonical_skill_id
        strength = {"core": 5, "secondary": 4, "incidental": 2}.get(skill.get("importance"), 3)
        label = skill["skill_id"].replace("_", " ")
        record(label, "output_skills_normalized", strength, identifier, level)
        evidence[identifier]["phrases"].add(tokens(skill.get("skill_label") or label))

    for field in ("discipline_tags", "topic_tags", "technology_tags", "technology_tags_explicit"):
        if field == "technology_tags_explicit" and payload.get("modified") and payload.get("technology_tags"):
            continue
        groups = payload.get(field, [])
        if field == "technology_tags" and isinstance(groups, dict):
            groups = {k: v for k, v in groups.items() if k in (
                "programming_languages", "libraries_frameworks_tools_explicit", "systems_platforms_explicit")}
        for label in strings(groups):
            record(label, field, 2 if field == "topic_tags" else 1)

    for field, groups in [
        ("learning_outcomes", payload.get("learning_outcomes")),
        ("practical_components", (payload.get("practical_components") or {}).get("implementation_tasks")),
        ("student_takeaway", payload.get("student_takeaway")),
    ]:
        # Match whole token sequences; repeating a mention within one field adds no votes.
        passages = [" " + " ".join(tokens(s)) + " " for s in strings(groups)]
        for item in evidence.values():
            if any(" " + " ".join(p) + " " in s for p in item["phrases"] if p for s in passages):
                item["weights"][field] = 2

    keywords = []
    for item in evidence.values():
        weights = item["weights"]
        keywords.append({"id": item["id"], "label": item["label"], "level": item["level"],
                         "strength": sum(weights.values()), "fields": sorted(weights)})
    return sorted(keywords, key=lambda item: (-item["strength"], -(item["level"] or 0), item["id"]))


def profile_keywords(completed, keywords):
    groups = defaultdict(list)
    for row, term in completed:
        for item in keywords[row.id]:
            groups[item["id"]].append({"course_id": row.id, "title": row.title, "semester": term,
                                       **item})
    ranked = []
    for identifier, sources in groups.items():
        strength = sum(s["strength"] for s in sources)
        best = max(sources, key=lambda s: s["strength"])
        ranked.append({"id": identifier, "label": best["label"], "strength": strength,
                       "level": max((s["level"] for s in sources if s["level"]), default=None),
                       "sources": sources})
    return sorted(ranked, key=lambda s: (-s["strength"], -len(s["sources"]), -(s["level"] or 0), s["id"]))
