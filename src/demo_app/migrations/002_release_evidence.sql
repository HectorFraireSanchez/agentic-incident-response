ALTER TABLE demo_releases
ADD COLUMN IF NOT EXISTS previous_revision text REFERENCES demo_releases (revision);

UPDATE demo_releases
SET previous_revision = 'support-v1'
WHERE revision = 'support-v2' AND previous_revision IS NULL;

INSERT INTO demo_releases (revision, snapshot, previous_revision)
VALUES ('support-v3', 'current', 'support-v1')
ON CONFLICT (revision) DO NOTHING;
