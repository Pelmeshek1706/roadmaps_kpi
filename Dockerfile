FROM python:3.11-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/roadmaps_mvp ./src/roadmaps_mvp
RUN python -m pip install --no-cache-dir '.[server]'
COPY data_drive ./data_drive
COPY integration/ds-e5-index.json ./integration/ds-e5-index.json
RUN studypath-index --check

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
EXPOSE 8765
CMD ["studypath-api", "--host", "0.0.0.0", "--port", "8765", "--workers", "2"]
