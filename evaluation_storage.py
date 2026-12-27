"""Tenant-scoped immutable datasets and runs; no model or repository access."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from evaluation import EVALUATOR, Case, Dataset, Review, Run, evaluate
from judging import ALLOWANCES, Sample, assess_cases, configured_judge, select_cases
from storage import connect, digest


class Missing(Exception):
    """Absent and inaccessible resources are indistinguishable."""


class Conflict(Exception):
    """Concurrent edit, name collision or changed replay."""


def admin_project(key: str) -> UUID | None:
    with connect() as db:
        row = db.execute(
            "SELECT id FROM projects WHERE admin_digest=%s", (digest(key),)
        ).fetchone()
        return row["id"] if row else None


def publish(
    project: UUID, data: Dataset, dataset: UUID | None = None, expected: int = 0
) -> dict:
    with connect() as db:
        if dataset is None:
            dataset = uuid4()
            if not db.execute(
                "INSERT INTO datasets VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                (project, dataset, data.name),
            ).rowcount:
                raise Conflict
        else:
            current = db.execute(
                "SELECT name FROM datasets WHERE project=%s AND id=%s FOR UPDATE",
                (project, dataset),
            ).fetchone()
            if not current:
                raise Missing
            latest = db.execute(
                "SELECT max(version) AS v FROM dataset_versions WHERE project=%s AND dataset=%s",
                (project, dataset),
            ).fetchone()
            if not latest or latest["v"] != expected or current["name"] != data.name:
                raise Conflict
        db.execute(
            "INSERT INTO dataset_versions(project,dataset,version,cases) VALUES(%s,%s,%s,%s)",
            (
                project,
                dataset,
                expected + 1,
                Jsonb([case.model_dump() for case in data.cases]),
            ),
        )
        return {"id": dataset, "version": expected + 1}


def catalog(project: UUID) -> list[dict]:
    with connect() as db:
        return db.execute(
            """SELECT d.id,d.name,max(v.version) AS version FROM datasets d JOIN dataset_versions v
        ON v.project=d.project AND v.dataset=d.id WHERE d.project=%s GROUP BY d.id,d.name ORDER BY d.name""",
            (project,),
        ).fetchall()


def version_data(project: UUID, dataset: UUID, version: int) -> dict:
    with connect() as db:
        row = db.execute(
            """SELECT d.name,v.cases FROM datasets d JOIN dataset_versions v ON d.project=v.project AND d.id=v.dataset
        WHERE v.project=%s AND v.dataset=%s AND v.version=%s""",
            (project, dataset, version),
        ).fetchone()
        if not row:
            raise Missing
        return row


def execute(project: UUID, dataset: UUID, version: int, run: Run) -> dict:
    data = version_data(project, dataset, version)
    report = evaluate([Case.model_validate(c) for c in data["cases"]], run)
    observations = run.model_dump(mode="json")["observations"]
    with connect() as db:
        created = db.execute(
            """INSERT INTO evaluation_runs(project,id,dataset,version,label,evaluator,observations,report)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            (
                project,
                run.id,
                dataset,
                version,
                run.label,
                EVALUATOR,
                Jsonb(observations),
                Jsonb(report),
            ),
        )
        if not created.rowcount:
            previous = db.execute(
                "SELECT dataset,version,label,observations,report FROM evaluation_runs WHERE project=%s AND id=%s",
                (project, run.id),
            ).fetchone()
            if not previous or (
                previous["dataset"],
                previous["version"],
                previous["label"],
                previous["observations"],
            ) != (dataset, version, run.label, observations):
                raise Conflict
            report = previous["report"]
    return {"id": run.id, "report": report}


def history(project: UUID, dataset: UUID, version: int) -> list[dict]:
    with connect() as db:
        return db.execute(
            """SELECT id,label,evaluator,created,report-'rows' AS summary FROM evaluation_runs
        WHERE project=%s AND dataset=%s AND version=%s ORDER BY created DESC LIMIT 50""",
            (project, dataset, version),
        ).fetchall()


