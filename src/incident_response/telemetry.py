import os
import re
from datetime import datetime
from functools import lru_cache
from importlib import import_module

import psycopg
from opentelemetry import trace
from pydantic import BaseModel

from demo_app.api import policy_snapshots
from incident_response.evidence import read_incident_evidence

_EVENT_KINDS = {
    "proposal_created", "diagnosis_escalated", "decision_recorded", "approval_expired",
    "approval_revision_changed",
    "rollback_started", "rollback_recorded", "rollback_conflict",
    "revision_changed_after_rollback", "verification_recorded",
}
_HEX_ID = re.compile(r"[0-9a-f]{32}")


class TraceStep(BaseModel):
    incident_id: int
    stage: str
    occurred_at: datetime
    evidence_id: str | None = None
    request_id: str | None = None
    probe_id: str | None = None
    action_id: str | None = None
    proposal_id: int | None = None
    revision: str | None = None
    target_revision: str | None = None
    passed: bool | None = None
    passed_count: int | None = None
    batch_number: int | None = None
    disposition: str | None = None
    cause: str | None = None
    decision: str | None = None
    evidence_ids: list[str] | None = None
    snapshot: str | None = None
    source_id: str | None = None


class IncidentTrace(BaseModel):
    incident_id: int
    served_revision: str
    status: str
    steps: list[TraceStep]


@lru_cache(maxsize=1)
def _tracer() -> trace.Tracer:
    if os.getenv("AIR_TRACE_STDOUT") != "1":
        return trace.get_tracer(__name__)
    sdk = import_module("opentelemetry.sdk.trace")
    export = import_module("opentelemetry.sdk.trace.export")
    provider = sdk.TracerProvider()
    provider.add_span_processor(export.SimpleSpanProcessor(export.ConsoleSpanExporter()))
    return provider.get_tracer(__name__)


def record_span(
    name: str, *, incident_id: int | None = None, request_id: str | None = None,
    action_id: str | None = None,
) -> None:
    attributes: dict[str, str | int] = {}
    if incident_id is not None:
        attributes["incident.id"] = incident_id
    if request_id is not None:
        attributes["demo.request_id"] = request_id
    if action_id is not None and _HEX_ID.fullmatch(action_id):
        attributes["rollback.action_id"] = action_id
    with _tracer().start_as_current_span(name, attributes=attributes):
        pass


def _known_string(value: object, allowed: set[str]) -> str | None:
    return value if isinstance(value, str) and value in allowed else None


def _safe_int(value: object, minimum: int, maximum: int) -> int | None:
    return value if type(value) is int and minimum <= value <= maximum else None


def _workflow_step(
    incident_id: int, kind: str, timestamp: datetime, details: dict,
    revisions: set[str], evidence_ids: set[str],
) -> TraceStep:
    action_id = details.get("action_id")
    passed = details.get("passed")
    cited = details.get("evidence_ids")
    return TraceStep(
        incident_id=incident_id,
        stage=kind,
        occurred_at=timestamp,
        action_id=action_id if isinstance(action_id, str) and _HEX_ID.fullmatch(action_id) else None,
        proposal_id=_safe_int(details.get("proposal_id"), 1, 2**63 - 1),
        revision=_known_string(details.get("revision", details.get("expected_revision")), revisions),
        target_revision=_known_string(
            details.get("rollback_revision", details.get("target_revision")), revisions,
        ),
        passed=passed if isinstance(passed, bool) else None,
        passed_count=_safe_int(details.get("passed_count"), 0, 10),
        batch_number=_safe_int(details.get("batch_number"), 1, 2),
        disposition=_known_string(details.get("disposition"), {"rollback", "escalate"}),
        cause=_known_string(details.get("cause"), {"stale_snapshot", "unknown", "unavailable"}),
        decision=_known_string(details.get("decision"), {"approve", "reject"}),
        evidence_ids=[v for v in cited if isinstance(v, str) and v in evidence_ids]
        if isinstance(cited, list) else None,
    )


def read_incident_trace(incident_id: int) -> IncidentTrace | None:
    """Return a durable, allowlisted summary for the local replay exporter."""
    evidence = read_incident_evidence(incident_id)
    if evidence is None:
        return None
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as db:
        db.read_only = True
        incident = db.execute(
            "SELECT status FROM incidents WHERE incident_id = %s", (incident_id,),
        ).fetchone()
        if incident is None:
            return None
        events = db.execute(
            """SELECT kind, recorded_at, details FROM incident_events
               WHERE incident_id = %s AND kind = ANY(%s)
               ORDER BY recorded_at, event_id""",
            (incident_id, sorted(_EVENT_KINDS)),
        ).fetchall()

    steps = [TraceStep(incident_id=incident_id, stage="incident_opened",
                       occurred_at=evidence.opened_at, revision=evidence.served_revision)]
    steps.extend(
        TraceStep(incident_id=incident_id, stage="probe", occurred_at=evidence.opened_at,
                  evidence_id=probe.evidence_id, probe_id=probe.probe_id, passed=probe.passed)
        for probe in evidence.probes
    )
    snapshots = policy_snapshots()
    sources = {answer.source_id for snapshot in snapshots.values() for answer in snapshot.values()}
    steps.extend(
        TraceStep(incident_id=incident_id, stage="retrieval", occurred_at=item.retrieved_at,
                  evidence_id=item.evidence_id, request_id=item.request_id, probe_id=item.probe_id,
                  revision=item.served_revision, snapshot=_known_string(item.snapshot, set(snapshots)),
                  source_id=_known_string(item.source_id, sources))
        for item in evidence.retrieval
    )
    evidence_ids = {item.evidence_id for item in evidence.releases}
    evidence_ids.update(item.evidence_id for item in evidence.probes)
    evidence_ids.update(item.evidence_id for item in evidence.retrieval)
    revisions = {evidence.served_revision, *(item.served_revision for item in evidence.releases)}
    steps.extend(
        _workflow_step(incident_id, kind, timestamp, details, revisions, evidence_ids)
        for kind, timestamp, details in events
    )
    steps.sort(key=lambda step: step.occurred_at)
    return IncidentTrace(incident_id=incident_id, served_revision=evidence.served_revision,
                         status=incident[0], steps=steps)
