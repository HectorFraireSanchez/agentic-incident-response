UPDATE demo_active_release SET revision = 'support-v1' WHERE revision = 'support-v3';
DELETE FROM demo_releases WHERE revision = 'support-v3';
ALTER TABLE demo_releases DROP COLUMN previous_revision;
