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

## Review and state changes

Hector owns design decisions and merge review, including AI-assisted changes. Record the verification evidence and any known limitations.

Keep investigation tools read-only. Execute only the supported rollback against the seeded demo app after authenticated approval of the exact incident, proposal, and revision pair. Check the active revision at execution and require independent recovery probes before resolving an incident. Publish only allowlisted synthetic replay data.
