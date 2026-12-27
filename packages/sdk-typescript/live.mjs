import { Client, envelope, request_bridge } from "./src/index.ts";
import { TracerProvider } from "@opentelemetry/sdk-trace";
import fixture from "./fixture.json" with { type: "json" };
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";

const { url, key } = JSON.parse(readFileSync(0, "utf8"));
const client = new Client(url, key, 1, 1, "hybrid");
await client.refresh();
assert.equal(client.version, 1);
assert.equal(
  client.record({
    operation: "request",
    duration_us: 5001,
    spans: [],
    failed: true,
  }),
  false,
);
assert.equal(client.sampled_out, 1);
assert.ok(client.record(fixture));
await client.close();
assert.equal(client.sent, 1);
assert.equal(client.metrics_lost, 0);
const instrumented = new Client(url, key, 2, 0);
const bridge = request_bridge(instrumented);
const provider = new TracerProvider({ spanProcessors: [bridge.processor] });
const tracer = provider.getTracer("fixture");
await bridge.run({ operation: "agent", environment: "test" }, async () => {
  tracer
    .startSpan("private", {
      attributes: {
        "agentwatch.kind": "vector_search",
        "agentwatch.result_count": 3,
        prompt: "private",
      },
    })
    .end();
  await bridge.run({ operation: "request" }, async () => {
    tracer
      .startSpan("private generation", {
        attributes: { "agentwatch.kind": "generation", response: "private" },
      })
      .end();
  });
});
await provider.shutdown();
await instrumented.close();
assert.equal(instrumented.sent, 1);
assert.equal(instrumented.metrics_lost, 0);
const event = envelope(fixture, 0);
async function post(data, token) {
  const response = await fetch(url + "/v1/ingest/traces", {
    method: "POST",
    redirect: "error",
    signal: AbortSignal.timeout(5000),
    headers: {
      Authorization: "Bearer " + token,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(data),
  });
  await response.body?.cancel();
  return response.status;
}
assert.equal(await post(event, "invalid"), 401);
for (const patch of fixture.denied)
  assert.equal(await post({ ...event, ...patch }, key), 422);
