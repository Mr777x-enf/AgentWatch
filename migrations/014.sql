CREATE TABLE IF NOT EXISTS provider_trials (
 project uuid, run uuid, event uuid NOT NULL, judge text NOT NULL,
 cap integer NOT NULL CHECK(cap BETWEEN 1 AND 20000000),
 reserved integer NOT NULL CHECK(reserved BETWEEN 1 AND cap),
 state text NOT NULL CHECK(state IN ('running','completed','failed')),
 results jsonb, created timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(project,run), UNIQUE(project,event),
 FOREIGN KEY(project,run) REFERENCES evaluation_runs(project,id)
);
