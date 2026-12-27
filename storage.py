"""Project-scoped persistence; connections commit on successful exit."""

import hashlib
import json
import os
import uuid
from calendar import monthrange
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agentwatch.policy import adaptive_rate
from incident_storage import record_incidents
from monitoring import DEFAULT_THRESHOLDS, groups, headroom, refusal


def connect():
    return psycopg.connect(
        os.environ["DATABASE_URL"], connect_timeout=3, row_factory=dict_row
    )


def check_readiness() -> None:
    """Resolve critical schema dependencies without reading tenant rows."""
    with connect() as db:
        db.execute("SET LOCAL statement_timeout = '2s'")
        db.execute("SELECT project,username,triage_digest FROM project_members LIMIT 0")
        db.execute("SELECT project,actor_id,revision FROM project_audit LIMIT 0")
        db.execute("SELECT source,expires,attempts FROM login_windows LIMIT 0")
        if not db.execute(
            "SELECT salt FROM viewer_settings WHERE singleton"
        ).fetchone():
            raise psycopg.OperationalError("viewer settings unavailable")
        db.execute("""
            SELECT projects.id, traces.release, spans.metadata, incidents.fingerprint,
                   evaluation_runs.project, fix_jobs.lease, credit_events.current_delta,
                   billing_members.role
            FROM projects, traces, spans, incidents, evaluation_runs, fix_jobs,
                 credit_events, billing_members
            LIMIT 0
        """)


def migrate():
    with connect() as db:
        for path in sorted(Path("migrations").glob("*.sql")):
            db.execute(path.read_text())


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def verifier(password: str, db: psycopg.Connection[dict] | None = None) -> str:
    if db is None:
        with connect() as connection:
            return verifier(password, connection)
    settings = db.execute("SELECT salt FROM viewer_settings WHERE singleton").fetchone()
    if not settings:
        raise psycopg.OperationalError("viewer settings unavailable")
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), settings["salt"].bytes, 600000
    ).hex()


def rotate_viewer(admin: str, password: str) -> bool:
    """Reset only the project authenticated by this admin key."""
    if (
        not admin
        or len(password) < 12
        or not password.isascii()
        or not password.isprintable()
        or admin == password
    ):
        raise ValueError("invalid viewer password")
    with connect() as db:
        project = db.execute(
            "SELECT id, ingest FROM projects WHERE admin_digest=%s FOR UPDATE",
            (digest(admin),),
        ).fetchone()
        if not project:
            return False
        if digest(password) == project["ingest"]:
            raise ValueError("separate credentials required")
        db.execute(
            "UPDATE projects SET viewer=%s WHERE id=%s",
            (verifier(password, db), project["id"]),
        )
        return True


def provision(key, read, admin=None):
    if key == read or (admin is not None and admin in (key, read)):
        raise ValueError("separate credentials required")
    with connect() as db:
        db.execute(
            "INSERT INTO projects(id,ingest,viewer,admin_digest) VALUES (%s,%s,%s,%s)",
            (
                uuid.uuid4(),
                digest(key),
                verifier(read, db),
                digest(admin) if admin else None,
            ),
        )


def identify(key, viewer=False):
    with connect() as db:
        row = db.execute(
            "SELECT id FROM projects WHERE viewer=%s"
            if viewer
            else "SELECT id FROM projects WHERE ingest=%s",
            (verifier(key, db) if viewer else digest(key),),
        ).fetchone()
        return row["id"] if row else None


