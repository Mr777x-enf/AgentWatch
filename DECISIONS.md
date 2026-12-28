# Engineering decisions

## ADR-001: Python + FastAPI
Status: Accepted  
Date: 2026-12-26  
Context: Thread capacity limits  
Decision: Python + FastAPI  
Reasoning: Share typed contracts and generate OpenAPI  
Alternatives considered: Node  
Trade-offs: Thread capacity limits  
Implementation location: api.py  
Validation: HTTP tests  
Reconsider when: two consecutive release checks fail this validation or exceed the agreed latency budget.  
Related decisions: ADR-003

## ADR-002: Server-rendered Jinja for first explorer
Status: Accepted  
Date: 2026-12-26  
Context: Full page requests  
Decision: Server-rendered Jinja for first explorer  
Reasoning: Avoid two build chains for read-only navigation  
Alternatives considered: Next.js + TypeScript for interactive console  
Trade-offs: Full page requests  
Implementation location: templates  
Validation: browser checks  
Reconsider when: interactive filtering requires independent client state.  
Related decisions: ADR-003

## ADR-003: PostgreSQL + psycopg, relational spans
Status: Accepted  
Date: 2026-12-26  
Context: Requires local server  
Decision: PostgreSQL + psycopg, relational spans  
Reasoning: Atomic admission, deduplication and grouping  
Alternatives considered: ClickHouse, SQLite  
Trade-offs: Requires local server  
Implementation location: migrations  
Validation: replay tests  
Reconsider when: two consecutive release checks fail this validation or exceed the agreed latency budget.  
Related decisions: ADR-001

## ADR-004: Bounded Python SDK
Status: Accepted  
Date: 2026-12-26  
Context: Drops on saturation  
Decision: Bounded Python SDK  
Reasoning: Fail open on collector outages  
Alternatives considered: Synchronous HTTP  
Trade-offs: Drops on saturation  
Implementation location: agentwatch  
Validation: outage tests  
Reconsider when: two consecutive release checks fail this validation or exceed the agreed latency budget.  
Related decisions: ADR-003

## ADR-005: Project keys with separate scopes
Status: Accepted  
Date: 2026-12-26  
Context: No team roles yet  
Decision: Project keys with separate scopes  
Reasoning: Keep ingest credentials out of reads  
Alternatives considered: Full user sessions  
Trade-offs: No team roles yet  
Implementation location: api.py  
Validation: cross-project denial  
Reconsider when: two consecutive release checks fail this validation or exceed the agreed latency budget.  
Related decisions: ADR-003

## ADR-006: Tail sampling after counters
Status: Proposed  
Date: 2026-12-26  
Context: Buffer and cap per request  
Decision: Tail sampling after counters  
Reasoning: Avoid biased rates; union failure, tag, tool and 25% ordinary reasons  
Alternatives considered: Head sampling  
Trade-offs: Buffer and cap per request  
Implementation location: future SDK  
Validation: quota concurrency  
Reconsider when: two consecutive release checks fail this validation or exceed the agreed latency budget.  
Related decisions: ADR-003

## ADR-007: SQL rollups + leased jobs before Redis
Status: Proposed  
Date: 2026-12-26  
Context: Lock contention  
Decision: SQL rollups + leased jobs before Redis  
Reasoning: Share durability and histogram buckets  
Alternatives considered: Celery  
Trade-offs: Lock contention  
Implementation location: future workers  
Validation: crash recovery  
Reconsider when: two consecutive release checks fail this validation or exceed the agreed latency budget.  
Related decisions: ADR-003

## ADR-008: Rules before budgeted judges
Status: Accepted  
Date: 2026-12-26  
Context: Lower recall  
Decision: Rules before budgeted judges  
Reasoning: Missing content must yield unknown; version provider and evaluator  
Alternatives considered: Always run model  
Trade-offs: Lower recall  
Implementation location: rules.py  
Validation: healthy controls  
Reconsider when: two consecutive release checks fail this validation or exceed the agreed latency budget.  
Related decisions: ADR-003

## ADR-009: Versioned incident keys
Status: Accepted  
Date: 2026-12-26  
Context: Coarse groups  
Decision: Versioned incident keys  
Reasoning: Group within project by operation and rule  
Alternatives considered: Semantic clustering  
Trade-offs: Coarse groups  
Implementation location: storage.py  
Validation: duplicate delivery  
Reconsider when: two consecutive release checks fail this validation or exceed the agreed latency budget.  
Related decisions: ADR-003

