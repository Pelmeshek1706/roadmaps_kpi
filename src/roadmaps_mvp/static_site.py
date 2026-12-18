"""Build the static StudyPath site, including its browser Python runtime."""

import argparse
import json
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile

from roadmaps_mvp.drive_catalog import read_drive_catalog
from roadmaps_mvp.drive_roadmap import prepare_catalog
from roadmaps_mvp.ds_planner import KnowledgeGraph, load_dense
from roadmaps_mvp.ds_planner.retrieval import INDEX_FILENAME
from roadmaps_mvp.web_plan import ASSETS, load_offerings

PYODIDE_VERSION = "314.0.8"
PYODIDE_CDN = f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE_VERSION}/full/"
RUNTIME_HASHES = {
    "pyodide.mjs": "1bb8cc14f9405aaa7cd4e00c12edd0a8539de9cc026618d6ee5a9663f367dc70",
    "pyodide.asm.mjs": "22514b8be6980e28a02c8b1d6387ce8dfe666fc4edf8d547cff5dce29ff4d972",
    "pyodide.asm.wasm": "e14d49ceca9b4a0e274ea918f3a898de2d3880b6e5573a6cfe1a2267ecc70329",
    "python_stdlib.zip": "2bd3394a145bfbbe5bbc9d9d6ab9136abbb986c6fef6c142b3a2962227aa5c28",
    "pyodide-lock.json": "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010",
}
LICENSE_FILES = [
    ("https://raw.githubusercontent.com/pyodide/pyodide/314.0.8/LICENSE", "LICENSE-pyodide.txt",
     "1f256ecad192880510e84ad60474eab7589218784b9a50bc7ceee34c2b91f1d5"),
    ("https://raw.githubusercontent.com/python/cpython/v3.14.2/LICENSE", "LICENSE-python.txt",
     "b0e25a78cffb43f4d92de8b61ccfa1f1f98ecbc22330b54b5251e7b6ba010231"),
]
PACKAGE_DIR = ASSETS.parent
PLANNER_MODULES = (
    "__init__.py", "course_profiles.py", "drive_catalog.py", "drive_keywords.py", "drive_roadmap.py",
    "drive_topics.py", "drive_vocabulary.py", "models.py", "normalize.py", "scoring.py", "student_skills.py", "validate.py", "web_plan.py",
)


def download(url: str, destination: Path, expected_hash: str) -> None:
    with urlopen(url, timeout=60) as response:
        payload = response.read()
    if sha256(payload).hexdigest() != expected_hash:
        raise ValueError(f"Unexpected checksum for {url}")
    destination.write_bytes(payload)


def download_runtime(runtime: Path) -> None:
    runtime.mkdir()
    lock = "pyodide-lock.json"
    download(PYODIDE_CDN + lock, runtime / lock, RUNTIME_HASHES[lock])
    packages = json.loads((runtime / lock).read_text(encoding="utf-8"))["packages"]
    names = ["pydantic", "jsonschema"]
    files = {name: digest for name, digest in RUNTIME_HASHES.items() if name != lock}
    visited = set()
    while names:
        name = names.pop().lower().replace("_", "-")
        if name in visited:
            continue
        visited.add(name)
        package = packages[name]
        files[package["file_name"]] = package["sha256"]
        names.extend(package["depends"])
    downloads = [
        (PYODIDE_CDN + name, name, digest) for name, digest in files.items()
    ] + LICENSE_FILES
    with ThreadPoolExecutor(max_workers=6) as pool:
        jobs = [
            pool.submit(download, url, runtime / name, digest)
            for url, name, digest in downloads
        ]
        for job in jobs:
            job.result()


def write_planner_bundle(
    destination: Path,
    data_dir: Path,
    schedule: Path | None = None,
    semantic_index: bytes | None = None,
) -> None:
    records = read_drive_catalog(data_dir)
    with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
        for name in PLANNER_MODULES:
            archive.write(PACKAGE_DIR / name, f"roadmaps_mvp/{name}")
        for path in sorted((PACKAGE_DIR / "ds_planner").glob("*.py")):
            if path.name != "evaluation.py":
                archive.write(path, f"roadmaps_mvp/ds_planner/{path.name}")
        for path in sorted((PACKAGE_DIR / "ds_planner").glob("*.json")):
            archive.write(path, f"roadmaps_mvp/ds_planner/{path.name}")
        if semantic_index is not None:
            archive.writestr(INDEX_FILENAME, semantic_index)
        archive.write(
            ASSETS / "uk_descriptions.json",
            "roadmaps_mvp/roadmap_web/uk_descriptions.json",
        )
        for record in records:
            relative = record.path.relative_to(data_dir)
            archive.write(record.path, (Path("data_drive") / relative).as_posix())
        if schedule:
            offerings = load_offerings(schedule)
            archive.writestr(
                "offerings.json", json.dumps([item.model_dump() for item in offerings])
            )


def build_static_site(
    output: Path,
    data_dir: Path,
    schedule: Path | None = None,
    *,
    with_e5: bool = False,
    semantic_cache: Path = Path(".studypath-cache/e5"),
) -> None:
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError(f"Use an empty output directory: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    semantic_index = None
    if with_e5:
        graph = KnowledgeGraph(prepare_catalog(read_drive_catalog(data_dir)))
        dense, error = load_dense(graph, semantic_cache)
        if dense is None:
            raise ValueError(f"Cannot build requested E5 index: {error}")
        semantic_index = dense.export_index(graph)
        print(f"E5 index: {len(semantic_index):,} bytes; {dense.stats}", flush=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        site = Path(temp) / "site"
        site.mkdir()
        for name in (
            "index.html",
            "app.js",
            "style.css",
            "roadmap-worker.js",
            "uk_labels.json",
        ):
            shutil.copyfile(ASSETS / name, site / name)
        shutil.copyfile(ASSETS / "roadmap-worker-client.js", site / "roadmap-client.js")
        write_planner_bundle(site / "studypath.zip", data_dir, schedule, semantic_index)
        download_runtime(site / "runtime")
        (site / ".nojekyll").touch()
        site.rename(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data_drive"))
    parser.add_argument("--output", type=Path, default=Path("dist/studypath"))
    parser.add_argument("--schedule", type=Path)
    parser.add_argument(
        "--with-e5",
        action="store_true",
        help="Build a local E5 cosine index from the pinned model",
    )
    parser.add_argument(
        "--semantic-cache", type=Path, default=Path(".studypath-cache/e5")
    )
    options = parser.parse_args()
    build_static_site(
        options.output,
        options.data_dir,
        options.schedule,
        with_e5=options.with_e5,
        semantic_cache=options.semantic_cache,
    )
    print(f"Built StudyPath in {options.output.resolve()}")


if __name__ == "__main__":
    main()
