CREATE TABLE IF NOT EXISTS incidents (
    incident_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    occurrence text NOT NULL UNIQUE,
    served_revision text NOT NULL,
    status text NOT NULL DEFAULT 'investigating',
    probe_results jsonb NOT NULL,
    opened_at timestamptz NOT NULL DEFAULT now()
);
