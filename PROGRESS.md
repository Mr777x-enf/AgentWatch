# AgentWatch Implementation Progress
Last updated: 2026-12-27. Last verified milestone: named team administrators and login throttling.
 
Phase | Total tasks | Completed | In progress | Blocked | Status
---|---|---|---|---|---
0 | 1 | 1 | 0 | 0 | COMPLETED — VERIFIED
1 | 2 | 2 | 0 | 0 | COMPLETED — VERIFIED
2 | 1 | 1 | 0 | 0 | COMPLETED — VERIFIED
3 | 1 | 1 | 0 | 0 | COMPLETED — VERIFIED
4 | 1 | 1 | 0 | 0 | COMPLETED — VERIFIED
5 | 1 | 1 | 0 | 0 | COMPLETED — VERIFIED (offline fixture only)
6 | 1 | 1 | 0 | 0 | COMPLETED — VERIFIED (sandbox only)
7 | 1 | 1 | 0 | 0 | COMPLETED — VERIFIED (local gates only)
8 | 1 | 1 | 0 | 0 | COMPLETED — VERIFIED (local trace contract only)
 
Counts use [roadmap](ROADMAP.md) rows, not effort estimates.
 
## Completed work
AW-00, AW-01 and AW-02 · COMPLETED — VERIFIED · 2026-12-26 · no commit or deployment.
 
- AW-00: empty directory, no reusable sources. Preserved the supplied specification, created 13 root engineering documents and six documentation sections. Defined isolation, architecture and acceptance gates. Checked paths and links. ADRs 001–013.
- AW-01: added disposable cluster launcher, migration 001, metadata SDK, API and storage. Dependencies in requirements.txt. Initial sandbox initialization failed; standard local execution succeeded. TCP, replay, privacy, saturation, exception propagation and project denial checks passed. ADRs 001, 003–005, 012–013.
- AW-02: added deterministic rules, six fixtures, explorer and five-case comparison. Updated contracts and generated [file and function inventory](docs/architecture/registry.md). In-process HTML assertions passed; visual browser review not performed. ADRs 002, 008–009.
 
- AW-03 COMPLETED — VERIFIED · 2026-12-26. Starting from the local demo, added pre-sampling counters, four tail policies, versioned YAML/dashboard settings, adaptive rate cap, shared transactional quotas, retention and overview. See [runtime map](STRUCTURE.md) for files and functions. Migrations 002–003, PyYAML 6.0.3, ADR-014/015/016. Follow-up: added bounded group reserves, coverage reporting, revisioned warning levels and preview. Changed storage, monitoring, API, templates and tests to protect uncommon failures without exceeding caps. See [registry](docs/architecture/registry.md).

- AW-04 COMPLETED — VERIFIED (local scope) · 2026-12-26. Starting from trace monitoring only, added dataset versions, JSON import/export, deterministic Hit@5 and MRR@5 with abstention, exact text comparison, run history, human review and a zero-cost judge adapter with separate monthly pools. See [runtime map](STRUCTURE.md) and [inventory](docs/architecture/registry.md) for files, functions and callers. Updated API, design, demo, security, testing, migration and deployment notes. Migrations 004–005, ADR-017/018, no new runtime dependencies. No commit or deployment.

- AW-05 COMPLETED — VERIFIED (local scope) · 2026-12-26. Replaced isolated rule counts with environment-aware fingerprinting, representative links, release cohorts, ten-admission windows, severity, deduplicated investigation history, triage and recurrence. Connected the SDK, trace explorer and demo to the incident center. Added [incident services](incident_storage.py), [analysis](incidents.py), [routes](incident_routes.py), UI and [tests](tests/test_incidents.py). See [registry](docs/architecture/registry.md) and [runtime map](STRUCTURE.md). Migrations 006–007, ADR-019/020; no new dependencies, deployment or commit. Fixed a syntax error during development and checked healthy requests can complete a comparison cohort.

AW-06: Migration 008, scoped approval and zero-dollar reservation, leased jobs, fixed manifest patch, five retrieval controls, diff review and separate local draft decision. No publication or charges.

AW-07: Project billing roles, simulated monthly plans and invoices, credit rollover, holds, settlement and dashboard. See API.md and ADR-023.

AW-08: Disposable restore, ingestion smoke load, readiness, scoped security review, local SDK gate and CI template. See TESTING.md and DEPLOYMENT.md.

AW-09: Private Node trace SDK, structural OTel conversion, usage adapters, sample analytics and shared TCP contracts. See API.md and ADR-025.

## Current work and remaining work
AW-09 local acceptance passed; broader expansion remains open. See [roadmap](ROADMAP.md). No live BuggKill sources; synthetic labels for missing coverage, ignored evidence and invalid or stalled tools are supplied by fixtures, not inferred from arbitrary code. Comparison checks retrieval only.
 
