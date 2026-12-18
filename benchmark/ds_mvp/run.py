"""Run from the checkout: python benchmark/ds_mvp/run.py [--graph-only]."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from time import perf_counter

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "src"))
from roadmaps_mvp.drive_catalog import read_drive_catalog
from roadmaps_mvp.drive_roadmap import prepare_catalog
from roadmaps_mvp.ds_planner import KnowledgeGraph, load_dense
from roadmaps_mvp.ds_planner.evaluation import (
    compare_profiles,
    load_reference,
    retrieval_benchmark,
)


def remaining_gaps(plans):
    counts = {name: Counter() for name in ("missing", "strict", "unverified")}
    for methods in plans.values():
        plan = methods.get("hybrid_graph")
        if plan is None:
            continue
        for term in plan["terms"]:
            for card in term["electives"]:
                for requirement in card["requirements"]:
                    if requirement["importance"] != "required":
                        continue
                    skill, level = requirement["skill"], requirement["level"]
                    if requirement["gap"]:
                        counts["missing"][skill] += 1
                    if requirement["strict_level"] < level:
                        counts["strict"][skill] += 1
                    if not requirement["verified"]:
                        counts["unverified"][skill] += 1
    return {name: dict(counter.most_common()) for name, counter in counts.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph-only", action="store_true")
    parser.add_argument(
        "--output", type=Path, default=root / "benchmark/ds_mvp/results.json"
    )
    args = parser.parse_args()
    start = perf_counter()
    graph = KnowledgeGraph(prepare_catalog(read_drive_catalog(root / "data_drive")))
    graph_seconds = perf_counter() - start
    dense, error = (
        (None, "graph-only requested")
        if args.graph_only
        else load_dense(graph, root / ".studypath-cache/e5")
    )
    print(
        "graph",
        len(graph.nodes),
        len(graph.edges),
        "dense",
        dense.stats if dense else error,
        flush=True,
    )
    grades, audit = load_reference(graph, root / "benchmark/ds_mvp/reference.csv")
    print(
        "Reference",
        audit["assessed"],
        "unknown",
        len(audit["unknown"]),
        "changed",
        len(audit["modified"]),
        flush=True,
    )
    retrieval = retrieval_benchmark(graph, grades, dense)
    print(
        "Retrieval",
        [(r["method"], round(r["f1"], 3), round(r["ndcg20"], 3)) for r in retrieval],
        flush=True,
    )
    summaries, plans = compare_profiles(graph, grades, dense)
    results = dict(
        reference_audit=audit,
        graph_seconds=graph_seconds,
        dense=dense.stats if dense else None,
        dense_error=error,
        retrieval=retrieval,
        profiles=summaries,
        hybrid_remaining_gaps=remaining_gaps(plans) if dense is not None else None,
        elapsed_seconds=perf_counter() - start,
    )
    args.output.write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("Profiles", len(summaries), "time", results["elapsed_seconds"], flush=True)


if __name__ == "__main__":
    main()
