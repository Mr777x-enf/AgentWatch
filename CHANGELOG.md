# Unreleased
Added discovery, architecture decisions and milestone plan. No existing schema or behavior to migrate.

Added local SDK, collector, trace explorer, incident rules, synthetic index comparison and source registry. Migration: 001 for disposable PostgreSQL. Security: scoped credentials and metadata allowlist. No external services enabled.

## Monitoring reliability
Added all-request histogram batches, four tail reasons, adaptive estimates, shared quotas, retention, versioned sampling configuration and dashboard metrics. Migration 002 and PyYAML 6.0.3 required. Behavior change: default ordinary sampling is now 25%; use Policy(ordinary_rate=1) for full capture within quotas. New admin credential is optional.

## Phase 2 acceptance
Added bounded capacity for previously unseen failure groups, monthly coverage and refusal reporting, read-only policy impact estimates and revisioned warning thresholds. Migration 003 required. No new application dependency. The quota status may now be returned before the hard limit for repeated or ordinary traffic.

## Evaluation center
Added versioned JSON datasets, scope-checked ranked observations, deterministic Hit@5, MRR@5, answer text match, comparable history, human verdicts and independently budgeted offline samples. Added migrations 004–005. No automatic trace evaluations, third-party judge calls or charges.

## Incident intelligence
Added environment-scoped grouping, release and window signals, representative traces, deduplicated investigations, manual recommendations, status/owner updates and recurrence tracking. Added optional SDK release/environment metadata and migrations 006–007. No paid investigation or automatic fixes enabled.

## 2026-12-27 — Offline assisted remediation
Added opt-in, zero-cost manifest patch jobs, approval scope, retries, cancellation, verification gates, diff review and a separate local PR draft decision. Added migration 008 and optional interactive admin key setup. No live checkout or billing capability.

## 2026-12-27 — Commercial sandbox
Added migration 009, scoped billing roles, simulated invoices, credit holds, reconciliation, rollover and read-only billing dashboard. No new dependencies or environment variables.

## 2026-12-27 — Local hardening
Added recovery/load drill, readiness schema probe, environment cleanup, SDK wheel verification, CI definition and operations notes. No release or deployment.

## 2026-12-27 — Local cross-client expansion
Added private Node TypeScript trace client, offline OTel and usage mapping, sample analytics and shared TCP contracts. Added Node checks to the standalone CI template. No server schema, deployment, paid APIs or SDK publication.

## 2026-12-27 — Node monitoring
Added periodic aggregate export, shutdown flush and optional dashboard/hybrid sampling. Existing constructors retain local selection; aggregate traffic is now enabled by default.

## 2026-12-27 — Project overview
Added responsive /dashboard, project metrics, interactive operation breakdown, failure group links, latency buckets and trace filters. Existing explorer URLs remain unchanged.

## 2026-12-27 — Workspace navigation
Unified navigation across six screens, added trace search, relative span bars, same-page sampling access and stacked mobile trace rows. No dependencies or migration.

## 2026-12-27 — Local workspace persistence and OTel
Added migration 010, local persistent workspace commands, admin viewer reset and a request-scoped Node OTel processor. Existing demo stays disposable. Existing pre-010 projects require viewer reset. No cloud deployment or paid calls.

## Windows runner startup
Hosted initdb could not read the temporary password file. Grant the runner user SID modify access only inside its disposable cluster directory; keep SCRAM authentication. Local runner-mode startup and shutdown passed.

## Named project members
Added Team, named Basic logins, developer triage-only keys, admin-controlled issue/revoke and migration 011. Existing demo and billing credentials are unchanged.

## Project audit log
Added migration 012, administrator-only audit history in Team and transaction-bound event recording for named membership and incident triage.

## Named team administrators and login throttling
Added migration 013, scoped team keys, attributed membership events, a shared Basic authentication budget and direct-peer handling on the loopback server.

- Added optional normalized offline evidence matching and provider status in Evaluations. Existing samples retain their original judge.

- Evaluations now offers explicitly approved, capped sandbox trials with saved results and refunds on handled provider failures.

- Recover interrupted offline sandbox trials and refund their holds without rerunning work or accepting late results.

- Added opt-in single-case OpenAI evidence checks with explicit export and spending consent, durable replay protection and scoped receipts.

- Added evidence previews, separate data and payment approvals, and receipt lookup to Evaluations.

- Added default-zero monthly live budgets, concurrent admission protection and one-time manual reconciliation of unresolved receipts.

- Added searchable unresolved receipts, case links and append-only live check history to Evaluations.

- Added optional named attribution for live commitments and verified costs without granting spending rights to team keys.

- Added opt-in named live operator enforcement and exact membership filtering for receipt searches.

- Added a portable four-screen offline AgentWatch walkthrough.

- Added offline search replay by project, revision and term.
