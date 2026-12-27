"""Durable, project-scoped approval and lease transitions for zero-cost fixture jobs."""

from random import uniform
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from fix_fixture import GENERATOR, verified
from incident_storage import log_event
from storage import connect

ACTIVE = ("queued", "running", "retrying")
ATTEMPTS = 3


class Denied(Exception):
    """Evidence changed, state conflict or missing permission."""


class Missing(Exception):
    """Outside the authenticated project or nonexistent."""


def bind_fixture(project: UUID, trace: UUID) -> None:
    """Only the demo seeder may bind its own known fixture trace."""
    with connect() as db:
        db.execute(
            """INSERT INTO fixture_sources(project,incident,trace)
            SELECT e.project,e.incident,e.trace FROM incident_examples e JOIN incidents i
            ON (i.project,i.id)=(e.project,e.incident)
            WHERE e.project=%s AND e.trace=%s AND i.operation='login'
            AND i.environment='test' AND i.rule IN ('Empty retrieval','Index mismatch')""",
            (project, trace),
        )


def source(db, project, incident, lock=False):
    query = """SELECT i.id,i.status,i.owner,i.revision,i.occurrences,i.rule,f.trace
       FROM incidents i JOIN fixture_sources f ON (i.project,i.id)=(f.project,f.incident)
       WHERE i.project=%s AND i.id=%s AND EXISTS (
        SELECT 1 FROM spans s WHERE s.project=i.project AND s.trace=f.trace AND s.name='vector_search'
        AND s.metadata @> '{"requested":"v2","indexed":"v1","result_count":0}'::jsonb)"""
    return db.execute(
        query + (" FOR UPDATE OF i,f" if lock else ""), (project, incident)
    ).fetchone()


def current(row, job) -> bool:
    return bool(
        row
        and row["status"] not in ("Resolved", "Ignored")
        and all(row[k] == job[k] for k in ("trace", "revision", "occurrences"))
        and job["generator"] == GENERATOR
    )


def plan(project, incident):
    with connect() as db:
        row = source(db, project, incident)
        if not row:
            raise Missing
        latest = db.execute(
            "SELECT id FROM fix_jobs WHERE project=%s AND incident=%s ORDER BY approved DESC LIMIT 1",
            (project, incident),
        ).fetchone()
        return {
            **row,
            "generator": GENERATOR,
            "repository": "sample",
            "commit": "v2",
            "estimate_micros": 0,
            "latest": latest["id"] if latest else None,
        }


def approve(project, incident, approval):
    with connect() as db:
        row = source(db, project, incident, True)
        if not row:
            raise Missing
        old = db.execute(
            "SELECT * FROM fix_jobs WHERE project=%s AND id=%s", (project, approval.id)
        ).fetchone()
        if old:
            if old["incident"] != incident or any(
                old[k] != getattr(approval, k)
                for k in ("trace", "revision", "occurrences", "generator", "cap_micros")
            ):
                raise Denied
            return old["id"]
        if (
            not current(row, approval.model_dump())
            or approval.cap_micros != 0
            or not approval.approved
            or not approval.allow_fixture
        ):
            raise Denied
        if not db.execute(
            """INSERT INTO fix_jobs(project,id,incident,trace,revision,occurrences,generator,cap_micros)
              VALUES(%s,%s,%s,%s,%s,%s,%s,0) ON CONFLICT DO NOTHING""",
            (
                project,
                approval.id,
                incident,
                row["trace"],
                row["revision"],
                row["occurrences"],
                GENERATOR,
            ),
        ).rowcount:
            raise Denied
        log_event(db, project, row, "Approved offline fixture job " + str(approval.id))
        return approval.id


def get_job(project, job_id):
    with connect() as db:
        job = db.execute(
            "SELECT * FROM fix_jobs WHERE project=%s AND id=%s", (project, job_id)
        ).fetchone()
        if not job:
            raise Missing
        job["current"] = current(source(db, project, job["incident"]), job)
        for field in ("lease", "deadline", "project"):
            job.pop(field)
        return job


def claim():
    with connect() as db:
        job = db.execute("""SELECT * FROM fix_jobs WHERE (status IN ('queued','retrying') AND scheduled<=now())
             OR (status='running' AND deadline<now()) ORDER BY scheduled LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
        if not job:
            return None
        key = (job["project"], job["id"])
        if job["attempts"] >= ATTEMPTS or not current(
            source(db, job["project"], job["incident"]), job
        ):
            db.execute(
                "UPDATE fix_jobs SET status='expired',reason='Lease exhausted or stale evidence',finished=now(),lease=NULL,deadline=NULL WHERE project=%s AND id=%s",
                key,
            )
            return None
        return db.execute(
            """UPDATE fix_jobs SET status='running',started=now(),lease=%s,
            deadline=now()+interval '30 seconds',attempts=attempts+1,reason=NULL
            WHERE project=%s AND id=%s RETURNING *""",
            (uuid4(), *key),
        ).fetchone()


def finish(job, report=None, transient=False):
    with connect() as db:
        project = job["project"]
        if not db.execute(
            "SELECT 1 FROM fix_jobs WHERE project=%s AND id=%s AND status='running' AND lease=%s FOR UPDATE",
            (project, job["id"], job["lease"]),
        ).fetchone():
            return
        row = source(db, project, job["incident"], True)
        status, reason = "completed", None
        if not current(row, job):
            status, reason = "expired", "Evidence changed or expired"
        elif transient and job["attempts"] < ATTEMPTS:
            status, reason = "retrying", "Temporary runner failure"
        elif not verified(report):
            status, reason = "failed", "Incomplete or unsafe verification"
        delay = 2 ** job["attempts"] + uniform(0, 1)
        updated = db.execute(
            """UPDATE fix_jobs SET status=%s,reason=%s,report=%s,actual_micros=0,
            lease=NULL,deadline=NULL,scheduled=now()+%s*interval '1 second',
            finished=CASE WHEN %s THEN NULL ELSE now() END
            WHERE project=%s AND id=%s AND status='running' AND lease=%s AND deadline>=clock_timestamp()""",
            (
                status,
                reason,
                Jsonb(report) if status == "completed" else None,
                delay,
                status == "retrying",
                project,
                job["id"],
                job["lease"],
            ),
        )
        if updated.rowcount and row:
            log_event(db, project, row, "Offline fixture job " + status)


def decide(project, job_id, action):
    with connect() as db:
        job = db.execute(
            "SELECT * FROM fix_jobs WHERE project=%s AND id=%s FOR UPDATE",
            (project, job_id),
        ).fetchone()
        if not job:
            raise Missing
        row = source(db, project, job["incident"], True)
        if action == "cancel":
            if job["status"] not in ACTIVE:
                raise Denied
            db.execute(
                "UPDATE fix_jobs SET status='cancelled',finished=now(),lease=NULL,deadline=NULL,actual_micros=0 WHERE project=%s AND id=%s",
                (project, job_id),
            )
        else:
            if job["status"] != "completed" or job["decision"] is not None:
                raise Denied
            if action == "draft" and (
                not current(row, job) or not verified(job["report"])
            ):
                raise Denied
            db.execute(
                "UPDATE fix_jobs SET decision=%s,decided=now() WHERE project=%s AND id=%s",
                (action, project, job_id),
            )
        if row:
            log_event(db, project, row, "Fixture decision: " + action)
