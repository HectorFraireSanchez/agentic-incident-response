from pathlib import Path

import psycopg
from fastapi.testclient import TestClient

from incident_response.api import app

QUESTION = {"question": "How many days do I have to request a refund?"}


def test_same_question_returns_200_from_both_seeded_revisions(release_database):
    with TestClient(app) as client:
        current = client.post("/demo/answer", json=QUESTION)

    with psycopg.connect(release_database) as connection:
        connection.execute(
            "UPDATE demo_active_release SET revision = %s WHERE singleton", ("support-v2",)
        )

    # A platform restart must preserve the active revision.
    with TestClient(app) as client:
        stale = client.post("/demo/answer", json=QUESTION)

    assert current.status_code == stale.status_code == 200
    assert current.json() == {
        "answer_days": 30,
        "source_id": "refund-policy-current",
        "served_revision": "support-v1",
    }
    assert stale.json() == {
        "answer_days": 14,
        "source_id": "refund-policy-archive",
        "served_revision": "support-v2",
    }


def test_unknown_question_returns_404(release_database):
    with TestClient(app) as client:
        response = client.post("/demo/answer", json={"question": "Who wrote this policy?"})

    assert response.status_code == 404


def test_startup_upgrades_existing_release_database_without_resetting_active_revision(
    release_database,
):
    initial_migration = (
        Path(__file__).resolve().parents[1] / "src/demo_app/migrations/001_releases.sql"
    )
    with psycopg.connect(release_database) as connection:
        connection.execute(initial_migration.read_text(encoding="utf-8"))
        connection.execute("UPDATE demo_active_release SET revision = 'support-v2'")

    with TestClient(app) as client:
        response = client.post("/demo/answer", json=QUESTION)

    assert response.status_code == 200
    assert response.json() == {
        "answer_days": 14,
        "source_id": "refund-policy-archive",
        "served_revision": "support-v2",
    }
