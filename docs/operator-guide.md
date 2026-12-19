# Operator and integration guide

## Scope and safety model

This guide operates the synthetic support-answer service shipped with this repository. It is designed for a local demonstration, not production traffic. The platform reads release, probe, and retrieval evidence. It does not let the investigator call the rollback tool. A rollback can affect only the demo service's active release pointer, and requires an authenticated operator decision bound to the incident and exact expected and target revisions. Recovery is determined by a separate verifier using held-back questions.

The fixture's default operator credential is `local-fixture-operator`. It is suitable only for local use. Set a different `OPERATOR_TOKEN` for a private local deployment, and do not expose this Compose stack publicly.

## Start and inspect a healthy service

From the repository root:

```sh
docker compose build
docker compose up -d --wait
docker compose ps
curl -i http://127.0.0.1:8000/health
```

The synthetic answer endpoint can be called directly. Both revisions return HTTP 200; the answer, source, and `served_revision` fields let the caller tell whether it returned expected content:

```sh
curl -sS -X POST http://127.0.0.1:8000/demo/answer \
  -H 'Content-Type: application/json' \
  -d '{"question":"How many days do I have to request a refund?"}'
```

For the seeded example, `support-v1` returns the intended 30-day answer and current source; `support-v2` is faulty and returns an archived 14-day answer. This models a semantic regression that ordinary HTTP health checks miss.

## Reproduce an incident

Run the stale-snapshot scenario. The CLI checks the initial release and then switches the demo to the stale revision before scanning it:

```sh
docker compose exec platform python -m incident_response.cli demo --scenario stale-snapshot
```

The command prints two JSON scan records. In the second record, note the `incident_id`; repeated scans of the same occurrence return the existing incident rather than opening duplicates. The local demo deliberately remains on the stale release after this command. Scan it again with:

```sh
docker compose exec platform python -m incident_response.cli scan
```

To reproduce the ambiguous variant, whose declared snapshot appears current while request-level retrieval evidence points to archived content, run:

```sh
docker compose exec platform python -m incident_response.cli demo --scenario ambiguous-snapshot
```

Each scan records ten quality probes. Read-only evidence is available as JSON at `GET /incidents/{incident_id}/evidence`. It includes the observed release and predecessor, probe outcomes, and captured retrieval records with stable evidence IDs. When an old occurrence lacks retrieval capture, use a new occurrence:

```sh
docker compose exec platform python -m incident_response.cli demo --scenario stale-snapshot --occurrence fresh-evidence
```

## Investigate, review, and approve

Use fixture mode to produce a deterministic diagnosis without a model key:

```sh
docker compose exec platform python -m incident_response.cli investigate <incident_id> --mode fixture
```

Live mode calls the configured Agents SDK investigation model and requires `OPENAI_API_KEY` in the repository-root `.env` file. Docker Compose passes it only to the platform service. This is optional; a fixture diagnosis does not demonstrate live-model performance. The model can read only incident evidence and can propose a rollback or escalate. It cannot approve or execute the proposal.

For an interactive live-model run in the synthetic service, pause the background worker before opening the incident. This gives you time to review the proposal before the worker sees an authenticated approval:

```sh
docker compose stop worker
docker compose exec platform python -m incident_response.cli demo --scenario stale-snapshot
docker compose exec platform python -m incident_response.cli investigate <incident_id> --mode live
```

Keep the printed incident ID. Review the page and its evidence, then approve the exact proposal in the browser. Start the worker only after approval:

```sh
docker compose start worker
```

Watch the incident page for the rollback receipt and both independent verification batches. The worker resumes existing approved work after restart, including receipt reconciliation. If the quality gate fails, the incident remains open for review. To resume the normal local fixture worker after rejecting a proposal, start it with `docker compose start worker`.

The `replay --mode live` command uses the isolated replay/benchmark harness and its scripted approval policy; it does not replace the operator-approved live interaction above. It is useful for generating a sanitized candidate replay, while the browser flow demonstrates an operator making the decision.

