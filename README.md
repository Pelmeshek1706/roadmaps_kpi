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

## Test

```bash
python3 -m pip install -e '.[dev]'
python3 -m pytest -q
```