## ADR-010: Approval before isolated patch runs
Status: Proposed  
Date: 2026-12-26  
Context: Review latency  
Decision: Approval before isolated patch runs  
Reasoning: Limit repository access and prohibit auto-merge  
Alternatives considered: Automatic editing  
Trade-offs: Review latency  
Implementation location: future remediation  
Validation: denied execution  
Reconsider when: two consecutive release checks fail this validation or exceed the agreed latency budget.  
Related decisions: ADR-003

## ADR-011: Separate integer credit ledger
Status: Proposed  
Date: 2026-12-26  
Context: Reconciliation jobs  
Decision: Separate integer credit ledger  
Reasoning: Reserve cap atomically, settle actuals using versioned prices  
Alternatives considered: Floating balance  
Trade-offs: Reconciliation jobs  
Implementation location: future billing  
Validation: parallel reservations  
Reconsider when: two consecutive release checks fail this validation or exceed the agreed latency budget.  
Related decisions: ADR-003

## ADR-012: Loopback first; containers later
Status: Accepted  
Date: 2026-12-26  
Context: Manual operations  
Decision: Loopback first; containers later  
Reasoning: No hosted resources needed for validation  
Alternatives considered: Managed deployment  
Trade-offs: Manual operations  
Implementation location: local.py  
Validation: cold start  
Reconsider when: two consecutive release checks fail this validation or exceed the agreed latency budget.  
Related decisions: ADR-003

## ADR-013: Metadata allowlist and scoped purge
Status: Accepted  
Date: 2026-12-26  
Context: Less diagnostic detail  
Decision: Metadata allowlist and scoped purge  
Reasoning: Minimize disclosure before transport  
Alternatives considered: Post-ingest redaction  
Trade-offs: Less diagnostic detail  
Implementation location: agentwatch  
Validation: wire capture  
Reconsider when: two consecutive release checks fail this validation or exceed the agreed latency budget.  
Related decisions: ADR-003

## ADR-014: Independent metric batch delivery
Status: Implemented · Date: 2026-12-26

Context: biased samples cannot measure overall failure rates.
Decision: locked fixed-size SDK histogram and retry-stable delta UUIDs, validated independently of detailed traces. Use PyYAML 6.0.3 safe loading only for optional configuration files.
Reasoning: losing trace capacity must not stop request counting.
Alternatives considered: per-request metric calls or inferring volume from stored traces.
Trade-offs: five-second batching can lose unflushed counts; no durable spool.
Implementation location: agentwatch/metrics.py, agentwatch/policy.py, storage.py, migrations/002.sql.
Validation: histogram boundaries, overlap, HTTP refresh, replay, retention and concurrent quota tests.
Reconsider when: batch scans miss dashboard latency targets or loss exceeds the agreed budget.
Related decisions: ADR-004, ADR-006, ADR-013.

## ADR-015: Serialize project admission
Status: Implemented · Date: 2026-12-26

Context: local SDK forecasts cannot enforce shared monthly caps.
Decision: lock the authenticated project, check replay and all three counters, then commit usage, trace, spans and incidents together. Version policy writes under the same lock, using a separate admin credential.
Reasoning: no distributed coordinator required.
Alternatives considered: per-instance quotas, Redis counters.
Trade-offs: hot projects serialize and bare policy refresh is eventually consistent.
Implementation location: storage.py, api.py, migrations/002.sql.
Validation: eight concurrent writes against two slots for each dimension, revision conflicts and denial tests.
Reconsider when: measured lock wait dominates admission latency.
Related decisions: ADR-003, ADR-005, ADR-014.

## ADR-016: Protect examples before quota exhaustion
Status: Implemented · Date: 2026-12-26

Context: repeated incidents could consume every slot before a different failure arrived.
Decision: reserve at most one tenth of each dimension, capped at 28 maximum envelopes. Only previously unrepresented project-month failure groups can use the reserve. Apply hard caps first. Keep versioned warning levels separate from actual allowance enforcement.
Reasoning: deterministic grouping under the present lock prevents races without retaining raw inputs.
Alternatives considered: first-come admission; evicting paid-for traces; unbounded per-label reservations.
Trade-offs: some quota can remain unused; a late failure still may not fit. Revisit group bounds when rule or operation enums change.
Implementation location: monitoring.py, storage.py, migrations/003.sql.
Validation: skewed traffic, hard caps, project-scoped preview, strict warning levels and browser checks.
Reconsider when: reviewing a new taxonomy or observing sustained unused reserves alongside underrepresented groups.
Related decisions: ADR-006, ADR-015.

