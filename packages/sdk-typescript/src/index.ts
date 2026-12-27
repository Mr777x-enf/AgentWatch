/** Node-only, metadata-only trace exporter. */
import { randomUUID } from "node:crypto";
import { setTimeout as delay } from "node:timers/promises";

import { defaults, Interval, resolve, type Mode } from "./monitoring.ts";
export type { Mode } from "./monitoring.ts";

export interface SpanInput {
  name: string;
  elapsed_us: number;
  [key: string]: unknown;
}
export interface TraceInput {
  operation: string;
  duration_us: number;
  spans: readonly SpanInput[];
  environment?: string;
  release?: string;
  failed?: boolean;
  tags?: readonly string[];
}

function bounded(value: unknown, limit = 1e9): value is number {
  return (
    typeof value === "number" &&
    Number.isInteger(value) &&
    value >= 0 &&
    value <= limit
  );
}

function clean_span(input: SpanInput) {
  const { name: label, elapsed_us } = input;
  if (!bounded(elapsed_us, 1e15)) throw new RangeError("invalid duration");
  const name = ["vector_search", "generation", "tool"].includes(label)
    ? label
    : "other";
  const out: Record<string, unknown> = { name, elapsed_us };
  for (const field of ["result_count", "latency_ms", "cost_micros"]) {
    const value = input[field];
    if (bounded(value)) out[field] = value;
  }
  for (const field of [
    "error",
    "invalid",
    "ignored",
    "missing_file",
    "no_progress",
  ]) {
    const value = input[field];
    if (typeof value === "boolean") out[field] = value;
  }
  for (const field of ["requested", "indexed"]) {
    const value = input[field];
    if (value === "v1" || value === "v2") out[field] = value;
  }
  return out;
}

export function envelope(input: TraceInput, rate = 0.25) {
  return select(input, defaults(rate));
}

function select(input: TraceInput, policy: ReturnType<typeof defaults>) {
  const rate = policy.ordinary_rate;
  const { duration_us } = input;
  if (
    !bounded(duration_us, 1e15) ||
    !Number.isFinite(rate) ||
    rate < 0 ||
    rate > 1
  )
    throw new RangeError("invalid trace settings");
  const spans = input.spans.slice(0, 64).map(clean_span);
  const reasons: string[] = [];
  if (Math.random() < rate) reasons.push("random");
  if (policy.capture_failures && input.failed === true) reasons.push("failure");
  if (input.spans.some((s) => policy.tools.includes(s.name)))
    reasons.push("selected_tool");
  if (
    input.tags?.slice(0, 64).some((tag) => policy.important_tags.includes(tag))
  )
    reasons.push("critical_tag");
  if (!reasons.length) return null;
  const { operation, environment, release } = input;
  return {
    id: randomUUID(),
    reasons,
    spans,
    failed: input.failed === true,
    duration_us,
    truncated: input.spans.length > 64,
    operation: ["login", "search", "agent"].includes(operation)
      ? operation
      : "request",
    ...(environment &&
    ["development", "staging", "production", "test"].includes(environment)
      ? { environment }
      : {}),
    ...(typeof release === "string" &&
    /^v(?:0|[1-9][0-9]{0,3})(?:\.(?:0|[1-9][0-9]{0,3})){0,3}$/.test(release)
      ? { release }
      : {}),
  };
}

async function read_json(response: Response, limit: number): Promise<unknown> {
  const reader = response.body?.getReader();
  if (!reader) return;
  const bytes = new Uint8Array(limit);
  let size = 0;
  while (true) {
    const chunk = await reader.read();
    if (chunk.done) break;
    if (chunk.value.length > bytes.length - size) {
      await reader.cancel();
      return;
    }
    bytes.set(chunk.value, size);
    size += chunk.value.length;
  }
  return JSON.parse(new TextDecoder().decode(bytes.subarray(0, size)));
}

export class Client {
  #url: URL;
  #key: string;
  #capacity: number;
  #mode: Mode;
  #base: ReturnType<typeof defaults>;
  #policy: ReturnType<typeof defaults>;
  #interval = new Interval();
  #flush?: Promise<void> | undefined;
  #refresh?: Promise<void> | undefined;
  #timers: NodeJS.Timeout[] = [];
  #version = 0;
  get version() {
    return this.#version;
  }
  config_errors = 0;
  metrics_lost = 0;
  #closed = false;
  #pending = 0;
  #tail = Promise.resolve();
  sent = 0;
  dropped = 0;
  sampled_out = 0;
  quota_denied = 0;

