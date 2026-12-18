from concurrent.futures import ThreadPoolExecutor

import psycopg
from fastapi.testclient import TestClient

from incident_response.api import app
from incident_response.investigator import Diagnosis
from incident_response.approval import store_diagnosis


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


def test_rejection_is_final_for_the_proposal(release_database, monkeypatch):
    monkeypatch.setenv("OPERATOR_TOKEN", "fixture-operator")
    headers = {"Authorization": "Bearer fixture-operator"}
    with TestClient(app) as client:
        incident, proposal = seed_proposal(release_database)
        route = f"/incidents/{incident}/proposals/{proposal}/decision"
        assert client.post(route, headers=headers, data={"decision": "reject"}).status_code == 200
        assert client.post(route, headers=headers, data={"decision": "approve"}).status_code == 409
        assert "needs_review" in client.get(f"/incidents/{incident}").text