## ADR-017: Immutable evaluation inputs
Status: Implemented · Date: 2026-12-26

Context: changing ground truth makes historical comparisons misleading.
Decision: version bounded JSON cases and save each run against one project, dataset, version and evaluator. Only compare that same scope.
Reasoning: stable inputs allow repeatable rank scoring without repository access.
Alternatives considered: mutable case lists, normalized result-per-document rows.
Trade-offs: duplication, 64 KiB request ceiling, synchronous work bounded to 100 cases.
Implementation location: evaluation.py, evaluation_storage.py, migrations/004.sql.
Validation: cutoffs, abstention, stale edits, replay and project denials.
Reconsider when: real datasets exceed the envelope or require per-document search.
Related decisions: ADR-003, ADR-008.

## ADR-018: Separate local judge pools
Status: Implemented · Date: 2026-12-26

Context: suspicious runs are biased and must not inflate random-sample quality metrics.
Decision: opt-in independent project/month pools, one persisted selection per run and population. Only a zero-cost literal adapter is active.
Reasoning: verify attribution, evidence availability and limits without sharing data.
Alternatives considered: always judge every retained trace or combine populations.
Trade-offs: no semantic scoring; no resampling a completed run.
Implementation location: judging.py, evaluation_storage.py, migrations/005.sql.
Validation: four competing reservations for one remaining slot, independent pools and safe replay.
Reconsider when: enabling an approved provider with asynchronous execution and token accounting.
Related decisions: ADR-008, ADR-011, ADR-017.

## ADR-019: Correlate by environment and compare release cohorts
Status: Implemented · Date: 2026-12-26

Context: the previous project/operation/rule counter could merge environments and had no denominator or trace references.
Decision: share the versioned fingerprint function with quota coverage, partition by project and environment, and treat numeric application release as a comparison dimension rather than a new incident. Keep index revisions on spans independent from application releases.
Reasoning: release-to-release comparison needs a stable key and a denominator that includes admitted healthy traces. Keep the existing key for unknown environments.
Alternatives considered: separate incident for every release, infer application-wide frequency from sampled traces, or retain full spans in investigations.
Trade-offs: intentionally coarse application failures, sample selection bias and possible release-label cardinality. Counters survive evidence expiry; never reconstruct expired content.
Implementation location: monitoring.py, incident_storage.py, migrations/006.sql and 007.sql.
Validation: concurrent replay, project and environment denial, healthy release threshold crossing, window rise and retention tests.
Reconsider when: operation-specific tool or error categories have a safe bounded taxonomy, or unbiased release counters are available.
Related decisions: ADR-009, ADR-015, ADR-016.

## ADR-020: Evidence-based local triage
Status: Implemented · Date: 2026-12-26

Context: repeated investigation of identical reports wastes compute and obscures new facts.
Decision: deterministic guidance, one evidence history entry per group/release/normalized fact set, separate recurrence and manual triage events. Version changes to assignment or state with optimistic concurrency.
Reasoning: no paid inference or customer content is necessary for the current rules.
Alternatives considered: one investigation per trace or model-generated diagnosis.
Trade-offs: guidance is not semantic analysis. Most root causes and incremental costs are unavailable. History does not identify an individual administrator.
Implementation location: incidents.py, incident_routes.py, incident_storage.py, templates/incidents.html.
Validation: deduplicated observations, revised evidence, stale edits and Chrome triage.
Reconsider when: pilot review shows poor grouping precision or unsupported recommendations.
Related decisions: ADR-008, ADR-019.

## ADR-021: Fixed-input, zero-spend remediation before live execution
Status: Implemented for local fixtures · Date: 2026-12-27

