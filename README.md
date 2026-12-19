# Agentic Incident Response

An incident-response workflow for an AI application that keeps returning HTTP 200 while a deployment makes its answers wrong. It investigates evidence, proposes a narrowly scoped rollback, waits for an operator to approve the exact revision pair, reconciles interrupted execution, and checks answer quality independently before resolving the incident.

The repository uses a local synthetic support-policy service. The default fixture runs without a model API key. Live investigation is optional and requires `OPENAI_API_KEY`.

## See the replay

The [hosted replay](https://hectorfrairesanchez.github.io/agentic-incident-response/) steps through an actual local live-model run: the stale answer, evidence, approved rollback, action receipt, and two passing recovery batches. It is read-only and needs no backend or credentials. The checked-in capture is `site/run.json`; `site/fixture.json` is the credential-free fallback.

To preview the same static site locally:

```sh
python -m http.server --bind 127.0.0.1 8080 --directory site
```

Open `http://127.0.0.1:8080`. Validate the checked-in capture with `python site/validate_capture.py`.

## Run the synthetic fixture

Requirements: Docker Compose and Git. From a clean checkout:

```sh
cp .env.example .env
docker compose build
docker compose up -d --wait
docker compose ps
curl http://127.0.0.1:8000/health
```

The fixture works with an empty `OPENAI_API_KEY`. Add a key to `.env` only for live-model investigation; Docker Compose passes it to the platform service. `.env` is ignored by Git.

Open the seeded quality regression and inspect its evidence:

```sh
docker compose exec platform python -m incident_response.cli demo --scenario stale-snapshot
docker compose exec platform python -m incident_response.cli scan
```

The demo command first probes the healthy release, then activates the stale release. It prints scan results as JSON; the scan returns an incident ID when the probes detect the regression. Open:

- `http://127.0.0.1:8000/incidents/<incident_id>` for the operator view.
- `http://127.0.0.1:8000/incidents/<incident_id>/evidence` for release, probe, and retrieval evidence.

The fixture operator credential defaults to `local-fixture-operator`. See the [operator and integration guide](docs/operator-guide.md) before approving a state change.

## What was measured

The [benchmark report](docs/benchmark-results.md) covers 50 deterministic fixture runs and a 50-run live-model release gate across five scenarios: a stale snapshot, ambiguous evidence, a healthy deployment, an unrelated regression, and a rollback whose recovery check fails. Both the agent and a deterministic runbook matched every frozen outcome; the live agent achieved 5/5 verified recoveries on the main scenario. Raw data: [fixture](docs/benchmark-fixture-results.json), [live](docs/benchmark-live-results.json).

## Safety boundaries

Investigation is read-only. The executor can only roll back the seeded demo's active release pointer, and only after authenticated approval of the exact incident, proposal, and revision pair. Independent held-back probes decide whether the incident can resolve. This is a synthetic demonstration, not a general production remediation system.

## Development checks

```sh
docker compose exec platform python -m ruff check .
docker compose exec platform python -m mypy src
docker compose exec platform python -m pytest -q
docker compose down
```

To run the Chromium browser suites locally, install Chromium in the container as CI does:

```sh
docker compose exec -T platform sh -ec "apt-get update && apt-get install -y --no-install-recommends libatomic1 && python -m playwright install --with-deps chromium"
docker compose exec -T platform python -m pytest -q browser_tests
```

See [AGENTS.md](AGENTS.md) for fixture endpoints and operational boundaries, the [V1 spec](docs/specs/agentic-incident-response-v1.md) for scope and release criteria, and [tasks/todo.md](tasks/todo.md) for verification evidence. The [case study](docs/case-study.md) covers design decisions, measured outcomes, and debugging narratives.
