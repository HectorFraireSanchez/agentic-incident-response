CREATE TABLE IF NOT EXISTS incident_verification (
    incident_id bigint NOT NULL REFERENCES incidents (incident_id),
    batch_number integer NOT NULL CHECK (batch_number BETWEEN 1 AND 2),
    result jsonb NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (incident_id, batch_number)
);
