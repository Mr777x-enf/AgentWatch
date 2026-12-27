/** Bind completed spans to an explicitly scoped Node request, not to a global exporter. */
import { AsyncLocalStorage } from "node:async_hooks";
import { from_otel, type CompletedSpan } from "./adapters.ts";
import type { SpanInput, TraceInput } from "./index.ts";

interface Scope {
  spans: SpanInput[];
  finished: boolean;
}

export function request_bridge(client: { record(input: TraceInput): boolean }) {
  const scopes = new AsyncLocalStorage<Scope>();
  const owners = new WeakMap<object, Scope>();
  let stopped = false;
  const processor = {
    onStart(span: object) {
      const scope = scopes.getStore();
      if (!stopped && scope && !scope.finished) owners.set(span, scope);
    },
    onEnd(span: CompletedSpan) {
      const scope = owners.get(span);
      owners.delete(span);
      // Keep one overflow marker so the existing envelope marks truncation.
      if (!stopped && scope && !scope.finished && scope.spans.length < 65)
        scope.spans.push(from_otel(span));
    },
    async forceFlush() {},
    async shutdown() {
      stopped = true;
    },
  };
  async function run<T>(
    metadata: Pick<
      TraceInput,
      "operation" | "release" | "environment" | "tags"
    >,
    handle: () => Promise<T>,
  ): Promise<T> {
    const parent = scopes.getStore();
    if (stopped || (parent && !parent.finished)) return handle();
    const scope: Scope = { spans: [], finished: false };
    const start = process.hrtime.bigint();
    return scopes.run(scope, async () => {
      let failed = false;
      try {
        return await handle();
      } catch (error) {
        failed = true;
        throw error;
      } finally {
        scope.finished = true;
        try {
          client.record({
            ...metadata,
            failed,
            spans: scope.spans,
            duration_us: Number((process.hrtime.bigint() - start) / 1000n),
          });
        } catch {
          /* Instrumentation cannot replace an application result. */
        }
      }
    });
  }
  return { processor, run };
}
