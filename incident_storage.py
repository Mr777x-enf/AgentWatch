"""Incident queries share the ingestion transaction and project boundary."""

import json
from uuid import UUID

from incidents import advice, comparison, evidence, severity


def release_rows(db, project, incident):
    return db.execute(
        """SELECT t.release,t.admitted,coalesce(r.affected,0) AS affected
        FROM operation_totals t LEFT JOIN incident_releases r
          ON r.project=t.project AND r.release=t.release AND r.incident=%s
        WHERE t.project=%s AND t.environment=%s AND t.operation=%s ORDER BY t.release""",
        (incident["id"], project, incident["environment"], incident["operation"]),
    ).fetchall()


def log_event(db, project, incident, event, release=None, signature=None):
    db.execute(
        """INSERT INTO incident_history(project,incident,event,status,owner,release,signature)
      VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
        (
            project,
            incident["id"],
            event,
            incident["status"],
            incident["owner"],
            release,
            signature,
        ),
    )


def record_incidents(db, project: UUID, event: dict, fingerprints: list[str]) -> None:
    """Called once per accepted envelope, after deduplication and quota admission."""
    env = event.get("environment", "unknown")
    release = event.get("release", "unknown")
    total = db.execute(
        """INSERT INTO operation_totals(project,environment,operation,release) VALUES(%s,%s,%s,%s)
      ON CONFLICT(project,environment,operation,release) DO UPDATE SET admitted=operation_totals.admitted+1 RETURNING admitted""",
        (project, env, event["operation"], release),
    ).fetchone()["admitted"]
    for key in fingerprints:
        rule = key.rsplit(":", 1)[-1]
        old = db.execute(
            "SELECT status FROM incidents WHERE project=%s AND fingerprint=%s FOR UPDATE",
            (project, key),
        ).fetchone()
        row = db.execute(
            """INSERT INTO incidents(project,fingerprint,occurrences,environment,operation,rule,first_seen,last_seen)
          VALUES(%s,%s,1,%s,%s,%s,clock_timestamp(),clock_timestamp())
          ON CONFLICT(project,fingerprint) DO UPDATE SET occurrences=incidents.occurrences+1,
          last_seen=clock_timestamp(),status=CASE WHEN incidents.status='Resolved' THEN 'Reopened' ELSE incidents.status END,
          revision=incidents.revision+CASE WHEN incidents.status='Resolved' THEN 1 ELSE 0 END
          RETURNING *""",
            (project, key, env, event["operation"], rule),
        ).fetchone()
        db.execute(
            """INSERT INTO incident_releases(project,incident,release) VALUES(%s,%s,%s)
          ON CONFLICT(project,incident,release) DO UPDATE SET affected=incident_releases.affected+1""",
            (project, row["id"], release),
        )
        detail = evidence(rule, event["spans"])
        quality = 2 * int(bool(detail["verified"])) + int(
            not event.get("truncated", False)
        )
        db.execute(
            "INSERT INTO incident_examples(project,incident,trace,completeness) VALUES(%s,%s,%s,%s)",
            (project, row["id"], event["id"], quality),
        )
        if old and old["status"] == "Resolved":
            log_event(db, project, row, "Returned after resolution", release)
        signature = json.dumps(
            [detail["facts"], detail["verified"], event.get("truncated", False)],
            sort_keys=True,
        )
        log_event(db, project, row, "Evidence reviewed", release, signature)
    if total % 10 == 0:
        check_windows(db, project, env, event["operation"], release, total)
    if release != "unknown":
        check_releases(db, project, env, event["operation"])


def check_windows(db, project, environment, operation, release, total):
    """Record a new signal only for a rise between two complete ten-trace windows."""
    rows = db.execute(
        """SELECT i.id,i.owner,i.status,r.affected-r.checkpoint_count AS current_count,
        r.previous_window AS previous_count FROM incident_releases r JOIN incidents i
        ON (r.project,r.incident)=(i.project,i.id) WHERE i.project=%s AND i.environment=%s
        AND i.operation=%s AND r.release=%s""",
        (project, environment, operation, release),
    ).fetchall()
    for row in rows:
        db.execute(
            "UPDATE incident_releases SET checkpoint_count=affected,previous_window=%s WHERE project=%s AND incident=%s AND release=%s",
            (row["current_count"], project, row["id"], release),
        )
        if total >= 20 and row["current_count"] - row["previous_count"] >= 3:
            log_event(
                db,
                project,
                row,
                f"Observed increase: {row['previous_count']}/10 to {row['current_count']}/10",
                release,
            )


def check_releases(db, project, environment, operation):
    """A healthy trace can complete a cohort too. Read only the two newest releases."""
    rows = db.execute(
        """SELECT release,admitted FROM operation_totals WHERE project=%s AND environment=%s AND operation=%s
        AND release<>'unknown' ORDER BY (string_to_array(substr(release,2),'.'))::integer[] DESC LIMIT 2""",
        (project, environment, operation),
    ).fetchall()
    if len(rows) < 2 or min(r["admitted"] for r in rows) < 5:
        return
    candidate, baseline = rows
    groups = db.execute(
        """SELECT i.id,i.owner,i.status,r.affected,coalesce(b.affected,0) AS prior
        FROM incidents i JOIN incident_releases r ON (r.project,r.incident)=(i.project,i.id)
        LEFT JOIN incident_releases b ON (b.project,b.incident)=(i.project,i.id) AND b.release=%s
        WHERE i.project=%s AND i.environment=%s AND i.operation=%s AND r.release=%s AND r.affected>=2""",
        (baseline["release"], project, environment, operation, candidate["release"]),
    ).fetchall()
    for row in groups:
        signal = comparison(
            [
                {**baseline, "affected": row["prior"]},
                {**candidate, "affected": row["affected"]},
            ]
        )
        if signal["signal"] == "Possible regression":
            log_event(
                db,
                project,
                row,
                "Possible regression vs " + baseline["release"],
                candidate["release"],
                "regression:" + baseline["release"],
            )


def listing(db, project: UUID) -> list[dict]:
    rows = db.execute(
        """SELECT i.id,i.fingerprint,i.operation,i.environment,i.rule,i.occurrences,i.first_seen,i.last_seen,
       i.status,i.owner,i.revision,coalesce(t.admitted,0)::bigint AS admitted,coalesce(r.affected,0)::bigint AS affected,
       coalesce(r.releases,'{}') AS releases FROM incidents i
       LEFT JOIN (SELECT operation,environment,sum(admitted) AS admitted FROM operation_totals WHERE project=%s
       GROUP BY operation,environment) t ON t.environment=i.environment AND t.operation=i.operation
       LEFT JOIN (SELECT incident,sum(affected) AS affected,array_agg(release ORDER BY release) AS releases
       FROM incident_releases WHERE project=%s GROUP BY incident) r ON r.incident=i.id
       WHERE i.project=%s ORDER BY i.last_seen DESC NULLS LAST,i.id""",
        (project, project, project),
    ).fetchall()
    for row in rows:
        row["severity"] = severity(row["rule"], row["occurrences"])
    return rows


def investigate(db, project: UUID, incident: dict) -> dict:
    key = (project, incident["id"])
    examples = db.execute(
        """SELECT t.id,t.release,t.duration_us,t.received,t.truncated
        FROM incident_examples e JOIN traces t ON (t.project,t.id)=(e.project,e.trace)
        WHERE e.project=%s AND e.incident=%s ORDER BY e.completeness DESC,e.received DESC,e.trace LIMIT 5""",
        key,
    ).fetchall()
    spans = []
    if examples:
        spans = [
            s["metadata"]
            for s in db.execute(
                "SELECT metadata FROM spans WHERE project=%s AND trace=%s ORDER BY position",
                (project, examples[0]["id"]),
            )
        ]
    history = db.execute(
        """SELECT event,status,owner,release,created FROM incident_history WHERE project=%s AND incident=%s
        ORDER BY sequence DESC LIMIT 30""",
        key,
    ).fetchall()
    releases = release_rows(db, project, incident)
    return {
        **incident,
        "fixture_available": bool(
            db.execute(
                "SELECT 1 FROM fixture_sources WHERE project=%s AND incident=%s", key
            ).fetchone()
        ),
        "examples": examples,
        "history": history,
        "release_stats": releases,
        "comparison": comparison(releases),
        "analysis": advice(incident["rule"], spans) if examples else None,
    }


def triage(
    db, project: UUID, incident_id: UUID, status: str, owner: str | None, expected: int
) -> dict | None:
    row = db.execute(
        """UPDATE incidents SET status=%s,owner=%s,revision=revision+1
       WHERE project=%s AND id=%s AND revision=%s RETURNING id,status,owner,revision""",
        (status, owner, project, incident_id, expected),
    ).fetchone()
    if row:
        log_event(db, project, row, "Triage updated")
    return row
