import os
from collections.abc import Callable
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from pydantic import BaseModel, TypeAdapter

from demo_app.api import PolicyAnswer, ServedAnswer

PROBES = Path(__file__).resolve().parents[2] / "evals/fixtures/detection.json"
MIGRATION = Path(__file__).with_name("migrations") / "001_incidents.sql"
FAILURE_THRESHOLD = 3


class QualityProbe(BaseModel):
    probe_id: str
    question: str
    expected: PolicyAnswer


class ProbeResult(BaseModel):
    probe_id: str
    expected: PolicyAnswer
    observed: ServedAnswer
    passed: bool


class QualityScan(BaseModel):
    served_revision: str
    passed: int
    failed: int
    incident_id: int | None


def initialize_incidents() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        connection.execute(MIGRATION.read_text(encoding="utf-8"))
        connection.execute(
            MIGRATION.with_name("005_deployment_observation.sql").read_text(encoding="utf-8")
        )


def scan_quality(
    occurrence: str, fetch_answer: Callable[[str], ServedAnswer]
) -> QualityScan:
    probes = TypeAdapter(list[QualityProbe]).validate_json(PROBES.read_bytes())
    results = []
    for probe in probes:
        observed = fetch_answer(probe.question)
        passed = (
            observed.answer_days == probe.expected.answer_days
            and observed.source_id == probe.expected.source_id
        )
        results.append(
            ProbeResult(probe_id=probe.probe_id, expected=probe.expected, observed=observed, passed=passed)
        )

    revisions = {result.observed.served_revision for result in results}
    if len(revisions) != 1:
        raise ValueError("Quality scan must observe one revision; retry the scan")

    revision = revisions.pop()
    failures = sum(not result.passed for result in results)
    incident_id = None
    if failures >= FAILURE_THRESHOLD:
        incident_id = record_incident(occurrence, revision, results)
    return QualityScan(
        served_revision=revision, passed=len(results) - failures, failed=failures, incident_id=incident_id
    )


def record_incident(occurrence: str, revision: str, results: list[ProbeResult]) -> int:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        inserted = connection.execute(
            """
            INSERT INTO incidents (occurrence, served_revision, probe_results, observed_deployment_at)
            VALUES (%s, %s, %s, (
                SELECT activated_at FROM demo_active_release WHERE revision = %s AND singleton
            ))
            ON CONFLICT (occurrence) DO NOTHING
            RETURNING incident_id
            """,
            (occurrence, revision, Jsonb([result.model_dump(mode="json") for result in results]), revision),
        ).fetchone()
        if inserted is not None:
            from incident_response.telemetry import record_span

            incident_id = inserted[0]
            record_span("workflow.incident_opened", incident_id=incident_id)
            for result in results:
                if result.observed.retrieval is not None:
                    record_span("workflow.probe", incident_id=incident_id,
                                request_id=result.observed.retrieval.request_id)
            return incident_id

        existing = connection.execute(
            "SELECT incident_id, served_revision FROM incidents WHERE occurrence = %s",
            (occurrence,),
        ).fetchone()
        if existing is None or existing[1] != revision:
            raise ValueError("Occurrence already belongs to a different incident revision")
        return existing[0]
