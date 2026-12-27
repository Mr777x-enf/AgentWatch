"""Disposable restore and synthetic ASGI ingestion smoke benchmark."""

import json
import os
import platform
import secrets
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi.testclient import TestClient

import billing_storage as ledger
import storage
from api import app
from local import cluster


def restore() -> float:
    source = os.environ["DATABASE_URL"]
    url = urlsplit(source)
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("PG") and k != "DATABASE_URL"
    }
    env.update(
        PGHOST="127.0.0.1",
        PGPORT=str(url.port),
        PGUSER="demo",
        PGPASSWORD=str(url.password),
    )

    def run(*args: str) -> None:
        result = subprocess.run(
            args,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=90,
        )
        if result.returncode:
            raise RuntimeError(f"{args[0]} failed")

    with tempfile.TemporaryDirectory() as tmp:
        archive = str(Path(tmp) / "snapshot.dump")
        run("pg_dump", "-Fc", "-f", archive, "postgres")
        run("createdb", "recovered")
        start = perf_counter()
        run(
            "pg_restore",
            "--single-transaction",
            "--exit-on-error",
            "-d",
            "recovered",
            archive,
        )
        seconds = perf_counter() - start
    os.environ["DATABASE_URL"] = source.rsplit("/", 1)[0] + "/recovered"
    return seconds


def drill() -> dict:
    with cluster(), TestClient(app) as client:
        key, other = secrets.token_hex(24), secrets.token_hex(24)
        viewer = secrets.token_hex(24)
        storage.provision(key, viewer)
        storage.provision(other, secrets.token_hex(24))
        project = storage.identify(key)
        ledger.post(project, uuid4(), "invoice", ledger.GRANT, "invoice")
        job = uuid4()
        ledger.post(project, job, "hold", 250, "hold")
        ids = [uuid4() for _ in range(40)]

        def send(i: int) -> float:
            start = perf_counter()
            response = client.post(
                "/v1/ingest/traces",
                headers={"Authorization": "Bearer " + key},
                json={
                    "id": str(ids[i]),
                    "operation": "search",
                    "failed": False,
                    "duration_us": 100,
                    "spans": [
                        {"name": "vector_search", "elapsed_us": 50, "result_count": 0}
                    ],
                },
            )
            if response.status_code != 200 or response.json()["status"] != "created":
                raise RuntimeError("ingestion failed")
            return 1000 * (perf_counter() - start)

        if client.get("/ready").status_code != 200:
            raise RuntimeError("not ready")
        with storage.connect() as db:
            version = db.info.server_version
        start = perf_counter()
        with ThreadPoolExecutor(4) as pool:
            times = sorted(pool.map(send, range(len(ids))))
        elapsed = perf_counter() - start
        before = storage.explore(project, ids[0])
        if len(before[0]) != 40 or sum(before[3].values()) != 40:
            raise RuntimeError("count mismatch")
        duration = restore()
        storage.migrate()
        foreign = storage.identify(other)
        if (
            storage.identify(key) != project
            or storage.identify(viewer, viewer=True) != project
            or not foreign
            or storage.explore(project, ids[0]) != before
            or storage.explore(foreign, ids[0])[1]
            or ledger.summary(foreign)["available_micros"]
            or ledger.summary(project)["held_micros"] != 250
        ):
            raise RuntimeError("restore mismatch")
        ledger.post(project, job, "close", 100, "completed")
        if ledger.summary(project)["available_micros"] != ledger.GRANT - 100:
            raise RuntimeError("settlement mismatch")
        return {
            "os": platform.system(),
            "cpu_count": os.cpu_count(),
            "python": platform.python_version(),
            "postgres": version,
            "requests": len(ids),
            "workers": 4,
            "rps": round(len(ids) / elapsed, 2),
            "median_ms": round(median(times), 2),
            "p95_ms": round(times[37], 2),
            "restore_seconds": round(duration, 3),
        }


if __name__ == "__main__":
    try:
        print(json.dumps(drill()))
    except Exception:  # noqa: BLE001 - CLI boundary must not emit connection details
        raise SystemExit(
            "ALERT: disposable ingestion or recovery drill failed"
        ) from None
