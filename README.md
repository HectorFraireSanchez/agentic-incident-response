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

The [fixture benchmark report](docs/benchmark-results.md) documents all 50 deterministic benchmark runs, including a healthy deployment, ambiguous evidence, an unrelated regression, and a rollback whose recovery check fails. The [raw fixture run data](docs/benchmark-fixture-results.json) is available for inspection.

## Replay

The interactive replay is intended to show a sanitized run without requiring a backend or credentials. The checked-in `site/fixture.json` supplies a fixture preview so the static page can work without credentials; it is not a live-model capture. A hosted replay URL is **pending publication**. To inspect the local fixture replay bundle:

```sh
docker compose exec platform python -m incident_response.cli replay --mode fixture
```

For a local live-model capture, configure `OPENAI_API_KEY` in `.env`. This exercises the isolated replay workflow and prints its allowlisted JSON bundle to stdout:

```sh
docker compose exec -T platform python -m incident_response.cli replay --mode live
```

Only after reviewing an actual live capture, save its JSON as `site/run.json`; it overrides the fixture preview when present. In PowerShell 7, capture it without a byte-order mark:

```powershell
docker compose exec -T platform python -m incident_response.cli replay --mode live |
  Set-Content -Encoding utf8NoBOM site/run.json
```

Keep `site/fixture.json` as the credential-free preview fallback. Serve the static site locally from the repository root:

```sh
python -m http.server --bind 127.0.0.1 8080 --directory site
```

Then open `http://127.0.0.1:8080`. The fixture preview works without the API key; the public replay should use an actual local live-model run. Do not present fixture output as a live-model run. Publication and any remote push require approval.

## Engineering evidence

- [V1 product spec](docs/specs/agentic-incident-response-v1.md) — scope, safety boundaries, and release criteria.
- [Task plan and verification notes](tasks/todo.md) — implementation sequence and recorded checks.
- [Operator and integration guide](docs/operator-guide.md) — reproduce, inspect, approve, and operate the fixture.
- [Case study](docs/case-study.md) — design decisions, measured fixture outcomes, and a debugging narrative.
- [Benchmark report](docs/benchmark-results.md) and [raw fixture results](docs/benchmark-fixture-results.json).

The workflow is intentionally limited to a seeded demo application's revision pointer. Investigation is read-only. The executor is restricted to the supported rollback and requires authenticated approval; independent held-back probes determine whether the incident can be resolved. It is not a general production remediation system.

## Development checks

```sh
docker compose exec platform python -m ruff check .
docker compose exec platform python -m mypy src
docker compose exec platform python -m pytest -q
docker compose down
```

See [AGENTS.md](AGENTS.md) for the fixture's service endpoints and operational boundaries. Live-model verification and publication are separate release steps; check the task notes for current status.
