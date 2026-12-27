# Acceptance
Run isolated synthetic controls, replay, auth denial, collector outage, privacy and transaction tests. Future gates: asynchronous compatibility, worker crash recovery, judge drift, exhausted budgets, parallel reservations and full tenant isolation. Benchmark SDK overhead, memory, throughput, query latency and costs with hardware, payload and concurrency recorded; no capacity claims.

From root with .venv active:
 
    python -m ruff format --check .
    python -m ruff check .
    python -m mypy --check-untyped-defs .
    python -m pytest -q
    python registry.py --check
 
Tests create disposable PostgreSQL clusters, never use the default server. test_http uses a real Uvicorn socket. test_slice exercises in-process HTML, metadata wire bytes, replay, two projects, saturation and a refused connection. Manual: inspect six traces; login should have zero results and v2 vs v1. Comparison should change only login from fail to pass. Tool loop totals 360 simulated ms and 120 microdollars. No browser automation, production load, model evaluation or hosted tenancy coverage.

## Reliability checks
Run python -m pytest -q tests/test_metrics.py tests/test_reliability.py tests/test_http.py and node --check templates/settings.js. Confirm the synthetic dashboard reports six requests; 0% ordinary sampling must still deliver counters. Exercise policy conflicts, denial, invalid YAML, privacy downgrades, eight contenders for two slots in each quota dimension, expiry without refunds and HTTP config refresh. No load benchmark or multi-month soak performed.

### AW-03 acceptance
The skew test submits 13 same-operation failures concurrently against ten slots, then two distinct operations. Expect nine initial admissions, four reserve refusals, one new group admitted and one hard refusal. Verify the latter is marked without an example. Unit tests cover trace, span and byte headroom and forecast limits. Integration tests cover preview denial, no writes, stale revisions, validation and omitted-threshold preservation.

Browser check: with temporary admin credentials, open settings, enter {"ordinary_rate":0.6} and 40, 70, 100. Preview, verify missing-key denial, then save, check revision 1, empty key input and persisted warnings. At 390×844 verify no document overflow and reject 70, 50. Executed in headless Chrome with temporary Playwright Core 1.56.1 outside the application dependencies.

## Evaluation acceptance
Run python -m pytest -q tests/test_evaluation.py and node --check templates/evaluations.js. Deterministic cases exercise ranks 1/2/5/6, empty versus null, symbol ambiguity, incorrect answers and mixed denominators. PostgreSQL tests cover immutable edits, foreign projects, wrong repository/commit, idempotency, human reviews and separate pools. Four simultaneous requests compete for one remaining random slot. Headless Chrome exercised the local judge, baseline comparison, saving review, creating a dataset, incomplete results, versioning and a 390px viewport. Not tested: external model semantics, costs, calibration or automatic trace scheduling.

## Incident acceptance
Run python -m pytest -q tests/test_incidents.py and node --check templates/incidents.js. Tests cover SDK label filtering, v2.9 versus v2.10 ordering, unknown and small cohorts, cost and severity, concurrent replay, tenant and environment separation, healthy denominator updates, repeated versus new evidence, admin denial, stale revision, recurrence, representative selection, expiry and a 0/10 → 10/10 window increase. Five admitted healthy v1 searches versus two affected of five v2 searches must yield +40 percentage points and a possible regression, including when the fifth v2 trace is healthy.

Manual smoke: follow Empty retrieval from the login fixture; verify requested v2 and indexed v1, inspect the copyable instructions, assign dev-2 with Investigating and confirm a history entry. Return via the representative link. Executed with headless Chrome and a 390×844 viewport. Clipboard permission itself was not exercised. No release significance, live traffic or load benchmark claims.

