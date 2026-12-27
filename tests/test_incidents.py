"""Phase 4: replay, release cohorts, evidence, triage and isolation."""

import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi.testclient import TestClient

import storage
from agentwatch import Client, Policy
from api import app
from incidents import advice, comparison, severity
from local import cluster


def test_release_privacy():
    wire: list[bytes] = []
    client = Client(
        "http://localhost",
        "test",
        policy=Policy(ordinary_rate=1),
        transport=wire.append,
    )
    with client.start_trace(environment="production", release="v2.10.1"):
        pass
    with client.start_trace(environment="sensitive", release="sensitive"):
        pass
    assert client.close()
    assert json.loads(wire[0])["release"] == "v2.10.1"
    assert b"sensitive" not in wire[1]


def test_signal():
    rows = [
        {"release": "v2.10", "admitted": 10, "affected": 2},
        {"release": "v2.9", "admitted": 10, "affected": 1},
        {"release": "unknown", "admitted": 99, "affected": 2},
    ]
    assert comparison(rows)["signal"] == "Possible regression"
    rows[0]["admitted"] = 3
    assert "inconclusive" in comparison(rows)["signal"]
    assert "Insufficient" in comparison(rows[1:])["signal"]
    assert severity("Application failure", 10) == "Critical"
    assert not advice(
        "Empty retrieval", [{"name": "vector_search", "result_count": 0}]
    )["verified"]
    assert (
        advice(
            "Repeated tool calls",
            [{"name": "tool", "no_progress": True, "cost_micros": 40}] * 3,
        )["retry_micros"]
        == 80
    )


def test_incident_lifecycle():
    with cluster(), TestClient(app) as http:
        storage.migrate()
        key, read, admin, foreign, other, other_admin = [
            secrets.token_hex(24) for _ in range(6)
        ]
        storage.provision(key, read, admin)
        storage.provision(foreign, other, other_admin)
        auth = ("demo", read)

        def send(body, token=key):
            return http.post(
                "/v1/ingest/traces",
                json=body,
                headers={"Authorization": "Bearer " + token},
            )

        def event(version="v2", count=0, env="production"):
            return {
                "id": str(uuid4()),
                "environment": env,
                "release": version,
                "operation": "search",
                "duration_us": 4,
                "failed": False,
                "spans": [
                    {"name": "vector_search", "elapsed_us": 2, "result_count": count}
                ],
            }

        assert send(event("not-a-release")).status_code == 422
        for _ in range(5):
            assert send(event("v1", 2)).status_code == 200
        first = event()
        with ThreadPoolExecutor(4) as pool:
            responses = list(pool.map(send, [first] * 4))
        assert sorted(r.json()["status"] for r in responses) == [
            "created",
            "duplicate",
            "duplicate",
            "duplicate",
        ]
        assert send(event()).status_code == 200
        for _ in range(3):
            assert send(event(count=2)).status_code == 200
        assert send(event(env="staging")).status_code == 200
        assert send(first, foreign).status_code == 200
        root = "/v1/incidents"
        rows = http.get(root, auth=auth).json()
        assert len(rows) == 2
        group = next(r for r in rows if r["environment"] == "production")
        assert (
            group["affected"] == group["occurrences"] == 2 and group["admitted"] == 10
        )
        path = root + "/" + group["id"]
        detail = http.get(path, auth=auth).json()
        assert detail["comparison"]["signal"] == "Possible regression"
        assert detail["comparison"]["delta_pp"] == 40
        assert any(h["event"] == "Possible regression vs v1" for h in detail["history"])
        assert len(detail["examples"]) == 2
        assert sum(h["event"] == "Evidence reviewed" for h in detail["history"]) == 1
        assert http.get(path, auth=("demo", other)).status_code == 404
        assert (
            http.get(
                "/incidents?incident=" + group["id"], auth=("demo", other)
            ).status_code
            == 404
        )
        assert (
            http.get(root, headers={"Authorization": "Bearer " + key}).status_code
            == 401
        )

        def change(token):
            return http.post(
                path + "/triage",
                headers={"Authorization": "Bearer " + token},
                json={"owner": "dev-1", "status": "Resolved", "expected": 1},
            )

        assert change(other_admin).status_code == 404
        assert change(key).status_code == 401
        assert change(admin).status_code == 200
        assert change(admin).status_code == 409
        assert send(first).json()["status"] == "duplicate"
        assert http.get(path, auth=auth).json()["status"] == "Resolved"
        novel = event()
        novel["spans"][0].update(requested="v2", indexed="v1")
        assert send(novel).status_code == 200
        detail = http.get(path, auth=auth).json()
        assert detail["status"] == "Reopened" and detail["owner"] == "dev-1"
        assert detail["examples"][0]["id"] == novel["id"]
        assert (
            detail["analysis"]["verified"]
            and "unknown" in detail["analysis"]["missing"]
        )
        assert "Index the requested commit" in detail["analysis"]["fix"]
        assert sum(h["event"] == "Evidence reviewed" for h in detail["history"]) == 2
        project = storage.identify(key)
        with storage.connect() as db:
            db.execute(
                "UPDATE traces SET received=now()-interval '40 days' WHERE project=%s",
                (project,),
            )
        storage.purge(project)
        detail = http.get(path, auth=auth).json()
        assert (
            not detail["examples"]
            and detail["analysis"] is None
            and detail["affected"] == 3
        )

        for _ in range(10):
            assert send(event("v3", 2)).status_code == 200
        for _ in range(10):
            assert send(event("v3")).status_code == 200
        window = http.get(path, auth=auth).json()
        assert any(
            h["event"] == "Observed increase: 0/10 to 10/10" for h in window["history"]
        )