def details(project: UUID, run: UUID) -> dict:
    with connect() as db:
        row = db.execute(
            "SELECT id,dataset,version,label,evaluator,created,report,observations FROM evaluation_runs WHERE project=%s AND id=%s",
            (project, run),
        ).fetchone()
        if not row:
            raise Missing
        reviews = db.execute(
            "SELECT case_id,verdict FROM evaluation_reviews WHERE project=%s AND run=%s",
            (project, run),
        )
        samples = db.execute(
            "SELECT population,judge,period,results FROM evaluation_samples WHERE project=%s AND run=%s",
            (project, run),
        ).fetchall()
        row["samples"] = {r["population"]: r for r in samples}
        row["reviews"] = {r["case_id"]: r["verdict"] for r in reviews}
        return row


def review(project: UUID, run: UUID, data: Review) -> None:
    with connect() as db:
        if not db.execute(
            """INSERT INTO evaluation_reviews(project,run,case_id,verdict)
        SELECT project,id,%s,%s FROM evaluation_runs WHERE project=%s AND id=%s AND report->'rows' @> %s
        ON CONFLICT(project,run,case_id) DO UPDATE SET verdict=excluded.verdict,created=now()""",
            (
                data.case_id,
                data.verdict,
                project,
                run,
                Jsonb([{"case_id": data.case_id}]),
            ),
        ).rowcount:
            raise Missing


class Exhausted(Exception):
    """The requested sample cannot fit the remaining pool."""


def budgets(project: UUID) -> dict:
    period = datetime.now(UTC).date().replace(day=1)
    with connect() as db:
        pools = {
            name: {"used": 0, "allowance": limit} for name, limit in ALLOWANCES.items()
        }
        for row in db.execute(
            "SELECT population,used,allowance FROM evaluation_allowances WHERE project=%s AND period=%s",
            (project, period),
        ):
            pools[row["population"]] = {
                "used": row["used"],
                "allowance": row["allowance"],
            }
        return pools


def sample_run(project: UUID, run: UUID, request: Sample) -> dict:
    """Exactly one offline sample per population and run, including across retries."""
    population = request.population
    with connect() as db:
        data = db.execute(
            """SELECT v.cases,r.observations,r.report FROM evaluation_runs r JOIN dataset_versions v
            ON (v.project,v.dataset,v.version)=(r.project,r.dataset,r.version)
            WHERE r.project=%s AND r.id=%s FOR UPDATE OF r""",
            (project, run),
        ).fetchone()
        if not data:
            raise Missing
        old = db.execute(
            "SELECT requested,judge,results FROM evaluation_samples WHERE project=%s AND run=%s AND population=%s",
            (project, run, population),
        ).fetchone()
        if old:
            if old["requested"] != request.count:
                raise Conflict
            return old
        judge = configured_judge()
        period = datetime.now(UTC).date().replace(day=1)
        pool = (project, period, population)
        db.execute(
            "INSERT INTO evaluation_allowances(project,period,population,allowance) VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (*pool, ALLOWANCES[population]),
        )
        ids = select_cases(data["report"]["rows"], data["observations"], request)
        n = len(ids)
        if not db.execute(
            """UPDATE evaluation_allowances SET used=used+%s WHERE project=%s AND period=%s AND population=%s
            AND used+%s<=allowance""",
            (n, *pool, n),
        ).rowcount:
            raise Exhausted
        results = assess_cases(data, ids, judge)
        db.execute(
            """INSERT INTO evaluation_samples(project,run,population,period,requested,judge,results)
            VALUES(%s,%s,%s,%s,%s,%s,%s)""",
            (
                project,
                run,
                population,
                period,
                request.count,
                judge.version,
                Jsonb(results),
            ),
        )
        return {"requested": request.count, "judge": judge.version, "results": results}
