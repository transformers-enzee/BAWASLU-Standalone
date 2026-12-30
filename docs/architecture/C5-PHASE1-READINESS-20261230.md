# C5 Phase 1 readiness (30 December 2026)

Phase 1 is the C5 unified assessment: one post plus one model answer become a validated record of
relevance, event, geography, screening, actors, type claims, human-review recommendation and the
Phase 2 plan. It is **implemented and verified offline**. It has **not** been measured against a
provider, and it is **not** persisted or served to an officer.

No provider request was made to produce this report, no frozen reference was changed, and no
post text appears here.

## 1. Implemented functionality

| Component | Version | Module |
| --- | --- | --- |
| Wire contract | `PHASE1_CONTEXT_20261229_C5` | `backend/app/assessment_c5_contract_20261229.py` |
| Contract | `C5_CONTRACT_20261229_3` | same |
| Prompt | `LAYER1_PROMPT_20261229_12` | `backend/app/assessment_layer1_c5_20261229.py` |
| Adapter C5→C4 | `C5_TO_C4_ADAPTER_20261229_3` | contract module |
| Adapter C4→C5 | `C4_TO_C5_COMPATIBILITY_20261229_1` | contract module |
| Unified record | `C5_UNIFIED_ASSESSMENT_20261229_1` | `backend/app/assessment_unified_c5_20261229.py` |
| Actor resolution | `C5_ACTOR_RESOLUTION_20261229_1` | `backend/app/assessment_c5_actors_20261229.py` |
| Claim interpretation | `C5_CLAIM_INTERPRETATION_20261229_1` | `backend/app/assessment_c5_violations_20261229.py` |
| Offline runner | — | `backend/scripts/c5_unified_assessment.py` |
| Phase 2 interface | `C6_PHASE1_TO_PHASE2_20261230_1` | `backend/app/assessment_c6_contract_20261230.py` |

Phase 1 decides what it can from the post, records what it cannot as `UNDETERMINED` with its own
excerpt, and hands Phase 2 a versioned, digest-protected view. A stored C4 answer still runs,
through the explicit compatibility adapter, and keeps its contract.

Three authorities stay apart: the model reads the post, the backend resolves identity, the
backend validates the relationship. A person named near an allegation is never an alleged actor
by proximity.

## 2. Offline-verified functionality

All of this ran in the repository's own test paths with no network call:

| Suite | Tests |
| --- | --- |
| `test_assessment_relevance_20261230.py` (Phase 1 relevance semantics) | 12 passed |
| `test_c6_relevance_semantics_20261230.py` (relevance and jurisdiction boundaries) | 38 passed |
| `test_c5_contract_20261229.py` (wire contract, adapters) | 25 passed |
| `test_c5_unified_pipeline_20261229.py` (unified record end to end) | 72 passed |
| Remaining C5 suites (actors, examples, provider readiness, R03 authority/separation/semantics, violations) | included in the 452-test focused run |

Offline verification covers: contract validation and rejection of malformed answers, C4
compatibility, actor resolution against a supplied registry, claim interpretation and downgrade,
relevance/geography/screening consistency, the Phase 2 plan, and a technical failure producing a
failed status instead of a negative assessment.

## 3. Semantic corrections applied

1. **Criterion relevance needs context, not vocabulary.** A criterion is affirmative only when
   the post supports it with a relevant excerpt; generic allegations resolve to `NEEDS_CONTEXT`.
2. **Electoral-jurisdiction boundaries are explicit.** BAWASLU operational jurisdiction over
   Pilkades and unrelated criminal allegations is not inferred from vocabulary; those resolve to
   `IRRELEVANT` under their own boundary code.
3. **DPRD relevance needs election-mechanism evidence**, not the office name alone.
4. **Overall relevance is derived** from the twelve criterion states at the shared assessment and
   review boundary; a contradictory overall label is rejected at package validation and export.
5. **Institution names are not geography.** A Bawaslu provincial office named in the post is
   institutional jurisdiction, not the incident location.
6. **R03 vocabulary is closed.** Only registered R03 codes may appear in a screening or a
   reference; an unregistered code is rejected rather than carried.

## 4. Pending human-confirmed V6 references

The V6 calibration package and its review bundle are private and **unconfirmed**. Every proposed
reference is `PROPOSED_AI_ASSISTED` and the package is `PENDING_DEVELOPER_CONFIRMATION`; the
reviewer is `PROPOSED_REVIEWER_PENDING_CONFIRMATION` and the audit log carries no imported
decision. Nothing is frozen, imported or treated as ground truth.

## 5. What remains unmeasured

- **Model accuracy is unmeasured.** No provider request was made for this milestone. The only
  post with a developer-confirmed reference label is the V5-079 canary; the other 29 calibration
  posts do not have confirmed labels, so accuracy cannot be stated.
- **Billed cost is unknown.** The provider adapter reports token usage, not billed cost.
- **The relevance prompt's real-world effect is unmeasured.** The semantic corrections above are
  verified against authored and replayed answers, not against a fresh model run.

## 6. Not in scope for Phase 1

No persistence of unified records, no officer-facing route, no Human Review integration, no
deployment, and no comparison against another vendor's model.
