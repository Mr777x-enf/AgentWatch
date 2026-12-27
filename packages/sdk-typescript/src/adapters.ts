import type { SpanInput } from "./index.ts";

/** Structural subset of a completed OTel JS span; ignore name, events, baggage and resource. */
export interface CompletedSpan {
  duration: readonly [number, number];
  attributes: Readonly<Record<string, unknown>>;
  status: { code: number };
}

export function from_otel(span: CompletedSpan): SpanInput {
  const [seconds, nanos] = span.duration;
  const a = span.attributes;
  const label = a["agentwatch.kind"];
  const out: SpanInput = {
    name:
      label === "vector_search" || label === "generation" || label === "tool"
        ? label
        : "other",
    elapsed_us: seconds * 1e6 + Math.floor(nanos / 1000),
    error: span.status.code === 2,
  };
  for (const key of ["result_count", "cost_micros", "latency_ms"]) {
    const count = a["agentwatch." + key];
    if (
      typeof count === "number" &&
      Number.isInteger(count) &&
      count >= 0 &&
      count <= 1e9
    )
      out[key] = count;
  }
  return out;
}

export interface Usage {
  input: number;
  output: number;
}
export type UsageAdapter = (
  usage: Readonly<Record<string, unknown>>,
) => Usage | null;

function counters(input: string, output: string): UsageAdapter {
  return (usage) => {
    const a = usage[input],
      b = usage[output];
    if (
      typeof a !== "number" ||
      typeof b !== "number" ||
      !Number.isSafeInteger(a) ||
      !Number.isSafeInteger(b) ||
      a < 0 ||
      b < 0
    )
      return null;
    return { input: a, output: b };
  };
}

// Offline adapters for caller-supplied usage objects only. No pricing assumptions.
export const chat_usage = counters("prompt_tokens", "completion_tokens");
export const message_usage = counters("input_tokens", "output_tokens");

export function summarize(spans: readonly SpanInput[]) {
  const durations = spans
    .map((s) => s.elapsed_us)
    .filter((n) => Number.isSafeInteger(n) && n >= 0)
    .sort((a, b) => a - b);
  const retrievals = spans.filter(
    (s) =>
      s.name === "vector_search" &&
      typeof s.result_count === "number" &&
      Number.isSafeInteger(s.result_count) &&
      s.result_count >= 0,
  );
  return {
    measured: durations.length,
    p95_us: durations[Math.ceil(durations.length * 0.95) - 1] ?? null,
    retrievals: retrievals.length,
    empty_rate: retrievals.length
      ? retrievals.filter((s) => s.result_count === 0).length /
        retrievals.length
      : null,
    failures: spans.filter((s) => s.error === true).length,
  };
}
