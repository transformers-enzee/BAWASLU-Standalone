# C6 final validation gate and V6 calibration readiness (2026-12-30)

Status: **readiness gate complete, offline only.** No paid provider request was made. No reference
was confirmed or frozen. No holdout post was inspected. No merge, deployment or Human Review
integration was performed.

Companion: `docs/architecture/C6-CALIBRATION-PLAN-20261230.md` (the run definition).

## 1. Registry version discrepancy and its resolution

### What the reports said

* `C5-LIVE-CALIBRATION-READINESS-20261229.md` §2: `violation_labels()` projects
  `registry_version` = `20261207-draft.2`.
* `C6-PARALLEL-COMPLETION-20261230.md` §2: "the registry in use is `20261207-draft.1`".
* `test_c6_contract_20261230.py` used `20261207-draft.1` in its request-identity examples.

Both statements were true of the module that made them, and neither was a stale snapshot. What was
missing was anything that reconciled them, and that gap was a **genuine compatibility defect**.

### The registry each consumer actually reads

| Consumer | Version it stamps | Module |
|---|---|---|
| C5 Phase 1 screening (record identity) | `20261207-draft.3` — the composed snapshot | `assessment_registry_cache_20261207` → `SNAPSHOT_VERSION` |
| C5 per-proposal labels | `20261207-draft.2` — the bilingual catalog | `assessment_unified_c4_20261229.violation_labels()` |
| C6 Phase 2 `P203` | `20261207-draft.1` — the executable bundle | `assessment_c6_contract_20261230.registry_snapshot()` |
| Unified assessment validation | `20261207-draft.1` (criteria) | `assessment_unified_c5_20261229` |
| Final consolidation | `20261207-draft.1` | `assessment_consolidation_20261230` |
| Private V6 reference package | `20261207-draft.1` | `v6_review_20261230.registry_records()` |

The three labels describe **one** vocabulary: 24 named R03 types plus `V99`, unchanged. `draft.2`
adds bilingual names, definitions, exclusions and evidence requirements; `draft.3` composes
`draft.2` with the historical schedules and the geographic inventory.

### The defect, reproduced

Running the real pipeline with the production registry cache, then the Phase 2 executor:

```
phase1 versions.registry_version = 20261207-draft.3
phase2 contract R03 version      = 20261207-draft.1
P203  DEFERRED  REGISTRY_VERSION_MISMATCH      (0 provider calls)
```

Two failure modes, both real:

1. **A real Phase 1 record could never run `P203`.** The gate compared the snapshot identity
   (`draft.3`) to the bundle version (`draft.1`) and deferred every time.
2. **A record with no identity skipped the gate entirely.** The comparison was
   `if phase1_registry and phase1_registry != current`, so an empty identity passed. The earlier
   C6 traces were produced exactly that way (`cache=None`), which is why they showed `P203`
   executing against an unvalidated registry.

### Resolution

`assessment_registry_identity_20261230` (`REGISTRY_IDENTITY_20261230_1`) declares one authoritative
vocabulary and the labels compatible with it, and every consumer now resolves through it:

* `resolve(label)` → the authoritative version plus `COMPATIBLE` / `REGISTRY_IDENTITY_MISSING` /
  `REGISTRY_VERSION_MISMATCH`. Empty and foreign labels are never compatible and are never coerced.
* Phase 1 stamps `versions.r03_registry_version` (`draft.1`) and `r03_registry_status` beside the
  unchanged cache identity, so a record names both.
* Every C5 proposal carries `registry_version` (the catalog it was labelled from) **and**
  `r03_registry_version` (the vocabulary it describes).
* The `P203` gate resolves `r03_registry_version`, falling back to `registry_version`, and refuses
  an empty or foreign label instead of skipping the comparison.
* Consolidation stamps the authoritative version plus `registry_identity` and keeps
  `phase1_registry_version` beside it.
* The V6 decision import accepts any compatible label and refuses a foreign one.

Draft status, historical records and existing evidence are preserved: no seed was edited, no
version string was rewritten, and every new field is additive. The four committed C5 example
records were regenerated so they stay byte-identical to the code; the diff is the new fields only
(`+44 −4`).

### Regression tests added — `backend/tests/test_registry_identity_20261230.py` (28 tests)

* the two seeds declare their own versions and the same 25-code vocabulary;
* `draft.1`, `draft.2` and `draft.3` resolve to the authoritative version;
* empty, whitespace, `draft.4`, `draft.2.1`, `OTHER-REGISTRY-1` and the schedules label are all
  incompatible, and a missing label is reported apart from a foreign one;
* Phase 1, the proposal row, the label projection, Phase 2, consolidation and the V6 review all
  name the same authoritative version;
