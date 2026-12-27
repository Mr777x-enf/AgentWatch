"""Phase 2: sampling, protected configuration and transactional enforcement."""

import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import storage
from agentwatch import Client, Policy
from agentwatch.policy import adaptive_rate, load_config, resolve
from api import app
from local import cluster


def test_unsampled_and_overlapping():
    traces: list[bytes] = []
    batches: list[bytes] = []
    client = Client(
        "http://localhost",
        "unused",
        transport=traces.append,
        metrics_transport=batches.append,
        policy=Policy(ordinary_rate=0, tools=("sensitive_tool",)),
    )
    for _ in range(10):
        with client.start_trace():
            pass
    with (
        pytest.raises(RuntimeError),
        client.start_trace(tags=("critical", "sensitive_tag")) as trace,
        trace.span("sensitive_tool"),
    ):
        raise RuntimeError("sensitive error")
    assert client.close()
    assert client.sampled_out == 10 and len(traces) == 1
    assert json.loads(traces[0])["reasons"] == [
        "failure",
        "selected_tool",
        "critical_tag",
    ]
    assert b"sensitive" not in b"".join(traces + batches)
    batch = json.loads(batches[0])
    assert batch["requests"] == sum(batch["buckets"]) == 11 and batch["failures"] == 1


def test_policy(tmp_path):
    local, mode = load_config("agentwatch.yaml")
    assert local.ordinary_rate == 0.25 and mode == "hybrid"
    assert adaptive_rate(0.25, 1000000, 60000, 100000) == pytest.approx(40000 / 940000)
    assert adaptive_rate(0.25, 0, 0, 100) == 0.25
    assert adaptive_rate(0.25, 40, 50, 40) == 0
    assert (
        resolve(
            local, {"sampling": {"ordinary_rate": 1}, "rate_cap": 0.1}, mode
        ).ordinary_rate
        == 0.1
    )
    with pytest.raises(ValueError):
        resolve(local, {"sampling": {}, "privacy": {"capture_prompts": True}}, mode)
    bad = tmp_path / "bad.yaml"
    bad.write_text("privacy: {metadata_only: false}")
    with pytest.raises(ValueError):
        load_config(str(bad))
    for rate in (-1, True, 1.2, float("nan")):
        with pytest.raises(ValueError):
            Policy(ordinary_rate=rate)


@pytest.fixture(scope="module")
def http():
    with cluster(), TestClient(app) as session:
        yield session


def bearer(key):
    return {"Authorization": "Bearer " + key}


def test_config_and_batches(http):
    key, read, admin = [secrets.token_hex(20) for _ in range(3)]
    storage.provision(key, read, admin)
    change = {"expected": 0, "sampling": {"ordinary_rate": 0.5}}
    route = "/v1/admin/config"
    assert http.post(route, json=change, headers=bearer(key)).status_code == 401
    assert http.post(route, json=change, headers=bearer(admin)).json() == {"version": 1}
    assert http.post(route, json=change, headers=bearer(admin)).status_code == 409
    assert (
        http.get("/v1/sdk/config", headers=bearer(key)).json()["sampling"]
        == change["sampling"]
    )
    change["sampling"] = {"privacy": {"capture_prompts": True}}
    assert http.post(route, json=change, headers=bearer(admin)).status_code == 422
    batch = {
        "id": str(uuid4()),
        "requests": 12,
        "failures": 3,
        "buckets": [12] + [0] * 9,
    }
    for expected in ("created", "duplicate"):
        assert (
            http.post("/v1/ingest/metrics", json=batch, headers=bearer(key)).json()[
                "status"
            ]
            == expected
        )
    batch["failures"] = 4
    assert (
        http.post("/v1/ingest/metrics", json=batch, headers=bearer(key)).status_code
        == 409
    )
    batch["requests"] = 1
    assert (
        http.post("/v1/ingest/metrics", json=batch, headers=bearer(key)).status_code
        == 422
    )
    assert http.get("/metrics", headers=bearer(key)).status_code == 401
    assert http.get("/metrics", auth=("demo", read)).json()["requests"] == 12
    assert "12 requests" in http.get("/", auth=("demo", read)).text


