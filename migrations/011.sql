CREATE TABLE IF NOT EXISTS project_members (
    project uuid NOT NULL REFERENCES projects ON DELETE CASCADE,
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    username text UNIQUE NOT NULL CHECK (username ~ '^[a-z][a-z0-9_.-]{2,47}$' AND username <> 'demo'),
    role text NOT NULL CHECK (role IN ('viewer','developer')),
    salt bytea NOT NULL,
    verifier bytea NOT NULL,
    triage_digest text UNIQUE,
    created timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (project,id),
    CHECK ((role='developer') = (triage_digest IS NOT NULL))
);
