# Source map
Root: API, persistence, rules and local tooling. agentwatch/ is public client only, no server imports. migrations/ contains ordered SQL, templates/ escaped read views, tests/ disposable integration checks. docs/ separates architecture, decisions, diagrams, examples, integrations and runbooks. Future apps/web and workers only when needed.
 
[Generated registry](docs/architecture/registry.md) tracks source locations. No application code at discovery.

## Runtime map
Feature | Frontend | API/controller | Service | Database | Worker | Tests
---|---|---|---|---|---|---
Collection | none | POST ingest | Client.start_trace → Trace.span → queue → Client.run → post → ingest → diagnose → save | projects, traces, spans, incidents | SDK daemon | test_http, test_slice
Investigation | templates/index.html | GET / explorer | viewer → identify → explore → diagnose | all four | none | test_login, test_isolation
Comparison | report section | GET /?compare=true | explorer → comparison → lookup | fixture memory | none | test_login
 
The single page template takes rows, selected trace t, spans, findings, counts, fixture flag, question, answer and optional report. URL state only; no reusable components yet. Run python registry.py after edits and python registry.py --check in validation. AST calls are heuristic, not a runtime graph; decorators and injected transports may not appear as callers. SQL and HTML appear at file granularity.

## Reliability map
- agentwatch/metrics.py: Metrics.record → snapshot(delta=True) → Client.flush_metrics → POST /v1/ingest/metrics → record_metrics → metric_batches. Tests: test_metrics, test_reliability, test_http.
- agentwatch/policy.py: load_config → Client.refresh → resolve → Policy.reasons → Client.enqueue → ingest → save → usage_month and traces. Client.run owns transport. Local launcher maintain → purge removes expired details.
- templates/index.html: stats, history, trace reasons and policy form. templates/settings.js saveRevision submits expected revision and JSON to update_policy → configure → policies. GET /metrics and SDK configuration use overview. Registry lists JS at file granularity; this callback is the only JS function.

## Coverage and settings execution
[monitoring.py](monitoring.py) owns pure groups, headroom, refusal and preview calculations. Ingest → save → groups → refusal → group_coverage and usage_month → trace writes only on admission. The viewer reads overview and history. [settings.js](templates/settings.js) uses draft and requestRevision: invalidate clears stale estimates; previewImpact → preview_policy → preview reads the authenticated snapshot, while saveRevision → update_policy → configure writes thresholds alongside sampling. Revision.validate_revision guards both. [Reliability tests](tests/test_reliability.py) cover these paths. JS callbacks are mapped manually; the generated inventory parses Python symbols.

## Evaluation flow
[API registration](evaluation_routes.py) attaches the viewer dashboard, version history and admin mutations to api.py. [Evaluation storage](evaluation_storage.py) owns SQL and domain errors. Admin → publish → datasets/dataset_versions; execute → [evaluate → score](evaluation.py) → evaluation_runs. Viewer dashboard → catalog, version_data, history, details and compare. Review → evaluation_reviews. sample_run → [select_cases → assess_cases → LiteralJudge.assess](judging.py) → evaluation_allowances/evaluation_samples. No worker. See [evaluation tests](tests/test_evaluation.py).

[Evaluation page](templates/evaluations.html) at /evaluations uses catalog, selected version, data, runs, active report, comparison, observed answers and pools. The URL selects dataset, version, run and baseline. [JS](templates/evaluations.js) importFile reads local JSON and submitEvaluation sends admin-authenticated mutations. No client storage. demo.seed_evaluations builds the synthetic example; no existing detector depends on it.

## Incident runtime
[SDK](agentwatch/__init__.py) start_trace → enqueue filters labels. [API](api.py) ingest → diagnose → storage.save → [groups and fingerprint](monitoring.py) → [record_incidents](incident_storage.py) → evidence, check_windows, check_releases and log_event. SQL shares the admission transaction. [Incident routes](incident_routes.py) load → listing → investigate → [comparison and advice](incidents.py); update → triage → log_event. No background worker. See [tests](tests/test_incidents.py).

[Incident center](templates/incidents.html) receives rows, selected item and statuses at /incidents. URL state selects the group. [Browser handlers](templates/incidents.js): saveTriage posts revision-guarded changes, copyInstructions copies or selects the manual recommendation. Trace explorer uses the shared key to link directly to each incident. Migrations 006–007 define persistence.

## Fixture remediation map
[Incident view](templates/incidents.html) → [review page](templates/fixes.html) receives scoped plan, job and active states. [Browser code](templates/fixes.js) submitDecision and pollJob use [routes](fix_routes.py). Demo seed → bind_fixture → fixture_sources. Submit → approve → fix_jobs and incident_history. The launcher starts [consume → process_one → run_fixture](fix_worker.py), using [claim and finish](fix_storage.py) around [generate, patch, lookup and verified](fix_fixture.py). Explicit decide → download → draft. [Migration](migrations/008.sql) and [tests](tests/test_fixes.py) cover ownership, lease fencing and decisions. The fixed runner imports only the standard library.

