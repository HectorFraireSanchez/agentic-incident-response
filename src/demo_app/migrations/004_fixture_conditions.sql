ALTER TABLE demo_active_release
    ADD COLUMN IF NOT EXISTS activated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    ADD COLUMN IF NOT EXISTS fixture_fault text CHECK (fixture_fault IN ('unrelated', 'recovery'));

INSERT INTO demo_releases (revision, snapshot, previous_revision)
VALUES ('support-v4', 'current', 'support-v1') ON CONFLICT DO NOTHING;

CREATE OR REPLACE FUNCTION record_demo_activation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.revision IS DISTINCT FROM OLD.revision THEN
        NEW.activated_at := clock_timestamp();
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE TRIGGER demo_revision_activation
    BEFORE UPDATE OF revision ON demo_active_release
    FOR EACH ROW EXECUTE FUNCTION record_demo_activation();