  constructor(
    base: string,
    key: string,
    capacity = 64,
    rate = 0.25,
    mode: Mode = "local",
  ) {
    const url = new URL(base);
    if (
      url.username ||
      url.password ||
      url.search ||
      url.hash ||
      (url.protocol !== "https:" &&
        !(
          url.protocol === "http:" &&
          ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname)
        ))
    )
      throw new Error("HTTPS required outside loopback");
    if (
      !Number.isSafeInteger(capacity) ||
      capacity < 1 ||
      !Number.isFinite(rate) ||
      rate < 0 ||
      rate > 1
    )
      throw new RangeError("invalid exporter settings");
    url.pathname = url.pathname.replace(/\/+$/, "") + "/v1/ingest/traces";
    this.#url = url;
    this.#key = key;
    this.#capacity = capacity;
    if (!["local", "hybrid", "dashboard"].includes(mode))
      throw new Error("invalid mode");
    this.#mode = mode;
    this.#base = defaults(mode === "dashboard" ? 0.25 : rate);
    this.#policy = this.#base;
    this.#timers.push(
      setInterval(() => void this.flush_metrics(), 5000).unref(),
    );
    if (mode !== "local") {
      void this.refresh();
      this.#timers.push(setInterval(() => void this.refresh(), 60000).unref());
    }
  }

  refresh(): Promise<void> {
    if (this.#closed || this.#mode === "local") return Promise.resolve();
    return (this.#refresh ??= this.#load().finally(() => {
      this.#refresh = undefined;
    }));
  }

  async #load() {
    try {
      const response = await fetch(new URL("../sdk/config", this.#url), {
        headers: { Authorization: "Bearer " + this.#key },
        redirect: "manual",
        signal: AbortSignal.timeout(2000),
      });
      if (response.status !== 200) {
        await response.body?.cancel();
        throw new Error("unavailable");
      }
      const next = resolve(
        await read_json(response, 16384),
        this.#version,
        this.#base,
      );
      this.#policy = next.policy;
      this.#version = next.version;
    } catch {
      this.config_errors++;
    }
  }

  flush_metrics(): Promise<void> {
    if (this.#flush) return this.#flush;
    if (!this.#interval.requests) return Promise.resolve();
    const count = this.#interval.requests;
    this.#flush = this.#send(this.#interval.take(), true)
      .then((ok) => {
        if (!ok) this.metrics_lost += count;
      })
      .finally(() => {
        this.#flush = undefined;
      });
    return this.#flush;
  }

  record(input: TraceInput): boolean {
    try {
      if (this.#closed || !bounded(input.duration_us, 1e15))
        throw new Error("unavailable");
      this.#interval.record(input.duration_us, input.failed === true);
      const data = select(input, this.#policy);
      if (!data) {
        this.sampled_out++;
        return false;
      }
      if (this.#pending >= this.#capacity) throw new Error("queue full");
      const body = JSON.stringify(data);
      this.#pending++;
      this.#tail = this.#tail
        .then(async () => {
          if (!(await this.#send(body, false))) this.dropped++;
        })
        .finally(() => {
          this.#pending--;
        });
      return true;
    } catch {
      this.dropped++;
      return false;
    }
  }

  async #send(body: string, metrics: boolean): Promise<boolean> {
    for (let attempt = 0; attempt < 3; attempt++) {
      if (attempt) await delay(50 * attempt);
      try {
        const response = await fetch(
          metrics ? new URL("metrics", this.#url) : this.#url,
          {
            method: "POST",
            redirect: "manual",
            body,
            signal: AbortSignal.timeout(2000),
            headers: {
              "Content-Type": "application/json",
              Authorization: "Bearer " + this.#key,
            },
          },
        );
        if (response.status === 200) {
          const result = await read_json(response, 1024);
          const status =
            result && typeof result === "object" && "status" in result
              ? result.status
              : undefined;
          if (!metrics && status === "quota") {
            this.quota_denied++;
            return true;
          }
          if (status === "created" || status === "duplicate") {
            if (!metrics) this.sent++;
            return true;
          }
          break;
        }
        await response.body?.cancel();
        if (response.status < 500 && response.status !== 429) break;
      } catch {
        /* Retry the same UUID; never log payloads or failures. */
      }
    }
    return false;
  }

  async close(): Promise<void> {
    this.#closed = true;
    for (const timer of this.#timers) clearInterval(timer);
    await Promise.all([this.#tail, this.#refresh, this.#flush]);
    await this.flush_metrics();
  }
}
export * from "./adapters.ts";
export { request_bridge } from "./otel.ts";
