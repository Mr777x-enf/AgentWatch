"""Credential-free event metadata. Writes share the caller's transaction."""

from uuid import UUID

import psycopg

import storage


def record(
    db: psycopg.Connection[dict],
    project: UUID,
    action: str,
    target: UUID,
    *,
    actor: UUID | None = None,
    role: str | None = None,
    revision: int | None = None,
) -> None:
    db.execute(
        """INSERT INTO project_audit(project,action,actor_id,target_id,member_role,revision)
           VALUES (%s,%s,%s,%s,%s,%s)""",
        (project, action, actor, target, role, revision),
    )


def recent(project: UUID) -> list[dict]:
    with storage.connect() as db:
        return db.execute(
            """SELECT recorded, action, actor_id, target_id, member_role, revision
               FROM project_audit WHERE project=%s ORDER BY sequence DESC LIMIT 100""",
            (project,),
        ).fetchall()
