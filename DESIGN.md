# Design
Developers debugging RAG need to distinguish no evidence from wrong generation. MVP: submit synthetic login failure, inspect ordered spans and grouped evidence, compare a corrected index against the same controls. No model calls or writes to customer repositories. Measure diagnosis time, useful recommendations, false alarms, regression pass rate, integration time, SDK overhead, unit costs and pilot willingness to pay. No measurements yet.
 
## Target flows (not delivery status)
### System
```mermaid
flowchart LR
Application --> SDK --> API --> PostgreSQL --> Explorer
```
### Integration
```mermaid
flowchart LR
Request --> Trace --> Span --> Queue
```
### Ingestion
```mermaid
flowchart LR
Bearer --> Validate --> Transaction --> Acknowledge
```
### Lifecycle
```mermaid
flowchart LR
Start --> Retrieve --> Generate --> Finish
```
### Sampling
```mermaid
flowchart LR
Counters --> TailPolicies --> Quota --> Retain
```
### Evaluation
```mermaid
flowchart LR
Dataset --> Budget --> Judge --> Review
```
### Incidents
```mermaid
flowchart LR
EmptySearch --> Fingerprint --> Upsert
```
### Diagnosis
```mermaid
flowchart LR
Facts --> MissingEvidence --> Hypothesis --> Test
```
### Fix
```mermaid
flowchart LR
Approval --> Reservation --> Sandbox --> Diff
```
### Regression
```mermaid
flowchart LR
Baseline --> ComparisonGate
Candidate --> ComparisonGate
```
### Authentication
```mermaid
flowchart LR
Key --> Scope --> Project --> Query
```
### Credits
```mermaid
flowchart LR
Estimate --> Reserve --> Settle --> Release
```
### Deployment
```mermaid
flowchart LR
Loopback --> Uvicorn --> PostgreSQL
```
## Module boundaries
SDK owns per-request metadata, monotonic timings and bounded background delivery; no raw content. Collector validates complete envelopes before transactional storage; duplicate IDs must not increment counts. Explorer reads one authenticated project; never infer overall failure rates from retained traces. Rules consume structured results and return evidence, uncertainty and next tests. Compare identical fixture inputs; a missing control blocks success.
 
Future: aggregate every request into mergeable histograms before adaptive sampling. Enforce shared quotas transactionally. Workers claim scoped jobs with leases, bounded jitter retries and dead letters; return 202 and poll. Isolate untrusted patches, forbid provider access without policy and reserve developer credits separately from automatic analysis. See [roadmap](ROADMAP.md) for future contracts.
 
## Interface
Compact system type, monospace identifiers, 8px spacing, slate ink, teal selection, amber warnings with text. Explorer list → timeline → evidence → comparison. Use native keyboard links, semantic headings and tables, stacked narrow layouts, explicit empty and unavailable states; server navigation uses browser loading. Future charts need accessible labels and measured denominators.
 
## Scale hypotheses
One developer: local process. At 10 projects inspect connection pressure; 100: pool and check fairness. At 1M requests/month benchmark rollups and retention. At 10M test partitions and batches. Enterprise: isolate workloads and benchmark analytical storage before switching. Not measured capacity.

## Implemented monitoring path
At request completion a lock updates cumulative fixed buckets before policy evaluation. Each trace snapshots its starting policy. Failure means an uncaught application exception, not a retrieval warning. Select once for the union of independent random, failure, tool and tag matches. Only reason enums travel. The worker flushes metric deltas every five seconds and on orderly shutdown; three failed attempts increment metrics_lost by request count. Custom transports require a separate metrics_transport to export counters.

Local mode never fetches configuration. Hybrid overlays validated remote sampling fields on YAML; dashboard mode starts from SDK defaults. Remote modes refresh on the worker every 60 seconds and retain the last valid in-memory revision on failure. The estimated remaining request count extrapolates received monthly counters, subtracts admitted priority demand once per trace and caps ordinary rate by remaining traces, average spans and bytes. This estimate is not enforcement. Project locks enforce limits even if clients ignore the forecast. Under the project lock each operation/rule pair (or uncategorized application failure) has a monthly admission count. An event introducing any unseen group may consume reserved capacity, but never pass a hard limit. Reserve floor(limit/10), capped at 28 traces, 28 × 64 spans or 28 × 65536 bytes. Skip byte reserves below 1024 bytes. Other traffic may be refused early. Refusals and admissions remain visible after details expire. Forecast ordinary capacity excludes the reserve. Preview holds estimated priority demand constant and warns when proposed selectors change. No preview can predict a new selector's match rate from aggregate counters. Counts are measured deliveries, not guaranteed complete traffic.

## Local evaluation center
A viewer inspects immutable ground truth → an admin submits ranked observations tied to the same repository, commit and case → pure scoring computes Hit@5 and reciprocal ranks → PostgreSQL stores observations and report together → a comparison binds the same dataset version and evaluator. Duplicate run IDs replay unchanged results. Per-case human verdicts are independent of scores.

A known empty ranking scores zero. Unknown rankings, unlabelled cases or ambiguous missing symbols abstain. Report denominators explicitly. Require an exact path and, if provided, exact symbol. Score answer text separately after trimming surrounding whitespace. When either run has incomplete retrieval coverage, withhold both aggregate deltas.

Offline samples are explicit, never triggered by trace ingestion. Select uniformly without replacement within answered cases or the suspicious subset (retrieval miss or exact mismatch). These populations can overlap; display separately. Column-level monthly counters reserve selected counts before bounded local assessment, with rollback on error. Each run and population stores its first selection for reproducibility. Literal substring overlap is not semantic grounding. Never call a network judge from this transaction. Future provider work requires separate asynchronous reservations, token caps and content permission.

