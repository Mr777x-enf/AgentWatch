import { randomUUID } from "node:crypto";

const bounds = [
  1000, 5000, 10000, 50000, 100000, 500000, 1000000, 5000000, 30000000,
];

export class Interval {
  requests = 0;
  failures = 0;
  buckets: number[] = Array(bounds.length + 1).fill(0);

  record(duration: number, failed: boolean) {
    const index = bounds.findIndex((limit) => duration <= limit);
    const bucket = index < 0 ? bounds.length : index;
    this.buckets[bucket] = this.buckets[bucket]! + 1;
    this.requests++;
    if (failed) this.failures++;
  }

  take() {
    const body = JSON.stringify({
      id: randomUUID(),
      requests: this.requests,
      failures: this.failures,
      buckets: this.buckets,
    });
    this.requests = this.failures = 0;
    this.buckets.fill(0);
    return body;
  }
}

export type Mode = "local" | "hybrid" | "dashboard";

export function defaults(ordinary_rate = 0.25) {
  return {
    ordinary_rate,
    capture_failures: true,
    tools: ["vector_search"],
    important_tags: ["critical", "payment", "authentication"],
  };
}

function fields(
  value: unknown,
  allowed: string[],
): asserts value is Record<string, unknown> {
  if (
    !value ||
    typeof value !== "object" ||
    Array.isArray(value) ||
    Object.keys(value).some((k) => !allowed.includes(k))
  )
    throw new Error("invalid policy fields");
}

function rate(value: unknown): number {
  if (typeof value !== "number" || !(value >= 0 && value <= 1))
    throw new Error("invalid rate");
  return value;
}

function selectors(value: unknown): string[] {
  if (
    !Array.isArray(value) ||
    value.length > 32 ||
    !value.every(
      (v) => typeof v === "string" && /^[a-zA-Z0-9_.-]{1,64}$/.test(v),
    )
  )
    throw new Error("invalid selectors");
  return [...new Set<string>(value)];
}

export function resolve(
  data: unknown,
  previous: number,
  base: ReturnType<typeof defaults>,
) {
  fields(data, ["version", "sampling", "rate_cap"]);
  const { version, sampling, rate_cap = 1 } = data;
  if (
    typeof version !== "number" ||
    !Number.isSafeInteger(version) ||
    version < previous
  )
    throw new Error("invalid version");
  fields(sampling, Object.keys(base));
  const merged = { ...base, ...sampling };
  if (typeof merged.capture_failures !== "boolean")
    throw new Error("invalid failure policy");
  return {
    version,
    policy: {
      ordinary_rate: Math.min(rate(merged.ordinary_rate), rate(rate_cap)),
      capture_failures: merged.capture_failures,
      tools: selectors(merged.tools),
      important_tags: selectors(merged.important_tags),
    },
  };
}
