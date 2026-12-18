from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from fastapi.testclient import TestClient

from demo_app.api import ServedAnswer
from incident_response.api import app
from incident_response.verifier import verify_recovery
from incident_response.worker import execute_approved, verify_next_batch
from test_approval import seed_proposal


@pytest.mark.parametrize("critical_failure", [False, True])
def test_verified_recovery_and_failed_recovery_are_persisted(
    release_database, monkeypatch, critical_failure,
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
        execute_approved(incident)

        def fetch(question):
            response = client.post("/demo/answer", json={"question": question})
            assert response.status_code == 200
            answer = ServedAnswer.model_validate(response.json())
            if critical_failure and "delayed order" in question:
                return answer.model_copy(update={"answer_days": 999})
            return answer

        def verify(revision):
            return verify_recovery(revision, fetch)

        verify_next_batch(incident, verify)
        first_status = "needs_review" if critical_failure else "verifying"
        assert first_status in client.get(f"/incidents/{incident}").text
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _: verify_next_batch(incident, verify), range(2)))
        view = client.get(f"/incidents/{incident}").text
        assert ("needs_review" if critical_failure else "resolved") in view
        assert ("9/10" if critical_failure else "10/10") in view
        audit = client.get(f"/incidents/{incident}/audit")
        assert audit.status_code == 200
        record = audit.json()
        assert record["proposals"][0]["actor"] == "local-operator"
        assert record["proposals"][0]["receipt"]["target_revision"] == "support-v1"
        assert len(record["verification"][0]["result"]["results"]) == 10

    with psycopg.connect(release_database) as db:
        rows = db.execute("SELECT batch_number, result->>'passed' FROM incident_verification "
                          "ORDER BY batch_number").fetchall()
    assert rows == ([(1, "false")] if critical_failure else [(1, "true"), (2, "true")])
