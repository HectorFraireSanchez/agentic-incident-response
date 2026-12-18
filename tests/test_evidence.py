import psycopg
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from demo_app.api import ServedAnswer
from incident_response.api import app
from incident_response.detector import scan_quality


def test_evidence_separates_declared_release_from_actual_retrieval(release_database):
    with TestClient(app) as client:
        def fetch(question: str) -> ServedAnswer:
            response = client.post(
                "/demo/answer", json={"question": question, "include_retrieval": True}
            )
            assert response.status_code == 200
            return ServedAnswer.model_validate(response.json())

        incidents = {}
        for revision in ("support-v2", "support-v3", "support-v1"):
            with psycopg.connect(release_database) as connection:
                connection.execute(
                    "UPDATE demo_active_release SET revision = %s WHERE singleton", (revision,)
                )
            if revision != "support-v1":
                scan = scan_quality(revision, fetch)
                assert scan.failed == 3
                incidents[revision] = scan.incident_id

        request_ids = set()
        for revision, incident_id in incidents.items():
            path = f"/incidents/{incident_id}/evidence"
            response = client.get(path)
            assert response.status_code == 200
            result = response.json()
            assert result == client.get(path).json()
            assert result["served_revision"] == revision

            active, prior = result["releases"]
            assert active["served_revision"] == revision
            assert active["previous_revision"] == prior["served_revision"] == "support-v1"
            assert active["declared_snapshot"] == ("stale" if revision == "support-v2" else "current")
            assert prior["declared_snapshot"] == "current"
            assert len(result["probes"]) == len(result["retrieval"]) == 10
            evidence = result["releases"] + result["probes"] + result["retrieval"]
            ids = {item["evidence_id"] for item in evidence}
            assert len(ids) == 22
            assert all(item.startswith(f"incident:{incident_id}:") for item in ids)

            refund_probe = next(item for item in result["probes"] if item["probe_id"] == "refund")
            refund_trace = next(item for item in result["retrieval"] if item["probe_id"] == "refund")
            assert not refund_probe["passed"]
            if revision == "support-v3":
                assert refund_probe["observed"]["source_id"] == refund_probe["expected"]["source_id"]
            assert refund_trace["served_revision"] == revision
            assert refund_trace["source_id"] == "refund-policy-archive"
            assert refund_trace["snapshot"] == "stale"
            current_ids = {item["request_id"] for item in result["retrieval"]}
            assert not request_ids & current_ids
            request_ids.update(current_ids)

        assert client.get("/incidents/999/evidence").status_code == 404


def test_legacy_incident_with_no_retrieval_field_has_no_invented_traces(release_database):
    with TestClient(app) as client:
        with psycopg.connect(release_database) as connection:
            connection.execute("UPDATE demo_active_release SET revision = 'support-v2'")

        def fetch(question: str) -> ServedAnswer:
            response = client.post("/demo/answer", json={"question": question})
            return ServedAnswer.model_validate(response.json())

        incident = scan_quality("legacy-without-traces", fetch)
        with psycopg.connect(release_database) as connection:
            (probes,) = connection.execute(
                "SELECT probe_results FROM incidents WHERE incident_id = %s",
                (incident.incident_id,),
            ).fetchone()
            for probe in probes:
                probe["observed"].pop("retrieval", None)
            connection.execute(
                "UPDATE incidents SET probe_results = %s WHERE incident_id = %s",
                (Jsonb(probes), incident.incident_id),
            )

        evidence = client.get(f"/incidents/{incident.incident_id}/evidence").json()
        assert len(evidence["probes"]) == 10
        assert evidence["retrieval"] == []


def test_evidence_limits_extra_stored_probe_and_retrieval_records(release_database):
    with TestClient(app) as client:
        with psycopg.connect(release_database) as connection:
            connection.execute("UPDATE demo_active_release SET revision = 'support-v2'")

        def fetch(question: str) -> ServedAnswer:
            response = client.post(
                "/demo/answer", json={"question": question, "include_retrieval": True}
            )
            return ServedAnswer.model_validate(response.json())

        scan = scan_quality("extra-probe", fetch)
        path = f"/incidents/{scan.incident_id}/evidence"
        original = client.get(path).json()

        with psycopg.connect(release_database) as connection:
            (probes,) = connection.execute(
                "SELECT probe_results FROM incidents WHERE incident_id = %s",
                (scan.incident_id,),
            ).fetchone()
            extra = {**probes[0], "probe_id": "extra-probe"}
            connection.execute(
                "UPDATE incidents SET probe_results = %s WHERE incident_id = %s",
                (Jsonb([*probes, extra]), scan.incident_id),
            )

        assert len(original["probes"]) == len(original["retrieval"]) == 10
        assert client.get(path).json() == original
