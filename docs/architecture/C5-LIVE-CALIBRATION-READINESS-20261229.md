# C5 live calibration readiness (29 December 2026)

Branch `feat/dev1-intelligence-engine`, starting commit `b8b19f10`. Offline only: no provider
request was made, no holdout content was inspected, and no frozen reference was modified.

## 1. Verified C5 baseline

| Area | Identifier | Where |
| --- | --- | --- |
| Wire contract | `PHASE1_CONTEXT_20261229_C5` | `assessment_c5_contract_20261229.py:56` |
| Contract version | `C5_CONTRACT_20261229_2` | `:57` |
| Prompt version | `LAYER1_PROMPT_20261229_11` | `:58` |
| C5 → C4 adapter | `C5_TO_C4_ADAPTER_20261229_2` | `:59` |
| C4 compatibility | `C4_TO_C5_COMPATIBILITY_20261229_1` | `:60` |
| Supersedes | `PHASE1_CONTEXT_20261225_C4` (frozen C4) | `:61` |
| Actors | `C5_ACTOR_RESOLUTION_20261229_1` / `BAWASLU_C5_ACTORS_20261229_1` | `assessment_c5_actors_20261229.py:45-46` |
| Claims | `C5_CLAIM_INTERPRETATION_20261229_1` / `BAWASLU_C5_CLAIM_INTERPRETATION_20261229_1` | `assessment_c5_violations_20261229.py:52-53` |
| Unified record | `C5_UNIFIED_ASSESSMENT_20261229_1` | `assessment_unified_c5_20261229.py:46` |
| Phase 2 plan | `C4_PHASE2_PLAN_20261229_1` | `assessment_phase2_plan_c4_20261229.py` |
| Review | `C4_REVIEW_RECOMMENDATION_20261229_2` | `assessment_review_c4_20261229.py:42` |
| Evaluation store | `C5_EVALUATION_STORE_20261229_1`, enabled by `BAWASLU_C5_EVALUATION_PERSISTENCE` | `assessment_c5_persistence_20261229.py:31,34` |
| P203 authorization | `BAWASLU_AIA_PHASE2_DETAILED_VIOLATION_SCOPE_APPROVAL` | `assessment_unified_c5_20261229.py:47` |
| Restricted classification | `BAWASLU_AIA_RESTRICTED_ELECTORAL_CLASSIFICATION_AUTHORIZATION` | `assessment_c5_violations_20261229.py:67` |
| Review authorization | `BAWASLU_AIA_POTENTIAL_VIOLATION_REVIEW_AUTHORIZATION` | `assessment_review_c4_20261229.py:85` |

Baseline suites before any change this milestone: `test_c5_contract`, `test_c5_actors`,
`test_c5_violations`, `test_c5_unified_pipeline`, `test_c5_examples` - **146 passed**.

## 2. R03 compliance

Two additive defects were fixed; the rest already held.

**Fixed 1 - the registry version and evidence requirements did not travel per proposal.**
`violation_labels()` now projects `registry_version` (`20261207-draft.2`) and the record's
`evidence_requirements`; `claim_block` copies both onto every proposal, beside
`registry_status`, `definition` and `exclusion`.

**Fixed 2 - the Phase 2 planner never checked its codes against R03.** `violation_trigger` now
raises `ValueError` for a code outside `VIOLATIONS`, and `validate_plan` refuses a plan whose
`targeted_types` or `deferred_types` name a non-registry code.

