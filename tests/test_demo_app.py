import os
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import conninfo, sql

from incident_response.api import app

QUESTION = {"question": "How many days do I have to request a refund?"}


@pytest.fixture
def release_database(monkeypatch):
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.fail("Run these integration tests with PostgreSQL via Docker Compose")

    schema = f"test_demo_{uuid4().hex}"
    identifier = sql.Identifier(schema)
    with psycopg.connect(database_url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(identifier))
        test_url = conninfo.make_conninfo(database_url, options=f"-c search_path={schema}")
        monkeypatch.setenv("DATABASE_URL", test_url)
        try:
            yield test_url
        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(identifier))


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
