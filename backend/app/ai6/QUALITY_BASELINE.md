# AI6 AI5-Brain Replica — Candidate Quality Baseline (NOT approved)

## Decision record
- Pre-replication recoverable checkpoint: `9d5a1c1989367f8dbb4429418bd5fd01d71c09f6` (published Build 204.4; QA-04B failed in staging).
- Replica profile: `AI5_REPLICA_V1`; live AI6 chat selects this profile.
- Source AI5 prompt/packet/schema/sanitizer: `backend/app/ai5/engine.py` at blob `08dfc3ff9ee0fce7aecaa114963aa0062c6eb12d`.
- The literal AI5 brain contract is frozen in `ai5_brain_snapshot.py`, changing only the assistant identity to AI6.
- `ai5_replica.py` reuses the original AI5 system instructions, JSON envelope, source packet and sanitizer, with AI6-only source-support checks and a bounded, source-verified legal follow-up recovery.
- Original AI5 and DANIA files were not edited. The previous AI6 reasoning is retained only as an explicitly selected legacy offline comparison path.
- The new implementation is a CANDIDATE, not an approved quality baseline. The user must evaluate and approve live answers before changing that status.

## Locked surface (file-level)
The authoritative exact Git blob checksums are in `quality_baseline.json`. The protected list covers:

1. System prompt, language and response schema: `ai5_brain_snapshot.py`, `ai5_replica.py`, `language.py`, `presentation.py`.
2. AI6 request/response and model routing: `chat.py`, `reasoning.py`; the AI5 validation/schema dependency is also pinned by checksum.
3. Public search and source eligibility: `research.py`, `legal.py`, `law_sources.py`, `procedure.py`, `plenary_recovery.py`, AI5 `web.py`.
4. Citations and verification: `verification.py`, `recovery.py` and the frozen sanitizer.
5. Context continuity and authorization: `context.py`, `history.py`.
6. Provider/model configuration contract: the AI6 model selection order and response schema are recorded in the manifest; the actual deployed values must be confirmed separately without exposing credentials.
7. AI5 itself: protected against modification by this change; **not** permission to edit its files in a later AI6 task.

UI changes may edit frontend files without editing these files or altering the request/response contract. A user-authorized change to a protected path must update the manifest only after an impact review, pre- and post-change QA, and a separate approval to release. The manifest is a CI tripwire; it is not a substitute for GitHub branch rules or reviewer approval.

## QA gate for promoting the candidate to APPROVED
No identical-wording requirement. Compare evidence-backed **facts, question coverage, legal accuracy, source-to-claim support, language, follow-up consistency and response clarity**. Do not simply demand longer responses.

- QA-04: complete handling procedure, Pasal 15 -> initial pleno Pasal 16 -> registration Pasal 17, later examination/pleno, category-specific decisions; real example with actual documented final outcome.
- QA-04B: before-registration pleno (Pasal 16) versus post-examination pleno (Pasal 36); correct functions, relative timing, outcomes and source IDs. Neither a successful PDF fetch nor a citation token alone proves a claim.
- QA-05A/B: subsequent short legal questions retain server-authorized context and relevant READ sources without invented legal findings.
- General / analytical / comparative / process questions: substantive direct answer and honest limitations.
- Language: English, Indonesian and Malay, controlled by question rather than source language.
- Citation safety: match each substantive claim against the actual READ passage and reject a contradicted real-case outcome.
- Source-outage: no invented legal provisions. An explanation assembled from two validated official source excerpts is labelled `SOURCE_BOUNDED_PRIMARY_UNAUDITED` when independent review is unavailable, **not** a verified PASS.
- Saved conversation isolation, source-mode permission and existing AI5/DANIA features remain intact.
- Knowledge Depository PDF-first + WWW **is not yet connected to AI6**. This cannot be called PASSED. It requires a separate approved integration and actual PDF+WWW acceptance testing.
- Run authenticated live staging research, evidence verification, follow-up and repeated-question tests. Existing offline suites are not a substitute.

**Promotion checklist:** reviewer supplies screenshots or complete JSON responses for accepted cases; record expected legal references and readable source URLs, test dates, model identifier and signed-off source commit, then obtain explicit approval. Only then set manifest status to `APPROVED_BY_USER` with a real approval reference. Do not update the baseline silently after that.

## Development / release safeguards
1. Before an edit, compare the changed-path list with `quality_baseline.json`.
2. If UI-only, do not change `brain_profile`, request payloads, response schema, auth scope, model configuration or source modes.
3. If any protected file must change, first obtain explicit user approval for the exact affected components and the rollback plan. Make controlled AI6-only changes on `feat/dev3-ai-knowledge`.
4. Run `python -m pytest -q tests/test_ai6_*.py` plus the complete protected AI5 and DANIA regressions and live staging QA. Treat model variability with rubric-based tests.
5. Keep Docker publication blocked by `[qa-only]` and never deploy without separate authorization. A future staging image must be immutable and its digest verified after GHCR publication.
6. If a protected response quality regression fails, stop release and revert AI6-only commits to the last approved state. Reverting code does not reverse database side effects or production changes.

**Current decision:** Continue development/QA without deployment. Do not call this baseline approved until the user passes the live acceptance matrix.