## Billing
[Routes and access checks](billing_routes.py) → [project locking, snapshots and member storage](billing_storage.py) → [migration 009](migrations/009.sql). [Dashboard](templates/billing.html) and [integration coverage](tests/test_billing.py).

[Recovery drill](drill.py) → local.cluster, API and scoped storage. [SDK gate](check_sdk.py) builds using [package metadata](pyproject.toml). [Readiness test](tests/test_readiness.py) checks failure redaction. [Workflow](.github/workflows/verify.yml) runs local gates on a standalone checkout.

[Node SDK](packages/sdk-typescript/src/index.ts) exports Client, envelope and [adapters](packages/sdk-typescript/src/adapters.ts). [Node tests](packages/sdk-typescript/contract.test.mjs) use compiled code; [loopback driver](packages/sdk-typescript/live.mjs) runs under [Python integration test](tests/test_clients.py). Registry indexes TypeScript paths, not TypeScript symbols.

[Monitoring](packages/sdk-typescript/src/monitoring.ts) provides Interval and policy validation for the [Node client](packages/sdk-typescript/src/index.ts). [TCP test](tests/test_clients.py) checks stored totals across both clients.

[Dashboard route](api.py) → [overview and recent_traces](storage.py) → [template](templates/dashboard.html) and [filter controls](templates/dashboard.js). [Slice tests](tests/test_slice.py) cover dashboard denial, isolation and empty states.

## Shared workspace
[Navigation](templates/workspace.html) uses workspace_path to select the current screen; fix review belongs to Incidents. [Shared styles](templates/workspace.css) are included inline by all six templates. The [explorer](templates/index.html) uses [settings and search handlers](templates/settings.js) for the sampling fragment and local trace filtering. [Slice tests](tests/test_slice.py) check navigation. Registry includes CSS.

[Persistent launcher](local_workspace.py) → [shared serve](local.py) and [viewer persistence](storage.py). [Rotation CLI](viewer_admin.py), [migration](migrations/010.sql), [restart and denial tests](tests/test_viewer.py). [Node bridge](packages/sdk-typescript/src/otel.ts) → [metadata allowlist](packages/sdk-typescript/src/adapters.ts) → client.record. [OTel tests](packages/sdk-typescript/otel.test.mjs) and [live driver](packages/sdk-typescript/live.mjs) exercise real spans.

[Team page](templates/team.html) and [browser actions](templates/team.js) use [member endpoints](member_routes.py) and [credential storage](member_storage.py). [Migration 011](migrations/011.sql), [viewer dependency](api.py), [triage dependency](incident_routes.py) and [role tests](tests/test_members.py) cover named access.

[Audit storage](audit_storage.py) receives transactional writes from [membership](member_storage.py) and [triage](incident_routes.py). [Migration 012](migrations/012.sql) protects history. [Member routes](member_routes.py) serve admin reads for [Team](templates/team.js). [Tests](tests/test_members.py) cover rollback, attribution and isolation.

[Migration 013](migrations/013.sql) extends the role and audit constraints. [Viewer admission](api.py) calls reserve_login and refund_login in [member storage](member_storage.py). [Team routes](member_routes.py) resolve project and actor from a scoped key. [Team tests](tests/test_members.py) cover delegation, denial, stale credentials, window expiry and concurrent admission.

Evaluation samples: evaluation_routes.py displays the active provider; evaluation_storage.py resolves it after checking retries. judging.py owns the offline evidence request, reply validation and matching.

Trial path: evaluations.js submits the displayed cap to evaluation_routes.py. trial_storage.py uses migration 014 and billing_storage.post_locked for reservation and settlement around local normalized assessment.

Both local launchers use local.serve maintenance: trial_storage.recover_interrupted checks the authenticated project on startup and each minute; hourly retention remains separate.

Live checks: evaluation_routes.py authenticates administrators, live_storage.py claims migration 015 rows and records receipts, live_provider.py gates consent and validates the fixed OpenAI response.

evaluation_routes.py supplies live_provider.evidence and configuration status to evaluations.html. evaluations.js clears the admin key and submits either a read-only receipt lookup or an approved single-case check.

Migration 016 supports live_storage.budget and reconcile. Evaluation routes display totals and accept admin attestations from the receipt form.

Migration 017 journals live_checks changes. live_storage.search joins journal and run metadata for the project admin receipt search in evaluation_routes.py and evaluations.js.

Live writes call live_storage.bind_actor inside the project lock. Migration 018 snapshots the validated membership in live_audit. The receipt search UI renders the name and stable ID as text.

live_storage.actor_required supplies the dashboard hint and bind_actor enforcement. ReceiptSearch.actor_id scopes both receipt views to the stored audit identity.

AgentWatch-Demo.html is a standalone offline presentation. Embedded styles and hash navigation keep it portable and independent of server routes.

The offline demo evaluation screen uses lookup for both its replay form and fixed suite.
