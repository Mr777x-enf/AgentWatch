# PostgreSQL boundary
Project identifies one isolation domain. All telemetry keys include project. Atomic insert of request, ordered spans and incident increments. Reject conflicting replay. No content columns. Tenant identity and billing remain separate future domains.
```mermaid
erDiagram
 projects ||--o{ traces : owns
 traces ||--o{ spans : contains
 projects ||--o{ incidents : groups
```

## Applied schema 001
[001.sql](migrations/001.sql) is the authoritative column/type and constraint list. projects.id is a generated UUID, unique ingest and viewer digests support scoped lookup. traces uses project + id for replay, digest for canonical payload conflict checks, received for latest-100 ordering (recent index), operation/failed/duration_us/truncated for display. spans keys include zero-based position for ordered reads; JSONB holds only validated metadata and duplicates name/elapsed_us for rendering. incidents uses project + versioned fingerprint for atomic increments. All key columns are non-null; foreign keys cascade on project or trace deletion. Counts are lifetime aggregates, not decremented per trace.
 
The launcher calls storage.migrate on an empty cluster. Reapplication creates absent objects only; it cannot repair schema drift. Each save commits trace, children and counts together or rolls them all back. Concurrent insert conflicts serialize on the primary key. No persistent retention worker: local cluster lifetime only. See [recovery](DEPLOYMENT.md).

## Migration 002 — monitoring
Applied after 001 in one transaction by storage.migrate. See [SQL](migrations/002.sql) for types, defaults and checks. Adds traces.reasons, project caps, retention days and unique nullable admin digest. Each new child references projects.id with cascade:
- usage_month keyed by project and UTC month start; trace/span/byte counts, distinct admitted priority count and rejected attempts. No refunds on purge.
- metric_batches keyed by project and batch UUID. Counts plus array of disjoint bins; metric_time supports monthly project reads. Repeatable-read dashboard snapshot. Hourly demo cleanup removes batches older than 62 days.
- policies keyed by project and integer version, with timestamp and validated sampling JSON. Reverse primary-key scan supplies revision history.

Details expire after 30 days by default, taking spans with them. Replay protection ends with record retention. Existing 001 data has no historical usage backfill; initialize only on disposable data or reconcile first. Before persistent upgrades take the backup described in DEPLOYMENT. Restore pre-002 backup to a separate database and revert code together; do not drop live counters.

## Migration 003 — coverage and warnings
[003.sql](migrations/003.sql) adds policies.thresholds (integer array, default 50/75/90/100) and usage_month.reserved_refusals (bigint, default 0). group_coverage stores admitted and refused bigint counters, keyed by project UUID, UTC period date and bounded fingerprint text. Composite foreign key to usage_month cascades deletes. The primary key supports both project-month scans and exact group lookups. Admission runs under the existing project lock; refused attempts commit counters without trace rows. Coverage is monthly historical usage, not proof an example remains after retention. Existing pre-003 groups are not backfilled. Applied transactionally by migrate; recover a persistent database from the matching pre-003 backup with the previous application build. No destructive downgrade in the launcher.

## 004 and 005 — evaluations
[004](migrations/004.sql) and [005](migrations/005.sql) define types, constraints and defaults. All keys include project UUID; the project relationship cascades through evaluation resources.

- datasets: UUID id and unique project/name. dataset_versions: dataset + positive version, JSONB cases, created timestamp. Lock dataset before comparing expected version and appending.
- evaluation_runs: UUID id, dataset/version FK, label, evaluator, immutable observations and report JSONB, creation time. runs_by_version supports newest 50. evaluation_reviews stores latest verdict and timestamp per run and case, validated against the run on write.
- evaluation_allowances: period (UTC month start) and population identify an allowance and bounded used count. evaluation_samples: run and population identify requested count, linked allowance period, judge version, timestamp and results. Run lock serializes replay; conditional allowance update, local assessment and sample insert commit together. Usage does not involve developer credits.

No trace content copied automatically. These standalone records live for the project lifetime, not the trace retention window. No persistent deployment migration was performed. Restore both schema and matching app from a pre-upgrade backup; dropping evaluation tables would destroy history.

```mermaid
erDiagram
 projects ||--o{ datasets : owns
 datasets ||--|{ dataset_versions : versions
 dataset_versions ||--o{ evaluation_runs : evaluates
 evaluation_runs ||--o{ evaluation_reviews : reviews
 evaluation_runs ||--o{ evaluation_samples : samples
 evaluation_allowances ||--o{ evaluation_samples : limits
```

## 006–007 — incident evidence and comparison
[006](migrations/006.sql) adds trace environment/release, incident UUID, environment, operation, rule, first/last seen, owner, status and optimistic revision. The original project/fingerprint PK remains; project/id uniquely addresses incident children. Unknown legacy groups retain lifetime counts and null historical timestamps; pre-migration cohorts and evidence are not invented.
- incident_examples links each admitted group and trace via project-bound foreign keys. Completeness/received index supports representative selection. Reverse project/trace index supports expiry cascade.
- operation_totals stores admitted counts by project, environment, operation and release. incident_releases stores affected counts by project, incident and release. Both are independent of detail retention.
- incident_history stores ordered events with status, owner, release and optional normalized signature. Partial unique index suppresses repeated diagnostics without suppressing lifecycle updates. Primary key supports newest-first reads.

