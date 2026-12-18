from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from demo_app import releases


@pytest.fixture
def stale_release(release_database):
    releases.initialize_releases()
    with psycopg.connect(release_database) as connection:
        connection.execute("UPDATE demo_active_release SET revision = 'support-v2'")
    return release_database


def test_concurrent_delivery_returns_one_durable_receipt(stale_release):
    expiry = datetime.now(UTC) + timedelta(minutes=5)

    def deliver():
        return releases.apply_rollback(
            "action-1", "support-v2", "support-v1", expires_at=expiry
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        requests = [executor.submit(deliver) for _ in range(2)]
        first, duplicate = [request.result() for request in requests]

    assert first == duplicate == releases.read_receipt("action-1")
    assert first.action_id == "action-1"
    assert first.expected_revision == "support-v2"
    assert first.target_revision == "support-v1"
    assert first.applied_at.tzinfo is not None
    assert releases.active_release() == ("support-v1", "current")
    with psycopg.connect(stale_release) as connection:
        assert connection.execute("SELECT count(*) FROM demo_rollback_receipts").fetchone() == (1,)


def test_replay_after_new_deployment_preserves_that_deployment(stale_release):
    expiry = datetime.now(UTC) + timedelta(minutes=5)
    receipt = releases.apply_rollback("action-1", "support-v2", "support-v1", expires_at=expiry)
    with psycopg.connect(stale_release) as connection:
        connection.execute("UPDATE demo_active_release SET revision = 'support-v3'")

    expired = datetime.now(UTC) - timedelta(minutes=5)
    replay = releases.apply_rollback("action-1", "support-v2", "support-v1", expires_at=expired)
    assert replay == receipt
    with pytest.raises(releases.RollbackConflict):
        releases.apply_rollback("action-1", "support-v3", "support-v1", expires_at=expiry)
    assert releases.active_release() == ("support-v3", "current")


@pytest.mark.parametrize(
    ("expected", "target", "expires_in"),
    [
        ("support-v3", "support-v1", 300),
        ("support-v2", "support-v3", 300),
        ("support-v2", "support-v2", 300),
        ("support-v2", "support-v1", -1),
    ],
)
def test_refuses_stale_unrelated_or_expired_change(stale_release, expected, target, expires_in):
    expiry = datetime.now(UTC) + timedelta(seconds=expires_in)
    with pytest.raises(releases.RollbackConflict):
        releases.apply_rollback("action-2", expected, target, expires_at=expiry)
    assert releases.active_release() == ("support-v2", "stale")
    assert releases.read_receipt("action-2") is None


def test_receipt_failure_reverts_revision_switch(stale_release):
    with psycopg.connect(stale_release) as connection:
        connection.execute(
            "ALTER TABLE demo_rollback_receipts ADD CONSTRAINT simulated_failure CHECK (false)"
        )

    with pytest.raises(psycopg.errors.CheckViolation):
        releases.apply_rollback(
            "action-3", "support-v2", "support-v1",
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
    assert releases.active_release() == ("support-v2", "stale")
    assert releases.read_receipt("action-3") is None