## Known bugs, debt and blockers
No failing tests. Starlette warns about deprecated httpx TestClient support. Single process, ephemeral viewer salt, no persistent auth, no rate limiting or parent span graph; retention runs only in the demo launcher. Scope denial covers only implemented resources. No launch economics verified. No approval pending for local work.
 
## Previous checkpoint (AW-06)
Entering Phase 6 after AW-06 (offline only). Run python local.py --admin in .venv; migrations 001–008 automatic. Choose temporary secrets locally. Open /incidents → login Empty retrieval → Review offline fix. See fix_routes.py, fix_storage.py, fix_worker.py and fix_fixture.py. The child process is not an OS sandbox. Never execute arbitrary repositories here. Live integrations and nonzero reservations remain unsupported.

Verification: 35 passed in 163.42s, one Starlette deprecation warning. TCP flush initially timed out during concurrent browser work; passed alone and on full rerun unchanged. Cause unconfirmed. Tested approval, tenant and budget denials, stale evidence, incomplete controls, concurrency, retry, cancellation and decline. Chrome verified approval through draft decision and mobile layout; draft content checked via API. Local only, not deployed.

Next AW-07: sandbox roles, plans, rollover and invoices. Prove concurrent ledger reservations cannot double spend. No real charges.

## Previous checkpoint (AW-07)
Phase 7 next: AW-08. Start with a disposable backup/restore drill including migration 009, then record benchmark environment, CI and security findings. Run python local.py --admin in .venv for /billing; fresh demo needed for new routes. No new secrets or dependencies. Migrations 001–009 automatic.

AW-07 local verification: 36 passed in 195.41s; final role and CSP assertions passed in focused rerun (192.42s, unusually slow, cause not established). One existing Starlette warning. Four simultaneous full holds: one accepted, three conflicts. Tested expiry, replay, partial failure, cancellation, immutable history and project isolation. Ruff format/check, mypy and pip check passed. Git project remains untracked; reviewed sources directly.

Scope: billing-only delegates, explicit sandbox renewals and settlements, no automated abandoned-hold cleanup, organization-wide identities, paid entitlements, provider prices, real charges or deployments. No change to monitoring or fixture spending.

## Previous checkpoint (AW-08)
Entering Phase 8, AW-09. Start with shared trace contract fixtures and a TypeScript client; verify valid and denied envelopes against the same server as Python. No publication or external providers. Continue using .venv and PostgreSQL 18 binaries on PATH. No new configuration or migrations.

AW-08: 36 existing tests passed in 185.66s; after readiness changes both targeted success and denial tests passed. Starlette TestClient warning persists. SDK wheel isolated installation, metadata filtering, Ruff, mypy, pip check and registry passed. Two 40-request recovery drills verified tenant separation, migration replay and pending credit settlement. Second run: 14.60 req/s, p95 375.52 ms, restore 0.565 s, previous DATABASE_URL restored. Not production capacity or recovery guarantees.

Workflow YAML parsed locally only; nested untracked project is not the Git root. No hosted CI, external alerts, deployment or SDK publication. Before production address persistent credentials, off-host backups, load/soak testing, independent security review and protected release infrastructure.

## Previous checkpoint (AW-09 trace contract)
AW-09 local contract verified. Node 24.14.0, npm 11.9.0, Python 3.14.0 and PostgreSQL 18. In packages/sdk-typescript run npm ci --ignore-scripts then npm test. At root use the existing venv for pytest. No database or environment changes. Git remains untracked under a parent checkout; reviewed changed sources directly. Hosted workflow not run.

38 Python tests passed in 238.72s (one existing Starlette warning); four Node tests passed after build. Final TCP rerun passed in 17.40s after response limiting. Initial assertion omitted the test environment prefix; corrected test verifies both scoped incident groups. Both clients reject forbidden wire data at the server. Ruff format/check, mypy, pip check, registry and links passed. Nothing published, deployed or charged.

Next: extend shared contracts to aggregate metrics and remote policy before treating Node traffic as complete dashboard usage. OTel conversion is manual, usage adapters do not call models and analytics cover explicit samples only. Framework integrations, advanced evaluation, enterprise identity and high-volume storage remain outside this checkpoint. Earlier production blockers still apply.


## Previous checkpoint (Node monitoring)
AW-09 follow-up: TypeScript aggregate delivery and remote policy verified locally. See ADR-026, API.md and packages/sdk-typescript/src/monitoring.ts. No dependencies, migrations or environment changes. Existing Node clients now send aggregate batches by default. Local mode still makes no configuration requests.

