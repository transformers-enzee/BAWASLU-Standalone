# C5 R03 semantics and private V6 calibration: milestone record (29 December 2026)

This milestone closes three R03 classification questions that the first C5 contract left to a
reviewer, proves the R03 authority holds across Phase 1 and Phase 2, and prepares a five-post
private V6 calibration review package from the already-captured corpus.

**No provider request was made. No holdout post was inspected. No frozen C4 reference was
changed. No calibration text was committed. Nothing was deployed.** The C4 prompt, wire
contract, cache identity and validator are untouched, so a stored C4 answer keeps its contract.

## 1. Versions

| Component | Version | Module |
| --- | --- | --- |
| Wire contract | `PHASE1_CONTEXT_20261229_C5` | `backend/app/assessment_c5_contract_20261229.py` |
| Contract | `C5_CONTRACT_20261229_3` | same |
| Prompt | `LAYER1_PROMPT_20261229_12` | `backend/app/assessment_layer1_c5_20261229.py` |
| Adapter C5→C4 | `C5_TO_C4_ADAPTER_20261229_3` | contract module |
| Adapter C4→C5 | `C4_TO_C5_COMPATIBILITY_20261229_1` | contract module |
| Claim interpretation | `C5_CLAIM_INTERPRETATION_20261229_2` | `backend/app/assessment_c5_violations_20261229.py` |
| V6 calibration | `BAWASLU_V6_CALIBRATION_20261229_1` | `backend/app/benchmark_v6_calibration_20261229.py` |
| V6 exposure screen | `BAWASLU_V6_EXPOSURE_SCREEN_20261229_1` | same |

Contract version 3 adds exactly one optional field to a type claim — `taxonomy_gap` — and asks
for it in the prompt. Every earlier claim shape stays readable, so a version-2 answer still
validates; it simply cannot state a taxonomy gap.

## 2. The three finalized rules

**One accepted category per canonical code.** `possible_types` is built from an explicit
deduplication pass. A later claim on an already-accepted code keeps its own row, excerpt and
reported act as *supporting evidence* when it rests on different wording
(`C5_DUPLICATE_CATEGORY_MERGED`), and is recorded as a rejected duplicate
(`C5_DUPLICATE_CLAIM_REJECTED`) when it repeats the accepted claim's excerpt and act. A merged
claim is never counted as a second, independent violation.

**V99 Others needs a stated taxonomy gap.** V99 is accepted only when the claim carries a
`taxonomy_gap` that names the reported conduct *and* says why it falls outside the named types.
It is refused when the gap only restates uncertainty, when a named category already rests on the
same excerpt and act, and always for a version-2 claim shape, which has nowhere to state a gap.

**A generic allegation stays NEEDS_CONTEXT.** The guard no longer depends on a phrase list. A
statement whose content words are only allegation abstractions carries no conduct and fails with
`GENERIC_ALLEGATION_NO_ACT` however it is worded. Conduct is detected structurally — Indonesian
verb morphology (`meN-`, `di-`, `ber-`, `ter-`) plus a small documented supplement — and the
excerpt's framing is checked: an illustrative example or a hypothetical is `NONE`, commentary is
`NEEDS_CONTEXT`, and a stated nature that contradicts the frame is recorded as
`C5_CLAIM_NATURE_CONTRADICTED`. No frame ever upgrades a status; the checks only downgrade.

R03 and R04 stay separate vocabularies: the C5 schema offers only violation codes, an R04
reference is never a category, and every accepted category carries a registry record whose
`DRAFT_NOT_APPROVED` status travels with it. Phase 1 and the P203 plan read the same registry
version, and a category Phase 1 refuses cannot be planned in Phase 2. In `PRODUCTION` mode a
draft category is withheld as `NOT_ASSESSED_PENDING_AUTHORIZATION` without a classification
authorization record; no mode produces a legal finding.

## 3. Verification

| Check | Result |
| --- | --- |
| Focused C5/V6 suites (7 files) | **180 passed** |
| R03 semantics tests | 25 tests: dedup, V99 gap, generic guard, frames, merged view, Phase 1→2 refusal |
| R03/R04 separation tests | 10 tests: disjoint vocabularies, registry identity, no approval, production withholding, C4-only record reports no category |
| Benchmark privacy scan | 0 of 15 post shingles from the package found in 3,550 tracked files |
| Full backend regression | **5,842 passed, 8 failed, 15 errors, 9 skipped** in 197 s |

