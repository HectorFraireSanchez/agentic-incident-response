import subprocess
import sys

import psycopg
import pytest
from fastapi.testclient import TestClient

from incident_response.api import app
from incident_response.worker import execute_approved
from test_approval import seed_proposal


@pytest.mark.parametrize("new_deployment", [False, True])
def test_restart_reconciles_committed_effect_without_a_second_rollback(
    release_database, monkeypatch, new_deployment,
):
    monkeypatch.setenv("OPERATOR_TOKEN", "fixture-operator")
    with TestClient(app) as client:
        with psycopg.connect(release_database) as db:
            db.execute("UPDATE demo_active_release SET revision = 'support-v2'")
        incident, proposal = seed_proposal(release_database)
        assert client.post(
            f"/incidents/{incident}/proposals/{proposal}/decision",
            data={"decision": "approve", "credential": "fixture-operator"},
        ).status_code == 200

    process = subprocess.run([sys.executable, "-c", """
import os
import sys
from incident_response import worker

original = worker.apply_rollback
def die_after_commit(*args, **kwargs):
    original(*args, **kwargs)
    os._exit(91)
worker.apply_rollback = die_after_commit
worker.execute_approved(int(sys.argv[1]))
""", str(incident)], check=False)
    assert process.returncode == 91
    with psycopg.connect(release_database) as db:
        assert db.execute("SELECT receipt FROM incident_actions").fetchone() == (None,)
        if new_deployment:
            db.execute("UPDATE demo_active_release SET revision = 'support-v3'")
        db.execute("UPDATE incident_decisions SET expires_at = clock_timestamp() - interval '1 second'")

    execute_approved(incident)
    execute_approved(incident)

    with psycopg.connect(release_database) as db:
        assert db.execute("SELECT count(*) FROM demo_rollback_receipts").fetchone() == (1,)
        assert db.execute("SELECT receipt IS NOT NULL FROM incident_actions").fetchone() == (True,)
        assert db.execute("SELECT status FROM incidents").fetchone() == (
            "needs_review" if new_deployment else "verifying",
        )
        assert db.execute("SELECT revision FROM demo_active_release").fetchone() == (
            "support-v3" if new_deployment else "support-v1",
        )
