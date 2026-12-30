# C6 controlled real-model calibration plan (2026-12-30)

Status: **PLANNED — NOT EXECUTED**. No paid provider request has been made. This document is the
run definition the developer approves or refuses; it is not a result.

Companion: `docs/architecture/C6-FINAL-VALIDATION-GATE-20261230.md` (readiness, GO/NO-GO).

## 1. Preconditions that must be true before the first call

| # | Precondition | State on 2026-12-30 |
|---|---|---|
| 1 | All 120 V6 review fields decided, in one consolidated decisions file | **NOT MET** — `decisions.jsonl` does not exist |
| 2 | The five references frozen by an explicitly authorized step | **NOT MET** — every reference is `PROPOSED_AI_ASSISTED` / `PENDING_DEVELOPER_CONFIRMATION` |
| 3 | Registry identity reconciled and validated | **MET** — `REGISTRY_IDENTITY_20261230_1`, 28 tests |
| 4 | C6 path proven end to end offline | **MET** — 9 traces, 0 failures |
| 5 | Provider credentials configured | **MET** — `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_BASE_URL` present in the process |
| 6 | Lifetime paid-call headroom ≥ the run's call count | **MET with 6 calls** — 48 of 60 used, 12 remaining |
| 7 | Private diagnostics destination writable and owner-only | **MET** — `/data/uploads/history` is `0700`; the switch is currently off |

The run cannot start until 1 and 2 are true. Scoring against unconfirmed references would measure
agreement with a proposal, not accuracy.

## 2. Exact versions this run pins

| Component | Version | Source |
|---|---|---|
| Phase 1 prompt | `LAYER1_PROMPT_20261229_12` | `assessment_c5_contract_20261229.PROMPT_VERSION` |
| Phase 1 wire contract | `PHASE1_CONTEXT_20261229_C5` | `assessment_layer1_c5_20261229.CONTRACT` |
| Phase 1 contract | `C5_CONTRACT_20261229_3` | `assessment_c5_contract_20261229.CONTRACT_VERSION` |
| Phase 1 adapter | `C5_TO_C4_ADAPTER_20261229_3` | same module |
| Unified C5 record | `C5_UNIFIED_ASSESSMENT_20261229_1` | `assessment_unified_c5_20261229.CONTRACT` |
| Phase 2 prompt | `C6_PHASE2_PROMPT_20261230_1` | `assessment_c6_contract_20261230.PROMPT_VERSION` |
| Phase 2 delta contract | `C6_PHASE2_DELTA_20261230_1` | same module |
| Phase 1 → Phase 2 interface | `C6_PHASE1_TO_PHASE2_20261230_1` | same module |
| Phase 2 execution | `C6_PHASE2_EXECUTION_20261230_1` | `assessment_phase2_exec_20261230` |
| Consolidation | `C6_FINAL_CONSOLIDATION_20261230_1` | `assessment_consolidation_20261230` |
| Runner | `C6_ASSESSMENT_20261230_1` | `assessment_c6_runner_20261230` |
| R03 authoritative vocabulary | `20261207-draft.1` (`DRAFT_NOT_APPROVED`) | `assessment_reference_seed_20261207.json` |
| R03 presentation catalog | `20261207-draft.2` | `assessment_reference_seed_20261207_draft2.json` |
| Registry cache identity | `20261207-draft.3` | `assessment_registry_snapshot_20261207.SNAPSHOT_VERSION` |
| Registry identity reconciliation | `REGISTRY_IDENTITY_20261230_1` | `assessment_registry_identity_20261230` |
| V6 criteria proposal | `BAWASLU_V6_CRITERIA_PROPOSAL_20261230_3` | `v6_criteria_20261230.CRITERIA_VERSION` |
| V6 calibration package | `BAWASLU_V6_CALIBRATION_20261230_2` | `benchmark_v6_calibration_20261230` |
| V6 review bundle | `BAWASLU_V6_REVIEW_20261230_6` revision 11 | `v6_review_20261230` |
| V6 review page | `v6_review_page_20261230` (presentation only) | `v6_review_page_20261230` |