## Incident intelligence
After authentication, validation, replay detection and admission, the collector increments one operation denominator and upserts one incident per unique finding. Fingerprints are project-scoped, with an optional environment prefix followed by operation, v1 and detector label. A failed trace without a specific finding becomes Application failure. The protected sampling reserve remains capped at the original 28-envelope budget across all environments, not 28 per environment.

Severity is a heuristic: application failures are High, Critical at ten admitted occurrences. Index mismatch, ignored evidence and repeated calls are High. Other recognized issues become High at ten; a first empty retrieval is Low, other recognized cases Medium. Unknown rules default to Informational for classification. Severity is not a service-level assertion.

The latest two numbered application releases are compared in numeric component order. Exclude unknown labels, include healthy-only releases and use same-project, same-environment, same-operation admitted totals. Flag a possible regression when both have ≥5 admitted observations, candidate has ≥2 affected and share increases by ≥10 percentage points. This is a screening heuristic, not significance or causality. Recheck on healthy admission too. For each release, also compare consecutive disjoint windows of ten admissions; a rise of at least three matching requests records an increase. No cross-environment rate comparison. Release history can be re-evaluated as new observations arrive.

A read-only snapshot returns up to five available examples, preferring direct verified revision evidence, then complete traces, then newest. The first drives investigation. Separate observed span flags, verified revision mismatch, hypotheses, missing evidence, checks, suggested changes, risk, effort and expected impact. Additional stalled-call cost sums only reported costs after the first stalled call; missing cost stays unknown. A repeated normalized observation does not create a new investigation within one release. A resolved incident reopens on a fresh admitted occurrence. Ignored remains ignored. History keeps deduplicated signals, recurrence and admin updates after trace expiry; no surviving example means no current diagnosis.

```mermaid
flowchart LR
  Admission --> Denominator
  Admission --> Fingerprint --> Incident --> Examples
  Incident --> ReleaseCounts
  Denominator --> Comparison
  ReleaseCounts --> Comparison --> History
  Examples --> Evidence --> Guidance
  Triage --> History
```

## Phase 5 local boundary
Only the seeded login example binds to a fixture through a composite foreign key. A matching incident label alone grants nothing. The viewer sees the permitted manifest, generator, incident revision, evidence and zero estimate. Admin approval binds the fixed repository, commit, generator, cap, trace, occurrence count and triage revision. Refuse ignored/resolved incidents, changed snapshots, unknown targets, unapproved access or any nonzero amount. The reserved amount is exactly zero, not an implementation of paid credits.

```mermaid
flowchart LR
  Evidence --> Plan --> Approval --> Queue --> Lease --> Fixture
  Fixture --> Gate
  Gate -->|Complete| Review --> Decision
  Gate -->|Missing or unsafe| Block
  Decision --> Decline
  Decision --> LocalDraft
```

The demo worker polls every second. It claims one ready job, launches a fixed isolated-mode interpreter in a disposable directory, and validates outputs before committing. No customer code, model prompt, network operation or changed working tree participates. The baseline and candidate use identical repository, commit and query controls. Only login coverage for v2 changes. Validate login, existing docs, missing index, foreign repository denial and v1 preservation. Require the exact approved manifest diff, a real improvement, all expected outputs and zero expenditure. No generation quality, latency or live security outcome is inferred.

Retry transient child failures up to three attempts with exponential delay plus jitter. Failed verification is terminal. Cancellation fences late writes, not a guarantee of immediate child termination. Evidence is checked before execution, on completion and before draft release. New occurrences, triage edits or expired links invalidate the snapshot. Lease expiry permits reclaim, but previous owners cannot complete. The developer may decline or prepare a local Markdown PR proposal; neither path opens or merges a PR.

## Commercial sandbox
Free is the default; an explicit monthly simulated invoice selects Pro for that UTC month. Unused credits survive the next calendar month regardless of renewal. Each grant is $10; at most two vintages count. Holds debit before work, settlement restores only unused portions to original vintages. Outstanding holds need explicit closure. A repeatable-read snapshot supplies the dashboard. This is not entitlement enforcement, a payment adapter or a provider price engine.

Node instrumentation → allowlisted span metadata → tail selection → bounded serial delivery → existing authenticated ingestion. The same synthetic fixture crosses both Python and Node boundaries. OTel mapping and token usage extraction are local, independent of provider credentials. Analytics run over explicit caller samples, not stored tenant data.

The Node client snapshots fixed-size metrics separately from the serial trace queue. Independent unreferenced timers trigger five-second delivery and optional 60-second policy polling. Shutdown stops timers, waits for current work and drains a final delta.

Project overview reads monthly usage and recent trace metadata in separate project-scoped queries. Under concurrent ingestion they may represent slightly different instants. Filtering occurs only in the browser; no queries or secrets enter URLs except existing detail identifiers.

Shared navigation collapses to two rows on mobile. Dashboard trace rows stack below 551px. Explorer search uses only rendered project rows and never sends search text to the server. Fix review retains its incident-specific back link.

Migration 010 makes compatible viewer lookup independent of process lifetime. Readiness requires persisted settings. The Node bridge owns up to 64 completed span records and one overflow marker per outer async request, then submits a single trace candidate and counter update through the existing exporter.

Named viewers and developers inherit project read access. Only developers receive a dedicated incident-write credential. The project admin bearer remains the authority for membership, not the browser's current viewer identity. No client-supplied project selector is used.

Project activity is separate from incident history. Successful membership and triage writes append minimal metadata to the same transaction. Team retrieves events with the admin key, not the browser viewer session.

Named team administrators authenticate for reads with Basic and use a distinct team key for membership actions. Password checking uses fixed 60-second windows per direct client address. The refund compares both source and expiration to avoid subtracting from a newer window.