The 8 failures and 15 errors are the known baseline/environment set, none of them in a C5 or
V6 file: three DANIA PDF tests need `poppler-utils`, which the development image does not
install (`shutil.which('pdftotext')` is `None`); the five gate1/inbox tests assert strings in
untouched frontend sources; and the fifteen `test_dev1_postgres_activation` errors need
`BAWASLU_TEST_DATABASE_URL`, which is unset in this stack.

All of this is offline: every answer is authored or mocked, so it demonstrates pipeline
behaviour, not model accuracy.

## 4. V6 calibration screening

Screened deterministically against V1–V3 public datasets, the private V4/V5 datasets, existing
assessments and near-duplicates, over the captured corpus:

| Counter | Value |
| --- | --- |
| Posts examined | 10,003 |
| Eligible after cheap rules | 1,453 |
| Rejected: length out of range | 6,543 |
| Rejected: language out of scope | 441 |
| Rejected: empty text | 99 |
| Rejected: already assessed | 1,449 |
| Rejected: exposed result id | 18 |
| Near-duplicate rejections | 0 |
| Exposed datasets / fingerprints / result ids | 5 / 180 / 180 |

**Source-pool shortfall.** The local replica holds no post collected after 29 December 2026; the
latest collection is 17 December. The preferred fresh-post window could therefore not be met, and
the package is drawn from the existing captured corpus only. Approval of a fresh V6 source pool
and an independent reviewer remains open.

## 5. Proposed private package

`review/v6_calibration_proposed_package.json` in the restricted store
(`/data/uploads/history/benchmark-private`), sha256 `ef27dea8…1adf`, status
`PENDING_DEVELOPER_CONFIRMATION`, references `PROPOSED_AI_ASSISTED`, reviewer
`PROPOSED_REVIEWER_PENDING_CONFIRMATION`.

| # | Case class | Public id (keyed digest) |
| --- | --- | --- |
| 1 | `CANDIDATE_SUPPORTED` | `351f39c704888891` |
| 2 | `CANDIDATE_NOT_INVOLVED` | `72ae6650294cbd89` |
| 3 | `R03_CATEGORY` | `f43cf6277ee021ba` |
| 4 | `AMBIGUOUS_ALLEGATION` | `05fd5098c7585951` |
| 5 | `MULTI_GEOGRAPHY_OR_ALIAS` | `be1f73d09f6b25c3` |

Only keyed digests are published; the result ids and post text stay in the private store.

All five case classes are filled; none is missing or substituted. Every case carries a
`proposed_reference` a reviewer confirms field by field. Only the developer sets
`HUMAN_CONFIRMED`; `validate_package` refuses a package that claims it.

## 6. Blockers before any paid calibration batch

1. Developer confirmation of the five proposed references — none is confirmed or frozen.
2. Approval of a fresh V6 source pool and an independent reviewer.
3. Explicit authorization for provider requests, with diagnostics and the private persistence
   destination confirmed, and one-request/no-retry behaviour.
4. Encrypted off-platform backup destination and key management — the workflow is tested
   locally but no independent copy exists.
5. Git-history exposure of earlier benchmark material, and repository visibility — unresolved,
   requiring explicit approval. Removing files from the tree does not remove them from history.

## 7. What this does not establish

* **No accuracy claim.** No provider request was made; the rules are exercised on authored and
  mocked answers only.
* **No live route.** Nothing here is served through an officer-facing route, and Human Review
  integration stays out of scope.
* **Duplicate independence is recorded, not proven.** Two claims on the same code with different
  wording are merged as supporting evidence; whether that wording is genuinely independent is a
  reviewer judgement the backend cannot make.
* **The generic guard is structural, not semantic.** Verb morphology plus a documented
  supplement catches allegation abstractions, but an unusual construction could still be read
  wrongly in either direction; the effect is measured only by an authorized evaluation.

## 8. Developer review workflow

`backend/app/v6_review_20261229.py` renders the five cases as one self-contained review page
(no network, no external assets, no application route) into
`review/v6-review/v6-calibration-review.html`, with a machine-readable companion beside it and
an append-only `decisions.jsonl` audit log. It is built by
`scripts/v6_review_export.py` and decisions are imported by `scripts/v6_review_import.py`.