@pytest.mark.parametrize("dimension", ["trace", "span", "byte"])
def test_shared_caps(http, dimension):
    key = secrets.token_hex(20)
    storage.provision(key, secrets.token_hex(20))
    project = storage.identify(key)
    events = [
        json.dumps(
            {
                "id": str(uuid4()),
                "operation": "request",
                "duration_us": 2,
                "failed": False,
                "spans": [{"name": "tool", "elapsed_us": 1}],
            }
        ).encode()
        for _ in range(8)
    ]
    limits = {"trace": 100, "span": 100, "byte": 100000}
    limits[dimension] = 2 * len(events[0]) if dimension == "byte" else 2
    with storage.connect() as db:
        db.execute(
            "UPDATE projects SET trace_limit=%s,span_limit=%s,byte_limit=%s WHERE id=%s",
            (*limits.values(), project),
        )

    def submit(body):
        return http.post(
            "/v1/ingest/traces",
            headers={**bearer(key), "Content-Type": "application/json"},
            content=body,
        ).json()["status"]

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(submit, events))
    assert results.count("created") == 2 and results.count("quota") == 6
    assert submit(events[results.index("created")]) == "duplicate"
    stats = storage.overview(project)
    assert (
        stats["traces"] == stats["spans"] == 2
        and stats["rejected"] == 6
        and stats["requests"] == 0
    )
    with storage.connect() as db:
        db.execute(
            "UPDATE traces SET received=now()-interval '31 days' WHERE project=%s",
            (project,),
        )
    assert storage.purge(project) == 2 and not storage.explore(project)[0]
    assert storage.overview(project)["traces"] == 2


def test_skewed_group_coverage(http):
    key, read = [secrets.token_hex(20) for _ in range(2)]
    storage.provision(key, read)
    project = storage.identify(key)
    with storage.connect() as db:
        db.execute("UPDATE projects SET trace_limit=10 WHERE id=%s", (project,))

    def submit(operation):
        body = {
            "id": str(uuid4()),
            "operation": operation,
            "duration_us": 2,
            "failed": True,
            "spans": [],
        }
        return http.post("/v1/ingest/traces", headers=bearer(key), json=body).json()[
            "status"
        ]

    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(submit, ["login"] * 13))
    assert results.count("created") == 9
    assert submit("search") == "created"
    assert submit("request") == "quota"
    stats = storage.overview(project)
    assert (
        stats["reserved_refusals"] == 4
        and stats["rejected"] == 5
        and stats["traces"] == 10
    )
    assert [(r["admitted"], r["refused"]) for r in stats["coverage"]] == [
        (9, 4),
        (0, 1),
        (1, 0),
    ]
    assert "No example admitted" in http.get("/", auth=("demo", read)).text


def test_thresholds_and_preview(http):
    key, read, admin = [secrets.token_hex(20) for _ in range(3)]
    storage.provision(key, read, admin)
    project = storage.identify(key)
    draft = {
        "expected": 0,
        "sampling": {"ordinary_rate": 0.4},
        "thresholds": [40, 85, 100],
    }
    path = "/v1/config/preview"
    auth = ("demo", read)
    assert http.post(path, json=draft, headers=bearer(key)).status_code == 401
    assert http.post(path, json=draft, auth=auth).json()["effective_rate"] == 0.4
    assert storage.history(project) == []
    for bad in ([0], [20, 20], [80, 50], [101], [], [True], ["50"]):
        assert (
            http.post(
                "/v1/admin/config",
                headers=bearer(admin),
                json={**draft, "thresholds": bad},
            ).status_code
            == 422
        )
    assert (
        http.post("/v1/admin/config", headers=bearer(admin), json=draft).status_code
        == 200
    )
    assert http.post(path, json=draft, auth=auth).status_code == 409
    assert storage.configure(admin, {}, 1) == 2
    assert storage.overview(project)["thresholds"] == [40, 85, 100]
    assert "Below 40%" in http.get("/", auth=auth).text


def test_reserve_and_preview_math():
    from monitoring import headroom, preview, refusal

    assert headroom(100000, "traces") == 28
    assert headroom(5000000000, "bytes") == 28 * 65536

    limits = {"trace_limit": 20, "span_limit": 100, "byte_limit": 50000}
    for usage in (
        {"traces": 18, "spans": 0, "bytes": 0},
        {"traces": 0, "spans": 90, "bytes": 0},
        {"traces": 0, "spans": 0, "bytes": 45000},
    ):
        assert refusal(usage, limits, 1, 200, False) == "reserve"
        assert refusal(usage, limits, 1, 200, True) is None
        assert refusal(usage, limits, 1, 50001, True) == "hard"
    stats = {
        "sampling": {},
        "rate_cap": 0.4,
        "forecast": 1100,
        "priority_forecast": 100,
    }
    result = preview(stats, Policy(ordinary_rate=0.9, tools=()))
    assert (
        result["before"] == 250
        and result["after"] == 400
        and result["priority_changed"]
    )
