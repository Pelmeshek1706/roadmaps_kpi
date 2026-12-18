# StudyPath

StudyPath builds a semester-by-semester study roadmap from the course JSON in `data_drive/`. Select a programme, a starting semester and a direction. The planner uses completed courses and electives to estimate starting skills, compares entry requirements before each term, and explains how it ranked the suggested courses.

The [architecture and planning algorithm](docs/architecture.md) guide documents the Data Science knowledge graph, skill normalization, hybrid retrieval, ordered learning path, academic constraints, browser execution and evaluation, with editable Mermaid diagrams and source links.

## Run locally

From the repository root with Python 3.11 or newer:

```bash
python3 -m pip install -e .
studypath
```

Open [StudyPath](http://127.0.0.1:8765/). You can also run `PYTHONPATH=src python3 -m roadmaps_mvp.web_server` from the repository root.

Use `--schedule path/to/offerings.json` for confirmed elective offerings. Each entry has a `course_id` relative to `data_drive/`, a `specialty`, an optional `department`, and an absolute `semester` from 1 to 8. Use `--data-dir` to point to a different copy of the catalog.

The [student roadmap notebook](output/jupyter-notebook/student-roadmap.ipynb) and the Data Science direction of the web app use the planner in `roadmaps_mvp.ds_planner`. Web development and embedded development use the established planner. The local API loads the pinned E5 model when it is available in the local cache; `--graph-only` selects the documented graph fallback.

## Data Science MVP notebook

From the repository root, install the optional local E5 and notebook dependencies into your Python 3.11+ environment.

```bash
python -m pip install -e '.[dev,hybrid,notebook]'
python -m ipykernel install --user --name studypath-ds --display-name "StudyPath DS"
```

Open the existing notebook, select the StudyPath DS kernel and run all cells. The first cell controls programme, completed courses, confirmed offerings, fixed choices and exclusions. E5-small loads the pinned model revision from the local Hugging Face cache by default. Set `MODEL_OFFLINE = False` for the first model download or set `PLANNER_MODE = "graph_only"` and `COMPARE_METHODS = False` to run the notebook without E5 dependencies. Embedding files are cached in `.studypath-cache/`.

Run the independent benchmark using the checkout's hash-joined reference fixture:

```bash
python benchmark/ds_mvp/run.py
python benchmark/ds_mvp/run.py --graph-only --output /tmp/studypath-graph-only.json
```

The [evaluation report](benchmark/ds_mvp/report.md) describes the captured historical experiment, current retrieval and seven-profile results. The new typed entry point is `plan_data_science(KnowledgeGraph(prepare_catalog(records)), PlanRequest(...), dense=...)`.

## Static site for GitHub Pages

Build the site and preview it under a URL prefix:

```bash
PYTHONPATH=src python3 -m roadmaps_mvp.static_site
python3 -m http.server 8767 --bind 127.0.0.1 --directory dist
```

Open [the static preview](http://127.0.0.1:8767/studypath/). The build downloads and verifies a pinned Pyodide runtime. It packages the Python planner and course JSON with the site. The browser runs the planner in a Web Worker and keeps student input in the browser. The static host serves files only.

For a static build with actual E5 retrieval, install the `hybrid` extra and run the following against an empty output directory.

```bash
python -m roadmaps_mvp.static_site --with-e5 --output dist/ds-preview/studypath
python -m http.server 8778 --bind 127.0.0.1 --directory dist/ds-preview
```

The builder computes the fixed-profile query/course cosine index with the pinned local E5 model. The worker validates the catalog, model and target identity and uses the student's locally computed skill gaps to rank courses dynamically. Standard builds without the optional model display graph-only mode.

To build again, use `--output` with an empty directory. The builder also accepts `--data-dir` and `--schedule`. The catalog bundle is publicly readable when deployed to public Pages. The Ukrainian interface displays the syllabus titles stored in `course_names.uk`. The same catalog field includes English titles in `course_names.en`. Local PDFs and other source documents stay in `data_drive/`.

The **Deploy StudyPath to GitHub Pages** workflow runs on pushes to `new-look`. With **GitHub Actions** selected in the repository's **Settings → Pages**, it builds and publishes `dist/studypath` as the project's site.

## Test

```bash
python3 -m pip install -e '.[dev]'
python3 -m pytest -q
```