* `P203` runs on a record whose identity is the composed snapshot (**the regression**);
* `P203` never executes on a missing or foreign label — 0 provider calls, 0 sends;
* a decisions file may name a compatible label and is refused on a foreign one.

`backend/tests/test_c6_phase2_execution_20261230.py` was updated so its records carry the real
production identity instead of none, and gained the snapshot-identity and missing-identity cases.

## 2. Confirmed C6 end-to-end execution status

Nine offline traces through `runner.assess_or_fail` (and one through the documented CLI), with a
mocked provider. Every trace: `phase1_kept_whole = true`, `phase1_digest_matches = true`.

Nine traces; the call count is every Phase 2 call the run made, so the two `P204` traces also
answer an eligible `P203` in the same run.

| Trace | Phase 2 status | Phase 2 calls | Accepted | Rejected |
|---|---|---|---|---|
| A — no uncertainty | `NO_UNCERTAINTY` | 0 | — | — |
| B — `P203` supported correction | `EXECUTED` | 1 | `screening.types.V08` | — |
| C — `P203` unsupported correction | `REJECTED_UNSUPPORTED` | 1 | — | `QUOTE_NOT_IN_SOURCE` |
| D — provider transport error | `TECHNICAL_ERROR` | 1 | — | — (`C6_PHASE2_TECHNICAL_ERROR` recorded) |
| P201 — undecided criterion | `EXECUTED` | 1 | `relevance.criteria.ER01.state` | — |
| P202 — unique registry alias | `EXECUTED` | **0** | `candidates.Budi.identity` (`DETERMINISTIC`) | — |
| P202 — alias not unique | `NO_USEFUL_EVIDENCE` | 1 | — | — |
| P204 — registry record verified | `EXECUTED` | 2 | `reference.V08.status` | — |
| P204 — unknown reference | `REJECTED_UNSUPPORTED` | 2 | — | `REFERENCE_NOT_IN_REGISTRY` |

CLI, documented entry point:

```
phase1: ASSESSED_C5 | relevance RELEVANT | screening POSSIBLE -> V08
plan: ELIGIBLE (P203)
phase2: EXECUTED | requests 1 | accepted 1 | rejected 0
final: FINAL_OFFLINE_ONLY | 1 change(s) | 0 rejected | validation VALID
```

What this establishes:

* **Phase 1 is immutable.** Every trace keeps the Phase 1 record whole under `phase1`, and its
  digest re-computes to the recorded `phase1_record_digest`.
* **An unsupported correction cannot become a finding.** A quote that is not in the source is
  rejected with `QUOTE_NOT_IN_SOURCE`; the final record keeps the Phase 1 value.
* **A technical error cannot become a substantive finding.** A transport failure yields
  `TECHNICAL_ERROR` with zero accepted deltas and no final value change; the failure is recorded as
  a technical status, `review_reason_raised: false`.
* **`P202` can settle a field with no provider call** when a registry alias is unique, and makes
  exactly one call when it is not.
* One attempt per request, never a retry — asserted by `validate_execution`.

Not established: model behaviour. Every answer in these traces is authored.

## 3. Remaining functional gaps

Phase 1 and Phase 2 are functionally complete for the offline contract. What remains is not a
rebuild:

| # | Gap | Impact on the calibration run |
|---|---|---|
| 1 | No officer-facing route persists or serves a unified assessment record | none — the run reads the returned record |
| 2 | `P203` needs the detailed-violation-scope authorization; in production the restricted classification also needs its own authorization | the run supplies `EVALUATION` mode plus the scope authorization |
| 3 | The C4 validator cannot recover a weekday the model omitted | scoring reads what the record carries |
| 4 | The four unnamed Kabupaten/Kota cannot be structurally represented | geography is scored on the places the contract carries |
| 5 | The publisher-tie check uses finite patterns; quoted office statements may count as ties | a possible false positive in `PUBLISHER` role scoring |
| 6 | `P204` consumes one call per eligible case | budgeted: only the `R03_CATEGORY` case is authorized |
| 7 | The provider adapter reports token usage, not billed cost | cost is an estimate only |

## 4. V6 review readiness

Authoritative bundle: `BAWASLU_V6_REVIEW_20261230_6`, **revision 11**, `authoritative: true`,
superseding revision 10 (the page no longer asks for the reviewer's name and exports the neutral
provenance label `UNNAMED_REVIEWER`; same package digest, same proposed values, same 107 of 120
bulk-eligible fields).