Each field carries three reviewer actions — confirm, correct, unresolved — and every case shows
its sampling provenance re-derived from the database and the store rather than from the
package's own claims: source row present, stored text identical to the package, fingerprint
recorded, fingerprint and result id absent from V4/V5 and the public datasets, no near
duplicate, no prior C4/C5 assessment, and collection before 29 December 2026.

The page states in its own banner that every value is an AI-assisted proposal. Importing
decisions appends them with the reviewer, timestamp and package digest and records
`RECORDED_ONLY_NOT_CONFIRMED`; the package keeps `PROPOSED_AI_ASSISTED` /
`PENDING_DEVELOPER_CONFIRMATION` and no code path in this module can set `HUMAN_CONFIRMED`.

The store lives under `uploads/history`, which `main.py`'s `_PublicUploads` refuses at the first
path segment, so `/uploads/history/…` answers 404 — verified for both the review page and the
package itself. Nothing in the repository carries post text.

### 8.1 Every criterion is proposed, with its basis

`backend/app/v6_criteria_20261229.py` proposes a state for all twelve ER/BR criteria of every
case from the post's own words and the recorded pipeline reads, offline and without a provider
request. No criterion reaches the reviewer as an empty slot, and every proposal names its basis:

| Basis | Rule |
| --- | --- |
| `AUTHORED_PROPOSAL` | the calibration package's own authored value is kept, for `YES` or `NO` |
| `DETERMINISTIC_TEXT_EVIDENCE` | a span matching the criterion's registry definition is in the post; the span travels with the proposal |
| `PIPELINE_READ` | the recorded assessment already proposed an R03 category whose evidence span supports `ER04` |
| `VERIFIED_ABSENCE` | the post names no election body of any kind, so `BR01`–`BR06` cannot apply |
| `UNRESOLVED` | nothing in the post resolves the criterion; it stays `UNDETERMINED` |

A criterion is never proposed `NO` merely because a cue is missing: absence of a cue is not
evidence of absence of the subject. An electoral criterion is never proposed `NO` at all, and an
institutional criterion is `NO` only with the absence rule stated in the proposal itself and
flagged for the reviewer.

On the current package: **36 of 60** criteria carry a supported proposed state — **12**
affirmative spans and **24** verified absences — and **24** remain explicitly unresolved, each
naming the evidence that would settle it. Both candidate cases and the multi-geography case are
flagged `INSUFFICIENT_SOURCE_EVIDENCE` (fewer than three affirmative spans), and the
`CANDIDATE_SUPPORTED` case is additionally flagged `NO_ELECTORAL_ANCHOR`.

### 8.2 Fields that need a human decision come first

Every field is scored for attention, and the page opens with a "Fields needing your judgment"
index (14 high, 66 medium on the current package) linking straight to each one. Flagged as high:
low-confidence candidate identity and involvement, ambiguous or low-confidence geographic
attribution, several geographic roles in one post, every potential-violation category proposal,
screening that needs context, and low-confidence overall relevance. Unresolved criteria are
flagged medium with the reason, and each field still carries its own confirm / correct /
unresolved controls and a place to record the excerpt that supports the correction.

### 8.3 One consolidated export, validated before it is recorded

The page exports a single decision file for all five cases, and refuses to export until every
field of every case is decided (115 fields on the current package). The importer validates, in
order: package identity (dataset, calibration version, package digest), the authoritative
review-bundle digest, the registry and criteria versions, the reviewer name and the export
timestamp, an exact match between decided and expected fields with no duplicate or unknown
entry, and a corrected or unresolved field's own value or reason. Only then are the rows
appended to `decisions.jsonl`, each as `RECORDED_ONLY_NOT_CONFIRMED`. Nothing in this path can
freeze a reference or set `HUMAN_CONFIRMED`.

### 8.4 Review versions and the superseded digest

Regenerating the page changes its digest, so every generation appends to
`review/v6-review/history.jsonl`: the new bundle becomes the authoritative review version and
the previous one is recorded as superseded. Decisions exported against a superseded bundle are
refused. The version-1 record was reconstructed from the preserved page after regeneration; its
companion digest was not preserved, so it is recorded as a prefix with the gap stated rather
than invented. The current authoritative version is `BAWASLU_V6_REVIEW_20261229_2`, companion
sha256 `14474a10…9c34`.
