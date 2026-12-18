"""Audit every required skill using documented outcomes, lexical and local E5 suggestions."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from time import perf_counter

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "src"))
from roadmaps_mvp.drive_catalog import key as catalog_key
from roadmaps_mvp.drive_catalog import read_drive_catalog
from roadmaps_mvp.drive_roadmap import CURRICULUM_VARIANTS, prepare_catalog
from roadmaps_mvp.ds_planner import KnowledgeGraph, load_dense
from roadmaps_mvp.ds_planner.graph import SkillBank, canonical
from roadmaps_mvp.ds_planner.planner import add_course
from roadmaps_mvp.ds_planner.skill_normalization import (
    NORMALIZATION_VERSION,
    REVIEW_DETAILS,
    REVIEWED_ALIASES,
    REVIEWED_COVERAGE,
    catalog_fingerprint,
    normalization_fingerprint,
)


def similarity(a, b):
    a, b = a.replace("_", " ").casefold(), b.replace("_", " ").casefold()
    tokens = set(a.split())
    others = set(b.split())
    return 0.5 * SequenceMatcher(None, a, b).ratio() + 0.5 * len(tokens & others) / max(
        1, len(tokens | others)
    )


def audit(graph, dense):
    required = defaultdict(list)
    documented = defaultdict(list)
    for i, r in graph.records.items():
        if r.raw is None:
            continue
        for s in r.raw.input_skills_normalized:
            if s.importance == "required":
                required[canonical(s.skill_id)].append(
                    dict(
                        course_id=i,
                        title=r.title,
                        raw_id=s.skill_id,
                        label=s.skill_label,
                        level=s.min_level_required,
                        source=s.source,
                        confidence=s.confidence,
                        evidence=s.evidence,
                        raw_mentions=s.raw_mentions,
                    )
                )
        for s in r.raw.output_skills_normalized:
            if (
                canonical(s.skill_id) in graph.levels[i]
                and s.source == "explicit"
                and s.confidence != "low"
                and s.importance != "incidental"
                and s.evidence
            ):
                documented[canonical(s.skill_id)].append((i, s))
    rows = []
    for skill, reqs in sorted(required.items()):
        min_level = min(r["level"] for r in reqs)
        providers = [
            i for i, levels in graph.levels.items() if levels.get(skill, 0) >= min_level
        ]

        def candidate(key, score):
            i, s = max(documented[key], key=lambda item: item[1].result_level)
            return dict(
                skill_id=key,
                similarity=round(score, 6),
                source_course=i,
                source_title=graph.records[i].title,
                raw_id=s.skill_id,
                source_label=s.skill_label,
                level=s.result_level,
                evidence=s.evidence[:2],
            )

        scores = {
            key: max(
                similarity(skill, key),
                max(
                    similarity(reqs[0]["label"], s.skill_label)
                    for _, s in documented[key]
                ),
            )
            for key in documented
            if key != skill
        }
        lexical = [
            candidate(k, v)
            for k, v in sorted(scores.items(), key=lambda x: (-x[1], x[0]))[:4]
        ]
        dense_matches = (
            dense.skill_neighbors(graph, skill, limit=4) if dense is not None else []
        )
        rows.append(
            dict(
                skill=skill,
                occurrences=len(reqs),
                min_level=min_level,
                raw_ids=sorted({r["raw_id"] for r in reqs}),
                requirements=reqs,
                providers=providers,
                provider_count=len(providers),
                mapped_occurrences=sum(
                    any(
                        i != r["course_id"] and levels.get(skill, 0) >= r["level"]
                        for i, levels in graph.levels.items()
                    )
                    for r in reqs
                ),
                lexical=lexical,
                semantic=dense_matches,
            )
        )
    stats = dict(
        records=len(graph.records),
        usable=sum(r.raw is not None for r in graph.records.values()),
        raw_required_ids=len({r["raw_id"] for rs in required.values() for r in rs}),
        canonical_required_ids=len(required),
        required_occurrences=sum(map(len, required.values())),
        documented_output_ids=len(documented),
        mapped_at_min=sum(r["provider_count"] > 0 for r in rows),
        mapped_occurrences=sum(r["mapped_occurrences"] for r in rows),
        unmapped_at_min=sum(r["provider_count"] == 0 for r in rows),
    )
    return dict(stats=stats, rows=rows)


def input_neighbors(rows, dense):
    """Independent input-to-input candidates, including IDs absent from all outputs."""
    by_raw = defaultdict(list)
    for row in rows:
        for r in row["requirements"]:
            by_raw[r["raw_id"]].append(r)
    ids = sorted(by_raw)
    labels = {i: by_raw[i][0]["label"] for i in ids}
    matrix = None
    if dense is not None:
        queries = ["query: skill " + i.replace("_", " ") + " " + labels[i] for i in ids]
        passages = [
            "passage: required skill "
            + i.replace("_", " ")
            + " "
            + labels[i]
            + " "
            + " ".join(by_raw[i][0]["raw_mentions"][:2])
            for i in ids
        ]
        matrix = dense.encode(queries) @ dense.encode(passages).T
    result = []
    for pos, i in enumerate(ids):
        lexical = sorted(
            (
                (j, max(similarity(i, j), similarity(labels[i], labels[j])))
                for j in ids
                if j != i
            ),
            key=lambda x: (-x[1], x[0]),
        )[:3]
        semantic = (
            sorted(
                ((j, float(matrix[pos, n])) for n, j in enumerate(ids) if j != i),
                key=lambda x: (-x[1], x[0]),
            )[:3]
            if matrix is not None
            else []
        )

        def item(pair):
            j, score = pair
            return dict(
                raw_id=j,
                label=labels[j],
                similarity=round(score, 6),
                same_canonical=canonical(i) == canonical(j),
                source_course=by_raw[j][0]["course_id"],
            )

        result.append(
            dict(
                raw_id=i,
                canonical=canonical(i),
                label=labels[i],
                lexical=list(map(item, lexical)),
                semantic=list(map(item, semantic)),
            )
        )
    return result


def curriculum_scope(graph):
    """Historical mandatory curriculum coverage at entry, without cross-program or same-term credit."""
    profiles = [("121", "іпі", None), ("121", "от", None), ("123", "default", None)] + [
        ("126", "default", v) for v in CURRICULUM_VARIANTS
    ]
    result = []
    for specialty, department, variant in profiles:
        curriculum = [
            i
            for i, r in graph.records.items()
            if (r.specialty, r.department) == (specialty, department)
            and r.semesters
            and (
                not variant
                or all(
                    name not in catalog_key(i) or code == variant
                    for code, name in CURRICULUM_VARIANTS.items()
                )
            )
        ]
        bank = SkillBank()
        total = verified = covered = 0
        missing = defaultdict(int)
        for term in range(1, 9):
            for i in curriculum:
                if graph.records[i].semesters[0] != term:
                    continue
                for req in graph.requirements[i]:
                    if req.importance != "required":
                        continue
                    total += 1
                    if not req.verified:
                        continue
                    verified += 1
                    if bank.support(req.skill, req.level, strict=True):
                        covered += 1
                    else:
                        missing[req.skill] += 1
            for i in curriculum:
                if graph.records[i].semesters[-1] == term:
                    add_course(graph, bank, i, term)
            bank.close()
        result.append(
            dict(
                profile=f"{specialty}-{variant or department}",
                required=total,
                verified=verified,
                covered_before_term=covered,
                missing_verified=verified - covered,
                missing=dict(sorted(missing.items(), key=lambda x: (-x[1], x[0]))),
            )
        )
    return result


def compact(result):
    for row in result["rows"]:
        for r in row["requirements"]:
            r["evidence"] = [e[:280] for e in r["evidence"][:2]]
            r["raw_mentions"] = r["raw_mentions"][:2]
        for candidate in row["semantic"] + row["lexical"]:
            candidate["evidence"] = [e[:280] for e in candidate["evidence"][:2]]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=root / "benchmark/ds_mvp/normalization_audit.json",
    )
    parser.add_argument("--graph-only", action="store_true")
    parser.add_argument("--before", type=Path, help="Frozen before-audit JSON")
    parser.add_argument("--publish-candidates", action="store_true")
    args = parser.parse_args()
    start = perf_counter()
    graph = KnowledgeGraph(prepare_catalog(read_drive_catalog(root / "data_drive")))
    dense, error = (
        (None, "graph-only requested")
        if args.graph_only
        else load_dense(graph, root / ".studypath-cache/e5")
    )
    if not args.graph_only and dense is None:
        raise RuntimeError(error)
    result = audit(graph, dense)
    result["normalization_version"] = NORMALIZATION_VERSION
    result["normalization_sha256"] = normalization_fingerprint()
    result["catalog_sha256"] = catalog_fingerprint(graph.records)
    result["input_candidates"] = input_neighbors(result["rows"], dense)
    result["curriculum_scope"] = curriculum_scope(graph)
    result["scope_note"] = (
        "Assumes mandatory courses completed before each entry term; no other programme, current-term, or elective outcomes are assumed. Inferred requirements are counted separately."
    )
    result["reviewed_aliases"] = [
        dict(canonical=k, aliases=v, review=REVIEW_DETAILS[k])
        for k, v in REVIEWED_ALIASES.items()
    ]
    result["reviewed_rules"] = [
        dict(target=k, sources=s.split(), cap=cap, cross_course=cross, review=why)
        for k, s, cap, cross, why in REVIEWED_COVERAGE
    ]
    if args.before:
        before = json.loads(args.before.read_text())
        result["before"] = {
            **before["stats"],
            "rows": [
                {
                    k: r[k]
                    for k in (
                        "skill",
                        "raw_ids",
                        "occurrences",
                        "min_level",
                        "provider_count",
                        "mapped_occurrences",
                    )
                }
                for r in before["rows"]
            ],
        }
    if args.publish_candidates:
        candidates = {
            r["skill"]: [
                {
                    k: c[k]
                    for k in (
                        "skill_id",
                        "similarity",
                        "source_course",
                        "source_title",
                        "source_label",
                        "level",
                    )
                }
                for c in r["semantic"]
            ]
            for r in result["rows"]
            if r["semantic"]
        }
        path = root / "src/roadmaps_mvp/ds_planner/normalization_candidates.json"
        path.write_text(
            json.dumps(
                dict(
                    version=NORMALIZATION_VERSION,
                    catalog_sha256=result["catalog_sha256"],
                    normalization_sha256=result["normalization_sha256"],
                    candidates=candidates,
                ),
                ensure_ascii=False,
                separators=(",", ":"),
            )
            + "\n"
        )
    result["model"] = dense.stats if dense else None
    result["seconds"] = perf_counter() - start
    args.output.write_text(
        json.dumps(compact(result), ensure_ascii=False, separators=(",", ":")) + "\n"
    )
    print(result["stats"], result["seconds"], flush=True)


if __name__ == "__main__":
    main()