Revision 8 of the review bundle carries two reference corrections made before any paid call:
ER06 is `NO` for the Constitutional Court hearing post (a hearing date is not the election
schedule, result or a voter-education announcement), and ER03 is `YES` for the DPRD-based Pilkada
proposal (a proposal about who selects the regional head is electoral governance). The criteria
proposal moved from `_2` to `_3` for those two rule corrections; the previous review revision is
recorded as superseded.

Revision 9 changes only how the same 120 fields are presented: five case reviews with the original
post beside its assessment, scrutiny-ordered fields, per-case and global progress, and one
"confirm remaining reviewed fields" action per case. That action may never confirm a field flagged
for the reviewer's judgment, an unresolved criterion, overall relevance over unresolved criteria, a
violation-category proposal, or a proposal citing evidence it does not carry; each field it
confirms is still recorded as its own decision, marked `BULK_CONFIRM`. The package, the proposed
references, the criteria rules, the decision schema, the digests and the import validation are
unchanged, and no decision has been imported.

Revision 10 is a semantic-safety pass over the same package: no criterion state, label, category,
geography, screening, Phase 2 plan or review recommendation changed, and the package digest is
unchanged. Two review-surface corrections were made so that a field cannot be confirmed in bulk
while it reads as self-contradictory:

* the two relevance categories are group labels (`ELECTORAL_OPERATIONS` for the ER criteria,
  `BAWASLU_REPUTATION` for the BR criteria), so each category now prints the criterion that
  carries it and, when the criterion its name suggests is `NO`, says so in the field's note - the
  `BOTH` case whose only institutional criterion is `BR01` no longer shows `BAWASLU_REPUTATION`
  against `BR04 = NO` without that basis;
* a relevance category that no criterion supports, a group with a `YES` criterion but no category,
  and a province read only from an election's location for a post whose subject is outside the
  electoral mandate are flagged and excluded from the per-case bulk action.

Bulk-eligible fields moved from 108 to 107 of 120; the single newly excluded field is case 5's
`province_regency`, whose `Jakarta` attribution rests on the Jakarta election the post's subject
lost rather than on the place of the reported matter.

No prompt, contract or registry may change between the first and last call. A change invalidates
the run and it restarts as a new run identity.

## 3. Provider configuration

| Item | Value |
|---|---|
| Model identifier | resolved from `OPENAI_MODEL` at run time; presence confirmed, value not read by the agent |
| Base URL | resolved from `OPENAI_BASE_URL` |
| Documented default when unset | `ai_provider_config.DEFAULT_MODEL` |
| Seed | `7` (`ai_provider_config.seed()`) |
| Max output tokens | `16000` |
| Schema mode | `JSON_OBJECT` (`BAWASLU_LAYER1_STRICT_SCHEMA` unset) |
| Cache behaviour | none — the paid-run cache key includes the post text, contract, prompt and model, and none of this run's identities match an earlier entry, so every call is paid |

The model id is a deployment secret and is recorded in the run row, never in a document or a log.

## 4. Budget

| Item | Value |
|---|---|
| Posts in the calibration set | 5 |
| Phase 1 requests per post | 1 |
| Phase 2 budget per post (`max_requests`) | 1 |
| Phase 2 triggers authorized | `P203` only, on the single `R03_CATEGORY` case |
| Expected provider calls | **6** (5 Phase 1 + 1 Phase 2) |
| Maximum allowed calls | **6** |
| Maximum retries | **0** |
| Lifetime ceiling | 60 paid calls; 48 used; 12 remaining before the run |
| Daily ceiling | 30 rounds; 0 used today |
| Headroom after the run | 6 paid calls |

Two independent stops enforce this: the Phase 2 executor's own budget (`max_requests`, one attempt
per trigger, never a retry) and the durable paid-run reservation, which refuses the call when the
lifetime ceiling is reached. Both are counted before the request is sent, so a ceiling breach costs
nothing.

If a Phase 2 trigger other than `P203` would be eligible, it is not authorized for this run and
reports `NOT_AUTHORIZED` — it does not spend a call.

## 5. Private diagnostics

| Item | Value |
|---|---|
| File | `/data/uploads/history/ai_assessment_diagnostics.jsonl` |
| Directory mode | `0700`, outside the repository, never served by a route |
| Switch | `BAWASLU_ASSESSMENT_DIAGNOSTICS=1` for the run window only; currently unset |
| Contents | raw structured answer, validated answer, rejected/normalised fields with reasons, prompt and contract versions, post SHA-256 and length |
| Not stored | post text — only its digest and length |
| Retention | bounded to 500 entries and 30 days, pruned on write |
| Risk accepted | the validated answer carries verbatim excerpts, so the file is restricted data even though it holds no whole post |