| Item | Value |
|---|---|
| Package | `BAWASLU_AI_TEST_SET_V6`, `5dc1e55735db6570c22b59ae125434a93ac3aeba8808ece8b6b2f97d6698302d` |
| Companion digest | `ac873db1b93771f1bfbd08be838818072f606009eb194b1fea22c7ed1fe34536` (matches the ledger) |
| Page digest | `57d10515bc0dffd0b79179d61438adb6a857664e00d7b45d4740671186921860` |
| Registry | `20261207-draft.1`, compatible with the authoritative vocabulary |
| Package status | `PENDING_DEVELOPER_CONFIRMATION` |
| Reference status | `PROPOSED_AI_ASSISTED` |
| Cases / fields | 5 / 120 (12 field types) |
| Decisions imported | **none** — `decisions.jsonl` does not exist |
| Storage | `review/v6-review`, directory `0700`, files `0600` |

### Semantic consistency of the five cases

| Case | Class | Overall | Screening | Consistency |
|---|---|---|---|---|
| `04dc4d2ef44e2d8c` | `CANDIDATE_SUPPORTED` | `ELECTORAL` (ER03) | `NONE` | a Constitutional Court candidacy challenge is a proceeding, not an R03 violation — coherent |
| `0583558a13d92fcf` | `CANDIDATE_NOT_INVOLVED` | `ELECTORAL` (ER03, ER05) | `NONE` | a party chair's policy proposal; the named person is `MENTIONED` only — coherent |
| `f43cf6277ee021ba` | `R03_CATEGORY` | `BOTH` (ER01, ER03, ER04, BR01) | `POSSIBLE` → `V24` | an organiser's drafting process allegedly carried a clause absent from the submitted draft — `V24` with `HR02` is coherent |
| `c7c4b0c83b5a3681` | `AMBIGUOUS_ALLEGATION` | `ELECTORAL` (ER03, ER04) | `NEEDS_CONTEXT` → `V24` hinted, not proposed | four uncharacterised ethics cases; proposing no category is the documented rule — coherent |
| `be1f73d09f6b25c3` | `MULTI_GEOGRAPHY_OR_ALIAS` | `IRRELEVANT` (all twelve NO) | `NONE` | the alleged conduct is regional-bank corruption, out of scope; the electoral content is the contest he lost — coherent as the designed negative control |

Two items deserve the developer's attention rather than a code change:

* **Case 1, `relevance.BR01` = `NO` while the post names Bawaslu as a hearing participant.**
  Already flagged `requires_developer_judgment` with `OTHER_SUBJECT`. The jurisdiction block
  records `in_bawaslu_scope: true` for the same post, so the two blocks can read as inconsistent.
* **Case 1 class `CANDIDATE_SUPPORTED` while involvement is `SUBJECT_OF_DISCUSSION`.** The class
  describes the calibration design; the involvement describes the mention. Worth confirming the
  class label means what the reviewer will assume.
* **Case 5 `province_regency` = `Jakarta` (`EXPLICIT_ROLE`).** The attribution rests on the Jakarta
  election the post's subject lost, not on the place of the reported bank matter, which the post
  does not name. Flagged and excluded from the case's bulk action in revision 10; the attribution
  the reviewer intends must be chosen explicitly.

### Reviewer summary and decision workflow

A reviewer summary was generated from the revision-7 companion into the private store:
`review/v6-review/reviewer-summary-rev7.md` (33,628 bytes, `0600`). Per case it carries the
verbatim post, overall relevance with the criteria grouped by evidence basis (every criterion keeps
its own row), jurisdiction, geography with roles and quotes, province/regency, candidate identity
and involvement with role quotes, R03 screening and per-code proposals with reported act and
evidence, allegation-versus-finding, dates, unknowns, the Phase 2 decision per trigger, the Human
Review recommendation, the uncertainty flags, and every field needing a decision.

Grouping keeps the decision count at 12 field types across five cases instead of 120 unrelated
slots; field-level auditability is retained because the worksheet lists every field and the
decision file still carries one row per field.

The consolidated import is already a single file for all five cases:
`v6-calibration-review.html` refuses to export until every field is decided, exports one
`v6-calibration-decisions.json`, and `v6_review.record_decisions` validates package identity,
review-bundle digest, reference versions, completeness and provenance, then appends 120 rows to
`decisions.jsonl`, each with `reference_effect: RECORDED_ONLY_NOT_CONFIRMED`. Importing decisions
cannot confirm or freeze a reference.

## 5. Calibration plan

`docs/architecture/C6-CALIBRATION-PLAN-20261230.md`. Summary: five posts, `LAYER1_PROMPT_20261229_12`
→ `C6_PHASE2_PROMPT_20261230_1`, registry `20261207-draft.1` under
`REGISTRY_IDENTITY_20261230_1`, one Phase 1 call per post, one authorized `P203` call on the
`R03_CATEGORY` case, **6 expected calls, 6 maximum, zero retries**, scored field by field.