Context: incident guidance is available but there is no authorized checkout, model budget or hardened runner.
Decision: only the demo seeder may bind an example to the synthetic sample v2 manifest. Require separate admin authorization, fixture permission, explicit generation approval, matching evidence and an integer cap of zero. A trusted Python child receives no repository input. Generate only an in-memory candidate, validate an exact diff and all five results, then allow a separate local draft decision.
Reasoning: this tests the control flow without granting code execution, network credentials, write authority or payment capability.
Alternatives considered: arbitrary local checkout access, a paid model, or a simulated success report without running checks.
Trade-offs: no semantic repair or live repository support. The child is not an OS sandbox; it is suitable only for this trusted bounded transformation.
Implementation location: fix_fixture.py, fix_worker.py, fix_routes.py, templates/fixes.html.
Validation: subprocess checks, modified reports, stale approval and draft denial, Chrome test.
Reconsider when: audited isolation and an explicit provider/repository grant exist.
Related decisions: ADR-010, ADR-011, ADR-020.

## ADR-022: Transactional, lease-fenced local jobs
Status: Implemented · Date: 2026-12-27

Context: approvals may be replayed, workers interrupted or evidence superseded between requests.
Decision: unique project/job UUID, one active job per incident, skip-locked PostgreSQL claims, short leases and a fresh ownership check on completion. Admission, user decisions and terminal updates recheck state and record history.
Reasoning: use existing database durability without a second service. A fixed trusted job has one priority and a five-second child timeout, shorter than its 30-second lease.
Alternatives considered: synchronous HTTP work or an in-memory task queue.
Trade-offs: one local consumer and polling. The launcher discards the cluster on exit; persistence lasts only for that cluster.
Implementation location: migrations/008.sql, fix_storage.py, local.py.
Validation: duplicate approvals, cancellation, competing lease recovery, stale completion and invalid transitions.
Reconsider when: jobs exceed lease duration or independent workers need priority, heartbeat and tenant fairness.
Related decisions: ADR-007, ADR-021.

## ADR-023: Sandbox credit vintages (implements ADR-011)
Decision: serialize events with the project row lock, store immutable signed integer deltas by UTC grant month, not a mutable balance. Oldest funds first; refunds reverse newest first. This prevents expired funds reappearing on late settlement. Project locking trades throughput for simple ordering. Reconsider dedicated account locks and snapshots after contention measurement. Validate with tests/test_billing.py. Delegated keys cover billing only; the existing admin is the local owner.

## ADR-024: Rehearse recovery and package independently
Use a temporary second database rather than destructive in-place restore. Record restore time separately from ingestion. Keep hosted deployment disabled. Pin flit_core 3.12.0 as build-only backend to package just agentwatch; PyYAML is already pinned for configuration. Validate with drill.py and check_sdk.py. Revisit after persistent authentication, off-host restore and a dedicated repository root.

## ADR-025: Shared ingestion contract before SDK parity
Use a private Node ESM package with pinned TypeScript 7.1.2 and Node typings 24.19.5 for development only. Native fetch and UUIDs avoid runtime dependencies. Node 24.14 runs the source integration driver while unit tests use compiler output. Structural OTel and usage inputs avoid pulling vendor SDKs into the exporter. Revisit when adding metrics, framework instrumentation or paid providers. Evidence: tests/test_clients.py and packages/sdk-typescript/contract.test.mjs.

## ADR-026: Separate aggregate delivery from trace backpressure
Count before sampling and queue admission. Allow one in-flight delta plus a fixed histogram; failed deliveries count as unacknowledged rather than being merged under a new ID. Validate the complete policy before replacing it. Accept equal versions because the forecast cap changes independently. No new packages or database changes. Revisit durable export for short-lived hosts.

## ADR-027: Project overview without a new frontend runtime
Use existing Jinja rendering and a small local filter script. Monthly counters and a bounded recent sample answer different questions. Keep them separate; do not extrapolate monthly errors from sampled traces. Read-only, no migration or dependency. Revisit pagination when users need older history.

## ADR-028: Shared server-rendered workspace
Reuse a Jinja navigation partial and inline CSS include to preserve existing CSP and page routes. Namespace workspace_path separately from evaluation state. Duration bars are relative only: spans have elapsed times but no reliable start offsets. Revisit waterfall rendering once parentage and timestamps are supported.

## ADR-029: Persist the existing project viewer verifier
Maintain indexed lookup under the shared demo username using a random salt per database, not per process. PBKDF2 parameters are unchanged. Pre-010 salts cannot be reconstructed. Admin-authenticated rotation is local and project-scoped. A dedicated local launcher separates migration, initial provisioning and serve. Revisit with named accounts, individual salts and sessions before hosting.