npm test: build and eight tests passed. Targeted pytest (test_clients, test_http, test_reliability): 11 passed in 71.96s, existing Starlette warning. TCP verified three requests including a sampled-out failure and two detailed traces. Ruff, mypy, pip check and registry checks passed. Reviewed untracked sources directly. No hosted workflow, release or deployment.

Next: exercise the structural OTel adapter against real completed spans from an isolated local framework fixture. Preserve metadata boundaries and confirm no duplicate counting. Remaining limitations: explicit shutdown needed, in-memory batches, remote policy async startup, no Node YAML loader or automatic instrumentation. Earlier production blockers remain.

## Previous checkpoint (overview)
Frontend follow-up: /dashboard verified locally, linked from existing screens. Run python local.py with the venv and select Overview. No new dependencies, migrations or deployment. Review ADR-027. Eight slice tests passed in 28.93s including credential denial and cross-project isolation. Chrome verified filters, reset, trace, incident and sampling links at desktop and 390px. Ruff format/check, mypy, JS syntax and registry passed. Existing Starlette warning remains. Files are untracked in parent checkout; reviewed directly.

Next frontend work: unify navigation across detail pages and improve mobile trace tables. Only latest 100 traces are searchable; snapshot needs manual refresh. OTel framework fixture and earlier production blockers remain open.

## Previous checkpoint (shared UI)
Shared navigation and mobile layout follow-up verified locally across overview, trace explorer, incident center, evaluation center, fix review and sandbox billing. See ADR-028 and STRUCTURE.md. No new dependencies, migrations or configuration. Run python local.py from the activated venv. No deployment.

26 affected tests passed; 18 passed in an overlapping rerun including a new navigation check. Chrome caught an evaluation variable collision, fixed by using workspace_path. Chrome rerun verified all six widths at 1360 and 390px, search, Sampling, incident → review, filters and comparison. Ruff format/check, mypy, JavaScript syntax and registry passed. Starlette warning remains. Untracked sources reviewed directly.

Search is limited to recent retained rows. Span bars do not reconstruct timing offsets. Next integration: real OTel completed spans in an isolated local framework fixture. Persistent authentication and production deployment remain separate milestones.

## Previous checkpoint (persistent workspace)
Local persistent workspace and Node OTel processor implemented. See DEPLOYMENT.md for explicit init, migrate and serve commands. Migration 010 changes viewer verification; pre-010 viewer credentials need admin reset. Disposable demo unchanged. Install Node dev dependencies before cross-client tests. Dedicated project Git root, main branch. Historical parent checkout notes above refer to earlier checkpoints.

Verification: 41 tests in full run before final launcher test expansion, 6 targeted tests after adding dedicated database init and loopback serve checks (Uvicorn entry mocked). Ten Node tests passed, including real concurrent HTTP and OTel spans. TCP confirmed one aggregate for nested scopes. Fresh process viewer and restore drill passed (40 traces, 1.065s restore). Ruff, mypy, pip and registry clean. Existing Starlette warning persists.

Next: named identities and role separation, then provider integration and production safeguards. No hosted deployment, real charges, repository remediation or package releases. OpenTelemetry is explicitly scoped, not auto-instrumentation.

## Previous checkpoint (named team)
Named team access: apply migration 011 via python local_workspace.py migrate after backup, or run python local.py --admin for a fresh demo. Team creates named viewer and developer logins. Developer tokens authorize triage only. No live provider, production deployment or charges.

CI: first hosted run failed on Windows initdb password file access. Runner-only SID grant in 18b92e8 passed hosted run 52141090759. Team changes verified locally: nine member, incident and viewer tests passed in 190.59s with existing Starlette warning. Chrome exercised create, one-time clearing, list and revoke at desktop and 390px. Lint, formatting, mypy, JS syntax and registry checks passed.

Next: add attributed audit events for membership and triage. Still missing distributed throttling, named admin sessions, SSO and production provider integration. Browser Basic auth may cache credentials; revoked credentials fail subsequent requests.

## Previous checkpoint (audit history)
Project audit history verified locally. Apply migration 012 after backup with python local_workspace.py migrate or use a fresh demo with --admin. Admin access via Team → View audit log. Four targeted member/incident tests passed in 76.04s, including rollback, denial, stale edit, attribution after revocation and append-only checks. Chrome verified creation, revoke, two audit events, key clearing and 390px layout. Ruff, mypy, JS syntax and registry passed. Existing Starlette warning persists. Previous 4380ae8 hosted run passed.

Next: authentication throttling and named administrator identities. Shared admin events currently identify only a credential class. No backfill, external archive or provider calls.

