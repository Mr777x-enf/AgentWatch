"""Commit a durable, non-retryable claim before exporting evidence."""

from uuid import UUID

from evaluation_storage import Missing
from judging import ProviderUnavailable
from live_provider import MODEL, Consent, authorize, check
from storage import connect


def execute(project: UUID, run: UUID, consent: Consent) -> dict:
    key = authorize(project, consent)
    params = (project, run, consent.case_id)
    with connect() as db:
        row = db.execute(
            """SELECT item FROM evaluation_runs, jsonb_array_elements(observations) item
        WHERE project=%s AND id=%s AND item->>'case_id'=%s""",
            params,
        ).fetchone()
        if not row or not row["item"].get("answer"):
            raise Missing
        obs = row["item"]
        excerpts = [
            r["excerpt"] for r in (obs.get("ranked") or [])[:5] if r.get("excerpt")
        ]
        if not excerpts:
            raise Missing
        claimed = db.execute(
            """INSERT INTO live_checks(project,run,case_id,model,cap_micros)
        VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING model""",
            (*params, MODEL, consent.cap_micros),
        ).fetchone()
        if not claimed:
            return receipt(project, run, consent.case_id)
    try:
        verdict, inputs, outputs = check(
            key, {"answer": obs["answer"], "excerpts": excerpts}
        )
    except ProviderUnavailable:
        return {"state": "unknown", "model": MODEL}
    with connect() as db:
        db.execute(
            """UPDATE live_checks SET verdict=%s,input_tokens=%s,output_tokens=%s
        WHERE project=%s AND run=%s AND case_id=%s""",
            (verdict, inputs, outputs, *params),
        )
    return receipt(project, run, consent.case_id)


def receipt(project: UUID, run: UUID, case_id: str) -> dict:
    with connect() as db:
        row = db.execute(
            """SELECT model,verdict,input_tokens,output_tokens,cap_micros FROM live_checks
        WHERE project=%s AND run=%s AND case_id=%s""",
            (project, run, case_id),
        ).fetchone()
        if not row:
            raise Missing
        return {"state": "completed" if row["verdict"] else "unknown", **row}
