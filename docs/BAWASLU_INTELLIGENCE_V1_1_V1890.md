# BAWASLU Intelligence V1.1 — v189.0 foundation

## Scope

- Production relevance prompt supports a dominant operational topic plus a distinct reputation topic, or reputation alone.
- The V1.1 compatibility projection uses saved topic labels and source-quoted preliminary issue signals.
- Existing Gate 1 queue and detail expose the same `assessment_v11` contract.
- Flagged potential violations and malformed/contradictory signals are routed to attention, independent of high relevance confidence. Current record-level review is respected; stale reviews re-enter attention.
- No legal finding or publication authorization is produced. No schema changes, automatic backfill, extra paid model calls, or permission changes.

## Shared API data contract

`assessment_v11` (read-only; in authorized existing Gate 1 source and queue response):

- `contract`: BAWASLU_INTELLIGENCE_V1_1
- `categories`: ELECTORAL_OPERATIONS and/or BAWASLU_REPUTATION
- `classification_status`: CLASSIFIED, UNDETERMINED, EXCLUDED
- `violation_screening`: POTENTIAL_VIOLATION, NO_POTENTIAL_VIOLATION_IDENTIFIED, UNDETERMINED, NOT_APPLICABLE
- `potential_violation_signals`: category_id, signal_type, time_context; use authorized evidence detail for source review
- `requires_human_review`, `review_reasons`, `assessment_version`
- `legal_violation_confirmed` and `publication_authorized`: always false for this AI-only projection

## Integration boundaries

Legacy topics and signal JSON are unchanged; the projection is not a substitute for
a field-level approval or incident-level review. Missing/unsupported information
must remain unresolved. Candidate identity/relationship, actual incident location,
legal reference retrieval, independent model verification, incident correlation,
maker-checker, transactional publication control, and assistant/action desk context
remain separate integration deliverables. Existing Gate 1 write flags and pilot
restrictions remain intact. Existing records may need explicit, authorized
reassessment to gain dual topic labels. Do not overwrite human corrections or run
a bulk paid reanalysis implicitly.

## QA

New offline tests cover dual classification, ordinary posts, unsupported evidence,
relevance conflict, missing data, preliminary models and review attention.
Full existing staging regression and Docker build must succeed before deployment.
Synthetic cases do not establish measured real-data accuracy.
