# Proposed local contract
POST /v1/ingest/traces with project Bearer key and JSON envelope. Return trace UUID after commit. GET / with separate read credentials, optional trace selector. GET /health and /ready for probes. No cross-origin clients. Future batch, metrics, config and job APIs are not promised by this contract.

## Implemented routes
FastAPI exposes /openapi.json, /docs and /redoc. See [controllers](api.py), [SQL](storage.py), [rules](rules.py) and [tests](tests/test_slice.py). No rate limiting yet. No cookies or CORS grants. Database failures return 503; invalid selectors or envelopes 422 without reflected input.
 
- GET /health → 200 {"status":"ok"} (public process probe); GET /ready returns the same after querying projects. Neither takes parameters or mutates state.
- GET /?compare=true with HTTP Basic user demo and temporary viewer password returns HTML for the latest trace. Optional trace UUID selects one; 404 for absent or foreign, 401 for missing or invalid credentials. Reads latest 100 traces, ordered spans and project incident counts. Comparison only runs for the seeded login. No cursor yet. All GETs repeat safely.
- POST /v1/ingest/traces with Authorization: Bearer <project-key>, Content-Type: application/json and Content-Length up to 65536, no chunking (413). Example:
 
      {"id":"25e54d86-34a9-46a8-944a-0ffff102cc78","operation":"search","failed":false,"duration_us":20,"spans":[{"name":"vector_search","elapsed_us":12,"result_count":0}]}
 
  200 after commit: {"id":"25e54d86-34a9-46a8-944a-0ffff102cc78","status":"created"}. Same normalized body returns duplicate; changed body at same project/id returns 409. Invalid key 401. No client project override. Max 64 ordered spans, nonnegative times, bounded counts, no extra keys. See Envelope and Span in OpenAPI for enums. Writes traces, spans and incidents. No batch or metrics route yet.

## Phase 2 contract
All POSTs require JSON with Content-Length ≤65536, no chunking. Invalid bodies return 422, invalid credentials 401, unavailable database 503. No rate limits yet. [Handlers](api.py) call [storage](storage.py); see [contract tests](tests/test_reliability.py) and /openapi.json.

- POST /v1/ingest/traces additionally accepts reasons (up to four: random, failure, selected_tool, critical_tag). 200 status quota means details were refused; do not retry. Admission uses incoming body bytes. Replay of a retained id does not consume quota.
- POST /v1/ingest/metrics (ingest Bearer) → metric_batches. Example {"id":"25e54d86-34a9-46a8-944a-0ffff102cc78","requests":2,"failures":1,"buckets":[2,0,0,0,0,0,0,0,0,0]}. Returns id and status created or duplicate; changed replay 409. Positive total equals sum, failures ≤ requests. Ten disjoint upper-inclusive microsecond buckets: 1000, 5000, 10000, 50000, 100000, 500000, 1000000, 5000000, 30000000, overflow.
- GET /v1/sdk/config (ingest Bearer) → e.g. {"version":0,"sampling":{},"rate_cap":1}. Reads policies, usage_month, projects and metric_batches. No secrets or privacy toggles.
- GET /metrics (Basic demo viewer) → same fields plus requests, failures, buckets, upper_bounds_us (null for overflow), traces, spans, bytes, rejected attempts, priority_count, forecast, trace_limit, span_limit, byte_limit, retention_days. Current UTC month by receipt. No pagination. Example subset: {"requests":6,"failures":0,"traces":6}. No data from other projects.
- POST /v1/admin/config (separate admin Bearer) → policies. Example {"expected":0,"sampling":{"ordinary_rate":0.1}} → {"version":1}. Replace overrides atomically, stale revision or repeated request 409. Only ordinary_rate (0–1), capture_failures (boolean), tools and important_tags (≤32 selectors each) are valid. Roll back by saving earlier JSON against the latest revision.
- GET / displays the latest 20 revisions and metrics. GET /settings.js serves public static form logic without data. GETs are read-only.

## Coverage and settings revisions
POST /v1/config/preview uses viewer Basic authentication. Example JSON: {"expected":0,"sampling":{"ordinary_rate":0.4},"thresholds":[40,75,100]}. Example result with no traffic: {"ordinary":0,"before":0,"after":0,"effective_rate":0.4,"priority_changed":false}. No writes, charges, pagination or admin key. 401 invalid credentials, 409 stale version, 422 invalid draft, 413 body too large, 503 unavailable database. Same size and rate-limit rules as ingestion.

