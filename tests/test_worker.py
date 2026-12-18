from fastapi.testclient import TestClient
import psycopg
import pytest

from demo_app.releases import active_release
from incident_response.api import app
from incident_response.worker import execute_approved
from test_approval import seed_proposal


@pytest.mark.parametrize(
    ("case", "expected_status", "expected_revision"),
    [
        ("approve", "verifying", "support-v1"),
        ("reject", "needs_review", "support-v2"),
        ("undecided", "awaiting_approval", "support-v2"),
        ("expired", "needs_review", "support-v2"),
        ("stale", "needs_review", "support-v3"),
    ],
)
def test_only_current_approved_rollback_can_change_release(
    release_database, monkeypatch, case, expected_status, expected_revision,
):
    monkeypatch.setenv("OPERATOR_TOKEN", "fixture-operator")
    headers = {"Authorization": "Bearer fixture-operator"}
    with TestClient(app) as client:
        with psycopg.connect(release_database) as db:
            db.execute("UPDATE demo_active_release SET revision = 'support-v2'")
        incident, proposal = seed_proposal(release_database)
        if case != "undecided":
            response = client.post(
                f"/incidents/{incident}/proposals/{proposal}/decision", headers=headers,
                data={"decision": "reject" if case == "reject" else "approve"},
            )
            assert response.status_code == 200
        if case == "expired":
            with psycopg.connect(release_database) as db:
                db.execute("UPDATE incident_decisions SET expires_at = clock_timestamp() - interval '1 second'")
        if case == "stale":
            with psycopg.connect(release_database) as db:
                db.execute("UPDATE demo_active_release SET revision = 'support-v3'")

        execute_approved(incident)

    assert active_release()[0] == expected_revision
    with psycopg.connect(release_database) as db:
        (status,) = db.execute("SELECT status FROM incidents").fetchone()
        assert status == expected_status
        receipts = db.execute("SELECT action_id FROM demo_rollback_receipts").fetchall()
        if case == "approve":
            assert receipts == db.execute(
                "SELECT action_id FROM incident_actions WHERE receipt IS NOT NULL"
            ).fetchall()
            assert len(receipts) == 1
        else:
            assert receipts == []


def test_old_approval_cannot_rollback_a_new_activation_of_the_same_revision(
    release_database, monkeypatch,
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
        with psycopg.connect(release_database) as db:
            db.execute("UPDATE demo_active_release SET revision = 'support-v1'")
            db.execute("UPDATE demo_active_release SET revision = 'support-v2'")
        execute_approved(incident)
    assert active_release()[0] == "support-v2"
    with psycopg.connect(release_database) as db:
        assert db.execute("SELECT status FROM incidents").fetchone() == ("needs_review",)
        assert db.execute("SELECT count(*) FROM demo_rollback_receipts").fetchone() == (0,)
