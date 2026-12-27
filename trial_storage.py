"""One explicitly approved sandbox trial per immutable run."""

from uuid import UUID, uuid4

from psycopg.types.json import Jsonb
from pydantic import Field

import billing_storage as ledger
from evaluation import StrictModel
from evaluation_storage import Conflict, Missing
from judging import NormalizedJudge, ProviderUnavailable, assess_cases
from storage import connect

UNIT_MICROS = 1000


class Approval(StrictModel):
    approved: bool = Field(strict=True)
    cap_micros: int = Field(strict=True, ge=1, le=20000000)


def recover_interrupted(project: UUID) -> int:
    """Release stale local holds once. Never infer the outcome of external work."""
    with connect() as db:
        db.execute("SELECT id FROM projects WHERE id=%s FOR UPDATE", (project,))
        rows = db.execute(
            """UPDATE provider_trials SET state='failed'
            WHERE project=%s AND state='running' AND judge='local/normalized-v1'
            AND created <= statement_timestamp() - interval '5 minutes'
            RETURNING event""",
            (project,),
        ).fetchall()
        for row in rows:
            ledger.post_locked(db, project, row["event"], "close", 0, "failed")
        return len(rows)


def status(project: UUID, run: UUID) -> dict | None:
    with connect() as db:
        return db.execute(
            "SELECT state, judge, reserved, cap, results FROM provider_trials WHERE project=%s AND run=%s",
            (project, run),
        ).fetchone()


def trial(project: UUID, run: UUID, approval: Approval) -> dict:
    if not approval.approved:
        raise PermissionError
    event = uuid4()
    judge = NormalizedJudge()
    with connect() as db:
        db.execute("SELECT id FROM projects WHERE id=%s FOR UPDATE", (project,))
        old = db.execute(
            "SELECT state, judge, reserved, cap, results FROM provider_trials WHERE project=%s AND run=%s",
            (project, run),
        ).fetchone()
        if old:
            if old["cap"] != approval.cap_micros:
                raise Conflict
            return old
        data = db.execute(
            """SELECT v.cases,r.observations FROM evaluation_runs r JOIN dataset_versions v
            ON (v.project,v.dataset,v.version)=(r.project,r.dataset,r.version)
            WHERE r.project=%s AND r.id=%s""",
            (project, run),
        ).fetchone()
        if not data:
            raise Missing
        ids = [o["case_id"] for o in data["observations"] if o.get("answer")]
        amount = len(ids) * UNIT_MICROS
        if not amount or amount > approval.cap_micros:
            raise ledger.Conflict
        ledger.post_locked(db, project, event, "hold", amount, "hold")
        db.execute(
            """INSERT INTO provider_trials(project,run,event,judge,cap,reserved,state)
            VALUES(%s,%s,%s,%s,%s,%s,'running')""",
            (project, run, event, judge.version, approval.cap_micros, amount),
        )
    # Never hold a database transaction across provider work.
    try:
        results = assess_cases(data, ids, judge)
    except ProviderUnavailable, ValueError:
        results = None
    state = "completed" if results is not None else "failed"
    with connect() as db:
        db.execute("SELECT id FROM projects WHERE id=%s FOR UPDATE", (project,))
        current = db.execute(
            """SELECT state,judge,reserved,cap,results FROM provider_trials
            WHERE project=%s AND run=%s AND event=%s""",
            (project, run, event),
        ).fetchone()
        if not current:
            raise Missing
        if current["state"] != "running":
            return current
        ledger.post_locked(
            db, project, event, "close", amount if results is not None else 0, state
        )
        row = db.execute(
            """UPDATE provider_trials SET state=%s,results=%s WHERE project=%s AND run=%s AND event=%s
            RETURNING state,judge,reserved,cap,results""",
            (
                state,
                Jsonb(results) if results is not None else None,
                project,
                run,
                event,
            ),
        ).fetchone()
        assert row
        return row
