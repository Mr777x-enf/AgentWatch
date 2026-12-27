CREATE TABLE IF NOT EXISTS billing_members (
 project uuid REFERENCES projects, id uuid DEFAULT gen_random_uuid(), digest text UNIQUE NOT NULL,
 role text NOT NULL CHECK(role IN ('admin','developer','viewer')), PRIMARY KEY(project,id)
);
CREATE TABLE IF NOT EXISTS credit_events (
 project uuid REFERENCES projects, id uuid NOT NULL, kind text NOT NULL CHECK(kind IN ('invoice','hold','close')),
 cycle integer NOT NULL, prior_delta integer NOT NULL, current_delta integer NOT NULL,
 outcome text NOT NULL, amount integer NOT NULL CHECK(amount BETWEEN 0 AND 20000000),
 recorded timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(project,id,kind)
);
CREATE UNIQUE INDEX IF NOT EXISTS monthly_invoice ON credit_events(project,cycle) WHERE kind='invoice';
CREATE OR REPLACE FUNCTION immutable_credit() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'immutable credit history'; END $$;
CREATE OR REPLACE TRIGGER immutable_credit BEFORE UPDATE OR DELETE ON credit_events
 FOR EACH ROW EXECUTE FUNCTION immutable_credit();
