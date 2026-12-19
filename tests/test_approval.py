from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from fastapi.testclient import TestClient

from incident_response.api import app
from incident_response.investigator import Diagnosis
from incident_response.approval import store_diagnosis
from incident_response.worker import execute_approved


def seed_proposal(database_url):
    with psycopg.connect(database_url) as db:
        incident_id = db.execute(
            """INSERT INTO incidents (occurrence, served_revision, probe_results)
               VALUES ('approval-test', 'support-v2', '[]') RETURNING incident_id"""
        ).fetchone()[0]
    proposal_id = store_diagnosis(
        incident_id,
        Diagnosis(disposition="rollback", cause="stale_snapshot", revision="support-v2",
                  rollback_revision="support-v1", evidence_ids=["probe-1"], reason="Stale source"),
    )
    return incident_id, proposal_id


def test_operator_reviews_proposal_and_only_authenticated_requests_decide_it(
    release_database, monkeypatch,
):
    monkeypatch.setenv("OPERATOR_TOKEN", "fixture-operator")
    with TestClient(app) as client:
        with psycopg.connect(release_database) as db:
            db.execute("UPDATE demo_active_release SET revision = 'support-v2'")
        incident, proposal = seed_proposal(release_database)
        view = client.get(f"/incidents/{incident}")
        assert view.status_code == 200
        for value in ("support-v2", "support-v1", "probe-1", "critical"):
            assert value in view.text
        route = f"/incidents/{incident}/proposals/{proposal}/decision"
        assert client.post(route, data={"decision": "approve"}).status_code == 401
        headers = {"Authorization": "Bearer fixture-operator"}
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: client.post(
                route, headers=headers, data={"decision": "approve"}), range(2)))
        assert sorted(response.status_code for response in responses) == [200, 409]

    with psycopg.connect(release_database) as db:
        decision, actor, expiry = db.execute(
            "SELECT decision, actor, expires_at IS NOT NULL FROM incident_decisions"
        ).fetchone()
    assert (decision, actor, expiry) == ("approve", "local-operator", True)


def test_incident_view_is_not_cached(release_database):
    with TestClient(app) as client:
        incident, _ = seed_proposal(release_database)
        response = client.get(f"/incidents/{incident}")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"


def test_rejection_is_final_for_the_proposal(release_database, monkeypatch):
    monkeypatch.setenv("OPERATOR_TOKEN", "fixture-operator")
    headers = {"Authorization": "Bearer fixture-operator"}
    with TestClient(app) as client:
        incident, proposal = seed_proposal(release_database)
        route = f"/incidents/{incident}/proposals/{proposal}/decision"
        assert client.post(route, headers=headers, data={"decision": "reject"}).status_code == 200
        assert client.post(route, headers=headers, data={"decision": "approve"}).status_code == 409
        assert "needs_review" in client.get(f"/incidents/{incident}").text


def test_expired_approval_requires_a_new_proposal_and_decision(release_database, monkeypatch):
    monkeypatch.setenv("OPERATOR_TOKEN", "fixture-operator")
    headers = {"Authorization": "Bearer fixture-operator"}
    with TestClient(app) as client:
        with psycopg.connect(release_database) as db:
            db.execute("UPDATE demo_active_release SET revision = 'support-v2'")
        incident, proposal = seed_proposal(release_database)
        route = f"/incidents/{incident}/proposals/{proposal}/decision"
        assert client.post(route, headers=headers, data={"decision": "approve"}).status_code == 200
        with psycopg.connect(release_database) as db:
            db.execute("UPDATE incident_decisions SET expires_at = clock_timestamp() - interval '1 sec'")
            (diagnosis,) = db.execute("SELECT diagnosis FROM incident_proposals").fetchone()
        execute_approved(incident)

        replacement = store_diagnosis(incident, Diagnosis.model_validate(diagnosis), repropose=True)
        assert replacement is not None and replacement != proposal
        assert client.post(route, headers=headers, data={"decision": "approve"}).status_code == 404
        execute_approved(incident)
        with psycopg.connect(release_database) as db:
            assert db.execute("SELECT count(*) FROM demo_rollback_receipts").fetchone() == (0,)
            assert db.execute("SELECT count(*) FROM incident_decisions").fetchone() == (1,)


def test_cannot_approve_if_the_revision_already_changed(release_database, monkeypatch):
    monkeypatch.setenv("OPERATOR_TOKEN", "fixture-operator")
    with TestClient(app) as client:
        incident, proposal = seed_proposal(release_database)
        response = client.post(
            f"/incidents/{incident}/proposals/{proposal}/decision",
            data={"decision": "approve", "credential": "fixture-operator"},
        )
        assert response.status_code == 409
    with psycopg.connect(release_database) as db:
        assert db.execute("SELECT count(*) FROM incident_decisions").fetchone() == (0,)
        assert db.execute("SELECT status FROM incidents").fetchone() == ("needs_review",)


def test_explicit_investigation_cannot_claim_a_prior_decision_as_its_result(release_database):
    with TestClient(app):
        incident, _ = seed_proposal(release_database)
        with psycopg.connect(release_database) as db:
            (diagnosis,) = db.execute("SELECT diagnosis FROM incident_proposals").fetchone()
        with pytest.raises(ValueError, match="already has a stored diagnosis"):
            store_diagnosis(incident, Diagnosis.model_validate(diagnosis), require_new=True)
