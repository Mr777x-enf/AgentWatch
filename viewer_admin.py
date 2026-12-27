"""Rotate the demo-compatible project viewer password without command-line secrets."""

import sys
from getpass import getpass

import psycopg

import storage


def main() -> None:
    if not sys.stdin.isatty():
        raise SystemExit("An interactive terminal is required")
    key = getpass("Project admin key: ")
    password = getpass("New viewer password (12+ printable ASCII characters): ")
    if not password.isprintable() or password != getpass("Confirm viewer password: "):
        raise SystemExit("Invalid or mismatched password")
    try:
        updated = storage.rotate_viewer(key, password)
    except psycopg.Error, ValueError, KeyError:
        raise SystemExit(
            "Reset failed; check database and credential requirements"
        ) from None
    if not updated:
        raise SystemExit("Reset denied")
    print("Viewer password updated")


if __name__ == "__main__":
    main()
