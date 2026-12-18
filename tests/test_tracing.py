import asyncio

import psycopg
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from demo_app.api import ServedAnswer
from incident_response.api import app
from incident_response.approval import store_diagnosis
from incident_response.detector import scan_quality
from incident_response.investigator import investigate_incident
from incident_response.telemetry import read_incident_trace
from incident_response.verifier import verify_recovery
from incident_response.worker import execute_approved, verify_next_batch


def test_trace_correlates_safe_durable_workflow_steps(release_database, monkeypatch):
    monkeypatch.setenv("OPERATOR_TOKEN", "fixture-operator")
    with TestClient(app) as client:
        with psycopg.connect(release_database) as db:
            db.execute("UPDATE demo_active_release SET revision = 'support-v2'")

        def fetch(question):
            response = client.post(
                "/demo/answer", json={"question": question, "include_retrieval": True}
            )
            return ServedAnswer.model_validate(response.json())

        scan = scan_quality("trace-demo", fetch)
        incident_id = scan.incident_id
        assert incident_id is not None
        diagnosis = asyncio.run(investigate_incident(incident_id))
        diagnosis.reason = "do-not-export raw prompt and secret"
        proposal = store_diagnosis(incident_id, diagnosis)
        response = client.post(
            f"/incidents/{incident_id}/proposals/{proposal}/decision",
            data={"decision": "approve", "credential": "fixture-operator"},
        )
        assert response.status_code == 200
        execute_approved(incident_id)
        for _ in range(2):
            verify_next_batch(incident_id, lambda revision: verify_recovery(revision, fetch))

        with psycopg.connect(release_database) as db:
            db.execute(
                "INSERT INTO incident_events (incident_id, kind, details) VALUES (%s, %s, %s)",
                (incident_id, "future_event", Jsonb({"secret": "do-not-export"})),
            )
            db.execute(
                """UPDATE incident_events SET details = details || %s
                   WHERE incident_id = %s AND kind = 'proposal_created'""",
                (Jsonb({"evidence_ids": ["do-not-export"]}), incident_id),
            )

    trace = read_incident_trace(incident_id)
    assert trace is not None
    assert trace == read_incident_trace(incident_id)
    assert trace.incident_id == incident_id
    assert trace.status == "resolved"
    assert trace.served_revision == "support-v2"
    stages = [step.stage for step in trace.steps]
    assert stages.count("retrieval") == 10
    assert stages.count("probe") == 10
    assert stages.count("verification_recorded") == 2
    assert "incident_opened" in stages
    assert "proposal_created" in stages
    assert "decision_recorded" in stages
    receipt = next(step for step in trace.steps if step.stage == "rollback_recorded")
    assert receipt.target_revision == "support-v1"
    assert receipt.action_id
    assert all(step.incident_id == incident_id for step in trace.steps)
    assert all(step.evidence_id and step.request_id for step in trace.steps
               if step.stage == "retrieval")
    assert "do-not-export" not in trace.model_dump_json()
    assert "future_event" not in stages
    assert read_incident_trace(999999) is None
