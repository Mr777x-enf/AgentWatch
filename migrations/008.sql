CREATE TABLE IF NOT EXISTS fixture_sources (
 project uuid, incident uuid, trace uuid NOT NULL,
 PRIMARY KEY(project,incident),
 FOREIGN KEY(project,incident,trace) REFERENCES incident_examples(project,incident,trace) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS fix_jobs (
 project uuid, id uuid, incident uuid NOT NULL, trace uuid NOT NULL,
 revision bigint NOT NULL, occurrences bigint NOT NULL, generator text NOT NULL,
 cap_micros bigint NOT NULL CHECK(cap_micros=0),
 reserved_micros bigint NOT NULL DEFAULT 0 CHECK(reserved_micros=0),
 actual_micros bigint CHECK(actual_micros=0),
 status text NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','running','retrying','completed','failed','cancelled','expired')),
 attempts int NOT NULL DEFAULT 0, scheduled timestamptz NOT NULL DEFAULT now(),
 approved timestamptz NOT NULL DEFAULT now(), started timestamptz, finished timestamptz,
 lease uuid, deadline timestamptz, reason text, report jsonb,
 decision text CHECK(decision IN ('draft','decline')), decided timestamptz,
 PRIMARY KEY(project,id),
 FOREIGN KEY(project,incident) REFERENCES incidents(project,id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX IF NOT EXISTS fix_active ON fix_jobs(project,incident)
 WHERE status IN ('queued','running','retrying');
CREATE INDEX IF NOT EXISTS fix_queue ON fix_jobs(scheduled) WHERE status IN ('queued','running','retrying');
CREATE INDEX IF NOT EXISTS fix_history ON fix_jobs(project,incident,approved DESC);
