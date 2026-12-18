ALTER TABLE incidents ADD COLUMN IF NOT EXISTS observed_deployment_at timestamptz;
