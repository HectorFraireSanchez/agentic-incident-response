import json
from unittest.mock import patch
from urllib.request import urlopen

import psycopg
from fastapi.testclient import TestClient

from incident_response.api import app

client = TestClient(app)


def test_compose_platform_reports_healthy_through_its_live_http_endpoint():
    with urlopen("http://127.0.0.1:8000/health", timeout=5) as response:
        assert response.status == 200
        assert json.load(response) == {"status": "ok"}


def test_health_checks_database(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://fixture@db/incident_response")
    with patch("incident_response.api.psycopg.connect") as connect:
        response = client.get("/health")

    connect.return_value.__enter__.return_value.execute.assert_called_once_with("SELECT 1")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_returns_503_when_database_is_unavailable(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://fixture@db/incident_response")
    with patch("incident_response.api.psycopg.connect", side_effect=psycopg.OperationalError):
        response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
