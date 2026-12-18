from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from fastapi.testclient import TestClient

from demo_app.api import ServedAnswer
from incident_response.api import app
from incident_response.detector import scan_quality


def test_three_wrong_answers_over_http_200_open_one_incident(release_database):
    with TestClient(app) as client:
        def fetch(question: str) -> ServedAnswer:
            response = client.post("/demo/answer", json={"question": question})
            assert response.status_code == 200
            return ServedAnswer.model_validate(response.json())

        healthy = scan_quality("seeded-release", fetch)
        assert (healthy.passed, healthy.failed, healthy.incident_id) == (10, 0, None)

        with psycopg.connect(release_database) as connection:
            assert connection.execute("SELECT incident_id FROM incidents").fetchall() == []
            connection.execute("UPDATE demo_active_release SET revision = 'support-v2'")

        with ThreadPoolExecutor(max_workers=2) as executor:
            scans = list(executor.map(lambda _: scan_quality("seeded-release", fetch), range(2)))
        first, duplicate = scans
        assert first == duplicate
        assert (first.served_revision, first.passed, first.failed) == ("support-v2", 7, 3)

    with psycopg.connect(release_database) as connection:
        rows = connection.execute(
            "SELECT incident_id, served_revision, status, probe_results FROM incidents"
        ).fetchall()
    assert len(rows) == 1
    incident_id, revision, status, evidence = rows[0]
    assert (incident_id, revision, status) == (first.incident_id, "support-v2", "investigating")
    assert len({item["probe_id"] for item in evidence}) == 10
    assert {item["probe_id"] for item in evidence if not item["passed"]} == {
        "refund", "return", "damage"
    }


def test_scan_does_not_combine_evidence_across_revisions(release_database):
    with TestClient(app) as client:
        def fetch(question: str) -> ServedAnswer:
            response = client.post("/demo/answer", json={"question": question})
            answer = ServedAnswer.model_validate(response.json())
            if "refund" in question:
                with psycopg.connect(release_database) as connection:
                    connection.execute("UPDATE demo_active_release SET revision = 'support-v2'")
            return answer

        with pytest.raises(ValueError, match="observe one revision"):
            scan_quality("mixed-release", fetch)

    with psycopg.connect(release_database) as connection:
        assert connection.execute("SELECT incident_id FROM incidents").fetchall() == []