# Next Session Handoff
Back up and run python local_workspace.py migrate for 013 or use python local.py --admin on a fresh demo. Team admin keys manage viewers/developers and read audit history; named writes carry the member UUID. Login budget covers HTTP Basic password checks only. See ADR-033.

Previous audit CI 52143924264 succeeded. Local targeted rerun: 16 passed in 105.69s, existing Starlette warning. An initial parallel run missed dashboard rows; cause unconfirmed, status assertion added. Chrome verified Team admin creation, clearing, listing, revocation and audit on mobile. 20/24 concurrent reservations admitted. Ruff, mypy, JS syntax and registry passed. No deployment or charges.

Next: provider configuration and offline transport contracts; require explicit authorization for any paid execution. Remaining auth gaps include SSO, shared project owner authority, distributed-source abuse and shared NAT throttling.

### Offline evaluation providers
Implemented version selection, normalized evidence transport and dashboard status. Nine evaluation tests passed locally including PostgreSQL isolation, retry, quota and denial cases. After narrowing exception handling, eight unit cases passed again; Ruff and mypy clean. Not deployed. No semantic scoring or live calls. Next: provider execution approval and cost controls outside the database transaction; SSO and hosted operations remain open.

### Approved sandbox trials
Implemented migration 014, project-scoped capped reservations, offline execution, receipts and dashboard controls. Local evaluation and billing suites passed (10 tests); reran all 9 evaluation tests with failure refund, replay and rendered receipt assertions. Ruff, mypy, JS syntax and registry passed. No live calls, deployment or browser interaction test. Next: recover interrupted running reservations before enabling external execution.

### Interrupted sandbox recovery
Implemented startup and minute checks for stale local holds. Ten local evaluation/billing tests passed, including simulated age, foreign project denial, concurrent recovery, late completion, replay and restored balance. Ruff, mypy and registry passed. No wall-clock crash drill or deployment. Standalone ASGI needs separate maintenance. Next: external provider integration with explicit spend and data authorization, not automatic offline refunds for unknown external outcomes.

### Opt-in live evidence API
Migration 015, provider adapter and project-admin endpoints implemented. Nine evaluation tests passed locally with PostgreSQL and mocked HTTP including consent denial, project isolation, replay and timeout. Ruff, mypy and registry clean. No paid execution, real provider verification or deployment. Next: dashboard evidence preview, explicit dual approval and receipt lookup. Unresolved calls require manual reconciliation; pricing assumptions are not a billing guarantee.

### Live dashboard
Implemented case preview, consent, project mismatch denial and receipt UI. Nine evaluation tests passed. Local Chrome smoke verified escaped preview, checkbox gating, key clearing and receipt lookup against mocked provider execution. Ruff, mypy and JS syntax passed. No real charge or deployment. Next: project-wide live budget and unresolved receipt reconciliation.

### Monthly budget and reconciliation
Migration 016 and project-serialized admission implemented. Nine evaluation tests passed including concurrent last-slot requests, denial, stale reconciliation and replay. Chrome smoke passed with simulated timeout, receipt lookup and verified zero cost. Ruff, mypy, JS and registry checks passed. No live calls or deployment. Next: searchable unresolved receipt queue and audit history. Provider amounts remain manually verified.

### Receipt queue and audit history
Implemented migration 017, scoped search, pagination and dashboard links. Nine evaluation tests passed with isolation, replay, cursor and mutation checks. Chrome smoke verified mocked timeout, reconciliation, history search and case navigation. No live calls or deployment. Older receipts have snapshots only. Next: named administrator attribution for live approvals and reconciliations.

### Named live audit attribution
Implemented migration 018 and optional scoped Team admin attribution alongside project admin authorization. Eleven evaluation and membership tests passed, including foreign/revoked key denial, replay and historical identity after revocation. Chrome smoke with a mock provider verified key clearing and journal display. Ruff, mypy, JS and registry checks passed. Not deployed. No real charges. Shared-key actions remain possible. Next: optional enforcement of named live operators and audit filtering by membership.

### Named operator enforcement and search
Implemented server-side optional enforcement and exact audit membership filtering. Nine evaluation tests passed on rerun (first concurrent run lacked report during run creation; cause unconfirmed). Chrome smoke passed with mocked provider, missing-key feedback, named approval and reconciliation, filter selection and search. Ruff, mypy, JS and registry passed. Not deployed. Next: improve run-creation diagnostics for intermittent integration failures.

### Offline presentation
Verified all four steps and restart in Chrome offline at widths 1360 and 390 with no horizontal overflow. Synthetic only; no backend, deployment or payment changes. Next: collect presentation feedback.

### Interactive search replay
Verified the offline tour, restart, recovered login, unchanged guide, absent revision and project denial in Chrome at widths 1360 and 390. Synthetic data only. No backend changes.