[007](migrations/007.sql) adds per-release checkpoint_count and previous_window for ten-observation comparisons. The partial numeric release index excludes unknown labels and supports newest-two selection. Install 006 and 007 together before accepting traffic. All counters, history and examples commit with the original trace transaction. Expiry removes example links, not aggregates. Project deletion cascades. To recover persistent data restore the matching pre-006 backup and application together, not a partial downgrade.

```mermaid
erDiagram
 projects ||--o{ operation_totals : aggregates
 projects ||--o{ incidents : owns
 incidents ||--o{ incident_examples : references
 traces ||--o{ incident_examples : supports
 incidents ||--o{ incident_history : records
 incidents ||--o{ incident_releases : compares
```

## 008 — local remediation
[008.sql](migrations/008.sql) is applied after 007. fixture_sources keys project and incident, referencing the exact incident_examples triple; trace expiry cascades authorization removal. fix_jobs uses project/id UUIDs for replay and a composite incident FK. The trace UUID is a historical reference, not a surviving authorization. revision, occurrences, generator and approved time capture the grant; cap_micros and reserved_micros are zero, actual_micros nullable until settled and constrained to zero. Status, attempts, scheduled/start/finish timestamps, lease UUID, deadline and reason track execution. JSONB report is set only after verification. decision and decided record a separate terminal draft or decline. No ledger or paid billing changes.

The partial active index excludes concurrent work per project/incident. Queue index supports ready job selection; history index supports the newest job view. Approval and history commit together. Worker claims and results use short, separate transactions; subprocess execution holds no database lock. Viewer reads and all decisions are project scoped. Expired evidence prevents new drafts but synthetic job history remains until project removal. Stop workers before restoring the pre-008 backup and matching application. No persistent database was upgraded.

## Migration 009
billing_members stores project-scoped role keys by digest. credit_events keys (project,id,kind) and unique monthly invoice index prevent duplicates. Trigger denies row updates and deletes; not protection from database owners. Ledger project references restrict deletion. Apply via existing transactional migrate. Take a pre-upgrade snapshot; restore it into an isolated database with the prior application, reconcile any events since snapshot before switching. Never roll back by deleting ledger rows.

## Migration 010
viewer_settings contains a single database-wide random UUID salt. Migration replay preserves the row; the migration runner commits the ordered SQL transaction together. Back up the entire database including this table and project verifiers. Restore into an isolated target, verify readiness and viewer login before switching. Never regenerate the salt during restore. Pre-010 passwords require admin reset since their process salt was not persisted. A rollback requires the matching pre-upgrade backup and application plus credential reissuance, not simply dropping the table.

## Migration 011
project_members holds a unique username, project-local ID, role, per-member random salt and password verifier, optional unique developer key digest, and creation timestamp. Applied transactionally with existing migrations. No demo or billing role changes. Back up before migration; restore to an isolated database and verify membership and project isolation. Coordinate schema and application rollback: old code cannot authenticate named users. Reconcile revocations before reopening access after restore.

## Migration 012
project_audit retains event metadata with project and sequence primary key. Actor and target UUIDs survive member removal. Statement trigger rejects update, delete and truncate. The project foreign key restricts project deletion. No backfill. Stop writers and retain an isolated backup before applying. To roll back restore the matching application and pre-migration backup in isolation; preserve subsequent audit history separately and reconcile changes before cutover.

## Migration 013
Transactional constraint changes permit team_admin and attributed membership writes. The existing unique triage_digest column now holds either a developer or team key digest; all lookups require the matching role. login_windows stores hashed source addresses, attempts and expiry. Expired entries are pruned on subsequent logins. Before upgrading, back up the full database. Older constraints cannot represent new events: restore a matching isolated pre-upgrade snapshot and reconcile access revocations and history before cutover.

014 adds provider_trials. Apply via the transactional migration runner before starting the new API. For rollback stop writers and restore the entire pre-014 snapshot with prior code; dropping trials alone would orphan ledger reservations. Inspect running trials after interruptions; do not repeat execution automatically.

015 adds live_checks. Apply transactionally before enabling the live endpoint. Disable live execution before rollback. Preserve every live claim separately and reconcile against provider usage before re-enabling after restore: an old snapshot can lose duplicate protection.

016 adds nullable verified cost and timestamp plus the project/time index. Apply transactionally. Disable live traffic and preserve claims and attestations before restoring a pre-016 snapshot. Reconcile any lost claims against provider records before restarting.

017 installs live_audit with transactional event triggers, mutation protection and one snapshot per previously untracked receipt. Reapplying does not invent historical transitions. Before rollback disable live writes, preserve the journal and claims, and restore a consistent pre-017 snapshot with matching code. Reconcile post-snapshot provider usage before enabling requests.

018 adds nullable actor metadata to live_audit and an insert trigger. Apply transactionally after 017. Existing events remain unattributed. The immutable journal retains account names and IDs after revocation. Disable live writes and archive the journal before restoring the matching pre-018 snapshot and code. Reconcile any missing claims before resuming.
