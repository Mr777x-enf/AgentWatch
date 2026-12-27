import test from "node:test";
import assert from "node:assert/strict";
import {
  Client,
  envelope,
  from_otel,
  summarize,
  chat_usage,
  message_usage,
} from "./dist/index.js";
import fixture from "./fixture.json" with { type: "json" };

test("metadata, selection, bounded spans and destinations", () => {
  const event = envelope(fixture, 0);
  assert.deepEqual(event.reasons, ["selected_tool"]);
  assert.equal(JSON.stringify(event).includes("private"), false);
  assert.equal(envelope({ ...fixture, spans: [] }, 0), null);
  const full = envelope(
    { ...fixture, spans: Array(65).fill(fixture.spans[0]) },
    0,
  );
  assert.equal(full.spans.length, 64);
  assert.equal(full.truncated, true);
  assert.throws(() => new Client("http://example.org", "test"));
  assert.throws(() => new Client("https://user@example.org", "test"));
});

test("retry identity, queue bound, quota and redirect denial", async (t) => {
  const bodies = [];
  const statuses = [503, 200, 200, 302];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    if (url.pathname.endsWith("/metrics")) {
      assert.equal(JSON.parse(options.body).requests, 4);
      return Response.json({ status: "created" });
    }
    assert.equal(options.redirect, "manual");
    bodies.push(options.body);
    return Response.json(
      { status: bodies.length === 3 ? "quota" : "duplicate" },
      { status: statuses.shift() },
    );
  });
  const client = new Client("https://example.invalid", "test", 3);
  for (let i = 0; i < 3; i++) assert.ok(client.record(fixture));
  assert.equal(client.record(fixture), false);
  await client.close();
  assert.equal(bodies[0], bodies[1]);
  assert.equal(bodies.length, 4);
  assert.deepEqual(
    [client.sent, client.dropped, client.quota_denied],
    [1, 2, 1],
  );
  assert.equal(client.record(fixture), false);
});

test("reject oversized acknowledgements", async (t) => {
  t.mock.method(globalThis, "fetch", async () =>
    Response.json({ status: "created", data: "x".repeat(1024) }),
  );
  const client = new Client("https://example.invalid", "test");
  client.record(fixture);
  await client.close();
  assert.equal(client.dropped, 1);
});

test("offline usage, OTel allowlist and measured denominators", () => {
  const span = from_otel({
    duration: [0, 101000],
    status: { code: 2 },
    attributes: {
      "agentwatch.kind": "vector_search",
      "agentwatch.result_count": 0,
      prompt: "private",
    },
  });
  assert.equal(JSON.stringify(span).includes("private"), false);
  const unsafe = from_otel({
    duration: [0, 0],
    status: { code: 0 },
    attributes: {
      "agentwatch.kind": "private",
      "agentwatch.result_count": "private",
    },
  });
  assert.equal(JSON.stringify(unsafe).includes("private"), false);
  assert.deepEqual(
    summarize([span, { name: "vector_search", elapsed_us: 2 }]),
    { measured: 2, p95_us: 101, retrievals: 1, empty_rate: 1, failures: 1 },
  );
  assert.equal(summarize([]).empty_rate, null);
  assert.deepEqual(
    chat_usage({ prompt_tokens: 3, completion_tokens: 2 }),
    message_usage({ input_tokens: 3, output_tokens: 2 }),
  );
  assert.equal(chat_usage({ prompt_tokens: -1, completion_tokens: 0 }), null);
});

test("metrics include rejected and sampled requests; retry once with identical delta", async (t) => {
  const batches = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    if (url.pathname.endsWith("/metrics")) {
      batches.push(options.body);
      if (batches.length === 1) return new Response(null, { status: 503 });
    }
    return Response.json({ status: "created" });
  });
  const c = new Client("https://example.invalid", "test", 1, 0);
  for (const duration_us of [1000, 1001, 5000, 5001, 30000001]) {
    c.record({ operation: "request", spans: [], duration_us });
  }
  const flushing = c.flush_metrics();
  assert.ok(c.record({ ...fixture, failed: true }));
  assert.equal(c.record(fixture), false);
  await Promise.all([flushing, c.close(), c.close()]);
  assert.equal(batches.length, 3);
  assert.equal(batches[0], batches[1]);
  const { id, ...first } = JSON.parse(batches[0]);
  assert.deepEqual(first, {
    requests: 5,
    failures: 0,
    buckets: [1, 2, 1, 0, 0, 0, 0, 0, 0, 1],
  });
  const last = JSON.parse(batches[2]);
  assert.notEqual(last.id, id);
  assert.equal(last.requests, 2);
  assert.equal(last.failures, 1);
  assert.equal(c.metrics_lost, 0);
  assert.equal(c.dropped, 1);
});

