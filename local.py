"""Disposable loopback database and demo launcher."""

import os
import secrets
import socket
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def cluster():
    """Create a password-protected cluster, then stop it before cleanup."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        if os.name == "nt" and os.getenv("GITHUB_ACTIONS") == "true":
            # initdb drops the elevated runner's Administrators group. Allow
            # only the runner's own user SID on this disposable directory.
            sid = os.environ["AGENTWATCH_RUNNER_SID"]
            subprocess.run(
                ["icacls", str(root), "/grant", f"*{sid}:(OI)(CI)M"],
                check=True,
                stdout=subprocess.DEVNULL,
            )
        data = root / "db"
        password = secrets.token_hex(24)
        pw = root / "pw"
        pw.write_text(password)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        subprocess.run(
            [
                "initdb",
                "-D",
                str(data),
                "-U",
                "demo",
                "-A",
                "scram-sha-256",
                "--pwfile",
                str(pw),
                "--locale=C",
                "-E",
                "UTF8",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        pw.unlink()
        ctl = ["pg_ctl", "-D", str(data), "-w"]
        subprocess.run(
            [
                *ctl,
                "-l",
                str(root / "postgres.log"),
                "-o",
                f"-h 127.0.0.1 -p {port}",
                "start",
            ],
            check=True,
        )
        previous = os.environ.get("DATABASE_URL")
        try:
            os.environ["DATABASE_URL"] = (
                f"postgresql://demo:{password}@127.0.0.1:{port}/postgres"
            )
            import storage

            storage.migrate()
            yield
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            subprocess.run([*ctl, "stop", "-m", "fast"], check=True)


def serve(key: str) -> None:
    """Run the loopback service for an already provisioned local project."""
    from threading import Event, Thread

    import psycopg
    import uvicorn

    import storage
    import trial_storage
    from billing_storage import Conflict as LedgerConflict

    project = storage.identify(key)
    if not project:
        raise SystemExit("Unknown project key")
    stop = Event()

    def maintain():
        minutes = 0
        while not stop.is_set():
            try:
                trial_storage.recover_interrupted(project)
            except psycopg.Error, LedgerConflict:
                print(
                    "Trial recovery unavailable; retrying next minute", file=sys.stderr
                )
            if stop.wait(60):
                return
            minutes += 1
            if minutes % 60:
                continue
            try:
                storage.purge(project)
            except psycopg.Error:
                print("Retention unavailable; retrying next hour", file=sys.stderr)

    worker = Thread(target=maintain, daemon=True)
    from fix_worker import consume

    runner = Thread(target=consume, args=(stop,), daemon=True)
    runner.start()
    worker.start()
    try:
        uvicorn.run("api:app", host="127.0.0.1", access_log=False, proxy_headers=False)
    finally:
        stop.set()
        worker.join(5)
        runner.join(8)


if __name__ == "__main__":
    with cluster():
        import storage

        if "check" not in sys.argv:
            from getpass import getpass

            from demo import seed

            key = secrets.token_urlsafe(32)
            read = getpass("Choose a temporary explorer password (12+ characters): ")
            if len(read) < 12:
                raise SystemExit("Password too short")
            admin = os.environ.get("AGENTWATCH_ADMIN_KEY") or None
            if not admin and "--admin" in sys.argv:
                admin = (
                    getpass(
                        "Choose a separate local admin key (24+ characters; leave blank for read-only): "
                    )
                    or None
                )
            if admin and len(admin) < 24:
                raise SystemExit("Use at least 24 characters for the admin key")
            storage.provision(key, read, admin)
            seed(key)
            print("Open http://127.0.0.1:8000/ as demo with your temporary password")
            serve(key)
