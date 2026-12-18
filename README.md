# StudyPath

StudyPath builds a semester-by-semester study roadmap from the course JSON in `data_drive/`. Select a programme, a starting semester and a direction. The planner uses completed courses and electives to estimate starting skills, compares entry requirements before each term, and explains how it ranked the suggested courses.

## Run locally

From the repository root with Python 3.11 or newer:

```bash
python3 -m pip install -e .
studypath
```

Open [StudyPath](http://127.0.0.1:8765/). You can also run `PYTHONPATH=src python3 -m roadmaps_mvp.web_server` from the repository root.

Use `--schedule path/to/offerings.json` for confirmed elective offerings. Each entry has a `course_id` relative to `data_drive/`, a `specialty`, an optional `department`, and an absolute `semester` from 1 to 8. Use `--data-dir` to point to a different copy of the catalog.

The [student roadmap notebook](output/jupyter-notebook/student-roadmap.ipynb) uses the same planner. Open it in Jupyter from this checkout.

## Static site for GitHub Pages

Build the site and preview it under a URL prefix:

```bash
PYTHONPATH=src python3 -m roadmaps_mvp.static_site
python3 -m http.server 8767 --bind 127.0.0.1 --directory dist
```

Open [the static preview](http://127.0.0.1:8767/studypath/). The build downloads and verifies a pinned Pyodide runtime. It packages the Python planner and course JSON with the site. The browser runs the planner in a Web Worker and keeps student input in the browser. The static host serves files only.

To build again, use `--output` with an empty directory. The builder also accepts `--data-dir` and `--schedule`. The catalog bundle is publicly readable when deployed to public Pages. The Ukrainian interface displays the syllabus titles stored in `course_names.uk`. The same catalog field includes English titles in `course_names.en`. Local PDFs and other source documents stay in `data_drive/`.

The **Deploy StudyPath to GitHub Pages** workflow runs on pushes to `new-look`. With **GitHub Actions** selected in the repository's **Settings → Pages**, it builds and publishes `dist/studypath` as the project's site.

## Test

```bash
python3 -m pip install -e '.[dev]'
python3 -m pytest -q
```
