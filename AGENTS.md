# StudyPath

The `new-look` branch contains StudyPath, a semester-by-semester academic roadmap planner. Its shared Python planner powers the local web app, the static browser build and the Jupyter notebook.

## Project layout

- `data_drive/` contains the source catalog. `drive_catalog.py` reads it recursively, using folder paths for programmes, years, semesters and elective groups.
- `src/roadmaps_mvp/drive_roadmap.py` builds starting skill profiles, ranks courses and compares elective semesters. `drive_topics.py` matches directions, and `drive_keywords.py` extracts and ranks teaching keywords.
- `src/roadmaps_mvp/web_server.py` serves the static frontend in `roadmap_web/` and exposes `POST /api/roadmap`. The interface is English and course descriptions are Ukrainian.
- `src/roadmaps_mvp/static_site.py` builds the Pages bundle. The Web Worker runs the shared planner in Pyodide without sending profiles to a server.
- `output/jupyter-notebook/student-roadmap.ipynb` calls the same planner as the website.
- `tests/test_drive_learning_path.py` covers the current planner against the catalog.

## Run and verify

Run commands from the repository root with Python 3.11 or newer.

```bash
python3 -m pip install -e '.[dev]'
python3 -m pytest -q
```

Start the site with `studypath` or `PYTHONPATH=src python3 -m roadmaps_mvp.web_server`. The default address is `http://127.0.0.1:8765/`. Use `--data-dir` to select a catalog and `--schedule` to pass confirmed elective offerings.

For changes to the planner, check the API and the tests. For changes to the static build, serve `dist/` locally and check the site under `/studypath/`. For changes to the interface, open the roadmap and a course card in a browser and check desktop and mobile layouts.

## Catalog and planner conventions

- Preserve the `data_drive/` hierarchy. The course ID is the JSON path relative to that directory. Git tracks the JSON catalog. PDFs and other source documents are kept locally.
- When enriching a course JSON from a syllabus, record the changed top-level fields in `modified.attributes` and the supporting files and pages or sections in `modified.sources`.
- Use completed curriculum courses, selected past electives and manual skills for the starting profile. Elective history starts in Year 2, with up to three in the first term and four in the second.
- Use documented course outcomes for prerequisite coverage. Keyword matches can support topic relevance. Directional skill mappings retain source outcomes and cap the level credited.
- Keep starting skills, projected skills and conditional projections distinct. A course in the same semester can inform preparation. Its outcomes count toward later semesters.
- Compare both remaining terms in the elective's catalog year. Confirmed offerings take precedence. Show at most four recommendations per semester and label suggested dates.
