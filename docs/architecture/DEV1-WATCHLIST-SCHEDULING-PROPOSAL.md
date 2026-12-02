# Developer 1 — Watchlist persistent monitoring proposal (not applied)
## Purpose
Allow an authorized officer to set profile and related-post monitoring frequency without repurposing free-text notes, aliases, or another developer's tables. Keep Projects independent and retain original evidence links. This proposal is not a migration or permission to activate a paid worker.
## Proposed storage
- dev1_watchlist_monitoring_policy: watchlist_id (FK), revision, enabled, own_interval_minutes nullable, related_interval_minutes nullable, related_lookback_days, approved_aliases_json, approved_by, updated_at, scope snapshot. Unique (watchlist_id, revision). Preserve history and explicit authorization.
- dev1_watchlist_collection_claim: claim_id, watchlist_id, policy_revision, collection_kind, normalized_alias or account_id, due_slot, state, requested_credit_reservation, provider_request_id, run_id, created_at, finalized_at. Unique deterministic dispatch key; states CLAIMED, SUBMITTING, COMPLETED, PARTIAL, HELD, REJECTED_NO_SPEND. No retry for held/uncertain attempts without reconciliation.
## Required coordination
1. Technical lead and Dev2/Dev3 review storage, scope rules, permissions and lifecycle; schema applied separately only after approval. RLS and backend service-role boundary must be reviewed.
2. Officer changes must be scoped and audited. Paid recurring dispatch needs separate explicit spending authorization, current active officer/permission check, active candidate, approved current aliases, and a fresh policy revision check.
3. Claim and credit reservation must be atomic against the shared budget, including Project and Watchlist spend; reconcile actual provider ledger before releasing reservations. No implicit global authorization, no duplicate submissions, no automatic retry after unknown outcome.
4. Keep provider pagination gaps, preserve raw records and independently authorized project links. A third-party name match is not personal attribution. Reuse compatible assessment results only, not human decisions.
5. Validate with two concurrent workers against isolated storage, revoked permission, policy revision races, crashes before/after submission, budget exhaustion, duplicate aliases, scope changes, and no provider keys in CI. Do not enable on shared services until approved.
## Current implementation
Administrator configuration and due planner are advisory only; manual confirmed searches continue. No new database table, automatic dispatcher, or migration included.

## Isolated executable proof (dev1-194.2)
`backend/app/watchlist_schedule_fixture_v13.py` creates its own disposable SQLite file, with atomic transactions, optimistic revision control, exact authorized alias selection, candidate/actor/scope checks, unique due slots, shared synthetic reservations, and a pre-submission recheck. Unknown outcomes, incomplete attempts and unexpected overruns stay held; no provider client or dispatcher exists. Tests exercise concurrent claim attempts, budget across fixture candidates, stale policies, revoked permissions, due time and overruns. This is not a production database migration, real provider budget, or real officer authorization service. Production design still requires coordinated persistent storage, authoritative actor validation, global provider credit accounting, reconciliation, and actual worker integration.