## Offline fix gates
Run python -m pytest -q tests/test_fixes.py and node --check templates/fixes.js. Exercise the actual child, invalid permission, cap, target and evidence, project denial, concurrent replay, one-active-job enforcement, cancellation fencing, retry, lease takeover, stale evidence, blocked drafts and incomplete, changed-path, nonzero-cost and unsafe results. Synthetic Chrome test: navigate from login → Empty retrieval → Review offline fix, verify unchecked scope and approval, approve with a temporary admin key, wait for polling, inspect the diff and all five results, then prepare a local draft at 390px. API tests verify the returned attachment. No external PR or model is used.

Run python -m pytest -q tests/test_billing.py against the disposable local PostgreSQL harness. Tests simulate UTC month changes without altering the system clock, race four full-balance requests, check refunds, expiry, duplicate events, role boundaries, project separation and history immutability.

## AW-08 smoke baseline — 2026-12-27
Windows, 12 logical CPUs, CPython 3.14.0, PostgreSQL 18.3 local, migrations 001–009. Four threads shared a FastAPI TestClient, sending 40 unique one-span empty retrieval traces to one project with no retries. 40 created, 15.38 requests/s, median 237.04 ms, nearest-rank p95 357.70 ms. pg_restore alone took 1.160 s. Excludes network, cluster initialization, dump and verification. Single small run, not sustained throughput, tail SLA, optimization evidence or disaster recovery timing. Repeat under controlled conditions before changing indexing or pooling.

Run python check_sdk.py with package index access. It builds via pinned flit_core (build isolation only), checks wheel payload and CRC, installs with pinned PyYAML into a temporary directory and tests config and metadata filtering under isolated Python without the checkout on sys.path. No package uploaded.

Node 24.14.0 is required for the shared integration test. In packages/sdk-typescript run npm ci --ignore-scripts then npm test. From root run python -m pytest -q tests/test_clients.py. Both clients should persist one selected search trace each in the same project, without prompts, and aggregate two empty retrievals and two index mismatches. Each driver also sends invalid credentials or missing authentication and five invalid body variants. Unit tests cover redirect, quota, retries, response limits, metadata filtering, OTel and offline usage analytics.

Node monitoring tests cover retries with identical batch IDs, interval overlap, sampled-out and saturated queues, timer cleanup, response limits, stale configurations and dynamic caps. The shared TCP test expects four requests, one failure and three stored traces: the remote policy suppresses the detailed failed request but not its counters.

Dashboard: run pytest tests/test_slice.py. With synthetic data, filter Search → v2 → Failed (zero), reset (six), open login timeline, a failure group and sampling. Check 390px viewport for page overflow. Other viewer projects should not see fixture IDs.

Workspace checks: verify the current navigation item on each viewer page. At 1360px and 390px inspect all six screens, including review from the seeded Empty retrieval group. Check search, no-match state, same-page Sampling, mobile dashboard filters and the synthetic comparison.

Install Node development dependencies before pytest. Run npm test in packages/sdk-typescript, then python -m pytest -q tests/test_clients.py tests/test_viewer.py from the root. The TCP contract includes an additional two-span OTel request with private attributes excluded. The workspace test creates a disposable database, exercises init, checks serve with a substituted Uvicorn entry point, authenticates from a fresh interpreter and verifies rotation. python drill.py additionally verifies post-restore viewer lookup.

Run pytest -q tests/test_members.py tests/test_incidents.py tests/test_viewer.py. For manual Team checks, create a developer, clear one-time credentials, list members, revoke and confirm the old login and triage key are rejected. Check Windows CI uses its own user SID on the test cluster, not broad ACL grants.

Audit checks: run pytest -q tests/test_members.py tests/test_incidents.py. Verify an unavailable event writer rolls back create, revoke and triage; stale edits add no event. On Team create and revoke a developer, then reload the audit log with the admin key.

Run pytest -q tests/test_members.py tests/test_viewer.py tests/test_slice.py. Concurrent admission should accept 20 out of 24 attempts. Check the Team admin creation screen displays a team key once, not a developer credential. Confirm audit attribution persists after revocation.
