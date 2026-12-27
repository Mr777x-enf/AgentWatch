ALTER TABLE traces ADD COLUMN IF NOT EXISTS environment text NOT NULL DEFAULT 'unknown',
 ADD COLUMN IF NOT EXISTS release text NOT NULL DEFAULT 'unknown';
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS id uuid NOT NULL DEFAULT gen_random_uuid(),
 ADD COLUMN IF NOT EXISTS environment text NOT NULL DEFAULT 'unknown',
 ADD COLUMN IF NOT EXISTS operation text,
 ADD COLUMN IF NOT EXISTS rule text,
 ADD COLUMN IF NOT EXISTS first_seen timestamptz,
 ADD COLUMN IF NOT EXISTS last_seen timestamptz,
 ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT 'Open',
 ADD COLUMN IF NOT EXISTS owner text,
 ADD COLUMN IF NOT EXISTS revision bigint NOT NULL DEFAULT 1;
UPDATE incidents SET operation=split_part(fingerprint,':',1), rule=split_part(fingerprint,':',3) WHERE operation IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS incident_ids ON incidents(project,id);
CREATE TABLE IF NOT EXISTS incident_examples(
 project uuid, incident uuid, trace uuid, completeness smallint NOT NULL, received timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(project,incident,trace),
 FOREIGN KEY(project,incident) REFERENCES incidents(project,id) ON DELETE CASCADE,
 FOREIGN KEY(project,trace) REFERENCES traces(project,id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS examples_by_trace ON incident_examples(project,trace);
CREATE INDEX IF NOT EXISTS representative ON incident_examples(project,incident,completeness DESC,received DESC);
CREATE TABLE IF NOT EXISTS operation_totals(
 project uuid REFERENCES projects ON DELETE CASCADE, environment text, operation text, release text,
 admitted bigint NOT NULL DEFAULT 1, PRIMARY KEY(project,environment,operation,release)
);
CREATE TABLE IF NOT EXISTS incident_releases(
 project uuid, incident uuid, release text, affected bigint NOT NULL DEFAULT 1,
 PRIMARY KEY(project,incident,release),
 FOREIGN KEY(project,incident) REFERENCES incidents(project,id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS incident_history(
 project uuid, incident uuid, sequence bigint GENERATED ALWAYS AS IDENTITY,
 created timestamptz NOT NULL DEFAULT now(), event text NOT NULL, status text NOT NULL,
 owner text, release text, signature text,
 PRIMARY KEY(project,incident,sequence),
 FOREIGN KEY(project,incident) REFERENCES incidents(project,id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX IF NOT EXISTS investigation_once ON incident_history(project,incident,release,signature) WHERE signature IS NOT NULL;
