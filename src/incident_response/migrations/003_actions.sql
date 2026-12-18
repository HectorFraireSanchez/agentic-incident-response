CREATE TABLE IF NOT EXISTS incident_actions (
    action_id text PRIMARY KEY,
    proposal_id bigint NOT NULL UNIQUE REFERENCES incident_proposals (proposal_id),
    receipt jsonb
);
