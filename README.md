# AgentWatch
Follow an AI request from retrieval to answer, inspect evidence and test a candidate before changing code. Start with [progress](PROGRESS.md), [local setup](DEPLOYMENT.md) and [tests](TESTING.md). The [roadmap](ROADMAP.md) describes targets, not shipped capabilities.
 
Discovery: empty project directory inside a parent Desktop Git checkout. No local product PDF, earlier instructions, application, BuggKill sources or evaluations supplied. No verified production economics. Synthetic integration only; leave sibling projects untouched.

## First run (PowerShell)
With PostgreSQL 18 bin on PATH and the supplied environment installed:
 
    .\.venv\Scripts\python.exe local.py
 
Choose a new disposable password. Open http://127.0.0.1:8000/ as demo. Select login, inspect both incidents and choose Test simulated re-index. Ctrl+C ends the disposable session. See [deployment](DEPLOYMENT.md) for clean installation.
 
[Design](DESIGN.md) · [ADRs](DECISIONS.md) · [source map](STRUCTURE.md) · [roadmap](ROADMAP.md) · [API](API.md) · [database](DATABASE.md) · [security](SECURITY.md) · [changes](CHANGELOG.md)

## Monitoring reliability
The demo retains all six fixtures. Normal clients sample 25% of ordinary requests plus failures, selected tools and important tags. To load [agentwatch.yaml](agentwatch.yaml) explicitly:

    from agentwatch import Client
    client = Client(url, ingest_key, config_path="agentwatch.yaml")
    with client.start_trace("search", tags=("critical",)) as trace:
        with trace.span("vector_search") as step:
            step["result_count"] = 0
    print(client.metrics.snapshot())
    client.close()

Use one client per process, close after producers stop, and never use the explorer password as an ingestion key. Expand **Latency, limits and sampling settings** to inspect all-request counters, quota usage and policy revisions. See [admin setup](DEPLOYMENT.md).

### Preview a monitoring change
Open **Latency, limits and sampling settings**. Enter an override such as {"ordinary_rate":0.1} and warning levels such as 40, 70, 95, 100. **Preview impact** is read-only and needs no admin key. The forecast covers ordinary traffic only, not new failure, tag or tool matches. **Save revision** requires the project admin key. Check failure group coverage to see refused attempts and groups with no admitted example.