POST /v1/admin/config accepts that same body with the existing separate admin Bearer credential. Optional thresholds are 1–10 strictly increasing integers from 1 to 100. Omission or null preserves the previous levels, initially [50,75,90,100]. The dashboard displays the highest reached level; these warnings do not change the hard cap. Thresholds are excluded from SDK responses.

GET /metrics additionally returns thresholds, priority_forecast, reserved_refusals (subset of rejected) and coverage entries {fingerprint, admitted, refused}. Refused counts are attempts, not unique requests. A trace can cover multiple fingerprints. POST /v1/ingest/traces retains status quota for both protected and exhausted capacity, avoiding retry storms. See [controllers](api.py), [admission](storage.py), [pure policy](monitoring.py) and [tests](tests/test_reliability.py).

## Evaluations
[Router](evaluation_routes.py) → [storage](evaluation_storage.py), [scoring](evaluation.py), [offline adapter](judging.py). See /openapi.json for field-level validation and [tests](tests/test_evaluation.py). Reads use Basic demo viewer (except static JS). Writes use Authorization: Bearer <admin-key> and application/json; no ingest rights. 64 KiB body limit including Content-Length; no chunked transfer. Common failures: 401 credentials, 404 absent/foreign resource, 409 stale or conflicting request, 413 size, 422 invalid input, 503 database. No rate limiting. Use UUIDs for D (dataset), R (run) and a positive revision V.

Method and path | Input and purpose | Success and replay
---|---|---
GET /evaluations | Optional dataset=D, version=V, run=R, baseline=R2 | HTML, latest 50 runs per selected version, no cursor. Only compare same version and evaluator.
GET /evaluations.js | Public browser logic | JavaScript, no project data
GET /v1/datasets | List project datasets | Array of id, name, latest version; no pagination
POST /v1/datasets | [Dataset JSON](docs/examples/dataset.json), 1–100 unique cases | 201 id and version 1; duplicate name 409
POST /v1/datasets/D/versions?expected=1 | Same name and edited cases | 201 id and version 2; stale revision 409
GET /v1/datasets/D/versions/V | Export | JSON download in dataset input format
POST /v1/datasets/D/versions/V/runs | id (UUID), label and [observations](docs/examples/observations.json) array | 200 id and report with rows, scored, total, hit5, mrr5, answer_count, exact_match; identical id and input replays, changed replay 409
GET /v1/evaluations/R | Retrieve snapshot | Run, report, observations, reviews and samples
POST /v1/evaluations/R/reviews | {"case_id":"login","verdict":"incorrect"} | Echo input; replaces latest human verdict (correct, incorrect or uncertain)
POST /v1/evaluations/R/samples | {"population":"random","count":10} | requested, judge and results; identical retry replays stored sample, changed count 409, insufficient allowance 429

Each observation must match the case repository and commit. Provide up to 100 ranked file/symbol entries per case; only the first five affect scores. Optional excerpt is for local quotation checks. Missing rankings abstain; [] means miss. The example returns hit5=1, mrr5=0.5, exact_match=1. The offline judge samples up to 100 eligible answered cases at a time. Random and suspicious have independent 800/200 monthly counts; there is no token use or monetary cost.

## Incident contracts
[Routes](incident_routes.py) → [scoped storage](incident_storage.py) → [deterministic analysis](incidents.py); [acceptance tests](tests/test_incidents.py). No new rate limiter. Database failures return 503. Unauthorized credentials 401, missing or foreign UUIDs 404, invalid selectors or bodies 422.

