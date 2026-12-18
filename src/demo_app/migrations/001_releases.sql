CREATE TABLE IF NOT EXISTS demo_releases (
    revision text PRIMARY KEY,
    snapshot text NOT NULL
);

CREATE TABLE IF NOT EXISTS demo_active_release (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    revision text NOT NULL REFERENCES demo_releases (revision)
);

INSERT INTO demo_releases (revision, snapshot)
VALUES ('support-v1', 'current'), ('support-v2', 'stale')
ON CONFLICT (revision) DO NOTHING;

INSERT INTO demo_active_release (revision)
VALUES ('support-v1')
ON CONFLICT (singleton) DO NOTHING;