The switch is turned on for the run and off immediately afterwards. A write failure never affects
the assessment.

## 6. Failure handling

| Failure | Recorded as | Effect on the run |
|---|---|---|
| Transport or HTTP error | `C6_PHASE2_TECHNICAL_ERROR`, trigger `TECHNICAL_ERROR` | the post keeps every Phase 1 value; no retry; the run continues |
| Answer not JSON / truncated | `ok: false`, `error` + `detail` | the post is `FAILED`, never a negative assessment; no retry |
| Correction without a verbatim excerpt | `QUOTE_NOT_IN_SOURCE` in `deltas.rejected` | the correction is dropped, Phase 1 kept |
| Reference not carried by a registry | `REFERENCE_NOT_IN_REGISTRY` | the correction is dropped |
| Registry identity missing or foreign | `REGISTRY_IDENTITY_MISSING` / `REGISTRY_VERSION_MISMATCH` | `P203` defers before any call |
| Authorization missing | `PHASE2_AUTHORIZATION_MISSING` | `P203` defers before any call |
| Budget exhausted | `BUDGET_EXHAUSTED` | no call is sent |
| Validation error anywhere | `assess_or_fail` → status `FAILED`, `review_reason_raised: false` | no final record, no finding, no officer-review case |

A technical status never becomes a substantive finding, and a failed post is reported as a
technical failure — not as "nothing found".

## 7. Scoring method, field by field

Each post is scored against its frozen reference, field by field. The unit is the field, not the
post, because a post-level pass would hide a wrong category behind a right relevance label.

| Field | Comparison | Outcome |
|---|---|---|
| Overall relevance | predicted label vs reference label | exact match; plus per-criterion agreement over the 12 ER/BR states |
| Candidate identity | per mention: matched identity / `UNREGISTERED_UNRESOLVED` | exact match, unmatched mention, invented identity |
| Candidate involvement | per mention: involvement role | exact match, over-claim (a stronger role), under-claim |
| Geographic attribution | per mention: role; plus province/regency attribution | exact match, wrong role, invented place |
| R03 categories | code set and per-code status (`POSSIBLE` / `NEEDS_CONTEXT` / `NONE`) | set precision and recall; a foreign code is a hard failure |
| Evidence accuracy | every accepted quote is a verbatim substring of the post **and** carries the value it supports | supported / unsupported / not-in-source |
| Phase 2 trigger decisions | per trigger: `EXECUTED` / `SKIPPED` / `DEFERRED` and the reason code | correct decision, missed correction, unnecessary call |
| Phase 2 improvement / regression | per field: final value vs Phase 1 value vs reference | improved, unchanged-correct, unchanged-wrong, regressed |
| Final consolidated outcome | the consolidated record vs reference, after Phase 2 | field-level table plus a post verdict |

Reported separately: the calibration-set result (these five posts, references confirmed by the
developer) and independent holdout accuracy (**not measurable today** — no holdout post has a
confirmed reference, and no holdout inspection is authorized).

## 8. What this run cannot establish

* It cannot establish accuracy on unseen posts: five posts, one of each designed class, all
  reviewed before the run.
* It cannot establish a legal conclusion, and no output is a finding of a violation.
* It cannot establish Phase 2 value on a category the single `P203` case does not exercise.
* It cannot establish stability across model versions: one model, one seed, one run.
* It cannot establish cost: the adapter reports token usage, not billed cost; any currency figure
  is an estimate from an assumed rate.

## 9. Execution sequence (after approval)

1. Turn on `BAWASLU_ASSESSMENT_DIAGNOSTICS=1`.
2. Confirm the six call budget and the 12-call headroom immediately before the first call.
3. Run the five posts through `runner.assess_or_fail` with the Phase 2 authorization for the
   `R03_CATEGORY` case and `max_requests: 1`.
4. Score each post field by field against its frozen reference.
5. Write the run record and the scoring table into the private store.
6. Turn the diagnostics switch off.
7. Report calibration-set results only; state holdout accuracy as not measured.
