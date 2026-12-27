# Development only
Use a dedicated disposable PostgreSQL cluster on loopback. Never point fixture tooling at production. Before persistent upgrades take pg_dump -Fc, restore with pg_restore into a separate empty database and verify counts and tenant boundaries before cutover. No deployment performed.

## Windows setup
Tested interpreter family: CPython 3.14. Install PostgreSQL client and server binaries including libpq, initdb and pg_ctl on PATH. From the project root:
 
    py -3.14 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe local.py check
    .\.venv\Scripts\python.exe local.py
 
The check creates an isolated temporary cluster, applies all migrations and shuts down. Normal launch also provisions keys, seeds six synthetic traces and serves on loopback port 8000. No external database or environment variables required. Stop with Ctrl+C. The launcher supplies DATABASE_URL internally; the demo reads the optional admin key but does not load .env files. If initialization fails under a restricted Windows token, run in a normal local terminal. No hosted service, CI or production backup automation.

## Phase 2
Reinstall pinned requirements for PyYAML support. The launcher applies 001 and 002 automatically and runs hourly expiry for its demo project. To enable settings writes, supply AGENTWATCH_ADMIN_KEY via the process environment before launching (use an independent random secret of at least 24 characters); otherwise the demo is read-only. The server never prints this key. The six seeded examples use an explicit local 100% policy, so saved changes affect connected dashboard/hybrid clients, not historical traces. No .env file is loaded.

Migration 003 now follows 002 automatically. No new environment variables. A stored policy without warning levels receives the original four defaults. See [migration notes](DATABASE.md) for rollback and coverage history limitations.

The launcher also applies 004–005 and seeds two synthetic retrieval runs. No new packages, environment variables or provider accounts. Use AGENTWATCH_ADMIN_KEY for evaluation writes. No live judge or asynchronous infrastructure required. See [recovery](DATABASE.md).

Local startup now applies 006–007 after 005. No additional dependencies or environment variables. The existing optional AGENTWATCH_ADMIN_KEY controls triage writes. The disposable demo starts with test-environment labels. See [incident migration notes](DATABASE.md) before upgrading persistent data.

The launcher migrates through 008 and starts one local polling consumer alongside retention. Use python local.py --admin to choose a separate temporary key without placing it in command history. An existing AGENTWATCH_ADMIN_KEY takes precedence. Blank admin input leaves writes disabled. The launcher runs on loopback only. A bare ASGI process does not start this worker. The temporary database is deleted on orderly exit; browser job links are session-local. No new dependencies or hosted services.

## AW-08 recovery and alert runbook
The [verification workflow](.github/workflows/verify.yml) expects this directory as repository root on a Windows runner with PostgreSQL 17 or 18 tools. The standalone checkout includes the workflow; local checks alone do not verify hosted execution. No credentials, publishing or deployment steps. Run locally from the project root with the venv active. Correcting earlier notes: local.py check applies all migrations, currently 001–011.

1. Run python drill.py with matching PostgreSQL binaries on PATH. It generates temporary credentials, forces a new loopback cluster, creates two projects, sends synthetic traces, reserves sandbox funds, takes a custom-format dump and restores in one transaction to a new database in the same temporary cluster. No existing database is a target. The private temporary dump is removed on normal exit.
2. Require exit 0 and a JSON result. Checks include trace IDs and timestamps, representative span, incident count, tenant isolation, pending hold, migration replay and settlement. On ALERT or timeout, stop promotion. Check binary versions, disk space, local permissions and database availability; retry only in a fresh cluster. Never print connection strings or attach dumps to tickets.
3. For any future persistent recovery: freeze writes, retain the source and encrypted backup, restore into a separate isolated target, validate permissions, tenant counts, history, pending jobs and ledger totals. For migration 010 and later verify the restored viewer login; older credentials require reset. Reconcile subsequent writes before approved cutover. Roll back routing only if no target-only writes would be lost. No production RTO/RPO established.
4. Probe /health for process liveness and /ready for storage. A readiness 503 means remove from traffic, check migration state, lock waits and connectivity; do not restart-loop a healthy process. A failed drill or release check blocks promotion. Local failure signals only: no external paging or automated deployment configured.

## Optional local persistence
The default demo is disposable. For a persistent development project, use a separate empty local PostgreSQL database, not a customer database. Environment variables are supplied by your terminal or secret manager, not read from files.

1. Set DATABASE_URL with literal host 127.0.0.1 or ::1 and a dedicated database name. Use a database role that can create the schema. Supply three different values: AGENTWATCH_INGEST_KEY and AGENTWATCH_ADMIN_KEY (random URL-safe tokens at least 24 characters), AGENTWATCH_READ_KEY (printable ASCII password, 12+ characters).
2. Run python local_workspace.py init once. This applies migrations and provisions one project, with no synthetic data. Retain the credentials securely. Do not repeat init to restart.
3. Remove the read and admin credentials from the process environment. Leave DATABASE_URL and AGENTWATCH_INGEST_KEY set. Run python local_workspace.py serve. Open http://127.0.0.1:8000/dashboard as demo. The server binds only to loopback and runs the local worker and hourly retention for the selected project. Stop with Ctrl+C; use serve again to restart.
4. Before upgrades, stop writers and take a verified backup. Run python local_workspace.py migrate explicitly. For pre-010 viewer records or rotation use python viewer_admin.py with DATABASE_URL set, then enter the project admin key and new password at hidden prompts. Without an existing admin key this utility cannot recover legacy viewer access. Do not delete or regenerate viewer_settings. Use one dedicated project per development database; this is not hosted SaaS authentication.