- POST /v1/ingest/traces now accepts optional environment (development, staging, production, test or unknown) and release (unknown or v followed by 1–4 dot-separated integers from 0 to 9999 without leading zeros). For example add {"environment":"staging","release":"v2.10.1"} to an envelope. SDK omits invalid values; direct invalid input is rejected. Existing omitted fields retain their old replay digest. Response unchanged.
- GET /v1/incidents with viewer Basic authentication returns all project groups newest first. Example subset: [{"operation":"login","environment":"test","rule":"Empty retrieval","severity":"Low","affected":1,"admitted":1,"status":"Open"}]. Also returns id, fingerprint, lifetime occurrences, first_seen, last_seen, owner, revision and affected releases. No pagination; bounded detector vocabulary.
- GET /v1/incidents/{incident} with viewer Basic returns that summary plus examples (up to 5), release_stats (including zero-hit cohorts), comparison, analysis (null if no example) and history (latest 30). Example comparison: {"baseline":"v1","candidate":"v2","delta_pp":40.0,"signal":"Possible regression"}. GET /incidents renders HTML; select with ?incident=UUID or ?key=URL-encoded-fingerprint. GET /incidents.js is public static code. All reads are repeatable without recording new events.
- POST /v1/incidents/{incident}/triage requires admin Bearer authorization, JSON, Content-Length ≤65536 and no chunked encoding. Example {"expected":1,"status":"Investigating","owner":"dev-2"}. Returns id, status, owner and revision 2. Supply null to clear owner; handles are 1–48 letters, digits, underscores, dots or hyphens. Status choices: Open, Investigating, Acknowledged, Fix proposed, Testing, Resolved, Reopened, Ignored. A stale or repeated write returns 409 without an extra history entry. Invalid length 413. No generated code or paid calls.

## Fixture fixes
[Routes](fix_routes.py), [transactions](fix_storage.py), [worker](fix_worker.py), [acceptance tests](tests/test_fixes.py). I and J are incident and job UUIDs. GETs use project viewer Basic auth except static JS; POSTs require a separate project admin Bearer credential and JSON with Content-Length ≤65536. No pagination or new rate limiter. 401 invalid credentials, 403 missing explicit approval, 404 absent or foreign scope, 409 stale state/active job/blocked draft, 413 body limit, 422 invalid schema, 503 storage failure. OpenAPI exposes the exact inputs.

- GET /v1/incidents/I/fix-plan returns the bound trace, rule, status, revision, occurrences, repository sample, commit v2, generator, estimate_micros 0 and latest job UUID or null. Only seeded eligible examples have a plan.
- POST /v1/incidents/I/fixes example (substitute actual IDs and plan counters): {"id":"00000000-0000-4000-a000-000000000001","trace":"00000000-0000-4000-a000-000000000002","revision":1,"occurrences":1,"repository":"sample","commit":"v2","generator":"offline/index-manifest-v1","cap_micros":0,"allow_fixture":true,"approved":true}. Returns 202 with job_id and status_url. Same ID and snapshot replay the existing job, not another execution. No paid settings, paths or custom commands are accepted.
- GET /v1/fixes/J returns status, current flag, evidence IDs, approved and actual amounts, attempts, times, optional reason, decision and verified report (diff, generator, rows and cost_micros). Poll queued/running/retrying; completed, expired, cancelled and failed terminate polling.
- POST /v1/fixes/J/decision with {"action":"cancel"} for active work, or {"action":"draft"} / {"action":"decline"} on a completed undecided job. Echoes the action. Repeated terminal decisions conflict. Draft requires unchanged evidence and revalidation.
- GET /v1/fixes/J/draft returns a Markdown attachment only after explicit draft preparation and fresh verification. No external action.
- GET /fixes?incident=I optionally accepts job=J for the corresponding history entry. GET /fixes.js is public static browser logic.

## Sandbox billing
GET /billing uses explorer Basic auth. GET /v1/billing uses billing bearer auth and returns plan, available/expiring/held/lifetime spent micro-USD, invoice history and member ids/roles. Existing project admin key acts as owner. Only owner may POST /v1/billing/members with {"role":"developer"} (or admin/viewer); save the returned token once. DELETE /v1/billing/members/{id} revokes it (204; missing or foreign 404). Rotate by issuing then revoking.
 
POST /v1/billing/events requires bearer auth. Example body: {"id":"fe747d94-b17b-4cef-8972-327b9465046e","action":"invoice","amount_micros":10000000,"approved":true}. Owner/admin may simulate one invoice per UTC month. Use a fresh job UUID with action hold and positive approved cap; developer may also hold. Owner/admin close using that same job UUID, action completed, failed or cancelled and actual simulated cost (including partial usage, zero allowed). Returns the stored event. Replay identical inputs safely; conflicting retries, missing hold, overspend and duplicate monthly grants return 409. Unknown credentials 401, unauthorized role or false approval 403, malformed input 422. Viewer cannot mutate. No provider execution.

