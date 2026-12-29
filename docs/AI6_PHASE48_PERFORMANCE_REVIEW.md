# AI6 Performance Phase 4.8 — QA-only Candidate Review

Source branch: `feat/dev3-ai-knowledge`
Prior approved-release source: `2e89f78a82ea7eec4a3e714885f03579aa460063`

## Problem and evidence
The user reported an AI6 /chat response exceeding eight minutes without a visible answer. The actual AI6 source has multiple synchronous stages: public WWW research, AI5-replica synthesis (90-second HTTP timeout per call), independent claim review (48-second timeout per call), optional source-grounded revisions, and an in-request evidence research retry. The independent reviewer previously retried large cited-line audits in serial small batches. These accumulated stages are a confirmed latency risk, **not** a measured cause for the specific live request because the AI6 Render service/logs were inaccessible via the connected account.

## Scope reviewed for this candidate
- `backend/app/ai6/verification.py`: inside an authenticated AI6 budget, independently review every cited claim in <=8-claim parallel batches (<=4 for long reports needing balanced passage windows). Preserve original claim indices; fail closed if any audit group is unavailable. Existing non-request regression paths are unchanged.
- `backend/app/ai6/chat.py`: record safe stage durations (research, generation+audit, supplemental recovery) without prompts, credentials, source passages, or chat content; prevent an OPTIONAL second full research attempt when request time is nearly exhausted, retaining the existing bounded safe answer.
- `backend/app/ai6/performance.py` and `backend/app/ai6/api.py`: bind a per-request deadline (default 240s) only to authenticated AI6 /chat. This is a **soft optional-work/audit budget**, NOT a guaranteed full response-time cap: protected source-discovery and AI5-replica calls are not interrupted.
- `backend/tests/test_ai6_phase48_performance.py`: offline regression for every-claim coverage, correct global issue indexes, fail-closed outages, and context reset.

## Quality-baseline review
The initial performance attempt modified pinned AI6 `ai5_replica.py`; its baseline check correctly failed. That file has been restored **byte-for-byte** to the prior git blob `53e749365de1b15a4eae9b1a23d0c98df6a2d9a2`.

The remaining authorized AI6-only performance modifications touch two pinned implementation files (`chat.py`, `verification.py`). Their *actual new Git blob hashes* are explicitly recorded in `quality_baseline.json` as a **candidate pending manual staging acceptance**, not reclassified as live-approved. No baseline test code is modified, disabled, or skipped. Frozen AI5-replica brain, prompts, routing, source-selection rules, and AI5/DANIA modules are unchanged.

## Known limitations and QA gates
- No live timing improvement is claimed until the new QA-only candidate is explicitly approved, published by immutable digest, deployed to staging with separate permission, and compared in live /chat tests.
- Soft budget can skip additional recovery; this must not be reported as complete independent coverage if the audit did not pass. All claim audit groups must pass for verified status.
- Verify first-answer completeness, factual source support, legal QA04/QA04B, follow-up continuity, total latency, and source-verification statuses on new/complex questions.
- Full backend regression and focused AI6 offline QA must pass before *any* publication approval; stage timeouts must not be treated as passing quality.

## Rollback
Revert the AI6 performance commits to commit `5bd87171ebbf67e0da02c9e04fb5c568594829c1` (previous release-trigger commit) or restore the earlier immutable GHCR staging image. Do not roll back AI5, DANIA, databases, or Render without explicit approval.
