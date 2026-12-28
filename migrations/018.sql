ALTER TABLE live_audit ADD COLUMN IF NOT EXISTS actor_id uuid;
ALTER TABLE live_audit ADD COLUMN IF NOT EXISTS actor_name text;
ALTER TABLE live_audit ADD COLUMN IF NOT EXISTS actor_kind text
 CHECK(actor_kind IN ('shared','named','system'));

CREATE OR REPLACE FUNCTION attribute_live_event() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.action IN ('claimed','reconciled') THEN
   NEW.actor_id := nullif(current_setting('agentwatch.live_actor',true),'')::uuid;
   IF NEW.actor_id IS NULL THEN
     NEW.actor_kind := 'shared';
   ELSE
     SELECT username INTO STRICT NEW.actor_name FROM project_members
       WHERE project=NEW.project AND id=NEW.actor_id AND role='team_admin' FOR SHARE;
     NEW.actor_kind := 'named';
   END IF;
 ELSIF NEW.action='completed' THEN
   NEW.actor_kind := 'system';
 END IF;
 RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER assign_live_actor BEFORE INSERT ON live_audit
 FOR EACH ROW EXECUTE FUNCTION attribute_live_event();
