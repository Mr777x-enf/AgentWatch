"""Viewer lookup across interpreters, credential boundaries and migration replay."""

import os
import secrets
import subprocess
import sys

import psycopg
import pytest
import uvicorn

import local_workspace
import storage
from local import cluster


def test_viewer_restart_and_rotation(monkeypatch):
    with cluster():
        key, viewer, admin, other, foreign, new = [
            secrets.token_hex(24) for _ in range(6)
        ]
        dsn = os.environ["DATABASE_URL"]
        with psycopg.connect(dsn, autocommit=True) as db:
            db.execute("CREATE DATABASE workspace_test")
        monkeypatch.setenv("DATABASE_URL", dsn.rsplit("/", 1)[0] + "/workspace_test")
        monkeypatch.setenv("AGENTWATCH_INGEST_KEY", key)
        monkeypatch.setenv("AGENTWATCH_READ_KEY", viewer)
        monkeypatch.setenv("AGENTWATCH_ADMIN_KEY", admin)
        monkeypatch.setattr(sys, "argv", ["local_workspace.py", "init"])
        local_workspace.main()
        monkeypatch.delenv("AGENTWATCH_READ_KEY")
        monkeypatch.delenv("AGENTWATCH_ADMIN_KEY")
        launched = []
        monkeypatch.setattr(
            uvicorn,
            "run",
            lambda app, host, access_log, proxy_headers: launched.append(
                (app, host, access_log, proxy_headers)
            ),
        )
        monkeypatch.setattr(sys, "argv", ["local_workspace.py", "serve"])
        local_workspace.main()
        assert launched == [("api:app", "127.0.0.1", False, False)]
        storage.provision(other, foreign)
        project = storage.identify(key)
        storage.migrate()
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import storage,sys;print(storage.identify(sys.stdin.read(), viewer=True))",
            ],
            input=viewer,
            text=True,
            capture_output=True,
            timeout=30,
        )
        assert result.returncode == 0 and result.stdout.strip() == str(project)
        assert not storage.rotate_viewer(key, new)
        assert not storage.rotate_viewer(viewer, new)
        for invalid in (admin, key, "short"):
            with pytest.raises(ValueError):
                storage.rotate_viewer(admin, invalid)
        assert storage.rotate_viewer(admin, new)
        assert storage.identify(viewer, True) is None
        assert storage.identify(new, True) == project
        assert storage.identify(foreign, True) == storage.identify(other)
        assert storage.identify(new) is None


@pytest.mark.parametrize(
    "dsn",
    [
        "",
        "host=example.invalid dbname=test",
        "host=127.0.0.1 dbname=postgres",
        "host=127.0.0.1 hostaddr=192.0.2.1 dbname=test",
    ],
)
def test_reject_non_workspace_database(dsn):
    with pytest.raises(ValueError):
        local_workspace.validate_database(dsn)
