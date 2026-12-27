"""Project-serialized sandbox accounting. All amounts are micro-USD."""

import secrets
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import storage

GRANT = 10_000_000


class Conflict(Exception):
    pass


def month() -> int:
    now = datetime.now(UTC)
    return now.year * 12 + now.month - 1


def identity(token: str) -> tuple[UUID, str] | None:
    digest = storage.digest(token)
    with storage.connect() as db:
        row = db.execute(
            "SELECT id AS project,'owner' AS role FROM projects WHERE admin_digest=%s UNION ALL SELECT project,role FROM billing_members WHERE digest=%s",
            (digest, digest),
        ).fetchone()
        return (row["project"], row["role"]) if row else None


def invite(project: UUID, role: str) -> dict:
    token = secrets.token_urlsafe(32)
    with storage.connect() as db:
        row = db.execute(
            "INSERT INTO billing_members(project,digest,role) VALUES(%s,%s,%s) RETURNING id",
            (project, storage.digest(token), role),
        ).fetchone()
        assert row
        return {"id": row["id"], "token": token}


def revoke(project: UUID, member: UUID) -> bool:
    with storage.connect() as db:
        return (
            db.execute(
                "DELETE FROM billing_members WHERE project=%s AND id=%s",
                (project, member),
            ).rowcount
            == 1
        )


def balances(db: Any, project: UUID, cycle: int) -> tuple[int, int]:
    row = db.execute(
        """SELECT COALESCE(sum(CASE WHEN cycle=%s THEN current_delta ELSE prior_delta END),0) AS prior,
    COALESCE(sum(current_delta) FILTER(WHERE cycle=%s),0) AS fresh
    FROM credit_events WHERE project=%s AND cycle BETWEEN %s AND %s""",
        (cycle - 1, cycle, project, cycle - 1, cycle),
    ).fetchone()
    return row["prior"], row["fresh"]


def post(project: UUID, event: UUID, kind: str, amount: int, outcome: str) -> dict:
    with storage.connect() as db:
        db.execute("SELECT id FROM projects WHERE id=%s FOR UPDATE", (project,))
        if db.execute(
            "SELECT 1 FROM provider_trials WHERE project=%s AND event=%s",
            (project, event),
        ).fetchone():
            raise Conflict
        return post_locked(db, project, event, kind, amount, outcome)


def post_locked(
    db: Any, project: UUID, event: UUID, kind: str, amount: int, outcome: str
) -> dict:
    """Caller holds the project row lock through commit."""
    cycle = month()
    rows = {
        r["kind"]: r
        for r in db.execute(
            "SELECT * FROM credit_events WHERE project=%s AND id=%s",
            (project, event),
        )
    }
    if kind in rows:
        old = rows[kind]
        if (old["amount"], old["outcome"]) != (amount, outcome):
            raise Conflict
        return old
    if kind == "invoice":
        if (
            rows
            or amount != GRANT
            or db.execute(
                "SELECT 1 FROM credit_events WHERE project=%s AND kind='invoice' AND cycle=%s",
                (project, cycle),
            ).fetchone()
        ):
            raise Conflict
        prior, fresh = 0, GRANT
    elif kind == "hold":
        available, new = balances(db, project, cycle)
        if rows or not 0 < amount <= available + new:
            raise Conflict
        prior = -min(available, amount)
        fresh = -amount - prior
    elif kind == "close":
        hold = rows.get("hold")
        if not hold or not 0 <= amount <= hold["amount"]:
            raise Conflict
        # Return unused newest funds first to their ORIGINAL vintage.
        cycle = hold["cycle"]
        unused = hold["amount"] - amount
        fresh = min(unused, -hold["current_delta"])
        prior = unused - fresh
    else:
        raise Conflict
    result = db.execute(
        "INSERT INTO credit_events(project,id,kind,cycle,prior_delta,current_delta,outcome,amount) VALUES(%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (project, event, kind, cycle, prior, fresh, outcome, amount),
    ).fetchone()
    assert result
    return result


def summary(project: UUID) -> dict:
    with storage.connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        cycle = month()
        prior, fresh = balances(db, project, cycle)
        invoices = db.execute(
            "SELECT id,cycle,recorded,amount AS credit_micros,30000000 AS total_micros FROM credit_events WHERE project=%s AND kind='invoice' ORDER BY cycle DESC",
            (project,),
        ).fetchall()
        usage = db.execute(
            """SELECT coalesce(sum(amount) FILTER(WHERE kind='close'),0) AS spent_micros,
        coalesce(sum(amount) FILTER(WHERE kind='hold' AND NOT EXISTS(SELECT 1 FROM credit_events c WHERE c.project=e.project AND c.id=e.id AND c.kind='close')),0) AS held_micros FROM credit_events e WHERE project=%s""",
            (project,),
        ).fetchone()
        return {
            "plan": "sandbox-pro"
            if invoices and invoices[0]["cycle"] == cycle
            else "free",
            "available_micros": prior + fresh,
            "expiring_micros": prior,
            "invoices": invoices,
            "members": db.execute(
                "SELECT id,role FROM billing_members WHERE project=%s", (project,)
            ).fetchall(),
            **usage,
        }