GET /health checks process liveness only. GET /ready resolves selected storage columns through migration 009 without returning tenant data; 200 on success, generic 503 on database errors. Neither probe certifies worker health or full migration integrity.

## Node trace contract
Client(base, key, capacity=64, rate=0.25, mode="local") → record(input) returns queue admission, not delivery. close() stops admission and drains the queue. Inspect sent, quota_denied, dropped and sampled_out. Uses POST /v1/ingest/traces with bearer auth, microsecond integers, UUID per accepted trace, max 64 spans. Selection: ordinary rate, failure, vector_search or a default critical tag. The [shared fixture](packages/sdk-typescript/fixture.json) contains intentional forbidden input: never POST it unfiltered. Unknown metadata is dropped by the SDK; raw extra fields are rejected by the server. Node sends aggregate deltas independently of trace selection.

Every five seconds and on awaited close(), POST /v1/ingest/metrics sends nonempty counts and ten latency buckets, including sampled-out and queue-refused requests. Retries retain the batch UUID. flush_metrics() joins an existing send; arrivals during it belong to the next interval. metrics_lost counts requests in unacknowledged batches, not necessarily server losses.

Local mode never fetches policy. Hybrid overlays the supplied rate and defaults; dashboard overlays SDK defaults. Both fetch GET /v1/sdk/config immediately and every minute. Await refresh() to join a pending refresh or request another. Until then the base or last valid policy applies. Remote ordinary_rate is constrained by rate_cap; capture_failures, tools and important_tags affect local selection only. Equal versions may update the cap. Invalid or stale responses increment config_errors without replacing the last valid policy. Inspect version for the accepted revision.

from_otel maps JS completed-span duration [seconds,nanoseconds], error status 2, agentwatch.kind and optional numeric agentwatch.result_count, agentwatch.latency_ms, agentwatch.cost_micros. No automatic instrumentation, OTLP receiver or trace reconstruction. chat_usage and message_usage map caller-supplied token counters to input/output or null. No inference, pricing, billing or provider calls. summarize reports nearest-rank p95 of valid durations, failure count and empty retrieval share over measured retrievals only, null when undefined. Not population estimates.

GET /dashboard: authenticated viewer HTML, no-store. Current UTC month totals and ten latency buckets come from delivered metrics. Admissions, refusals and group counts are separately measured. Trace mix and filters use only the newest 100 retained traces. A finished request can still produce rule findings. GET /dashboard.js serves only static controls.

Browser fragments /#sampling and /?trace=<uuid>#timeline target the existing settings and trace sections. The server receives the same query parameters as before. No new endpoints or authorization changes.

Node request_bridge(client) returns processor and run(metadata, asyncHandler). Wrap the entire application request once. Nested calls on the same bridge share the outer request; rejected handlers propagate unchanged and count as failures. Completed spans in the same async scope are recorded in completion order, not as a parent graph. Unscoped or late completions are ignored. The processor does not flush the AgentWatch transport; await client.close() separately. No new HTTP route. Viewer Basic authentication continues to use demo.

## Project members
GET /team requires a viewer login. Named HTTP Basic credentials work on existing viewer routes; demo remains supported. GET /v1/members, POST /v1/members with {"username":"alex","role":"developer"}, and DELETE /v1/members/{id} require the project admin Bearer key. The bearer selects the project independently of the viewer session. Usernames are server-unique, 3–48 lowercase ASCII letters, digits, dots, underscores or hyphens, starting with a letter. demo is reserved. Creation returns 201 with id, username, role, password and triage_key (null for viewer); duplicates 409. Listing never returns credentials. Deletion returns 204, foreign/missing 404. Only admin and developer triage tokens authorize incident triage. Named developer keys do not authorize other mutations.

GET /v1/audit requires the project admin bearer. Returns up to 100 events in descending insertion sequence, scoped to that key, with recorded timestamp, action, actor_id (null for shared admin), target_id, member_role for membership changes, and resulting revision for incident.triaged. No historical backfill or failed attempts. Invalid credentials return 401.