def save(project, event, findings, size: int):
    signature = digest(json.dumps(event, sort_keys=True))
    tid = event["id"]
    with connect() as db:
        limits = db.execute(
            "SELECT * FROM projects WHERE id=%s FOR UPDATE", (project,)
        ).fetchone()
        if not limits:
            raise ValueError("unknown project")
        existing = db.execute(
            "SELECT digest FROM traces WHERE project=%s AND id=%s", (project, tid)
        ).fetchone()
        if existing:
            return "duplicate" if existing["digest"] == signature else "conflict"
        period = datetime.now(UTC).date().replace(day=1)
        db.execute(
            "INSERT INTO usage_month(project,period) VALUES(%s,%s) ON CONFLICT DO NOTHING",
            (project, period),
        )
        usage = db.execute(
            "SELECT * FROM usage_month WHERE project=%s AND period=%s",
            (project, period),
        ).fetchone()
        assert usage
        count = len(event["spans"])
        fingerprints = groups(event, findings)
        seen = set()
        if fingerprints:
            seen = {
                row["fingerprint"]
                for row in db.execute(
                    "SELECT fingerprint FROM group_coverage WHERE project=%s AND period=%s AND admitted>0 AND fingerprint=ANY(%s)",
                    (project, period, fingerprints),
                )
            }
        reason = refusal(usage, limits, count, size, bool(set(fingerprints) - seen))
        for fingerprint in fingerprints:
            db.execute(
                """INSERT INTO group_coverage(project,period,fingerprint,admitted,refused)
                        VALUES(%s,%s,%s,%s,%s) ON CONFLICT(project,period,fingerprint)
                        DO UPDATE SET admitted=group_coverage.admitted+excluded.admitted,
                                      refused=group_coverage.refused+excluded.refused""",
                (
                    project,
                    period,
                    fingerprint,
                    int(reason is None),
                    int(reason is not None),
                ),
            )
        if reason:
            db.execute(
                "UPDATE usage_month SET rejected=rejected+1,reserved_refusals=reserved_refusals+%s WHERE project=%s AND period=%s",
                (int(reason == "reserve"), project, period),
            )
            return "quota"
        reasons = event.get("reasons", [])
        db.execute(
            "UPDATE usage_month SET traces=traces+1,spans=spans+%s,bytes=bytes+%s,priority_count=priority_count+%s WHERE project=%s AND period=%s",
            (count, size, int(bool(set(reasons) - {"random"})), project, period),
        )
        db.execute(
            "INSERT INTO traces(project,id,operation,failed,duration_us,digest,truncated,reasons,environment,release) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                project,
                tid,
                event["operation"],
                event["failed"],
                event["duration_us"],
                signature,
                event.get("truncated", False),
                reasons,
                event.get("environment", "unknown"),
                event.get("release", "unknown"),
            ),
        )
        for i, s in enumerate(event["spans"]):
            db.execute(
                "INSERT INTO spans VALUES (%s,%s,%s,%s,%s,%s)",
                (project, tid, i, s["name"], s["elapsed_us"], Jsonb(s)),
            )
        record_incidents(db, project, event, fingerprints)
    return "created"


def recent_traces(project: uuid.UUID) -> list[dict]:
    with connect() as db:
        return db.execute(
            """SELECT id, operation, failed, duration_us, received, environment, release
               FROM traces WHERE project=%s ORDER BY received DESC, id DESC LIMIT 100""",
            (project,),
        ).fetchall()


def explore(project, tid=None):
    with connect() as db:
        rows = db.execute(
            "SELECT id,operation,failed,duration_us,received FROM traces WHERE project=%s ORDER BY received DESC LIMIT 100",
            (project,),
        ).fetchall()
        tid = tid or (rows[0]["id"] if rows else None)
        chosen = db.execute(
            "SELECT id,operation,failed,duration_us,truncated,reasons,environment,release FROM traces WHERE project=%s AND id=%s",
            (project, tid),
        ).fetchone()
        spans = db.execute(
            "SELECT metadata FROM spans WHERE project=%s AND trace=%s ORDER BY position",
            (project, tid),
        ).fetchall()
        counts = db.execute(
            "SELECT fingerprint,occurrences FROM incidents WHERE project=%s", (project,)
        ).fetchall()
        return (
            rows,
            chosen,
            [s["metadata"] for s in spans],
            {r["fingerprint"]: r["occurrences"] for r in counts},
        )


def record_metrics(project, batch) -> str:
    with connect() as db:
        added = db.execute(
            "INSERT INTO metric_batches(project,id,requests,failures,buckets) VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (project, batch.id, batch.requests, batch.failures, batch.buckets),
        )
        if added.rowcount:
            return "created"
        old = db.execute(
            "SELECT requests,failures,buckets FROM metric_batches WHERE project=%s AND id=%s",
            (project, batch.id),
        ).fetchone()
        return "duplicate" if old == batch.model_dump(exclude={"id"}) else "conflict"


