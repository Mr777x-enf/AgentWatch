CREATE TABLE IF NOT EXISTS project_audit (
    project uuid NOT NULL REFERENCES projects,
    sequence bigint GENERATED ALWAYS AS IDENTITY,
    recorded timestamptz NOT NULL DEFAULT clock_timestamp(),
    action text NOT NULL CHECK(action IN ('member.created','member.revoked','incident.triaged')),
    actor_id uuid,
    target_id uuid NOT NULL,
    member_role text CHECK(member_role IN ('viewer','developer')),
    revision bigint,
    PRIMARY KEY(project,sequence),
    CHECK((action='incident.triaged' AND member_role IS NULL AND revision IS NOT NULL AND revision>0)
       OR (action<>'incident.triaged' AND member_role IS NOT NULL AND revision IS NULL AND actor_id IS NULL))
);
CREATE OR REPLACE FUNCTION protect_project_audit() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'audit events cannot be changed'; END $$;
CREATE OR REPLACE TRIGGER protect_project_audit BEFORE UPDATE OR DELETE OR TRUNCATE
ON project_audit FOR EACH STATEMENT EXECUTE FUNCTION protect_project_audit();
