"""Python and Node must agree on the actual loopback ingestion boundary."""

import json
import secrets
import subprocess
from pathlib import Path
from socket import socket
from threading import Thread
from time import monotonic, sleep
from uuid import uuid4

import httpx
import uvicorn

import storage
from agentwatch import Client, Policy
from api import app
from local import cluster


def test_shared_contract():
    root = Path("packages/sdk-typescript")
    fixture = json.loads((root / "fixture.json").read_text())
    with cluster(), socket() as listener:
        key = secrets.token_hex(24)
        admin = secrets.token_hex(24)
        storage.provision(key, secrets.token_hex(24), admin)
        assert (
            storage.configure(admin, {"ordinary_rate": 0, "capture_failures": False}, 0)
            == 1
        )
        listener.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(
            uvicorn.Config(app, log_level="error", access_log=False)
        )
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 10
            while not server.started and monotonic() < deadline:
                sleep(0.02)
            assert server.started
            client = Client(url, key, policy=Policy(ordinary_rate=0))
            span = fixture["spans"][0]
            with (
                client.start_trace(
                    fixture["operation"],
                    environment=fixture["environment"],
                    release=fixture["release"],
                ) as trace,
                trace.span(**span),
            ):
                pass
            assert client.close() and client.sent == 1
            event = {**fixture, "id": str(uuid4()), "spans": trace.spans}
            with httpx.Client(base_url=url, trust_env=False) as http:
                path = "/v1/ingest/traces"
                assert http.post(path, json=event).status_code == 401
                for patch in event.pop("denied"):
                    assert (
                        http.post(
                            path,
                            headers={"Authorization": "Bearer " + key},
                            json={**event, **patch},
                        ).status_code
                        == 422
                    )
            result = subprocess.run(
                ["node", str(root / "live.mjs")],
                input=json.dumps({"url": url, "key": key}),
                text=True,
                capture_output=True,
                timeout=30,
            )
            assert result.returncode == 0, "Node contract failed"
            project = storage.identify(key)
            stats = storage.overview(project)
            assert stats["requests"] == 4 and stats["failures"] == 1
            assert stats["buckets"][0] >= 1 and stats["buckets"][2] >= 1
            assert sum(stats["buckets"]) == 4
            rows, _, _, counts = storage.explore(project)
            assert len(rows) == 3
            assert sum(row["operation"] == "agent" for row in rows) == 1
            assert counts["test:search:v1:Empty retrieval"] == 2
            assert counts["test:search:v1:Index mismatch"] == 2
            for row in rows:
                _, chosen, spans, _ = storage.explore(project, row["id"])
                assert chosen["reasons"] == ["selected_tool"]
                if row["operation"] == "agent":
                    assert chosen["environment"] == "test"
                    assert [s["name"] for s in spans] == ["vector_search", "generation"]
                    assert spans[0]["result_count"] == 3
                    assert all(
                        set(s) <= {"name", "elapsed_us", "result_count", "error"}
                        for s in spans
                    )
                    continue
                assert chosen["environment"] == "test" and chosen["release"] == "v2"
                assert len(spans) == 1
                assert spans[0].pop("elapsed_us") >= 0
                assert spans == [
                    {
                        "name": "vector_search",
                        "requested": "v2",
                        "indexed": "v1",
                        "result_count": 0,
                    }
                ]
        finally:
            server.should_exit = True
            thread.join(5)