## Evaluation center
Start the demo and open [Evaluations](http://127.0.0.1:8000/evaluations). In the synthetic dataset choose **Use as baseline** beside Baseline. Re-indexed improves Hit@5 from 2/3 to 3/3 and MRR@5 from 0.500 to 0.833. Expand login: the expired-token answer still differs from the reference. Retrieval does not establish correctness.

Viewer credentials allow inspection and JSON export. For writes, set AGENTWATCH_ADMIN_KEY before launch as described in [deployment](DEPLOYMENT.md). Import [a sample dataset](docs/examples/dataset.json) or edit the JSON. Keep the name when saving versions. Under Run evaluation, paste [observations](docs/examples/observations.json), give the run a label and submit. Ranked results are supplied, not fetched. Use only permitted, non-sensitive examples. The optional local judge checks literal text only, makes no model calls and has independent monthly sample counts. No live provider is configured.

## Incident center
Open [Incidents](http://127.0.0.1:8000/incidents) or select **Empty retrieval** on the synthetic login trace. Inspect the requested v2 versus indexed v1 evidence, read the uncertainty and copy the manual investigation. Use the representative trace link to inspect the actual spans. A revision mismatch does not prove why login failed.

For release comparisons supply optional environment and numeric version labels:

    with client.start_trace("search", environment="staging", release="v2.10.1") as trace:
        with trace.span("vector_search") as step:
            step["result_count"] = 0

Counts describe admitted observations, not total application failure rates. The six-trace fixture intentionally shows insufficient data for a reliable trend. Use the separate admin key to change status or assignment. A new admitted occurrence reopens a resolved incident; a replay does not. See [comparison rules](DESIGN.md). No automated repair is performed.

## Offline fix review (synthetic only)
From the project root in PowerShell:

    .\.venv\Scripts\python.exe local.py --admin

Choose a temporary viewer password and a different admin key (24+ characters) in the terminal. Blank admin key means read-only. Sign in as demo and open **Login → Empty retrieval → Review offline fix**. Inspect the synthetic sample v2 manifest scope and $0 cap. To run this fixture, explicitly allow fixture access and approve the checks, then enter the admin key. Inspect the diff and five controls. Preparing a local PR draft is a separate decision; download the Markdown or decline. No checkout, model, GitHub request or payment is involved. The ordinary start command remains read-only unless an admin environment key is provided.

Only seeded login incidents offer this workflow. Do not supply customer files or credentials. The disposable child process is not a security boundary for untrusted code.

## Sandbox billing
Run the demo with --admin. Follow Billing from Incidents or open /billing. Free starts at zero. To simulate Pro, use the [billing API](API.md) with the separate admin bearer key. Each approved sandbox invoice simulates $30 ($20 platform and $10 credit); no card, external service, automatic renewal or real charge. Demo data disappears on shutdown. No change to monitoring limits or offline fixes.

## Local release checks
With the development environment activated, run python drill.py for a synthetic database recovery and ingestion check, then python check_sdk.py to build and test a temporary SDK wheel. Neither command deploys or publishes. See [operations](DEPLOYMENT.md) and [benchmark method](TESTING.md).

## TypeScript trace SDK (local, Node 24.14)
In [packages/sdk-typescript](packages/sdk-typescript) run npm ci --ignore-scripts then npm test. After building, use the following from that folder in a server-side ESM application with a provisioned ingestion key. The demo does not print the key; the [cross-client test](tests/test_clients.py) provisions a disposable one automatically.

```js
import { Client } from "./dist/index.js";
const client = new Client("http://127.0.0.1:8000", process.env.AGENTWATCH_INGEST_KEY);
client.record({ operation: "search", duration_us: 500,
  spans: [{ name: "vector_search", elapsed_us: 100, result_count: 0 }] });
await client.close(); // at application shutdown, not per request
```

Use from_otel on completed spans before recording them. See [wire contract and limitations](API.md). No browser secrets, dependency on a live model, or npm publication.

Node now exports request totals, failures and latency buckets even for sampled-out requests. For remote sampling use new Client(base, key, 64, 0.25, "hybrid") and await client.refresh() before recording if startup policy matters. The default remains local sampling. Always await client.close() before exit: background timers do not keep Node running.

## Project overview
With the demo running, open /dashboard using the same viewer credentials, or choose Overview from the trace explorer. Select an operation in Trace mix, search by ID or release, and open a trace or monthly failure group. Refresh reloads the snapshot and clears filters.

## Workspace navigation
Overview, Trace explorer, Incidents, Evaluations, Billing and Sampling share a navigation menu. Fix review opens from an eligible incident. Search recent traces by operation or trace ID on the explorer. Span bars compare elapsed times with the longest recorded span, not start offsets. On narrow screens the overview table stacks trace fields without hiding filters.

## Persistent development and Node OpenTelemetry
For restartable local data, see [local persistence](DEPLOYMENT.md). The existing demo still discards its database. Before cross-client tests, install pinned development dependencies with npm ci --ignore-scripts in packages/sdk-typescript.

Use a single bridge per client and register its processor on the application's tracing provider. Await the complete request handler, including span endings. Do not separately call client.record for the same request.

```js
import { Client, request_bridge } from "./dist/index.js";
import { TracerProvider } from "@opentelemetry/sdk-trace";
const client = new Client("http://127.0.0.1:8000", process.env.AGENTWATCH_INGEST_KEY);
const bridge = request_bridge(client);
const provider = new TracerProvider({ spanProcessors: [bridge.processor] });
const tracer = provider.getTracer("search");
await bridge.run({ operation: "search" }, async () => {
  const span = tracer.startSpan("lookup");
  try {
    span.setAttribute("agentwatch.kind", "vector_search");
    span.setAttribute("agentwatch.result_count", 0);
  } finally { span.end(); }
});
await provider.shutdown();
await client.close();
```

## Named team access
Start the local demo with --admin or migrate your persistent development database. Open Team and enter the project admin key to create a viewer or developer. Save the generated credentials immediately; they are shown once. Use a separate browser profile to sign in with the new username and password. Developers can paste their separate triage key into the incident form. Revoke and recreate a member to replace credentials. These accounts do not grant billing administration or fix approval.

On Team, enter the project admin key and select **View audit log** to see the latest 100 member creations, revocations and incident triage changes. Match developer IDs to the member list. Project admin indicates the shared key, not an individual identity.

## Delegated team administration
On Team, use the project admin key to issue a Team admin login. Save the separate team key once. It can list members, manage viewers and developers, and read audit history. It cannot issue or revoke team admins, perform triage directly, configure sampling, approve fixes or administer billing. Basic login attempts are throttled; wait one minute after a 429 before retrying.

### Offline evaluation provider
Before launching, optionally set `$env:AGENTWATCH_JUDGE = "local/normalized-v1"` in PowerShell. This finds case-insensitive evidence across whitespace differences in the first five excerpts. It does not change exact reference matching or infer correctness. Remove the variable to restore literal matching. No API key or network required.

### Try the sandbox credit flow
With simulated credits available in Billing, open an answered run in Evaluations and expand Sandbox trial. Review the quote, check approval and enter the project admin key. This runs normalized matching locally once per run, separately from free sampling. It never calls an external provider or charges real money.

The local launcher checks for interrupted sandbox trials on startup and once per minute. After five minutes, unfinished normalized trials are marked failed and their simulated credits returned to the original grant. Refresh Evaluations to see the receipt. Running the API alone does not start maintenance.

### Optional live evidence check (dashboard and API)
Offline operation is unchanged. To opt in, configure AGENTWATCH_LIVE_PROJECT with one project UUID and OPENAI_API_KEY in the server process, then migrate through 018. Never put the provider key in the browser or commit it. Only an explicitly approved [live request](API.md) exports an answer and up to five excerpts to OpenAI. Review the text for secrets first. This uses real provider billing, not sandbox credits. Leave disabled unless authorized.

In Evaluations, expand an answered case with evidence in its top five results, then OpenAI evidence check. Review the exact JSON and rate assumption before approving export and payment separately. Use Look up receipt with your project admin key to read results without sending data, even when live checks are disabled.

Set AGENTWATCH_LIVE_MONTHLY_MICROS consistently across server workers for the authorized project. Missing or invalid values permit no new paid checks. Units are micro-USD (1,000,000 = USD 1). Budget estimates reset by UTC claim month and are not a provider billing guarantee. To resolve an unknown receipt, verify the final cost against provider records, then use Look up receipt and Record verified cost. This cannot refund or repeat a request.

Under Evaluations, open Live receipts & audit history. Use the project admin key to search across runs by case or run ID. Select a result to open the case, then look up its receipt before verifying any cost. Searching never sends evidence. The key is cleared after each search; re-enter it for older records.

For named attribution, enter your own Team admin key alongside the project admin key when approving a live check or recording a verified amount. Audit history retains the username and membership ID even after revocation. Without a team key, new actions show Shared project admin. Never share the project key merely to enable attribution.

Set AGENTWATCH_REQUIRE_LIVE_ACTOR=1 on every server worker to require a current Team admin key alongside the project admin key for live approvals and reconciliations. The default is optional. Receipt lookup and search still need only the project admin key. In audit history, choose Filter by this administrator, then enter the project key and search. The membership ID distinguishes reused usernames.

### Show AgentWatch without setup
Double-click [AgentWatch-Demo.html](AgentWatch-Demo.html) to present a four-step offline walkthrough. Follow Inspect trace, Investigate incident and Compare results. This standalone sample uses synthetic data, not a live backend. It requires no credentials, payment setup or database.

Choose Try a search to compare the sample indexes. Start with login / v2 / sample, then switch to private to demonstrate access denial. Run comparison changes only the interactive result, not the four fixed regression inputs.
