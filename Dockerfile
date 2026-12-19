FROM ghcr.io/astral-sh/uv:0.10.12 AS uv
FROM python:3.12-slim

WORKDIR /app
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked

ENV PATH="/app/.venv/bin:$PATH" PYTHONPATH=/app/src
COPY src/ src/
COPY tests/ tests/
COPY browser_tests/ browser_tests/
COPY site/index.html site/styles.css site/replay.js site/fixture.json site/run.json site/validate_capture.py site/
COPY evals/fixtures/support_policy.json evals/fixtures/detection.json evals/fixtures/
COPY evals/fixtures/recovery.json evals/fixtures/outcomes.json evals/fixtures/

CMD ["python", "-m", "uvicorn", "incident_response.api:app", "--host", "0.0.0.0", "--port", "8000"]
