# Dev1 20261207 methodology foundation — dev1-205.9

Continuation of dev1-205.8. Source: user-supplied BAWASLU AI Assessment Decision Methodology, 20261207.
This release adds isolated development primitives and a draft seed inventory; does not activate a new assessment pipeline.

## Acceptance mapping
- D1.4.01: partial audit: existing intelligence_assessment_v13, issue_taxonomy_v13, candidate_references_v13, geography, platform_policy_screening, assessment_run_v13, and the combined CI workflow inspected.
- D1.4.02: methodology baseline recorded here; full implementation/acceptance remains open.
- D1.4.05 / .25: draft version and catalog completeness validation only; persistent registry versioning pending.
- D1.4.13 / .14: 24 named categories and V99 draft compact definitions/exclusions seeded for review; no validated legal tests.
- D1.4.26–28: twelve criterion definitions and isolated deterministic relevance/classification primitives; no live prompt integration.
- D1.4.35–37: isolated eligibility/necessity gate primitive; actual retrieval, scope contradiction checks and stopping rules pending.
- D1.7: existing labelled evaluation infrastructure retained; new offline fixtures cover deterministic rules, not model accuracy.
- D1.5/D1.6: existing independent verifier, incident correlation and correction contracts preserved. No closure claimed.

## Reference population and storage
R01: reuse canonical existing candidate registry and reviewed participation reference contract; do not create duplicate identities.
R02: reuse existing regions.json and geography module; verify administrative source version and ambiguities before use.
R03: draft compact screening catalog supplied; detailed criteria, exceptions, references and approved rules pending.
R04: four broad classification labels seeded; official provisions and approved authority mappings pending.
R05: existing platform policy entrypoints in platform_policy_screening.py are reference leads only; current versions and applicability pending.
R06: two official KPU historical election source records seeded; schedules, amendments, local exceptions and approval pending.
No seed record is approved or used by live AI. No shared DB writes. Next step is to review existing tables and coordinate a private/versioned PostgreSQL storage contract; authenticated read-only registry UI must enforce existing permissions. Do not expose draft records to production AI. No direct client privileged access. No new candidate list or personal data in Git.

## Execution contract
Two independent layers, identical evidence and approved versioned criteria, each mandatory Phase 1 and conditional Phase 2. Backend uses three-state OR and validated deterministic rules; no third AI layer. All plausible in-scope allegations require authorized human review; ordinary advocacy, criticism and uncertainty alone are not violations. No live prompt, dispatcher, receipt, provider or publication change in this release. Existing two-request limit remains enforced until coordinated per-phase receipts, preview approvals, provider schemas and budget controls are upgraded together. The new four-request ceiling function is an offline primitive only. Existing source data and results preserved.

## Verification
Existing combined branch workflow automatically discovers the new test module. No new workflow, paid requests, migrations, staging changes or Render deployment. Actual model accuracy remains unmeasured. B1 partial; not milestone completion.