def overview(project) -> dict:
    now = datetime.now(UTC)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        usage = db.execute(
            """SELECT trace_limit,span_limit,byte_limit,retention_days,
         coalesce(traces,0) AS traces,coalesce(spans,0) AS spans,coalesce(bytes,0) AS bytes,
         coalesce(reserved_refusals,0) AS reserved_refusals,coalesce(rejected,0) AS rejected,coalesce(priority_count,0) AS priority_count
         FROM projects LEFT JOIN usage_month ON project=id AND period=%s WHERE id=%s""",
            (start.date(), project),
        ).fetchone()
        assert usage
        totals = db.execute(
            """SELECT coalesce(sum(requests),0)::bigint AS requests,coalesce(sum(failures),0)::bigint AS failures
        FROM metric_batches WHERE project=%s AND received>=%s""",
            (project, start),
        ).fetchone()
        assert totals
        histogram = db.execute(
            """SELECT i,sum(buckets[i])::bigint AS n FROM metric_batches CROSS JOIN generate_series(1,10) AS i WHERE project=%s AND received>=%s GROUP BY i ORDER BY i""",
            (project, start),
        ).fetchall()
        coverage = db.execute(
            "SELECT fingerprint,admitted,refused FROM group_coverage WHERE project=%s AND period=%s ORDER BY fingerprint",
            (project, start.date()),
        ).fetchall()
        policy = db.execute(
            "SELECT version,sampling,thresholds FROM policies WHERE project=%s ORDER BY version DESC LIMIT 1",
            (project,),
        ).fetchone() or {"version": 0, "sampling": {}, "thresholds": DEFAULT_THRESHOLDS}
    slots = min(
        usage["trace_limit"]
        - headroom(usage["trace_limit"], "traces")
        - usage["traces"],
        (usage["span_limit"] - headroom(usage["span_limit"], "spans") - usage["spans"])
        * max(1, usage["traces"])
        // max(1, usage["spans"]),
        (usage["byte_limit"] - headroom(usage["byte_limit"], "bytes") - usage["bytes"])
        * max(1, usage["traces"])
        // max(1, usage["bytes"]),
    )
    factor = (
        monthrange(now.year, now.month)[1]
        * 86400
        / max(1, (now - start).total_seconds())
        - 1
    )
    forecast = int(totals["requests"] * factor)
    priority = int(usage["priority_count"] * factor)
    return {
        **usage,
        **totals,
        **policy,
        "buckets": [r["n"] for r in histogram] or [0] * 10,
        "rate_cap": adaptive_rate(1, forecast, priority, slots),
        "forecast": forecast,
        "priority_forecast": min(priority, forecast),
        "coverage": coverage,
    }


def purge(project) -> int:
    with connect() as db:
        deleted = db.execute(
            "DELETE FROM traces t USING projects p WHERE t.project=p.id AND p.id=%s AND t.received<now()-make_interval(days=>p.retention_days)",
            (project,),
        )
        db.execute(
            "DELETE FROM metric_batches WHERE project=%s AND received<now()-interval '62 days'",
            (project,),
        )
        return deleted.rowcount


def configure(
    admin: str, sampling: dict, expected: int, thresholds: list[int] | None = None
) -> int | None:
    with connect() as db:
        row = db.execute(
            "SELECT id FROM projects WHERE admin_digest=%s FOR UPDATE", (digest(admin),)
        ).fetchone()
        if not row:
            return None
        project = row["id"]
        latest = db.execute(
            "SELECT coalesce(max(version),0) AS v FROM policies WHERE project=%s",
            (project,),
        ).fetchone()
        if not latest or latest["v"] != expected:
            return -1
        if thresholds is None:
            previous = db.execute(
                "SELECT thresholds FROM policies WHERE project=%s AND version=%s",
                (project, expected),
            ).fetchone()
            thresholds = previous["thresholds"] if previous else DEFAULT_THRESHOLDS
        db.execute(
            "INSERT INTO policies(project,version,sampling,thresholds) VALUES(%s,%s,%s,%s)",
            (project, expected + 1, Jsonb(sampling), thresholds),
        )
        return expected + 1


def history(project):
    with connect() as db:
        return db.execute(
            "SELECT version,created,sampling,thresholds FROM policies WHERE project=%s ORDER BY version DESC LIMIT 20",
            (project,),
        ).fetchall()
