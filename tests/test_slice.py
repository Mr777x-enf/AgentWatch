import json
import secrets
import uuid
from threading import Event

import pytest
from fastapi.testclient import TestClient

import demo
import storage
from agentwatch import Client, Policy
from api import app
from local import cluster
from rules import diagnose


@pytest.fixture(scope="module")
def system():
    with cluster(), TestClient(app) as http:
        storage.migrate()
        key, read, other, foreign = [secrets.token_hex(24) for _ in range(4)]
        storage.provision(key, read)
        storage.provision(other, foreign)
        demo.seed(key)
        yield http, key, read, other, foreign


def test_dashboard(system):
    http, key, read, _, foreign = system
    assert http.get("/dashboard").status_code == 401
    assert http.get("/dashboard", auth=("demo", key)).status_code == 401
    page = http.get("/dashboard", auth=("demo", read))
    assert page.status_code == 200
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert page.text.count("data-trace=") == 6
    assert "Index mismatch" in page.text
    empty = http.get("/dashboard", auth=("demo", foreign))
    assert "No traces received" in empty.text and "Index mismatch" not in empty.text
    for row in storage.recent_traces(storage.identify(key)):
        assert str(row["id"]) in page.text and str(row["id"]) not in empty.text


def test_workspace_navigation(system):
    http, _, read, _, _ = system
    for path in ("/", "/dashboard", "/billing", "/incidents", "/evaluations"):
        response = http.get(path, auth=("demo", read))
        assert response.status_code == 200
        navigation = response.text.split('aria-label="Workspace">', 1)[1].split(
            "</div>", 1
        )[0]
        assert navigation.count('aria-current="page"') == 1
        assert f'href="{path}" aria-current="page"' in navigation
        assert 'href="/#sampling"' in navigation


def test_login(system):
    http, key, read, _other, _foreign = system
    assert http.get("/ready").status_code == 200
    page = http.get("/?compare=true", auth=("demo", read))
    for fact in [
        demo.QUESTION,
        demo.ANSWER,
        "Index mismatch",
        "result_count = 0",
        "All five candidate checks passed",
    ]:
        assert fact in page.text
    rows, *_ = storage.explore(storage.identify(key))
    assert len(rows) == 6
    pages = [
        http.get("/?trace=" + str(row["id"]), auth=("demo", read)).text for row in rows
    ]
    for fact in [
        "Coverage gap",
        "Ignored evidence",
        "Invalid tool arguments",
        "360 ms",
        "No rule matched",
    ]:
        assert any(fact in p for p in pages)
    assert [b for _, b, c in demo.comparison()] == [False, True, True, True, True]


def test_isolation(system):
    http, key, _read, _other, foreign = system
    assert http.get("/", auth=("demo", key)).status_code == 401
    assert (
        http.get(
            "/?trace=" + str(app.state.login_id), auth=("demo", foreign)
        ).status_code
        == 404
    )
    assert "No traces received" in http.get("/", auth=("demo", foreign)).text
    assert http.get("/").status_code == 401


def test_replay(system):
    http, key, read, *_ = system
    body = {
        "id": str(uuid.uuid4()),
        "operation": "request",
        "failed": False,
        "duration_us": 5,
        "spans": [{"name": "vector_search", "elapsed_us": 2, "result_count": 0}],
    }

    def post(token):
        return http.post(
            "/v1/ingest/traces", json=body, headers={"Authorization": "Bearer " + token}
        )

    assert post(read).status_code == 401
    assert post(key).json()["status"] == "created"
    assert post(key).json()["status"] == "duplicate"
    assert storage.explore(storage.identify(key))[3]["request:v1:Empty retrieval"] == 1
    body["duration_us"] = 7
    assert post(key).status_code == 409
    body["password"] = "restricted"
    result = post(key)
    assert result.status_code == 422 and "restricted" not in result.text


def test_privacy():
    wire: list[bytes] = []
    client = Client(
        "http://localhost",
        "test",
        transport=wire.append,
        policy=Policy(ordinary_rate=1),
    )
    with client.start_trace("restricted") as t:
        for _ in range(65):
            with t.span(
                "restricted", password="restricted", result_count="restricted"
            ) as s:
                s["prompt"] = "restricted"
    assert client.close()
    assert b"restricted" not in wire[0]
    assert len(json.loads(wire[0])["spans"]) == 64 and json.loads(wire[0])["truncated"]


def test_outage():
    client = Client(
        "http://127.0.0.1:1",
        "test",
        policy=Policy(ordinary_rate=1),
        metrics_transport=lambda _: None,
    )
    with client.start_trace():
        value = 42
    assert value == 42
    assert client.close(10) and client.dropped == 1 and client.errors == 3


def test_saturation():
    gate = Event()
    client = Client(
        "http://localhost",
        "test",
        1,
        lambda _: gate.wait(3),
        policy=Policy(ordinary_rate=1),
    )
    with pytest.raises(RuntimeError, match="business"), client.start_trace():
        raise RuntimeError("business")
    for _ in range(5):
        with client.start_trace():
            pass
    gate.set()
    assert client.close() and client.dropped >= 4
    assert client.metrics.snapshot()["requests"] == 6


def test_unknown():
    assert not diagnose([{"name": "vector_search"}])
