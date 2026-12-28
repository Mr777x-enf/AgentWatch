"""Commit a durable, non-retryable claim before exporting evidence."""

import os
from typing import Any
from uuid import UUID

from pydantic import Field

from evaluation import StrictModel
from evaluation_storage import Conflict, Missing
from judging import ProviderUnavailable
from live_provider import MODEL, QUOTE, Consent, authorize, check, evidence
from storage import connect, digest


class BudgetExceeded(Exception):
    pass


class Reconciliation(StrictModel):
    verified: bool = Field(strict=True)
    amount_micros: int = Field(strict=True, ge=0, le=10**12)


def budget(db: Any, project: UUID) -> dict:
    raw = os.getenv("AGENTWATCH_LIVE_MONTHLY_MICROS", "")
    limit = (
        int(raw)
        if raw.isascii()
        and raw.isdecimal()
        and len(raw) <= 12
        and os.getenv("AGENTWATCH_LIVE_PROJECT") == str(project)
        else 0
    )
    row = db.execute(
        """SELECT coalesce(sum(coalesce(verified_micros,
          (input_tokens::bigint*3+output_tokens::bigint*18+3)/4, %s)),0) AS used,
          count(*) FILTER(WHERE verified_micros IS NULL AND verdict IS NULL) AS pending
        FROM live_checks WHERE project=%s AND created >= date_trunc('month',now(),'UTC')""",
        (QUOTE, project),
    ).fetchone()
    return {"limit": limit, "used": int(row["used"]), "pending": row["pending"]}


def overview(project: UUID) -> dict:
    with connect() as db:
        return budget(db, project)


def actor_required() -> bool:
    return os.getenv("AGENTWATCH_REQUIRE_LIVE_ACTOR", "0").strip().lower() not in {
        "0",
        "false",
        "off",
    }


def bind_actor(db: Any, project: UUID, team_key: str | None) -> None:
    if actor_required() and not team_key:
        raise PermissionError
    actor = ""
    if team_key is not None:
        row = db.execute(
            """SELECT id FROM project_members WHERE project=%s AND role='team_admin'
            AND triage_digest=%s FOR SHARE""",
            (project, digest(team_key)),
        ).fetchone()
        if not row:
            raise PermissionError
        actor = str(row["id"])
    db.execute("SELECT set_config('agentwatch.live_actor',%s,true)", (actor,))


def reconcile(
    project: UUID,
    run: UUID,
    case_id: str,
    data: Reconciliation,
    team_key: str | None = None,
) -> dict:
    if not data.verified:
        raise PermissionError
    params = (project, run, case_id)
    with connect() as db:
        db.execute("SELECT id FROM projects WHERE id=%s FOR UPDATE", (project,))
        bind_actor(db, project, team_key)
        row = db.execute(
            """SELECT verdict,verified_micros,created <= now()-interval '10 minutes' AS stale
            FROM live_checks WHERE project=%s AND run=%s AND case_id=%s FOR UPDATE""",
            params,
        ).fetchone()
        if not row:
            raise Missing
        if (
            row["verdict"]
            or not row["stale"]
            or row["verified_micros"] not in (None, data.amount_micros)
        ):
            raise Conflict
        if row["verified_micros"] is None:
            db.execute(
                """UPDATE live_checks SET verified_micros=%s,verified_at=now()
                WHERE project=%s AND run=%s AND case_id=%s""",
                (data.amount_micros, *params),
            )
    return receipt(project, run, case_id)


def execute(
    project: UUID, run: UUID, consent: Consent, team_key: str | None = None
) -> dict:
    key = authorize(project, consent)
    params = (project, run, consent.case_id)
    with connect() as db:
        row = db.execute(
            """SELECT item FROM evaluation_runs, jsonb_array_elements(observations) item
        WHERE project=%s AND id=%s AND item->>'case_id'=%s""",
            params,
        ).fetchone()
        payload = evidence(row["item"]) if row else None
        if not payload:
            raise Missing
        db.execute("SELECT id FROM projects WHERE id=%s FOR UPDATE", (project,))
        bind_actor(db, project, team_key)
        claimed = db.execute(
            """INSERT INTO live_checks(project,run,case_id,model,cap_micros)
        VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING model""",
            (*params, MODEL, consent.cap_micros),
        ).fetchone()
        if not claimed:
            return receipt(project, run, consent.case_id)
        totals = budget(db, project)
        if totals["used"] > totals["limit"]:
            raise BudgetExceeded
    try:
        verdict, inputs, outputs = check(key, payload)
    except ProviderUnavailable:
        return {"state": "unknown", "model": MODEL}
    with connect() as db:
        db.execute(
            """UPDATE live_checks SET verdict=%s,input_tokens=%s,output_tokens=%s
        WHERE project=%s AND run=%s AND case_id=%s AND verified_micros IS NULL""",
            (verdict, inputs, outputs, *params),
        )
    return receipt(project, run, consent.case_id)


def receipt(project: UUID, run: UUID, case_id: str) -> dict:
    with connect() as db:
        row = db.execute(
            """SELECT model,verdict,input_tokens,output_tokens,cap_micros,verified_micros,verified_at,created FROM live_checks
        WHERE project=%s AND run=%s AND case_id=%s""",
            (project, run, case_id),
        ).fetchone()
        if not row:
            raise Missing
        state = (
            "reconciled"
            if row["verified_micros"] is not None
            else "completed"
            if row["verdict"]
            else "unknown"
        )
        return {"state": state, **row}


class ReceiptSearch(StrictModel):
    actor_id: UUID | None = None
    history: bool = Field(default=False, strict=True)
    query: str = Field(default="", max_length=64, pattern=r"^[a-zA-Z0-9_.-]*$")
    before: int | None = Field(default=None, strict=True, gt=0, le=2**63 - 1)


def search(project: UUID, filters: ReceiptSearch) -> dict:
    with connect() as db:
        rows = db.execute(
            """SELECT a.sequence,a.recorded,a.run,a.case_id,a.action,a.verdict,a.amount_micros,
          a.actor_id,a.actor_name,a.actor_kind,r.dataset,r.version,c.created,c.model,
          c.created <= now()-interval '10 minutes' AS stale
          FROM live_audit a JOIN live_checks c USING(project,run,case_id)
          JOIN evaluation_runs r ON r.project=a.project AND r.id=a.run
          WHERE a.project=%s AND a.sequence < %s
          AND (%s::uuid IS NULL OR a.actor_id=%s)
          AND (%s OR (a.action IN ('claimed','snapshot') AND c.verdict IS NULL AND c.verified_micros IS NULL))
          AND (strpos(lower(a.case_id),lower(%s))>0 OR strpos(a.run::text,lower(%s))>0)
          ORDER BY a.sequence DESC LIMIT 26""",
            (
                project,
                filters.before or 2**63 - 1,
                filters.actor_id,
                filters.actor_id,
                filters.history,
                filters.query,
                filters.query,
            ),
        ).fetchall()
        return {
            "items": rows[:25],
            "before": rows[24]["sequence"] if len(rows) > 25 else None,
        }
