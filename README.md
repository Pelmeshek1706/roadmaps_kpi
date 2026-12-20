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

## Internal Data Science API (FICE Space)

The private API uses the same `DataSciencePlanner`, 14 target competencies and catalog as the standalone website and notebook. The FICE Space pilot supports 121 IPI, 121 OT, 123 and the three 126 curriculum variants (F6.01, F6.02 and F6.03).
Build or validate the versioned E5 cosine index from the repository root.

```bash
python -m pip install -e '.[server,dev]'
studypath-index --check
# After changing the catalog or normalization, regenerate with optional hybrid dependencies:
# python -m pip install -e '.[hybrid]'
# studypath-index --download-model
STUDYPATH_API_TOKEN=local-development-token studypath-api --port 8765
```

The server uses the index in `integration/ds-e5-index.json` by default, checks the catalog and model fingerprints,
and reports graph-only mode if the index is missing or incompatible. Set `STUDYPATH_DATA_DIR` and
`STUDYPATH_INDEX` to use alternative data. For containers, build `docker build -t studypath-planner:<version> .`
and configure a service token and an internal network. Only catalog JSON files belong to the image.

`GET /health` reports readiness and version fingerprints. Authenticated internal requests use
`Authorization: Bearer <service-token>`. `GET /v1/catalog` lists programme, course and skill identities,
`GET /v1/directions/data-science` lists the target competencies, and `POST /v1/data-science/plan`
accepts the existing roadmap request plus per-request `offerings` and an optional `expected_version`.
Absolute semester keys are used for previous electives and fixed choices. A semester offering can include
`curriculum_variant` for F6 programmes.

The response contains a compact map in `summary`, lazy course details in `course_details` keyed by short
catalog keys, and initial skill evidence in `skill_sources`. FICE Space stores the settings and handles
authentication for the student. The service receives academic inputs only.

The integration projects the complete academic calculation into a career-specific student roadmap.

- `summary.terms` presents recommended electives and mandatory courses that contribute to Data Science skills, provide a documented foundation or supply a verified prerequisite used on the route. `summary.course_relevance` records the reason for inclusion.
- Documented outcomes from previous mandatory courses and completed electives are credited automatically. The starting profile also includes manually added skills and accounts for corrected elective history and unfinished courses.
- `summary.preparation` contains missing, verified prerequisites for courses on the displayed route, grouped by the semester deadline in FICE Space. The skill and required proficiency are sufficient to describe the preparation. Student-facing readiness is available as `student_status`.
- FICE Space uses its native roadmap design, course cards and Ukrainian proficiency labels. It shows current and expected coverage of the target competencies. The internal strict and scenario values remain available to the planning engine and integration contract.

See [FICE Space integration in the architecture guide](docs/architecture.md#fice-space-integration-api). Verify the private API and its agreement with the shared planner for all six programme configurations using `python -m pytest -q tests/test_integration_api.py`.
