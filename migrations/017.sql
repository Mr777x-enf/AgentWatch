CREATE TABLE IF NOT EXISTS live_audit (
 project uuid NOT NULL, run uuid NOT NULL, case_id text NOT NULL,
 sequence bigint GENERATED ALWAYS AS IDENTITY,
 recorded timestamptz NOT NULL DEFAULT clock_timestamp(),
 action text NOT NULL CHECK(action IN ('claimed','completed','reconciled','snapshot')),
 amount_micros bigint, verdict text,
 PRIMARY KEY(project,sequence), UNIQUE(project,run,case_id,action),
 FOREIGN KEY(project,run,case_id) REFERENCES live_checks(project,run,case_id)
);
CREATE OR REPLACE TRIGGER immutable_live_audit BEFORE UPDATE OR DELETE OR TRUNCATE
ON live_audit FOR EACH STATEMENT EXECUTE FUNCTION protect_project_audit();

CREATE OR REPLACE FUNCTION record_live_event() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='INSERT' THEN
   INSERT INTO live_audit(project,run,case_id,action,amount_micros)
   VALUES(NEW.project,NEW.run,NEW.case_id,'claimed',NEW.cap_micros);
 ELSIF OLD.verified_micros IS NULL AND NEW.verified_micros IS NOT NULL THEN
   INSERT INTO live_audit(project,run,case_id,action,amount_micros)
   VALUES(NEW.project,NEW.run,NEW.case_id,'reconciled',NEW.verified_micros);
 ELSIF OLD.verdict IS NULL AND NEW.verdict IS NOT NULL THEN
   INSERT INTO live_audit(project,run,case_id,action,verdict)
   VALUES(NEW.project,NEW.run,NEW.case_id,'completed',NEW.verdict);
 END IF;
 RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER log_live_event AFTER INSERT OR UPDATE OF verified_micros,verdict
ON live_checks FOR EACH ROW EXECUTE FUNCTION record_live_event();
INSERT INTO live_audit(project,run,case_id,action,amount_micros,verdict)
SELECT c.project,c.run,c.case_id,'snapshot',c.verified_micros,c.verdict FROM live_checks c
WHERE NOT EXISTS (SELECT 1 FROM live_audit a WHERE (a.project,a.run,a.case_id)=(c.project,c.run,c.case_id))
ORDER BY c.created ON CONFLICT DO NOTHING;
