import os
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg.types.json import Jsonb
from pydantic import BaseModel

from demo_app.releases import RollbackConflict, RollbackReceipt, apply_rollback, read_receipt
from incident_response.approval import transition

MIGRATION = Path(__file__).with_name("migrations") / "003_actions.sql"


class AuthorizedAction(BaseModel):
    action_id: str
    expected_revision: str
    target_revision: str
    expires_at: datetime


def initialize_actions() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as db:
        db.execute(MIGRATION.read_text(encoding="utf-8"))


def claim_approved(incident_id: int) -> AuthorizedAction | None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as db:
        incident = db.execute(
            "SELECT status FROM incidents WHERE incident_id = %s FOR UPDATE", (incident_id,)
        ).fetchone()
        if not incident or incident[0] != "awaiting_approval":
            return None
        proposal = db.execute(
            """SELECT p.proposal_id, p.expected_revision, p.target_revision,
                      d.expires_at, d.expires_at > clock_timestamp()
               FROM incident_proposals p JOIN incident_decisions d USING (proposal_id)
               WHERE p.incident_id = %s AND d.decision = 'approve'
                 AND d.actor = 'local-operator'
                 AND p.proposal_id = (SELECT max(proposal_id) FROM incident_proposals
                                      WHERE incident_id = p.incident_id)""", (incident_id,)
        ).fetchone()
        if proposal is None:
            return None
        proposal_id, expected, target, expires_at, valid = proposal
        if not valid:
            transition(db, incident_id, "needs_review", "approval_expired", {"proposal_id": proposal_id})
            return None
        action_id = uuid4().hex
        db.execute(
            "INSERT INTO incident_actions (action_id, proposal_id) VALUES (%s, %s)",
            (action_id, proposal_id),
        )
        transition(db, incident_id, "executing", "rollback_started",
                   {"action_id": action_id, "proposal_id": proposal_id})
        return AuthorizedAction(action_id=action_id, expected_revision=expected,
                                target_revision=target, expires_at=expires_at)


def finish_action(
    incident_id: int, action_id: str, receipt: RollbackReceipt | None, reason: str = ""
) -> None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as db:
        row = db.execute(
            "SELECT status FROM incidents WHERE incident_id = %s FOR UPDATE", (incident_id,)
        ).fetchone()
        if not row or row[0] != "executing":
            return
        if receipt is None:
            transition(db, incident_id, "needs_review", "rollback_conflict",
                       {"action_id": action_id, "reason": reason})
            return
        payload = receipt.model_dump(mode="json")
        db.execute("UPDATE incident_actions SET receipt = %s WHERE action_id = %s",
                   (Jsonb(payload), action_id))
        active = db.execute("SELECT revision FROM demo_active_release WHERE singleton FOR SHARE").fetchone()
        if active != (receipt.target_revision,):
            transition(db, incident_id, "needs_review", "revision_changed_after_rollback", payload)
        else:
            transition(db, incident_id, "verifying", "rollback_recorded", payload)


def pending_action(incident_id: int) -> AuthorizedAction | None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as db:
        row = db.execute(
            """SELECT a.action_id, p.expected_revision, p.target_revision, d.expires_at
               FROM incidents i JOIN incident_proposals p USING (incident_id)
               JOIN incident_actions a USING (proposal_id) JOIN incident_decisions d USING (proposal_id)
               WHERE i.incident_id = %s AND i.status = 'executing' AND a.receipt IS NULL
                 AND d.decision = 'approve' AND d.actor = 'local-operator'
               ORDER BY p.proposal_id DESC LIMIT 1""", (incident_id,)
        ).fetchone()
    if row is None:
        return None
    action_id, expected, target, expiry = row
    return AuthorizedAction(action_id=action_id, expected_revision=expected,
                            target_revision=target, expires_at=expiry)


def execute_approved(incident_id: int) -> None:
    action = pending_action(incident_id) or claim_approved(incident_id)
    if action is None:
        return
    try:
        receipt = read_receipt(action.action_id)
        if receipt is None:
            receipt = apply_rollback(action.action_id, action.expected_revision, action.target_revision,
                                     expires_at=action.expires_at)
        elif (receipt.expected_revision, receipt.target_revision) != (
            action.expected_revision, action.target_revision
        ):
            raise RollbackConflict("Stored receipt does not match the authorized revisions")
    except RollbackConflict as exc:
        finish_action(incident_id, action.action_id, None, str(exc))
    else:
        finish_action(incident_id, action.action_id, receipt)