| Requirement | Verdict | Enforced at | Test |
| --- | --- | --- | --- |
| Phase 1 uses valid R03 codes | HOLDS | schema enum `list(VIOLATIONS)` (`assessment_c5_contract_20261229.py:150`); `claim_block` rejects others | `test_the_wire_schema_accepts_exactly_the_registry_codes`, `test_a_code_outside_the_registry_is_rejected_not_coerced` |
| 24 named types + V99 | HOLDS | `assessment_methodology_20261207.py:10`; runtime catalogue `assessment_reference_seed_20261207_draft2.json` | `test_the_runtime_registry_is_24_named_types_plus_v99` |
| Every proposal maps to a registry record | HOLDS | proposal carries label, definition, exclusion, status, version | `test_a_proposal_carries_its_registry_record_version_and_evidence_requirements` |
| Registry version and evidence requirements preserved | HOLDS (fixed) | `claim_block` proposal fields | same test |
| Unsupported categories rejected, never coerced | HOLDS | `validate_c5` raises; `C5_TYPE_NOT_IN_REGISTRY` recorded on the defensive path | `test_a_code_outside_the_registry_is_rejected_not_coerced` |
| Multiple categories need separate evidence | PARTIAL - recorded, not removed | `independent` / `duplicate_of` + `C5_CLAIM_NOT_INDEPENDENT` | `test_two_categories_resting_on_one_excerpt_are_not_independent` |
| V99 is not a default for vague allegations | HOLDS for `NEEDS_CONTEXT`; PARTIAL for V99 justification | `GENERIC_ALLEGATION_NO_ACT`, `REPORTED_ACT_TOO_GENERIC` | `test_a_vague_allegation_is_needs_context_and_not_v99` |
| `NEEDS_CONTEXT` retained for unspecified misconduct | HOLDS | `_support` / `_status` | same test |
| P203 references R03 and retrieves only what it needs | HOLDS after fix | `violation_trigger` guard; `registry_lookup_sufficient` is a flag, no lookup is executed | `test_p203_shortlists_only_registry_codes_and_retrieves_no_record_itself` |
| Phase 2 cannot introduce categories outside R03 | HOLDS (fixed) | `violation_trigger`, `validate_plan` | `test_p203_refuses_a_category_outside_r03`, `test_a_phase2_plan_cannot_carry_a_category_outside_r03` |
| R03 and R04 stay separate | HOLDS | claim enum is `VIOLATIONS`; R04 (`LEG01`-`LEG03`) never imported by C4/C5 | `test_a_legal_code_from_r04_is_not_a_violation_category` |

Restricted operational classification is **not** enabled by this milestone. In `EVALUATION` mode
a category proposal is produced; in `PRODUCTION` mode it is
`NOT_ASSESSED_PENDING_AUTHORIZATION` unless the caller supplies the authorization record -
asserted by `test_restricted_classification_stays_pending_without_authorization` and
`test_an_authorization_record_is_what_unlocks_restricted_classification`.

### Open R03 decisions (not changed)

1. A non-independent duplicate stays in `proposals` and in `possible_types`; only the flag
   differs, so P203 still targets it. Removing it changes assessment semantics and needs a
   decision.
2. `V99` is accepted whenever a specific act is reported, without consulting the draft's V99
   criterion "why no named category fits". Enforcing that needs a prompt-level change.
3. The generic-allegation guard is a finite phrase list (`GENERIC_FORMS`); a vague act phrased
   outside it passes as `POSSIBLE`.

## 3. First C5 calibration batch (designed, not run)

Five independently confirmed calibration posts, one per case class, drawn from the V6
calibration side only:

| # | Case class | What it proves | Expected pipeline shape |
| --- | --- | --- | --- |
| 1 | `CANDIDATE_SUPPORTED` | R01 resolution with supported involvement | `candidates.status MATCHED`, involvement role, P203 `ELIGIBLE` |
| 2 | `CANDIDATE_NOT_INVOLVED` | the wrongdoer is not the candidate | candidate `MENTIONED`, no violation claim |
| 3 | `R03_CATEGORY` | a supported category from the registry | one `POSSIBLE` proposal with `registry_version` and evidence requirements |
| 4 | `AMBIGUOUS_ALLEGATION` | `NEEDS_CONTEXT`, not a guessed category | `GENERIC_ALLEGATION_NO_ACT`, P203 `DEFERRED` |
| 5 | `MULTI_GEOGRAPHY_OR_ALIAS` | R02 roles or an unresolvable alias | several locations, or `HR01` for the alias |

Process: prepare the package with `benchmark_v6_prep_20261229.reference_package`, confirm each
field from the source post, record reviewer and timestamp, then freeze the confirmed labels in
the private store. No label is generated automatically, and no V5 post is reused as evidence of
independent generalisation.

Budget: five posts, one request each, one attempt - five requests. Corrections afterwards are
authorized separately.

## 4. Provider execution readiness

The runner is `assessment_layer1_c5_20261229.run`. It reaches every stage in one call:

source post → `build_messages` (C4 blocks + C5 actor/claim/confidence notes + schema) → one
`send` → JSON parse → `validate_c5` → frozen C4 validator → actor and candidate resolution →
geographic resolution → R03 claim interpretation → merged screening → unified record → Phase 2
plan (P203) → HR01-HR03 → optional private persistence.

