"""Build or verify the pinned E5 index for a versioned catalog."""

import argparse
from pathlib import Path
from tempfile import NamedTemporaryFile

from roadmaps_mvp.drive_catalog import read_drive_catalog
from roadmaps_mvp.drive_roadmap import prepare_catalog
from roadmaps_mvp.ds_planner import KnowledgeGraph, load_dense
from roadmaps_mvp.ds_planner.retrieval import CosineTable


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data_drive"))
    parser.add_argument(
        "--output", type=Path, default=Path("integration/ds-e5-index.json")
    )
    parser.add_argument(
        "--semantic-cache", type=Path, default=Path(".studypath-cache/e5")
    )
    parser.add_argument("--download-model", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    graph = KnowledgeGraph(prepare_catalog(read_drive_catalog(args.data_dir)))
    if args.check:
        CosineTable.load(graph, args.output)
        print(f"Verified {args.output}")
        return
    dense, error = load_dense(
        graph, args.semantic_cache, offline=not args.download_model
    )
    if dense is None:
        parser.exit(1, f"Cannot build E5 index: {error}\n")
    data = dense.export_index(graph)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=args.output.parent, delete=False) as handle:
        handle.write(data)
        temporary = Path(handle.name)
    try:
        CosineTable.load(graph, temporary)
        temporary.replace(args.output)
    finally:
        temporary.unlink(missing_ok=True)
    args.output.chmod(0o644)
    print(f"Built {args.output}: {len(data):,} bytes")


if __name__ == "__main__":
    main()
