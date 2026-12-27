ALTER TABLE project_members
  DROP CONSTRAINT IF EXISTS project_members_role_check,
  DROP CONSTRAINT IF EXISTS project_members_check,
  ADD CONSTRAINT project_members_role_check CHECK(role IN ('viewer','developer','team_admin')),
  ADD CONSTRAINT project_members_check CHECK((role <> 'viewer') = (triage_digest IS NOT NULL));

ALTER TABLE project_audit
  DROP CONSTRAINT IF EXISTS project_audit_member_role_check,
  DROP CONSTRAINT IF EXISTS project_audit_check,
  ADD CONSTRAINT project_audit_member_role_check CHECK(member_role IN ('viewer','developer','team_admin')),
  ADD CONSTRAINT project_audit_check CHECK(
    (action='incident.triaged' AND member_role IS NULL AND revision IS NOT NULL AND revision>0)
    OR (action<>'incident.triaged' AND member_role IS NOT NULL AND revision IS NULL
        AND (member_role<>'team_admin' OR actor_id IS NULL)));

CREATE TABLE IF NOT EXISTS login_windows (
    source text PRIMARY KEY,
    expires timestamptz NOT NULL,
    attempts integer NOT NULL CHECK(attempts BETWEEN 0 AND 20)
);
CREATE INDEX IF NOT EXISTS login_expiry ON login_windows(expires);
