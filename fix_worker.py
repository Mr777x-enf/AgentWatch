"""One local queue consumer. Only a fixed trusted script runs; no repository input."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

import psycopg

import fix_storage as store


def run_fixture() -> dict:
    script = Path(__file__).with_name("fix_fixture.py").resolve()
    # Never forward application credentials, Python search paths, stdin or a user command.
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ}
    with TemporaryDirectory() as scratch:
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(script)],
            cwd=scratch,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=True,
        )
        return json.loads(result.stdout)


def process_one() -> bool:
    job = store.claim()
    if not job:
        return False
    try:
        report = run_fixture()
    except subprocess.SubprocessError, OSError:
        store.finish(job, transient=True)
    except ValueError:
        store.finish(job)
    else:
        store.finish(job, report)
    return True


def consume(stop: Event) -> None:
    while not stop.is_set():
        try:
            if not process_one():
                stop.wait(1)
        except psycopg.Error:
            print("Remediation queue temporarily unavailable", file=sys.stderr)
            stop.wait(5)
