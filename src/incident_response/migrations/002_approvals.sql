CREATE TABLE IF NOT EXISTS incident_proposals (
    proposal_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    incident_id bigint NOT NULL REFERENCES incidents (incident_id),
    expected_revision text NOT NULL,
    target_revision text NOT NULL,
    diagnosis jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (expected_revision <> target_revision)
);

CREATE TABLE IF NOT EXISTS incident_decisions (
    proposal_id bigint PRIMARY KEY REFERENCES incident_proposals (proposal_id),
    decision text NOT NULL CHECK (decision IN ('approve', 'reject')),
    actor text NOT NULL,
    decided_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    expires_at timestamptz,
    CHECK ((decision = 'approve') = (expires_at IS NOT NULL))
);

ALTER TABLE incident_proposals ADD COLUMN IF NOT EXISTS expected_activation timestamptz;

CREATE TABLE IF NOT EXISTS incident_events (
    event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    incident_id bigint NOT NULL REFERENCES incidents (incident_id),
    kind text NOT NULL,
    details jsonb NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
