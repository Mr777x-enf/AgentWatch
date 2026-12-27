CREATE TABLE IF NOT EXISTS projects(
 id uuid PRIMARY KEY, ingest text UNIQUE NOT NULL, viewer text UNIQUE NOT NULL, CHECK (ingest <> viewer)
);
CREATE TABLE IF NOT EXISTS traces(
 project uuid REFERENCES projects ON DELETE CASCADE, id uuid, received timestamptz NOT NULL DEFAULT now(),
 operation text NOT NULL, failed boolean NOT NULL, duration_us bigint NOT NULL, digest text NOT NULL, truncated boolean NOT NULL,
 PRIMARY KEY(project,id)
);
CREATE INDEX IF NOT EXISTS recent ON traces(project,received DESC);
CREATE TABLE IF NOT EXISTS spans(
 project uuid, trace uuid, position smallint, name text NOT NULL, elapsed_us bigint NOT NULL, metadata jsonb NOT NULL,
 PRIMARY KEY(project,trace,position), FOREIGN KEY(project,trace) REFERENCES traces ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS incidents(
 project uuid REFERENCES projects ON DELETE CASCADE, fingerprint text, occurrences bigint NOT NULL,
 PRIMARY KEY(project,fingerprint)
);

