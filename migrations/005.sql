CREATE TABLE IF NOT EXISTS evaluation_allowances (
 project uuid REFERENCES projects ON DELETE CASCADE, period date,
 population text CHECK(population IN ('random','suspicious')),
 allowance integer NOT NULL CHECK(allowance>=0), used integer NOT NULL DEFAULT 0 CHECK(used>=0 AND used<=allowance),
 PRIMARY KEY(project,period,population)
);
CREATE TABLE IF NOT EXISTS evaluation_samples (
 project uuid, run uuid, population text, period date NOT NULL, requested integer NOT NULL,
 judge text NOT NULL, results jsonb NOT NULL, created timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(project,run,population),
 FOREIGN KEY(project,run) REFERENCES evaluation_runs ON DELETE CASCADE,
 FOREIGN KEY(project,period,population) REFERENCES evaluation_allowances
);
