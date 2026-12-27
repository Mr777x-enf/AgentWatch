"""Explicit opt-in to a dedicated persistent, loopback-only development database."""

import argparse
import os

import psycopg
from psycopg.conninfo import conninfo_to_dict

import storage
from local import serve


def validate_database(dsn: str) -> None:
    params = conninfo_to_dict(dsn)
    if (
        params.get("host") not in ("127.0.0.1", "::1")
        or params.get("hostaddr")
        or params.get("service")
        or not params.get("dbname")
        or params["dbname"] in ("postgres", "template0", "template1")
        or any(os.getenv(k) for k in ("PGHOSTADDR", "PGSERVICE"))
    ):
        raise ValueError("dedicated loopback database required")


def initialize(key: str, viewer: str, admin: str) -> None:
    if (
        len(key) < 24
        or len(admin) < 24
        or len(viewer) < 12
        or len({key, viewer, admin}) != 3
        or not all(v.isascii() and v.isprintable() for v in (key, viewer, admin))
    ):
        raise ValueError("invalid credentials")
    storage.migrate()
    storage.provision(key, viewer, admin)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["init", "migrate", "serve"])
    args = parser.parse_args()
    try:
        validate_database(os.environ["DATABASE_URL"])
        if args.command == "migrate":
            storage.migrate()
            return
        key = os.environ["AGENTWATCH_INGEST_KEY"]
        if args.command == "init":
            initialize(
                key,
                os.environ["AGENTWATCH_READ_KEY"],
                os.environ["AGENTWATCH_ADMIN_KEY"],
            )
            return
        storage.check_readiness()
        serve(key)
    except KeyError, ValueError, psycopg.Error:
        raise SystemExit(
            "Check local database, schema, unique credentials and environment settings"
        ) from None


if __name__ == "__main__":
    main()
