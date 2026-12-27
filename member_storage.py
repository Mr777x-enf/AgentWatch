"""Named project logins. Triage keys are deliberately not administrator keys."""

import hashlib
import hmac
import secrets
from datetime import datetime
from uuid import UUID

import psycopg

import audit_storage
import storage


def derive(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000)


def authenticate(username: str, password: str) -> UUID | None:
    if username == "demo":
        return storage.identify(password, True)
    with storage.connect() as db:
        row = db.execute(
            "SELECT project,salt,verifier FROM project_members WHERE username=%s",
            (username,),
        ).fetchone()
    candidate = derive(password, row["salt"] if row else bytes(16))
    if row and hmac.compare_digest(candidate, row["verifier"]):
        return row["project"]
    return None


def reserve_login(peer: str) -> datetime | None:
    """Reserve before password hashing; concurrent workers share the same budget."""
    with storage.connect() as db:
        db.execute("DELETE FROM login_windows WHERE expires <= now()")
        row = db.execute(
            """INSERT INTO login_windows(source,expires,attempts)
            VALUES(%s,now()+interval '60 seconds',1)
            ON CONFLICT(source) DO UPDATE SET attempts=login_windows.attempts+1
            WHERE login_windows.attempts<20 RETURNING expires""",
            (storage.digest(peer),),
        ).fetchone()
        return row["expires"] if row else None


def refund_login(peer: str, expires: datetime) -> None:
    with storage.connect() as db:
        db.execute(
            """UPDATE login_windows SET attempts=attempts-1
            WHERE source=%s AND expires=%s AND attempts>0""",
            (storage.digest(peer), expires),
        )


def team_identity(key: str) -> tuple[UUID, UUID | None] | None:
    token = storage.digest(key)
    with storage.connect() as db:
        row = db.execute(
            """SELECT id AS project,NULL::uuid AS actor FROM projects WHERE admin_digest=%s
            UNION ALL SELECT project,id FROM project_members WHERE role='team_admin' AND triage_digest=%s""",
            (token, token),
        ).fetchone()
        return (row["project"], row["actor"]) if row else None


def check_actor(
    db: psycopg.Connection[dict], project: UUID, actor: UUID | None
) -> None:
    if (
        actor
        and not db.execute(
            """SELECT 1 FROM project_members
        WHERE project=%s AND id=%s AND role='team_admin' FOR SHARE""",
            (project, actor),
        ).fetchone()
    ):
        raise PermissionError


def create(project: UUID, username: str, role: str, actor: UUID | None = None) -> dict:
    if actor and role == "team_admin":
        raise PermissionError
    password = secrets.token_urlsafe(24)
    key = secrets.token_urlsafe(32) if role != "viewer" else None
    salt = secrets.token_bytes(16)
    verifier = derive(password, salt)
    with storage.connect() as db:
        check_actor(db, project, actor)
        row = db.execute(
            """INSERT INTO project_members(project,username,role,salt,verifier,triage_digest)
        VALUES (%s,%s,%s,%s,%s,%s) RETURNING id,username,role""",
            (
                project,
                username,
                role,
                salt,
                verifier,
                storage.digest(key) if key else None,
            ),
        ).fetchone()
        assert row
        audit_storage.record(
            db, project, "member.created", row["id"], role=role, actor=actor
        )
        return {
            **row,
            "password": password,
            "triage_key": key if role == "developer" else None,
            "team_key": key if role == "team_admin" else None,
        }


def members(project: UUID) -> list[dict]:
    with storage.connect() as db:
        return db.execute(
            "SELECT id,username,role,created FROM project_members WHERE project=%s ORDER BY username",
            (project,),
        ).fetchall()


def revoke(project: UUID, member: UUID, actor: UUID | None = None) -> bool:
    with storage.connect() as db:
        check_actor(db, project, actor)
        row = db.execute(
            """DELETE FROM project_members WHERE project=%s AND id=%s
            AND (%s OR role<>'team_admin') RETURNING role""",
            (project, member, actor is None),
        ).fetchone()
        if not row:
            return False
        audit_storage.record(
            db, project, "member.revoked", member, role=row["role"], actor=actor
        )
        return True


def triage_identity(
    db: psycopg.Connection[dict], key: str
) -> tuple[UUID, UUID | None] | None:
    token = storage.digest(key)
    row = db.execute(
        "SELECT id FROM projects WHERE admin_digest=%s", (token,)
    ).fetchone()
    if row:
        return row["id"], None
    row = db.execute(
        """SELECT project,id FROM project_members
        WHERE role='developer' AND triage_digest=%s FOR SHARE""",
        (token,),
    ).fetchone()
    return (row["project"], row["id"]) if row else None
