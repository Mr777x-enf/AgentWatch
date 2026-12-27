"""Named project logins. Triage keys are deliberately not administrator keys."""

import hashlib
import hmac
import secrets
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


def create(project: UUID, username: str, role: str) -> dict:
    password = secrets.token_urlsafe(24)
    key = secrets.token_urlsafe(32) if role == "developer" else None
    salt = secrets.token_bytes(16)
    verifier = derive(password, salt)
    with storage.connect() as db:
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
        audit_storage.record(db, project, "member.created", row["id"], role=role)
        return {**row, "password": password, "triage_key": key}


def members(project: UUID) -> list[dict]:
    with storage.connect() as db:
        return db.execute(
            "SELECT id,username,role,created FROM project_members WHERE project=%s ORDER BY username",
            (project,),
        ).fetchall()


def revoke(project: UUID, member: UUID) -> bool:
    with storage.connect() as db:
        row = db.execute(
            "DELETE FROM project_members WHERE project=%s AND id=%s RETURNING role",
            (project, member),
        ).fetchone()
        if not row:
            return False
        audit_storage.record(db, project, "member.revoked", member, role=row["role"])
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