Migration 013 extends /v1/members with role team_admin. Creation returns team_key only for this role (null otherwise); use it as a Bearer token for membership and /v1/audit. Only the original project admin can issue team_admin (403 for delegated attempts) or revoke one (404 for delegated attempts). Membership events record the delegate UUID. Existing developer tokens remain triage-only. Viewer authentication returns 429 with Retry-After: 60 when 20 failures or outstanding password checks occupy the source window. Successful checks release their slot. This does not limit bearer requests.

New evaluation samples use AGENTWATCH_JUDGE (local/literal-v1 by default or local/normalized-v1). Unknown settings or invalid evidence replies return 503 without debiting allowance. Identical retries return the saved judge and results, including after configuration changes. No per-request provider override.

POST /v1/evaluations/{run}/trial requires project admin bearer authentication and {"approved":true,"cap_micros":1000} for a one-answer example. Fixed local/normalized-v1 simulation: 1,000 micro-USD per answered observation. Denials: 403 unapproved, 404 inaccessible run, 409 no answers, insufficient funds, low cap or changed replay. Same cap returns existing state (running, completed or failed), judge, reserved, cap and results. Only completed trials consume simulated funds; individual local assessments still have zero real cost.

Sandbox recovery: a running local/normalized-v1 trial at least five minutes old can transition to failed with null results and a zero-cost close. Identical submissions return this final receipt without launching new work.

### Live evidence checks (project admin bearer only)
POST /v1/evaluations/{run}/live accepts case_id, model (gpt-5.4-mini-2026-03-17), approve_export and approve_charge (both strict true), and integer cap_micros. Approval covers one case, not an entire dataset. Only the answer and nonempty excerpts among the first five results leave the server. No reference, question, identifiers or filenames are appended. Content itself may contain identifiers.

At [standard model rates](https://developers.openai.com/api/docs/models/gpt-5.4-mini), 400,000 input tokens at $0.75/M plus 512 output tokens at $4.50/M gives a conservative approval threshold of 302304 micro-USD. This is a per-call rate assumption, not a provider-enforced bill limit. Verify pricing, taxes and account terms before enabling. Monthly admission limits apply separately. 403 for insufficient approval, 503 for disabled configuration, 404 for missing evidence. GET /v1/evaluations/{run}/live/{case_id} reads the receipt. Completed verdicts are supported, unsupported or uncertain, not ground truth. Unknown includes pending, interrupted and malformed responses; check provider usage manually. Reposting never resends a claimed case.

Dashboard live requests include X-Preview-Project. Both receipt and submission reject an explicitly mismatched project with 404. The bearer key remains authoritative; the optional header cannot select a project.

Live admission reserves 302304 micro-USD per new case under the project lock. HTTP 429 rolls back the claim. Completed receipts count standard-rate usage rounded up to whole micro-USD; unresolved cases retain the reservation in their original UTC month. The limit accepts 1-12 ASCII digits, otherwise zero.
POST /v1/evaluations/{run}/live/{case_id}/reconcile requires project admin bearer, verified=true and integer amount_micros (0-10^12). Only unresolved claims at least ten minutes old qualify. Matching retries return the stored receipt. Changed amounts, completed and premature claims return 409. Records are operator attestations, not provider confirmations. A reconciled receipt cannot be executed again.

POST /v1/live/receipts is a read-only project admin search. Optional fields: query (literal case-insensitive case or run ID substring, up to 64 identifier characters), history (default false for unresolved only), before (exclusive sequence cursor). Returns items newest sequence first, up to 25, and before for the next page or null. History actions: claimed (approved ceiling), completed (verdict), reconciled (verified amount), snapshot (pre-migration state, not original event time). No answers, excerpts or credentials.

Live submission and reconciliation optionally accept X-Team-Key alongside the required project admin bearer. Invalid, revoked, wrong-role and foreign team credentials return 403; omitting this header preserves shared attribution. Redact both headers in proxies. Receipt search returns actor_kind (named, shared, system or null for unavailable history), actor_id and actor_name. Replays do not replace attribution.

AGENTWATCH_REQUIRE_LIVE_ACTOR overrides optional X-Team-Key behavior for both live POST actions, including retries. Unset, 0, false or off permit shared actions; other values require valid named credentials (403 if missing). Read-only receipt endpoints are unchanged. POST /v1/live/receipts accepts optional actor_id (exact membership UUID), combined with query, history and before. Pending rows filter by claimant; history filters by event actor. Invalid UUID returns 422.
