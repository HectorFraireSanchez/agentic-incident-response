import os
import secrets
from html import escape
from pathlib import Path
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Form, Header, HTTPException
from fastapi.responses import HTMLResponse
from psycopg.types.json import Jsonb

from incident_response.investigator import Diagnosis
from incident_response.telemetry import record_span

router = APIRouter(prefix="/incidents", tags=["Operator"])
MIGRATION = Path(__file__).with_name("migrations") / "002_approvals.sql"
Decision = Literal["approve", "reject"]


def initialize_approvals() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as db:
        db.execute(MIGRATION.read_text(encoding="utf-8"))


def transition(db: psycopg.Connection, incident_id: int, status: str, event: str, details: dict) -> None:
    db.execute("UPDATE incidents SET status = %s WHERE incident_id = %s", (status, incident_id))
    db.execute(
        "INSERT INTO incident_events (incident_id, kind, details) VALUES (%s, %s, %s)",
        (incident_id, event, Jsonb(details)),
    )
    record_span(f'workflow.{event}', incident_id=incident_id, action_id=details.get('action_id'))


def store_diagnosis(incident_id: int, diagnosis: Diagnosis) -> int | None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as db:
        incident = db.execute(
            "SELECT served_revision, status FROM incidents WHERE incident_id = %s FOR UPDATE",
            (incident_id,),
        ).fetchone()
        if incident is None:
            raise ValueError("Incident not found")
        if incident[1] != "investigating":
            existing = db.execute(
                """SELECT proposal_id FROM incident_proposals WHERE incident_id = %s
                   ORDER BY proposal_id DESC LIMIT 1""", (incident_id,)
            ).fetchone()
            return existing[0] if existing else None

        details = diagnosis.model_dump(mode="json")
        if (diagnosis.disposition != "rollback" or not diagnosis.rollback_revision
                or diagnosis.revision != incident[0]):
            transition(db, incident_id, "needs_review", "diagnosis_escalated", details)
            return None
        row = db.execute(
            """INSERT INTO incident_proposals
               (incident_id, expected_revision, target_revision, diagnosis)
               VALUES (%s, %s, %s, %s) RETURNING proposal_id""",
            (incident_id, diagnosis.revision, diagnosis.rollback_revision, Jsonb(details)),
        ).fetchone()
        assert row is not None
        proposal_id = row[0]
        transition(db, incident_id, "awaiting_approval", "proposal_created",
                   {"proposal_id": proposal_id, **details})
        return proposal_id


@router.get("/{incident_id}", response_class=HTMLResponse)
def incident_view(incident_id: int) -> HTMLResponse:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as db:
        row = db.execute(
            """SELECT i.status, p.proposal_id, p.expected_revision, p.target_revision,
                      p.diagnosis, d.decision
               FROM incidents i LEFT JOIN incident_proposals p USING (incident_id)
               LEFT JOIN incident_decisions d USING (proposal_id)
               WHERE i.incident_id = %s ORDER BY p.proposal_id DESC LIMIT 1""", (incident_id,)
        ).fetchone()
        batches = db.execute(
            """SELECT batch_number, result->>'passed_count', result->>'passed'
               FROM incident_verification WHERE incident_id = %s ORDER BY batch_number""",
            (incident_id,),
        ).fetchall()
    if row is None:
        raise HTTPException(404, "Incident not found")
    status, proposal, expected, target, diagnosis, decision = row
    page = f'<h1>Incident {incident_id}</h1><p role="status">{escape(status)}</p>'
    for number, count, passed in batches:
        result = "passed" if passed == "true" else "failed"
        page += f"<p>Verification batch {number}: {escape(count)}/10 ({result}).</p>"
    if proposal is not None:
        page += (
            f"<p>Expected revision: {escape(expected)}. Rollback target: {escape(target)}.</p>"
            f"<p>{escape(diagnosis['reason'])}</p>"
            '<p>Recovery requires two batches with all critical answers correct and at least '
            'nine of ten passing on the target revision.</p>'
            f"<p>Evidence: {escape(', '.join(diagnosis['evidence_ids']))}</p>"
            f'<a href="/incidents/{incident_id}/evidence">Inspect evidence</a>'
        )
        if status == "awaiting_approval" and decision is None:
            page += (
                f'<form method="post" action="/incidents/{incident_id}/proposals/{proposal}/decision">'
                '<label>Operator credential <input type="password" name="credential" required></label>'
                '<button name="decision" value="approve">Approve rollback</button>'
                '<button name="decision" value="reject">Reject rollback</button></form>'
            )
    return HTMLResponse(
        f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Incident {incident_id}</title>{page}</html>',
        headers={"Cache-Control": "no-store"},
    )


@router.post("/{incident_id}/proposals/{proposal_id}/decision", response_class=HTMLResponse)
def decide(
    incident_id: int, proposal_id: int, decision: Annotated[Decision, Form()],
    credential: Annotated[str | None, Form()] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> str:
    supplied = authorization.removeprefix("Bearer ") if authorization else credential
    expected = os.getenv("OPERATOR_TOKEN")
    if not expected or not supplied or not secrets.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(401, "Operator authentication required")

    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as db:
        incident = db.execute(
            "SELECT status FROM incidents WHERE incident_id = %s FOR UPDATE", (incident_id,)
        ).fetchone()
        proposal = db.execute(
            """SELECT proposal_id FROM incident_proposals WHERE incident_id = %s
               ORDER BY proposal_id DESC LIMIT 1""", (incident_id,)
        ).fetchone()
        if not incident or not proposal or proposal[0] != proposal_id:
            raise HTTPException(404, "Proposal not found")
        if incident[0] != "awaiting_approval":
            raise HTTPException(409, "Incident is not awaiting a decision")
        row = db.execute(
            """INSERT INTO incident_decisions (proposal_id, decision, actor, expires_at)
               VALUES (%s, %s, 'local-operator',
                       CASE WHEN %s = 'approve' THEN clock_timestamp() + interval '5 minutes' END)
               ON CONFLICT (proposal_id) DO NOTHING RETURNING proposal_id""",
            (proposal_id, decision, decision),
        ).fetchone()
        if row is None:
            raise HTTPException(409, "Decision already recorded")
        transition(db, incident_id, "awaiting_approval" if decision == "approve" else "needs_review",
                   "decision_recorded", {"proposal_id": proposal_id, "decision": decision,
                                         "actor": "local-operator"})
    return f'<p>Decision recorded: {decision}.</p><a href="/incidents/{incident_id}">View incident</a>'
