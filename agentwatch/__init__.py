"""Small metadata-only client. No server dependencies."""

import json
import re
from contextlib import contextmanager
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
from time import monotonic, monotonic_ns, sleep
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4

from .metrics import Metrics
from .policy import Policy as Policy
from .policy import load_config, resolve


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def micros(start):
    return (monotonic_ns() - start) // 1000


class Trace:
    def __init__(self, policy: Policy | None = None):
        self.policy = policy or Policy()
        self.selected = False
        self.spans: list[dict] = []
        self.truncated = False

    @contextmanager
    def span(self, name, **attributes):
        """Only export known operation labels and bounded numeric or flag values."""
        start = monotonic_ns()
        if type(name) is str and name in self.policy.tools:
            self.selected = True
        data: dict = {}
        record: dict = {
            "name": name
            if type(name) is str and name in ("vector_search", "generation", "tool")
            else "other"
        }
        if len(self.spans) < 64:
            self.spans.append(record)
        else:
            self.truncated = True
        try:
            yield data
        except BaseException:
            record["error"] = True
            raise
        finally:
            record["elapsed_us"] = micros(start)
            for field in ("result_count", "latency_ms", "cost_micros"):
                v = data.get(field, attributes.get(field))
                if type(v) is int and 0 <= v <= 10**9:
                    record[field] = v
            for field in ("invalid", "ignored", "no_progress", "missing_file"):
                v = data.get(field, attributes.get(field))
                if type(v) is bool:
                    record[field] = v
            for field in ("requested", "indexed"):
                v = attributes.get(field)
                if type(v) is str and v in ("v1", "v2"):
                    record[field] = v


class Client:
    def __init__(
        self,
        url,
        key,
        capacity=64,
        transport=None,
        *,
        policy: Policy | None = None,
        config_path: str | None = None,
        metrics_transport=None,
    ):
        if type(capacity) is not int or capacity < 1:
            raise ValueError("positive capacity required")
        target = urlsplit(url)
        if target.scheme != "https" and not (
            target.scheme == "http"
            and target.hostname in ("localhost", "127.0.0.1", "::1")
        ):
            raise ValueError("HTTPS required outside loopback")
        self.url = url.rstrip("/") + "/v1/ingest/traces"
        self.key = key
        self.base = url.rstrip("/")
        if config_path and policy is not None:
            raise ValueError("choose either policy or config_path")
        self.local, self.mode = (
            load_config(config_path) if config_path else (policy or Policy(), "local")
        )
        self.policy = self.local if self.mode != "dashboard" else Policy()
        self.version = 0
        self.config_errors = self.metrics_lost = 0
        self.sampled_out = self.quota_denied = 0
        self.lifecycle = Lock()
        self.metric_send = metrics_transport or (
            self.post_metrics if transport is None else None
        )
        self.send = transport or self.post
        self.queue: Queue[bytes] = Queue(capacity)
        self.closed = Event()
        self.metrics = Metrics()
        self.dropped = self.errors = self.sent = 0
        self.worker = Thread(target=self.run, daemon=True)
        self.worker.start()

    def refresh(self) -> None:
        try:
            req = Request(
                self.base + "/v1/sdk/config",
                headers={"Authorization": "Bearer " + self.key},
            )
            with build_opener(ProxyHandler({}), NoRedirect()).open(
                req, timeout=1
            ) as response:
                remote = json.loads(response.read(16385))
            version = remote["version"]
            if type(version) is not int or version < self.version:
                raise ValueError("invalid version")
            self.policy = resolve(self.local, remote, self.mode)
            self.version = version
        except Exception:  # noqa: BLE001 - malformed responses must not kill the worker
            self.config_errors += 1

    def post_metrics(self, body: bytes) -> None:
        self.post(body, self.base + "/v1/ingest/metrics")

    def flush_metrics(self) -> None:
        if not self.metric_send:
            return
        batch = self.metrics.snapshot(delta=True)
        if not batch["requests"]:
            return
        body = json.dumps({"id": str(uuid4()), **batch}).encode()
        for attempt in range(3):
            try:
                self.metric_send(body)
                return
            except Exception:  # noqa: BLE001 - isolate transport callbacks
                if attempt < 2:
                    sleep(0.05 * 2**attempt)
        self.metrics_lost += batch["requests"]

    def post(self, body, url=None):
        req = Request(
            url or self.url,
            body,
            {"Authorization": "Bearer " + self.key, "Content-Type": "application/json"},
        )
        with build_opener(ProxyHandler({}), NoRedirect()).open(
            req, timeout=1
        ) as response:
            if response.status not in (200, 201):
                raise ValueError("not acknowledged")
            if (
                response.status == 200
                and not url
                and json.loads(response.read(1024)).get("status") == "quota"
            ):
                self.quota_denied += 1
                return False
        return True

    def run(self):
        refresh_at = 0.0
        flush_at = monotonic() + 5
        while not self.closed.is_set() or not self.queue.empty():
            if (
                self.mode != "local"
                and monotonic() >= refresh_at
                and not self.closed.is_set()
            ):
                self.refresh()
                refresh_at = monotonic() + 60
            if monotonic() >= flush_at:
                self.flush_metrics()
                flush_at = monotonic() + 5
            try:
                body = self.queue.get(timeout=0.05)
            except Empty:
                continue
            for attempt in range(3):
                try:
                    if self.send(body) is not False:
                        self.sent += 1
                    break
                except Exception:  # noqa: BLE001 - exporter failure must not escape into application code
                    self.errors += 1
                    if attempt == 2:
                        self.dropped += 1
                    else:
                        sleep(0.05 * 2**attempt)
            self.queue.task_done()
        self.flush_metrics()

    @contextmanager
    def start_trace(
        self,
        name="request",
        *,
        tags: tuple[str, ...] = (),
        environment: str = "unknown",
        release: str = "unknown",
    ):
        trace = Trace(self.policy)
        start = monotonic_ns()
        failed = False
        try:
            yield trace
        except BaseException:
            failed = True
            raise
        finally:
            try:
                duration = micros(start)
                self.metrics.record(duration, failed)
                important = type(tags) in (tuple, list) and any(
                    type(tag) is str and tag in trace.policy.important_tags
                    for tag in tags[:64]
                )
                reasons = trace.policy.reasons(failed, trace.selected, important)
                if not reasons:
                    self.sampled_out += 1
                else:
                    self.enqueue(
                        name, trace, failed, duration, reasons, environment, release
                    )
            except Exception:  # noqa: BLE001 - do not mask customer exceptions
                self.dropped += 1

    def enqueue(
        self,
        name,
        trace,
        failed,
        duration,
        reasons,
        environment="unknown",
        release="unknown",
    ):
        event = {
            "reasons": reasons,
            "id": str(uuid4()),
            "operation": name
            if type(name) is str and name in ("login", "search", "agent")
            else "request",
            "failed": failed,
            "duration_us": duration,
            "spans": trace.spans,
            "truncated": trace.truncated,
        }
        if type(environment) is str and environment in (
            "development",
            "staging",
            "production",
            "test",
        ):
            event["environment"] = environment
        if (
            type(release) is str
            and len(release) <= 21
            and re.fullmatch(
                r"v(?:0|[1-9][0-9]{0,3})(?:\.(?:0|[1-9][0-9]{0,3})){0,3}", release
            )
        ):
            event["release"] = release
        with self.lifecycle:
            if self.closed.is_set():
                raise Full
            self.queue.put_nowait(json.dumps(event).encode())

    def close(self, timeout=4):
        with self.lifecycle:
            self.closed.set()
        self.worker.join(timeout)
        return not self.worker.is_alive()