## 6. Paid-call budget and model configuration

| Item | Value |
|---|---|
| Expected calls | 6 |
| Maximum calls | 6 |
| Retries | 0 |
| Lifetime ceiling | 60 paid calls; **48 used**; 12 remaining |
| Headroom after the run | 6 |
| Daily ceiling | 30 rounds; 0 used today |
| Model | resolved from `OPENAI_MODEL` (present); default `ai_provider_config.DEFAULT_MODEL` |
| Seed / max output tokens | `7` / `16000` |
| Schema mode | `JSON_OBJECT` |

The lifetime ceiling is the binding constraint: a plan that authorizes `P204` or a second `P203`
case would exceed the 12 remaining calls and be refused by the reservation, not merely reported.

## 7. Privacy and authorization status

| Gate | State |
|---|---|
| Provider authorization for a paid request | **NOT GRANTED** — no request was made; a run needs an explicit developer authorization |
| Restricted classification authorization | not granted; the run uses `EVALUATION` mode, where a category proposal is recorded `PENDING_AUTHORIZATION` and never a finding |
| Detailed-violation-scope authorization | supplied by the run definition for the single `P203` case |
| Registry approval | `DRAFT_NOT_APPROVED` — no category, criterion or legal mapping is approved |
| Private diagnostics | destination `/data/uploads/history` (`0700`); switch `BAWASLU_ASSESSMENT_DIAGNOSTICS` currently **off**; no post text stored, digests and excerpts only |
| Credentials | `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL` present in the process; values never read or printed |
| Repository data protection | post text and labels live only in the private store; the repository carries a manifest of keys, strata and digests |
| V6 references | proposed, unconfirmed, unfrozen; no decision imported |
| Repository visibility / Git history | **unchanged and unresolved** — earlier benchmark material remains in public history; rewriting history or changing visibility needs explicit approval and was not done |

## 8. Regression-test results

Recorded on this branch, in the `api` container, after every change in this milestone:

| Suite | Result |
|---|---|
| `test_registry_identity_20261230.py` (new) | 28 passed |
| `test_c6_phase2_execution_20261230.py` | 22 passed |
| `test_c5_examples_20261229.py` | 7 passed |
| Focused C5 / C6 / V6 / registry / consolidation / unified / phase1 / phase2 / benchmark / privacy | **931 passed, 0 failed** |
| Full backend suite | **6066 passed, 8 failed, 15 errors, 9 skipped, 142 subtests passed** (192 s) |

The 8 failures and 15 errors are baseline and environmental, and this milestone changed no file
they read (the diff touches seven backend assessment modules, one test file, four sample JSONs and
documentation — no frontend file):

* 3 × `test_dania_*` — `AssertionError: Install poppler-utils for native DANIA PDF regression`;
  `pdftotext` is not installed in the container.
* 5 × `test_gate1_*` / `test_inbox_*` — assertions on frontend source strings that the current
  frontend no longer contains.
* 15 × `test_dev1_postgres_activation.py` — `RuntimeError: Explicit disposable loopback CI
  database required` at setup.

This matches the classification recorded before this milestone; no new failure was introduced and
no previously passing assessment suite broke.

## 9. Blockers before live execution

1. **The five V6 references are unconfirmed.** Scoring against a proposal measures agreement with
   a proposal. All 120 fields must be decided and the references frozen by an explicit step.
2. **No paid-request authorization exists.** None was sought; the run needs one.
3. **Headroom is 12 calls against a 6-call run.** Any expansion (a second `P203` case, `P204`
   scoring) needs a deliberate ceiling raise, which is a code change with a test.
4. **Diagnostics are off.** The switch must be turned on for the run window and off afterwards.
5. **The historical Git exposure is unresolved.** It does not block the run, but it is an open
   privacy decision that needs the owner.

## 10. Recommendation

**NO-GO for the paid calibration run; GO for the offline gate.**

The engine is validated as an architecture: the registry discrepancy was a real defect, it is
fixed at its cause, both phases now stamp the same authoritative version, and the full path —
Phase 1, validation, conditional Phase 2, field-level delta validation, consolidation — runs end to
end with Phase 1 immutable, unsupported corrections rejected and technical errors contained.

The run itself is blocked on human decisions, not on code: 120 field decisions, five frozen
references, one explicit paid-request authorization, and a diagnostics window. Complete those and
the plan in `C6-CALIBRATION-PLAN-20261230.md` can execute within 6 calls and zero retries.