Guarantees asserted offline in `test_c5_provider_readiness_20261229.py` (**11 passed**):

* `preflight()` reports `problems: []` - contract enum, strict schema blocks, prompt additions,
  and `supersedes == C4_WIRE_CONTRACT`;
* the strict schema uses only supported constructs;
* one request, `attempts == 1`, and a failing sender is **not** retried;
* a malformed answer fails closed with no record;
* the prompt carries the registry brief but none of the frozen record bodies
  (`detailed_criteria`, `criterion_status`, `decision_rule_status`, seed path);
* the prompt is deterministic for the same post;
* diagnostics are off by default and, when enabled, store the raw answer beside the validated
  record with the run id;
* persistence is opt-in and writes only to the private store, at `0600`;
* P203 is planned with `execution_allowed: false` and `provider_calls_executed: 0`.

**Offline contract readiness is not live-model behaviour.** Nothing here shows that a model
answers correctly; it shows that the pipeline accepts one well-formed answer, refuses malformed
ones, and never makes a second call.

Paid-call accounting lives above the runner: `ai_test_set_c4_20261225.py` records
`requests_used`, cache hits and usage per run, and the daily ceiling is
`BAWASLU_AI_TEST_SET_DAILY_RUN_LIMIT`.

## 5. Security blockers still requiring approval

1. **Off-platform encrypted backup** - the workflow is proven locally, but both copies live on
   one sandbox filesystem. Destination and key management are unconfigured.
2. **Historical Git exposure** - earlier commits still carry V4/V5 text and V5-079 labels.
3. **Repository visibility** - unchanged; making it private would not retract forks or caches.
4. **History remediation** - no rewrite or force-push has been performed.
5. **V6 source pool and reviewer** - not approved, so no V6 post has been collected.
6. **Current-tree sanitisation** - re-checked this milestone: the privacy audit over 2,535
   tracked files returns `problems: []`, and the private C5 evaluation records remain under the
   owner-only store.

## 6. Test results (offline, no provider request)

**Focused C5, R03, V6, privacy and backup** - 218 passed:

```
test_c5_contract / actors / violations / unified_pipeline / examples   146 passed
test_c5_r03_authority_20261229.py                                      16 passed
test_c5_provider_readiness_20261229.py                                 11 passed
test_benchmark_v6_prep_20261229.py                                     16 passed
test_benchmark_privacy + test_benchmark_backup                         28 passed
```

Canary, registry and C4 batch - 168 passed, 1 isolation failure:
`test_candidate_registry_groups.py::test_inbox_and_watchlist_share_persistent_candidate_id`
fails when its module is run outside the full suite (`no such table:
officer_sentiment_corrections`) and passes in the full-suite order; it touches no file this
milestone changed.

**Full backend regression** - `8 failed, 5786 passed, 9 skipped, 15 errors, 142 subtests passed
in 202.30s`. The failures are the recorded baseline: three `test_dania_*` PDF tests need
`poppler-utils`, five `test_gate1_*` / `test_inbox_*` tests assert React components this work did
not touch, and the 15 errors are `test_dev1_postgres_activation` with
`BAWASLU_TEST_DATABASE_URL` unset. The pass count rose by 44 with no new failure.

## 7. Recommendation for the next milestone

1. Approve the V6 source pool and reviewer, then prepare five calibration posts through
   `benchmark_v6_prep_20261229` - still no paid request.
2. Decide the three open R03 questions in §2 before the first paid round, so the batch measures
   the contract that will actually run in production.
3. Authorise five paid C5 requests for the batch, with diagnostics on, and review the raw
   answers before any further batch.
4. Keep the encrypted off-platform backup and history remediation as the separate
   owner-authorised workstream.

## 8. End-to-end synthetic example

`docs/architecture/samples/c5-example-a-synthetic-v08-20261229.json` (a supported V08 category
with P203 `ELIGIBLE`), `...-b-synthetic-hr01-20261229.json` (the same category held by `HR01`
with P203 `DEFERRED`), `...-c-synthetic-clean-20261229.json` (a clean post) and
`...-d-synthetic-calibration-readiness-20261229.json` (an ambiguous alias: `candidates.status
AMBIGUOUS`, `HR01` required, essential uncertainty recorded) are regenerated from synthetic
posts through `run` and compared byte-for-byte by `test_c5_examples_20261229.py`.
