# DEV2 M1 — initial audit and batch 189.1

Baseline: 6867ed05d7278688888fe18d50adf519e392b4a8, canonical release 189.0. Developer label dev2-189.1 is feature metadata only; shared release files remain unchanged.

## Findings

- Inbox and Gate 1 UI exist: authorized campaign queue, pagination, original evidence, corrections, decisions, history and preliminary Gate 2 readiness.
- Backend routes are registered in main.py: inbox_human_gate, inbox_human_corrections, inbox_human_handoff, inbox_human_full_review_v1868. Write authorization is deliberately limited to isolated staging QA evidence. Do not remove these gates.
- Existing v189.0 V1.1 assessment_v11 contract is read-only; legal_violation_confirmed and publication_authorized are false. See docs/BAWASLU_INTELLIGENCE_V1_1_V1890.md.
- Gate 2 readiness is preliminary only. Independent approval/publication is not established by that endpoint.
- Missing/awaiting agreement: locked V1.3 schema and review tiers, independent verifier and incident contract, production review authorization, maker-checker and transactional publication rules. The expected V1.3 document and DEV2 task file were not found at the proposed paths. Do not invent these policies.
- Identified defect: delayed audit-history success can appear on another selected evidence item. Handoff and feedback reads also need navigation-generation guards (including A-B-A) and stale-error suppression.

## Batch change

Scope history, handoff and source-feedback responses to campaign, evidence and navigation generation; invalidate on selection/campaign changes and successful review saves. Clear old detail immediately on evidence navigation. Preserve all existing authorization, pilot and publication restrictions. No schema, API contract, infrastructure, or shared version changes.

## QA

Run from repository root: node frontend/scripts/test-dev2-review-request-scope.mjs

The same helper behavior was exercised in an isolated JavaScript runtime (10 checks), and 9 structural wiring checks passed against the proposed source. Full browser, backend integration and GitHub CI remain required before milestone acceptance. This is a targeted first batch, not completion of D2-M1.
