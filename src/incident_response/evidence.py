import os

import psycopg
from fastapi import APIRouter, HTTPException
from pydantic import TypeAdapter

from incident_response.contracts import (
    IncidentEvidence,
    ProbeEvidence,
    ReleaseEvidence,
    RetrievalEvidence,
)
from incident_response.detector import ProbeResult

router = APIRouter(prefix="/incidents", tags=["Investigation evidence"])
MAX_PROBES = 10


def read_incident_evidence(incident_id: int) -> IncidentEvidence | None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        connection.read_only = True
        connection.execute("SET LOCAL statement_timeout = '3s'")
        incident = connection.execute(
            """SELECT served_revision, opened_at, probe_results, observed_deployment_at
               FROM incidents WHERE incident_id = %s""",
            (incident_id,),
        ).fetchone()
        if incident is None:
            return None

        revision, opened_at, raw_probes, activated_at = incident
        releases = connection.execute(
            """
            SELECT related.revision, related.snapshot, related.previous_revision
            FROM demo_releases AS active
            JOIN demo_releases AS related
                ON related.revision IN (active.revision, active.previous_revision)
            WHERE active.revision = %s
            ORDER BY (related.revision = active.revision) DESC
            """,
            (revision,),
        ).fetchall()

    probes = TypeAdapter(list[ProbeResult]).validate_python(raw_probes[:MAX_PROBES])
    prefix = f"incident:{incident_id}"
    return IncidentEvidence(
        incident_id=incident_id,
        served_revision=revision,
        opened_at=opened_at,
        releases=[
            ReleaseEvidence(
                evidence_id=f"{prefix}:release:{release}",
                served_revision=release,
                declared_snapshot=snapshot,
                previous_revision=previous,
                activated_at=activated_at if release == revision else None,
            )
            for release, snapshot, previous in releases
        ],
        probes=[
            ProbeEvidence(
                evidence_id=f"{prefix}:probe:{probe.probe_id}",
                probe_id=probe.probe_id,
                expected=probe.expected,
                observed=probe.observed,
                passed=probe.passed,
            )
            for probe in probes
        ],
        retrieval=[
            RetrievalEvidence(
                evidence_id=f"{prefix}:retrieval:{trace.request_id}",
                probe_id=probe.probe_id,
                **trace.model_dump(),
            )
            for probe in probes
            if (trace := probe.observed.retrieval) is not None
        ],
    )


@router.get("/{incident_id}/evidence", response_model=IncidentEvidence)
def get_incident_evidence(incident_id: int) -> IncidentEvidence:
    try:
        evidence = read_incident_evidence(incident_id)
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Evidence store unavailable") from exc
    if evidence is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return evidence
