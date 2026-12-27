"""Probe failures must never expose database details."""

import psycopg
from fastapi.testclient import TestClient

import storage
from api import app


def test_readiness_failure(monkeypatch):
    def unavailable():
        raise psycopg.OperationalError("private database detail")

    monkeypatch.setattr(storage, "connect", unavailable)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        response = client.get("/ready")
        assert response.status_code == 503
        assert response.json() == {"detail": "storage unavailable"}
        assert response.headers["cache-control"] == "no-store"
