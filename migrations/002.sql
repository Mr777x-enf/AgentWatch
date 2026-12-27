ALTER TABLE traces ADD COLUMN IF NOT EXISTS reasons text[] NOT NULL DEFAULT '{}';
ALTER TABLE projects ADD COLUMN IF NOT EXISTS trace_limit bigint NOT NULL DEFAULT 100000 CHECK(trace_limit>=0),
 ADD COLUMN IF NOT EXISTS span_limit bigint NOT NULL DEFAULT 1000000 CHECK(span_limit>=0),
 ADD COLUMN IF NOT EXISTS byte_limit bigint NOT NULL DEFAULT 5000000000 CHECK(byte_limit>=0),
 ADD COLUMN IF NOT EXISTS retention_days integer NOT NULL DEFAULT 30 CHECK(retention_days BETWEEN 1 AND 365),
 ADD COLUMN IF NOT EXISTS admin_digest text UNIQUE;
CREATE TABLE IF NOT EXISTS usage_month(
 project uuid REFERENCES projects ON DELETE CASCADE, period date,
 traces bigint NOT NULL DEFAULT 0, spans bigint NOT NULL DEFAULT 0, bytes bigint NOT NULL DEFAULT 0,
 rejected bigint NOT NULL DEFAULT 0, priority_count bigint NOT NULL DEFAULT 0,
 PRIMARY KEY(project,period));
CREATE TABLE IF NOT EXISTS metric_batches(
 project uuid REFERENCES projects ON DELETE CASCADE, id uuid, received timestamptz NOT NULL DEFAULT now(),
 requests bigint NOT NULL, failures bigint NOT NULL, buckets bigint[] NOT NULL,
 PRIMARY KEY(project,id));
CREATE INDEX IF NOT EXISTS metric_time ON metric_batches(project,received);
CREATE TABLE IF NOT EXISTS policies(
 project uuid REFERENCES projects ON DELETE CASCADE, version integer, sampling jsonb NOT NULL,
 created timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(project,version));