## ADR-030: Explicit request ownership for Node spans
Use AsyncLocalStorage and weak span ownership, not one aggregate per span. Pin @opentelemetry/api 1.10.0 and @opentelemetry/sdk-trace 3.2.0 as test-only dependencies to exercise real span lifecycles. No global tracing provider, OTLP receiver or runtime vendor dependency. Test concurrent requests, malformed content boundaries, truncation and nested scopes.

## ADR-031: Named logins and separate incident capability
Retain HTTP Basic compatibility with the project viewer. Use globally unique names to select one salted verifier without trusting a client project identifier. Give developers a high-entropy triage token rather than expanding the shared admin dependency. Keep existing sandbox billing roles independent. Tradeoffs: no SSO, self-service rotation, login throttling or session management yet.

## ADR-032: Atomic project activity history
Write membership and triage events on the mutation connection, not asynchronously. Fail closed on storage failure. Resolve the developer with a shared row lock in the triage transaction to order concurrent revocation. Retain IDs rather than names, owner text or credentials. Shared admin actions cannot identify a person. Revisit retention and independent archival before hosted use.

## ADR-033: Delegated team keys and source login windows
Use separate team-only capabilities, not a copy of the project key. Recheck the acting membership under a shared lock in each mutation. Store its ID with the audit record. Keep project admin as the recovery authority. Use PostgreSQL atomic reservations before password verification so concurrent workers cannot bypass the same source budget. Accept added connections and shared NAT contention for this local deployment; revisit edge limits and pooling before hosting.

### Offline provider boundary
Allow only versioned local implementations. The normalized transport receives case ID, answer and up to five excerpts, not the reference or project credentials. Validate identity, rank and shape before persistence. Keep stored samples authoritative across configuration changes. Never put network calls in the sampling transaction.

### Approved sandbox trial
Serialize reservations by project, insert the hold and unique run record together, then release the connection before local assessment. Settle and store results atomically. Generic billing cannot close trial events. One run is one idempotency key. A process crash can strand a reservation; reconcile before introducing live providers.

### Interrupted local trials
Use database time and the existing project lock to serialize timeout refunds with settlement. Five minutes is a conservative timeout for bounded local matching, not evidence that a remote request failed. Discard late results. Never apply this policy to paid external providers.

### Live evidence boundary
One project allowlist and explicit administrator consent for both data and charges. Reuse pinned httpx with fixed HTTPS origin, no ambient proxy, redirects, tools or retries. Commit the per-case claim before sending and keep ambiguous outcomes blocked, separate from local refunds. Store only verdict and usage, not provider text.

### Live dashboard
Share a single evidence projection between preview and provider. Receipt lookup is the default submit action; payment requires a separate button and two affirmative choices. Never render provider credentials. Bind dashboard requests to the viewed project as well as the bearer identity.

### Monthly live admission
Count committed claims and the candidate together under the project row lock. Unknown costs stay reserved; no timeout refunds. Only explicit admin verification can settle an unknown outcome after ten minutes. Keep reconciled amounts even above the estimate and reject late overwrites. Provider billing remains authoritative.

### Live receipt history
Record transitions in the same transaction as the claim or outcome, not on reads or retries. Existing receipts get snapshots, not synthetic event times. Keep case-level metadata behind project admin access. The journal does not identify individual users of the shared admin key or resist database-owner tampering.

### Live attribution
Require the existing project bearer for spending authority. An optional team credential identifies the acting membership, not a second independent approver. Validate under a shared row lock and pass only its ID transaction-locally to the audit trigger. Snapshot the username to avoid misattribution after account deletion or name reuse. Never infer names for older events.

### Named operator policy
Enforce the switch inside the live write transaction, not only in the dashboard. Unknown configured values require attribution. Filter by the immutable event membership ID rather than current username so revoked and reissued accounts remain distinct. This identifies a credential, not two independent humans.

### Offline showcase
Keep synthetic sample screens separate from authenticated routes. No login bypass or live integration. The demo CSP blocks network connections and external assets.

The presentation computes search comparisons and regression outcomes from the same two in-memory fixtures so its results agree. It does not query a repository.