test("cap updates, malformed or stale config, and last known good selectors", async (t) => {
  let config = {
    version: 2,
    rate_cap: 0,
    sampling: {
      tools: ["custom"],
      important_tags: ["chosen"],
      capture_failures: false,
    },
  };
  const traces = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    if (url.pathname === "/base/v1/sdk/config") return Response.json(config);
    if (url.pathname.endsWith("/traces")) traces.push(JSON.parse(options.body));
    return Response.json({ status: "created" });
  });
  const c = new Client("https://example.invalid/base", "test", 4, 1, "hybrid");
  await c.refresh();
  assert.equal(c.version, 2);
  for (const bad of [
    { version: 1, sampling: {} },
    { version: 3, sampling: { capture_prompts: true } },
    { version: 3, sampling: { tools: ["bad name"] } },
    { version: 4, sampling: {}, rate_cap: null },
    { version: 5, sampling: { capture_failures: 1 } },
  ]) {
    config = bad;
    await c.refresh();
  }
  assert.equal(c.config_errors, 5);
  assert.equal(c.version, 2);
  assert.equal(c.record({ ...fixture, failed: true }), false);
  assert.ok(
    c.record({
      ...fixture,
      spans: [{ name: "custom", elapsed_us: 0 }],
      tags: ["chosen"],
    }),
  );
  config = { version: 2, sampling: {}, rate_cap: 1 };
  await c.refresh();
  assert.ok(c.record({ ...fixture, spans: [] }));
  await c.close();
  assert.deepEqual(traces[0].reasons, ["selected_tool", "critical_tag"]);
  assert.equal(traces[0].spans[0].name, "other");
  assert.deepEqual(traces[1].reasons, ["random"]);
});

test("dashboard overrides local rate; denied metrics never count as trace loss", async (t) => {
  t.mock.method(globalThis, "fetch", async (url) => {
    if (url.pathname.endsWith("/config"))
      return Response.json({ version: 1, sampling: { ordinary_rate: 0 } });
    return new Response(null, { status: 403 });
  });
  const c = new Client("https://example.invalid", "test", 1, 1, "dashboard");
  await c.refresh();
  assert.equal(c.record({ ...fixture, spans: [] }), false);
  await c.close();
  assert.equal(c.metrics_lost, 1);
  assert.equal(c.dropped, 0);
});

test("intervals export only new requests and stop on close", async (t) => {
  const timers = new Map();
  t.mock.method(globalThis, "setInterval", (fn, ms) => {
    timers.set(ms, fn);
    return { unref: () => ms };
  });
  t.mock.method(globalThis, "clearInterval", (ms) => timers.delete(ms));
  let polls = 0;
  const batches = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    if (url.pathname.endsWith("/config")) {
      polls++;
      if (polls === 2) return new Response("x".repeat(16385));
      return Response.json({ version: 1, sampling: { ordinary_rate: 0 } });
    }
    batches.push(JSON.parse(options.body));
    return Response.json({ status: "created" });
  });
  const c = new Client("https://example.invalid", "test", 1, 1, "dashboard");
  await c.refresh();
  timers.get(60000)();
  await c.refresh();
  assert.equal(c.config_errors, 1);
  assert.equal(c.record({ ...fixture, spans: [] }), false);
  timers.get(5000)();
  await c.flush_metrics();
  assert.equal(batches.length, 1);
  timers.get(5000)();
  await c.close();
  assert.equal(timers.size, 0);
  assert.equal(batches.length, 1);
  assert.equal(polls, 2);
});
