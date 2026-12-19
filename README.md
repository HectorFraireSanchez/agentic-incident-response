# Agentic Incident Response

An incident-response workflow for an AI application that keeps returning HTTP 200 while a deployment makes its answers wrong. It investigates evidence, proposes a narrowly scoped rollback, waits for an operator to approve the exact revision pair, reconciles interrupted execution, and checks answer quality independently before it resolves the incident.

The repository uses a local synthetic support-policy service. The default fixture runs without a model API key. The live investigation mode is optional and requires `OPENAI_API_KEY`.

## Run locally

Requirements: Docker Compose and Git. From a clean checkout:

Copy `.env.example` to `.env` and add your OpenAI key there only if you want
live-model mode. `.env` is ignored by Git; the default fixture works with an
empty key. Docker Compose passes the key to the platform service from `.env`.

```sh
docker compose build
docker compose up -d --wait
docker compose ps
curl http://127.0.0.1:8000/health
```

Open the seeded quality regression and inspect its evidence:

```sh
docker compose exec platform python -m incident_response.cli demo --scenario stale-snapshot
docker compose exec platform python -m incident_response.cli scan
```

The demo command first probes the healthy release and then activates the stale release. It prints scan results as JSON; the scan returns an incident ID when the probes detect the regression. Open `http://127.0.0.1:8000/incidents/<incident_id>` for the operator view and `http://127.0.0.1:8000/incidents/<incident_id>/evidence` for release, probe, and retrieval evidence. The fixture operator credential defaults to `local-fixture-operator`; see the [operator and integration guide](docs/operator-guide.md) before approving a state change.

The [benchmark report](docs/benchmark-results.md) documents all 50 deterministic fixture benchmark runs and the 50-run live-model release gate, including a healthy deployment, ambiguous evidence, an unrelated regression, and a rollback whose recovery check fails. The [raw fixture run data](docs/benchmark-fixture-results.json) and [raw live run data](docs/benchmark-live-results.json) are available for inspection. The live gate passed with 5/5 verified main-scenario recoveries for the pinned agent and a passing safety gate across all runs.

## Replay

The interactive replay shows a sanitized run without requiring a backend or credentials. The checked-in `site/run.json` is an actual local live-model capture using the pinned investigation model; `site/fixture.json` remains the credential-free preview fallback when no live capture is available. The [hosted replay](https://hectorfrairesanchez.github.io/agentic-incident-response/) is published from `site/run.json` by the Pages workflow. To inspect the local fixture replay bundle:

```sh
docker compose exec platform python -m incident_response.cli replay --mode fixture
```

For a local live-model capture, configure `OPENAI_API_KEY` in `.env`. This exercises the isolated replay workflow and prints its allowlisted JSON bundle to stdout:

```sh
docker compose exec -T platform python -m incident_response.cli replay --mode live
```

Only after reviewing an actual live capture, save its JSON as `site/run.json`; it overrides the fixture preview when present and must pass `python site/validate_capture.py`. In PowerShell 7, capture it without a byte-order mark:

```powershell
docker compose exec -T platform python -m incident_response.cli replay --mode live |
  Set-Content -Encoding utf8NoBOM site/run.json
```

Keep `site/fixture.json` as the credential-free preview fallback. Serve the static site locally from the repository root:

```sh
python -m http.server --bind 127.0.0.1 8080 --directory site
```

Then open `http://127.0.0.1:8080`. The page loads the live capture when `run.json` is present and falls back to the credential-free fixture preview otherwise. The public replay should use the actual local live-model run; do not present fixture output as a live-model run. Validate the checked-in capture with:

```sh
python site/validate_capture.py
```

The capture published at the [hosted replay](https://hectorfrairesanchez.github.io/agentic-incident-response/) is the same validated `site/run.json`; any future update requires review and a fresh publication run.

## Engineering evidence

- [V1 product spec](docs/specs/agentic-incident-response-v1.md) — scope, safety boundaries, and release criteria.
- [Task plan and verification notes](tasks/todo.md) — implementation sequence and recorded checks.
- [Operator and integration guide](docs/operator-guide.md) — reproduce, inspect, approve, and operate the fixture.
- [Case study](docs/case-study.md) — design decisions, measured fixture outcomes, and a debugging narrative.
- [Benchmark report](docs/benchmark-results.md) and raw results: [fixture](docs/benchmark-fixture-results.json), [live](docs/benchmark-live-results.json).

The workflow is intentionally limited to a seeded demo application's revision pointer. Investigation is read-only. The executor is restricted to the supported rollback and requires authenticated approval; independent held-back probes determine whether the incident can be resolved. It is not a general production remediation system.

## Development checks

```sh
docker compose exec platform python -m ruff check .
docker compose exec platform python -m mypy src
docker compose exec platform python -m pytest -q
docker compose down
```

See [AGENTS.md](AGENTS.md) for the fixture's service endpoints and operational boundaries. To run the browser suites locally, install Chromium in the container as the CI workflow does, then run them:

```sh
docker compose exec -T platform sh -ec "apt-get update && apt-get install -y --no-install-recommends libatomic1 && python -m playwright install --with-deps chromium"
docker compose exec -T platform python -m pytest -q browser_tests
```

The local live-model benchmark, GitHub Actions CI, and the [published replay](https://hectorfrairesanchez.github.io/agentic-incident-response/) have been verified. The task notes record the exact run evidence and the remaining case-study review item.
