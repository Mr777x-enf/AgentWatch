# Delivery plan
Each row is one milestone task; actions are subtasks, acceptance evidence is the deliverable. See [progress](PROGRESS.md) for status and [design](DESIGN.md) plus corresponding specification sections for requirements.
 
Phase | Task | Priority | Depends | Epic and work | Acceptance | Risk
---|---|---|---|---|---|---
0 | AW-00 | P0 | none | Discovery: inventory workspace, preserve brief, define boundaries and acceptance tests|review docs and verify links|missing product PDF
0 | AW-01 | P0 | AW-00 | Capture: migrate database, authenticate, export traces and spans|SDK delivery persists once and denies foreign reads|collector outage
1 | AW-02 | P0 | AW-01 | Debug: explore timeline, group empty search and compare fixtures|login demo identifies mismatch and runs controls without model access|false attribution
2 | AW-03 | P1 | AW-02 | Reliability: aggregate before sampling, cap quotas, sync YAML, purge expired rows|multiple SDKs respect shared limits and local privacy|sampling bias
3 | AW-04 | P1 | AW-03 | Evaluation: datasets, Hit@5, MRR@5, budgeted judge and review|known rankings score correctly and unavailable evidence abstains|model drift
4 | AW-05 | P1 | AW-04 | Intelligence: fingerprint releases and investigate representative traces|repeated failures group without merging tenants|overgrouping
5 | AW-06 | P2 | AW-05 | Remediation: authorize repository, reserve funds, sandbox patch and compare|block unsafe, over-budget or incomplete runs|untrusted code
6 | AW-07 | P2 | AW-06 | Commercial: roles, plans, rollover and sandbox invoices|concurrent reservations cannot double spend|ledger drift
7 | AW-08 | P2 | AW-07 | Hardening: CI, restore, load, security review, alerts and SDK release checks|record restore drill and benchmark environment|capacity unknown
8 | AW-09 | P3 | AW-08 | Expansion: TS SDK, OTel, provider adapters and analytics|contract suite passes across clients|schema drift
