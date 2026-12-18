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


def store_diagnosis(
    incident_id: int, diagnosis: Diagnosis, *, repropose: bool = False, require_new: bool = False
) -> int | None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as db:
        incident = db.execute(
            """SELECT served_revision, status, observed_deployment_at
               FROM incidents WHERE incident_id = %s FOR UPDATE""",
            (incident_id,),
        ).fetchone()
        if incident is None:
            raise ValueError("Incident not found")
        if repropose:
            last_event = db.execute(
                """SELECT kind FROM incident_events WHERE incident_id = %s
                   ORDER BY event_id DESC LIMIT 1""", (incident_id,),
            ).fetchone()
            if incident[1] != "needs_review" or last_event not in {
                ("approval_expired",), ("rollback_conflict",), ("approval_revision_changed",)
            }:
                raise ValueError("Only an expired or unapplied conflicting proposal can be replaced")
        elif incident[1] != "investigating":
            if require_new:
                raise ValueError("Incident already has a stored diagnosis. Start a new occurrence.")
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
        active = db.execute(
            "SELECT revision, activated_at FROM demo_active_release WHERE singleton FOR SHARE"
        ).fetchone()
        activation = incident[2]
        if activation is None and active is not None and active[0] == diagnosis.revision:
            activation = active[1]
        if repropose and (activation is None or active != (diagnosis.revision, activation)):
            raise ValueError("Release activation changed. Scan a new occurrence before proposing again")
        row = db.execute(
            """INSERT INTO incident_proposals
               (incident_id, expected_revision, target_revision, diagnosis, expected_activation)
               VALUES (%s, %s, %s, %s, %s) RETURNING proposal_id""",
            (incident_id, diagnosis.revision, diagnosis.rollback_revision, Jsonb(details), activation),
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
    page += f'<p><a href="/incidents/{incident_id}/audit">Inspect decision and recovery audit</a></p>'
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


@router.get("/{incident_id}/audit")
def incident_audit(incident_id: int) -> dict:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as db:
        db.read_only = True
        if db.execute("SELECT 1 FROM incidents WHERE incident_id = %s", (incident_id,)).fetchone() is None:
            raise HTTPException(404, "Incident not found")
        records = db.execute(
            """SELECT p.proposal_id, p.expected_revision, p.target_revision,
                      d.decision, d.actor, d.decided_at, d.expires_at, a.receipt
               FROM incident_proposals p LEFT JOIN incident_decisions d USING (proposal_id)
               LEFT JOIN incident_actions a USING (proposal_id)
               WHERE p.incident_id = %s ORDER BY p.proposal_id DESC LIMIT 10""", (incident_id,),
        ).fetchall()
        verification = db.execute(
            """SELECT batch_number, recorded_at, result FROM incident_verification
               WHERE incident_id = %s ORDER BY batch_number""", (incident_id,),
        ).fetchall()
    keys = ("proposal_id", "expected_revision", "target_revision", "decision",
            "actor", "decided_at", "expires_at", "receipt")
    return {
        "incident_id": incident_id,
        "proposals": [dict(zip(keys, record, strict=True)) for record in records],
        "verification": [{"batch_number": number, "recorded_at": at, "result": result}
                         for number, at, result in verification],
    }


@router.post("/{incident_id}/proposals/{proposal_id}/decision", response_class=HTMLResponse)
def decide(
    incident_id: int, proposal_id: int, decision: Annotated[Decision, Form()],
    credential: Annotated[str | None, Form()] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> str:
    supplied = credential
    if authorization is not None:
        supplied = authorization[7:] if authorization.startswith("Bearer ") else None
    expected = os.getenv("OPERATOR_TOKEN")
    if not expected or not supplied or not secrets.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(401, "Operator authentication required")

    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as db:
        incident = db.execute(
            "SELECT status FROM incidents WHERE incident_id = %s FOR UPDATE", (incident_id,)
        ).fetchone()
        proposal = db.execute(
            """SELECT proposal_id, expected_revision, expected_activation
               FROM incident_proposals WHERE incident_id = %s
               ORDER BY proposal_id DESC LIMIT 1""", (incident_id,)
        ).fetchone()
        if not incident or not proposal or proposal[0] != proposal_id:
            raise HTTPException(404, "Proposal not found")
        if incident[0] != "awaiting_approval":
            raise HTTPException(409, "Incident is not awaiting a decision")
        prior_decision = db.execute(
            "SELECT decision FROM incident_decisions WHERE proposal_id = %s", (proposal_id,)
        ).fetchone()
        if prior_decision is not None:
            raise HTTPException(409, "Decision already recorded")
        active = db.execute(
            "SELECT revision, activated_at FROM demo_active_release WHERE singleton FOR SHARE"
        ).fetchone()
        stale = decision == "approve" and active != (proposal[1], proposal[2])
        if stale:
            transition(db, incident_id, "needs_review", "approval_revision_changed",
                       {"proposal_id": proposal_id})
        else:
            db.execute(
                """INSERT INTO incident_decisions (proposal_id, decision, actor, expires_at)
                   VALUES (%s, %s, 'local-operator',
                           CASE WHEN %s = 'approve' THEN clock_timestamp() + interval '5 minutes' END)""",
                (proposal_id, decision, decision),
            )
            transition(db, incident_id, "awaiting_approval" if decision == "approve" else "needs_review",
                       "decision_recorded", {"proposal_id": proposal_id, "decision": decision,
                                             "actor": "local-operator"})
    if stale:
        raise HTTPException(409, "Release changed since this proposal was recorded")
    return f'<p>Decision recorded: {decision}.</p><a href="/incidents/{incident_id}">View incident</a>'
