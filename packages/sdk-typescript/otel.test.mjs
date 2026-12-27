import test from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { once } from "node:events";
import { TracerProvider } from "@opentelemetry/sdk-trace";
import { SpanStatusCode } from "@opentelemetry/api";
import { request_bridge, Client } from "./dist/index.js";

test("real OTel spans, concurrent HTTP requests, nested hooks and privacy", async () => {
  const requests = [];
  const bridge = request_bridge({
    record(data) {
      requests.push(data);
      return true;
    },
  });
  const provider = new TracerProvider({ spanProcessors: [bridge.processor] });
  const tracer = provider.getTracer("local-test");
  const server = createServer(async (req, res) => {
    const count = req.url === "/a" ? 1 : 2;
    const answer = await bridge.run(
      { operation: count === 1 ? "login" : "search" },
      () =>
        bridge.run({ operation: "agent" }, async () => {
          const span = tracer.startSpan("private operation", {
            attributes: {
              "agentwatch.kind": "vector_search",
              "agentwatch.result_count": count,
              prompt: "private",
            },
          });
          await new Promise((resolve) =>
            setTimeout(resolve, count === 1 ? 25 : 2),
          );
          span.addEvent("private event").end();
          const generation = tracer.startSpan("private", {
            attributes: { "agentwatch.kind": "generation" },
          });
          generation
            .setStatus({ code: SpanStatusCode.ERROR, message: "private" })
            .end();
          return "ok";
        }),
    );
    res.end(answer);
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  try {
    const root = "http://127.0.0.1:" + server.address().port;
    const answers = await Promise.all(
      ["/a", "/b"].map(async (path) => (await fetch(root + path)).text()),
    );
    assert.deepEqual(answers, ["ok", "ok"]);
    assert.equal(requests.length, 2);
    for (const data of requests) {
      assert.equal(data.spans.length, 2);
      assert.equal(
        data.spans[0].result_count,
        data.operation === "login" ? 1 : 2,
      );
      assert.equal(data.spans[1].error, true);
      assert.equal(data.failed, false);
    }
    assert.ok(!JSON.stringify(requests).includes("private"));
  } finally {
    server.close();
    await provider.shutdown();
  }
});

test("late spans, overflow, failure passthrough and one aggregate per scope", async (t) => {
  const wire = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    wire.push(JSON.parse(options.body));
    return Response.json({ status: "created" });
  });
  const client = new Client("https://example.invalid", "test", 4, 1);
  const bridge = request_bridge(client);
  const provider = new TracerProvider({ spanProcessors: [bridge.processor] });
  const tracer = provider.getTracer("local-test");
  let late;
  const failure = new Error("private");
  await assert.rejects(
    bridge.run({ operation: "agent" }, async () => {
      late = tracer.startSpan("private");
      for (let i = 0; i < 70; i++) tracer.startSpan("private").end();
      throw failure;
    }),
    (error) => error === failure,
  );
  late.end();
  await provider.shutdown();
  await client.close();
  assert.equal(wire.length, 2);
  assert.equal(wire[0].spans.length, 64);
  assert.equal(wire[0].truncated, true);
  assert.equal(wire[0].failed, true);
  assert.equal(wire[1].requests, 1);
  assert.equal(wire[1].failures, 1);
  assert.ok(!JSON.stringify(wire).includes("private"));
});
