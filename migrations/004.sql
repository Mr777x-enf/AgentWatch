CREATE TABLE IF NOT EXISTS datasets (
 project uuid REFERENCES projects ON DELETE CASCADE, id uuid, name text NOT NULL,
 PRIMARY KEY(project,id), UNIQUE(project,name)
);
CREATE TABLE IF NOT EXISTS dataset_versions (
 project uuid, dataset uuid, version integer CHECK(version>0),
 cases jsonb NOT NULL, created timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(project,dataset,version),
 FOREIGN KEY(project,dataset) REFERENCES datasets ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS evaluation_runs (
 project uuid, id uuid, dataset uuid NOT NULL, version integer NOT NULL,
 label text NOT NULL, evaluator text NOT NULL, observations jsonb NOT NULL,
 report jsonb NOT NULL, created timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(project,id),
 FOREIGN KEY(project,dataset,version) REFERENCES dataset_versions ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS runs_by_version ON evaluation_runs(project,dataset,version,created DESC);
CREATE TABLE IF NOT EXISTS evaluation_reviews (
 project uuid, run uuid, case_id text, verdict text NOT NULL CHECK(verdict IN ('correct','incorrect','uncertain')),
 created timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(project,run,case_id),
 FOREIGN KEY(project,run) REFERENCES evaluation_runs ON DELETE CASCADE
);
