CREATE TABLE IF NOT EXISTS live_checks (
 project uuid, run uuid, case_id text, model text NOT NULL,
 created timestamptz NOT NULL DEFAULT now(), cap_micros integer NOT NULL,
 verdict text CHECK(verdict IN ('supported','unsupported','uncertain')),
 input_tokens integer, output_tokens integer,
 PRIMARY KEY(project,run,case_id),
 FOREIGN KEY(project,run) REFERENCES evaluation_runs(project,id)
);
