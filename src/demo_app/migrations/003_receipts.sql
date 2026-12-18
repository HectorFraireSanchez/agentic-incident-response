CREATE TABLE IF NOT EXISTS demo_rollback_receipts (
    action_id text PRIMARY KEY,
    expected_revision text NOT NULL REFERENCES demo_releases (revision),
    target_revision text NOT NULL REFERENCES demo_releases (revision),
    applied_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (expected_revision <> target_revision)
);
