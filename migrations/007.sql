ALTER TABLE incident_releases ADD COLUMN IF NOT EXISTS checkpoint_count bigint NOT NULL DEFAULT 0,
 ADD COLUMN IF NOT EXISTS previous_window integer NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS release_order ON operation_totals
 (project,environment,operation,((string_to_array(substr(release,2),'.'))::integer[]) DESC)
 WHERE release <> 'unknown';
