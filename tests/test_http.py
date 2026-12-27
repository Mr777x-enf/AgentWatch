import secrets
from socket import socket
from threading import Thread
from time import monotonic, sleep

import uvicorn

import storage
from agentwatch import Client
from api import app
from local import cluster


def test_over_tcp():
    with cluster(), socket() as listener:
        key = secrets.token_hex(24)
        admin = secrets.token_hex(24)
        storage.provision(key, secrets.token_hex(24), admin)
        assert storage.configure(admin, {"ordinary_rate": 0}, 0) == 1
        listener.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 5
            while not server.started and monotonic() < deadline:
                sleep(0.02)
            assert server.started
            client = Client(f"http://127.0.0.1:{listener.getsockname()[1]}", key)
            with (
                client.start_trace("search") as trace,
                trace.span("vector_search", result_count=0),
            ):
                pass
            assert client.close() and client.sent == 1
            project = storage.identify(key)
            assert storage.overview(project)["requests"] == 1
            remote = Client(
                f"http://127.0.0.1:{listener.getsockname()[1]}",
                key,
                config_path="agentwatch.yaml",
            )
            deadline = monotonic() + 5
            while remote.version != 1 and monotonic() < deadline:
                sleep(0.02)
            assert remote.version == 1 and remote.policy.ordinary_rate == 0
            with remote.start_trace():
                pass
            assert remote.close() and remote.sampled_out == 1 and remote.sent == 0
            assert storage.overview(project)["requests"] == 2
            assert storage.explore(storage.identify(key))[3] == {
                "search:v1:Empty retrieval": 1
            }
        finally:
            server.should_exit = True
            thread.join(5)