Open `http://127.0.0.1:8000/incidents/<incident_id>`. Check the diagnosis, cited evidence IDs, expected current revision, rollback target, and recovery criteria. Follow the evidence link if you need to validate the source records. Approve or reject in the page using the configured operator credential. An approval expires after five minutes and applies to that proposal's immutable revision pair. If the active revision changed or the approval expired, execution must stop and a fresh proposal and decision are required.

The local worker watches for approved work. To request one processing pass directly:

```sh
docker compose exec platform python -m incident_response.cli work <incident_id>
```

Execution checks the active revision and the approval again. The supported operation is a rollback to the approved target revision. A stable action ID and service receipt make retries idempotent.

## Recovery verification and escalation

After the action, an independent verifier requests ten held-back questions and checks the actual served revision, structured answer values, and source IDs against fixture truth. Recovery requires all critical questions to pass and at least nine of ten answers to pass in each of two consecutive batches. A rollback alone does not resolve an incident. A critical answer failure or unavailable probe keeps it open for review even when `/health` and answer requests return HTTP 200.

The incident page shows status and any recorded verification batches. Inspect the event and evidence APIs for the underlying records. Treat `needs_review`, a stale revision, a missing receipt, or a failed verifier batch as an escalation. Do not retry around an authorization or revision conflict.

## Integration surface

| Surface | Purpose |
| --- | --- |
| `POST /demo/answer` | Synthetic support-answer request; reports the actual served revision and source. |
| `GET /health` | Service and database liveness; not an answer-quality signal. |
| `GET /incidents/{id}/evidence` | Read-only incident evidence and stable evidence references. |
| `GET /incidents/{id}` | Operator view of diagnosis, proposal, approval state, and verification batches. |
| `GET /incidents/{id}/audit` | Local audit record with decision actor and expiry, rollback receipt, and per-probe recovery results. |
| `POST /incidents/{id}/proposals/{proposal_id}/decision` | Authenticated approve/reject decision for the current proposal. |
| `python -m incident_response.cli demo` / `scan` | Seeded detection workflows. |
| `python -m incident_response.cli investigate` | Fixture or optional live evidence investigation. |
| `python -m incident_response.cli work` / worker loop | Execute already-approved work and progress verification. |
| `python -m incident_response.cli benchmark` | Run the frozen fixture or opt-in live comparative benchmark. |
| `python -m incident_response.cli replay` | Export an allowlisted fixture or live incident replay bundle. |

See the [benchmark report](benchmark-results.md), [raw fixture results](benchmark-fixture-results.json), and [raw live results](benchmark-live-results.json). The fixture replay is reproducible without a paid model key. The checked-in `site/run.json` is an actual local live-model capture, validated with `python site/validate_capture.py`; inspect it at the [hosted replay](https://hectorfrairesanchez.github.io/agentic-incident-response/) or use the [repository replay instructions](../README.md#replay) for replay export and local static viewing.

## Reset and stop

The benchmark isolates each run in a temporary PostgreSQL schema and cleans it up. To reset the entire demo database, stop Compose and remove its named volume (this permanently deletes the local fixture's state):

```sh
docker compose down -v
docker compose up -d --wait
```

Use plain `docker compose down` to stop services while preserving their state.

## Export a replay

The fixture replay is reproducible without a model key:

```sh
docker compose exec -T platform python -m incident_response.cli replay --mode fixture
```

A live replay requires `OPENAI_API_KEY` in `.env` and runs the isolated replay workflow with
its scripted approval policy:

```sh
docker compose exec -T platform python -m incident_response.cli replay --mode live
```

To save a live capture as `site/run.json` without a byte-order mark, write it inside the
container and copy it out:

```sh
docker compose exec -T platform sh -c 'python -m incident_response.cli replay --mode live > /tmp/run.json'
docker compose cp platform:/tmp/run.json site/run.json
python site/validate_capture.py
```

Review the capture before publishing it. The hosted replay must use an actual live-model run;
do not present fixture output as a live-model run.
