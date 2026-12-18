# Agentic Incident Response

Use the [V1 spec](docs/specs/agentic-incident-response-v1.md) and [task checklist](tasks/todo.md) to scope each change. Keep the default fixture local, synthetic, and runnable without a model API key.

## Local verification

```sh
docker compose build
docker compose up -d --wait
docker compose ps
curl http://127.0.0.1:8000/health
docker compose exec platform python -m pytest -q
docker compose down
```

Run the task's focused checks and verify affected behavior through its normal entry point. Generate dependency changes with `uv lock` and commit `uv.lock` with the manifest. The Compose build enforces the lock.

The synthetic support endpoint is `POST /demo/answer`. Submit a JSON object with a `question` field, such as `{"question":"How many days do I have to request a refund?"}`. The response reports `answer_days`, `source_id`, and `served_revision`. Run `docker compose exec platform python -m pytest -q tests/test_demo_app.py` to exercise both seeded releases in an isolated database schema.

Run `docker compose exec platform python -m incident_response.cli demo --scenario stale-snapshot` to scan both seeded revisions. This local fixture command leaves the demo app on the stale revision. Run `docker compose exec platform python -m incident_response.cli scan` to rescan the same occurrence and retrieve its existing incident ID.

Run the demo with `--scenario ambiguous-snapshot` to reproduce a release whose declared snapshot stays current while retrieval serves archived answers. Read `GET /incidents/{incident_id}/evidence` to inspect the observed release and its predecessor, ten probe results, and their captured retrieval records. Use `demo --scenario stale-snapshot --occurrence fresh-evidence` to capture a separate run if the original incident predates retrieval capture.

## Review and state changes

Hector owns design decisions and merge review, including AI-assisted changes. Record the verification evidence and any known limitations.

Keep investigation tools read-only. Execute only the supported rollback against the seeded demo app after authenticated approval of the exact incident, proposal, and revision pair. Check the active revision at execution and require independent recovery probes before resolving an incident. Publish only allowlisted synthetic replay data.
