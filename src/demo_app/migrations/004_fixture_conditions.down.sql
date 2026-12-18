DROP TRIGGER demo_revision_activation ON demo_active_release;
DROP FUNCTION record_demo_activation();
UPDATE demo_active_release SET revision = 'support-v1' WHERE revision = 'support-v4';
DELETE FROM demo_releases WHERE revision = 'support-v4';
ALTER TABLE demo_active_release DROP COLUMN activated_at, DROP COLUMN fixture_fault;
