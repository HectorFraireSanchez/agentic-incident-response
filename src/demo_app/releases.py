import os
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg.rows import class_row
from pydantic import BaseModel

MIGRATIONS = Path(__file__).with_name("migrations")


def initialize_releases() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        for name in ("001_releases.sql", "002_release_evidence.sql", "003_receipts.sql",
                     "004_fixture_conditions.sql"):
            connection.execute((MIGRATIONS / name).read_text(encoding="utf-8"))


def active_release() -> tuple[str, str] | None:
    context = serving_context()
    return (context[0], context[1]) if context else None


def serving_context() -> tuple[str, str, str | None] | None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        return connection.execute(
            """
            SELECT release.revision, release.snapshot, active.fixture_fault
            FROM demo_active_release AS active
            JOIN demo_releases AS release ON release.revision = active.revision
            """
        ).fetchone()


class RollbackConflict(ValueError):
    """The requested rollback conflicts with the current release or a past action."""


class RollbackReceipt(BaseModel):
    action_id: str
    expected_revision: str
    target_revision: str
    applied_at: datetime


def _receipt(connection: psycopg.Connection, action_id: str) -> RollbackReceipt | None:
    with connection.cursor(row_factory=class_row(RollbackReceipt)) as cursor:
        return cursor.execute(
            """
            SELECT action_id, expected_revision, target_revision, applied_at
            FROM demo_rollback_receipts WHERE action_id = %s
            """,
            (action_id,),
        ).fetchone()


def read_receipt(action_id: str) -> RollbackReceipt | None:
    """Look up the original effect even if the release has since changed."""
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        connection.read_only = True
        return _receipt(connection, action_id)


def apply_rollback(
    action_id: str, expected_revision: str, target_revision: str, *, expires_at: datetime,
    expected_activation: datetime | None = None,
) -> RollbackReceipt:
    """Apply a worker-authorized rollback to the seeded predecessor, at most once."""
    if not action_id.strip() or expires_at.utcoffset() is None:
        raise RollbackConflict("An action ID and timezone-aware expiry are required")

    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        # All actions share one release pointer. Read receipts after taking its lock
        # so a concurrent retry sees the first transaction's committed result.
        connection.execute("SELECT revision FROM demo_active_release WHERE singleton FOR UPDATE")
        existing = _receipt(connection, action_id)
        if existing is not None:
            if (existing.expected_revision, existing.target_revision) != (
                expected_revision, target_revision
            ):
                raise RollbackConflict("Action ID already used for a different revision pair")
            return existing

        updated = connection.execute(
            """
            UPDATE demo_active_release AS active
            SET revision = release.previous_revision
            FROM demo_releases AS release
            WHERE active.singleton AND active.revision = %s
              AND release.revision = active.revision
              AND release.previous_revision = %s
              AND clock_timestamp() < %s
              AND (%s::timestamptz IS NULL OR active.activated_at = %s)
            """,
            (expected_revision, target_revision, expires_at, expected_activation, expected_activation),
        )
        if updated.rowcount != 1:
            raise RollbackConflict("Approval expired or release pair is no longer applicable")

        with connection.cursor(row_factory=class_row(RollbackReceipt)) as cursor:
            receipt = cursor.execute(
                """
                INSERT INTO demo_rollback_receipts (action_id, expected_revision, target_revision)
                VALUES (%s, %s, %s)
                RETURNING action_id, expected_revision, target_revision, applied_at
                """,
                (action_id, expected_revision, target_revision),
            ).fetchone()
            if receipt is None:
                raise RuntimeError("Rollback receipt was not stored")
            return receipt
