# V5 single-developer confirmation and C4 canary readiness

Milestone: V5 ground truth now uses a streamlined single-developer confirmation, V5-079 is
presented for that confirmation with its complete source, and the C4 one-request canary is
ready but still blocked on the human answer.

**No paid request was sent. No label was filled by the pipeline. No ground truth was frozen in
the repository. Nothing was deployed, no migration ran, Human Review / Command Center / Case
Management were not touched, and Phase 2 stays disabled.** Paid usage was **2 daily rounds and
43 lifetime calls before and after** the run.

## 1. Simplified developer ground-truth workflow

One authorised developer confirms a post's expected assessment. The confirmation is recorded
with:

* the reviewer's **name** and the attestation basis `HUMAN_DEVELOPER`;
* the complete **label set** and a SHA-256 **fingerprint** of it;
* the **evidence** the reviewer recorded, field by field;
* an append-only **history** entry (`sequence`, `at`, `supersedes`), so a revision supersedes an
  earlier answer without erasing it;
* the reviewer's own ambiguity note and whether the agent proposal was visible.

An independent second review is optional. It becomes required only when the developer explicitly
flags the post as **materially ambiguous** (`material_ambiguity.flagged` with a reason). The
second review must be attested `HUMAN_INDEPENDENT`, and its reviewer name must differ from the
developer's; recording the developer's own name again does not satisfy the gate. If two
reviewers disagree, the disagreement is kept with both values and the agent proposal, and an
adjudication is a separate attributed record.

**Agent proposals are never approved automatically.** The editable answer starts empty, and the
confirmation path refuses an untouched template. The proposal is shown only as a separated
reference (`reference_proposal`, `reference_proposal_is_confirmation: false`) and can be omitted
with `--no-proposal`.

**Existing two-reviewer records remain compatible.** A post with two different attested
`HUMAN_INDEPENDENT` reviewers still freezes exactly as before, and the frozen source stays
`TWO_INDEPENDENT_HUMAN_REVIEWERS` with basis `["HUMAN_INDEPENDENT"]`. A dataset-level freeze now
records `SINGLE_DEVELOPER_CONFIRMATION`, `MIXED_HUMAN_CONFIRMATION` or the old two-reviewer
source, plus `confirmation_workflow`.

## 2. V5-079 review readiness

Generated outside the repository:

```
/data/uploads/v5-review/V5-079_developer_review.json   editable answer
/data/uploads/v5-review/V5-079_developer_review.md     readable companion
```

A copy of the same sheet is committed so it can be opened directly in the editor:

```
docs/review/V5-079_developer_review.md      the sheet, readable
docs/review/V5-079_developer_review.json    the sheet the confirm command reads
```

It is a copy of generated output, not a second workflow. Regenerating with
`prepare_v5_review.py --developer --key V5-079 --overwrite` refreshes the container copy, so
re-copy it after a regeneration. Neither copy is written by the pipeline. The committed copy now
carries a **prepared, unattested** answer (see below); `reviewer` stays `""` and `confirmed`
stays `false` until an authorised developer records the confirmation in their own name.

The sheet carries the **complete original post** (1,896 characters), its canonical URL,
platform, publication time, author and content fingerprint, plus the nine review areas:

| # | Area | Fields |
| --- | --- | --- |
| 1 | Electoral relevance | `relevance` |
| 2 | Potential-violation screening | `violation_screening` |
| 3 | Substantive event and anchor class | `event_anchor_class`, `event_anchor_value` |
| 4 | Province and Kabupaten/Kota | `registry_derived_province`, `kabupaten_kota` |
| 5 | Geographic roles and attribution | `explicit_geographic_mentions`, `geographic_roles` |
| 6 | Explicit vs registry-derived province | `registry_derived_province` (basis) |
| 7 | Incident vs affected geography | `incident_vs_affected_geography` |
| 8 | Event and incident dates | `dates` |
| 9 | Supporting evidence and unknown fields | `unknown_outcome`, `unresolved_ambiguity`, plus the separate `evidence` block |

As generated: `mode: SINGLE_DEVELOPER_CONFIRMATION`, `reviewer: ""`, `confirmed: false`, every
`expected_labels` value empty, every `evidence` value empty,
`material_ambiguity: {flagged: false, reason: ""}`, and
`reference_proposal_is_confirmation: false`. The agent proposal is present only under the
separated reference block.

### Prepared answer (unattested)

The reviewer has read the post and stated their reading; it is written up in
`docs/review/V5-079_developer_review.json` under `expected_labels`, with the supporting words
from the post under `evidence`:

| Field | Prepared value |
| --- | --- |
| `relevance` | `RELEVANT` |
| `violation_screening` | `POSSIBLE` - an officially reported BAWASLU administrative finding |
| `event_anchor_class` | `REPORTED_ALLEGED_CONDUCT` |
| `event_anchor_value` | the ruling's own words: `melakukan perbuatan yang melanggar tata cara prosedur dan mekanisme pada pelaksanaan rekapitulasi hasil penghitungan perolehan suara tingkat nasional` |
| `registry_derived_province` | `Jawa Timur VI` → `35` `EXPLICIT`; `Jakarta` → `31` `EXPLICIT` (DKI Jakarta resolved as the hearing venue) |
| `kabupaten_kota` | `{}` - the four kabupaten/kota are never named |
| `explicit_geographic_mentions` | `Jawa Timur VI`, `Jakarta` |
| `geographic_roles` | `Jawa Timur VI` → `AFFECTED_LOCATION`; `Jakarta` → `ACTIVITY_LOCATION` |
| `incident_vs_affected_geography` | `incident: []`, `affected: [Jawa Timur VI]`, `named_only: []`, `institutional: []` - the hearing venue is an activity, not an institutional jurisdiction |
| `dates` | `Rabu, 20 Maret 2024` → `EVENT_DATE` (KPU result determination, not the incident); `Selasa` → `HEARING_DATE` |
| `unknown_outcome` | `provinces: []`; `fields: kabupaten_kota`, `incident_location`, `incident_date` |
| `unresolved_ambiguity` | the four regencies unnamed, no incident date or place, the result dispute referred to the MK |

Checked offline against the module's own gates on a throwaway in-memory copy - not recorded,
not frozen, no provider call: `validate_labels` passes, `post_confirmation_problems` and
`grounding_problems` both return no problems, and the scored view resolves provinces `31` and
`35`, both `EXPLICIT`. `material_ambiguity.flagged` stays `false`. This is **not** a human
confirmation: a model-drafted answer, however close, never freezes ground truth, and only the
developer's own attested `--confirmed-by` recording can.

### Steps to complete V5-079's reference answers

1. Open `docs/review/V5-079_developer_review.md` and read the complete post (1,896 characters).
   The agent proposal sits in its own `reference_proposal` block and is never an answer.
2. Fill all twelve fields of `expected_labels` in `docs/review/V5-079_developer_review.json`
   with your own reading: `relevance`, `violation_screening`, `event_anchor_class`,
   `event_anchor_value`, `registry_derived_province`, `kabupaten_kota`,
   `explicit_geographic_mentions`, `geographic_roles`, `incident_vs_affected_geography`,
   `dates`, `unknown_outcome`, `unresolved_ambiguity`. Use the closed vocabularies —
   `RELEVANT`/`IRRELEVANT`/`UNDETERMINED`, `POSSIBLE`/`NEEDS_CONTEXT`/`NONE`, the five C4
   anchor classes and the six geographic roles — and quote the post's own words in `evidence`
   for each field you fill. `UNKNOWN` is a correct answer where the post and the registry do
   not support a place.
3. Leave `material_ambiguity.flagged` false unless the post genuinely leaves the expected
   answer open. If you set it true, give a `reason`; a second attested reviewer with a
   different name is then required before the post can freeze.
4. Record the confirmation and try to freeze:

```
docker compose -f docker-compose.base44.yml exec -T api \
  sh -c 'cd /workspace/backend && python scripts/prepare_v5_review.py \
    --confirm /workspace/docs/review/V5-079_developer_review.json \
    --confirmed-by "<your name>"'
```

The command writes `v5_recorded_V5-079.json` (the confirmation history) and, only if every gate
and the grounding check pass, `v5_frozen_V5-079.json`, both outside the repository. It never
writes the committed dataset, and an untouched sheet is refused as `CONFIRMATION_REFUSED`. The
`--confirmed-by` name is the attested identity; the basis is always `HUMAN_DEVELOPER`.
5. With the frozen record in place the canary preflight prints `READY_NOT_SENT`. The single
paid request still needs `--authorize-paid-request` **and** your separate authorisation.

### Durable record and the uploads guard

The freeze output lives outside the repository, so V5-079's confirmed post is also committed:

```
docs/review/ground_truth/V5-079_durable_ground_truth.json   frozen record + confirmation record
backend/scripts/restore_v5_ground_truth.py                  rebuilds a frozen dataset from it
```

The artifact holds the frozen post object and the confirmation record it was frozen from,
verbatim - labels, evidence, reviewer, timestamp, source, label fingerprint and the
append-only confirmation history. `restore_v5_ground_truth.py` verifies that the record still
belongs to the post's content fingerprint, that the frozen block is `FROZEN` under
`AI_TEST_SET_V5_GROUND_TRUTH_20261225_1`, that the label fingerprint recomputes, and that both
records agree on provenance; it then freezes exactly that one post in a copy of the committed
dataset and refuses a holdout post. Restoring V5-079 from the committed artifact reproduces
`v5_frozen_V5-079.json` exactly, and the canary then reports `READY_NOT_SENT`:

```
python scripts/restore_v5_ground_truth.py --out /tmp/v5_frozen_V5-079.json
python scripts/c4_canary.py --key V5-079 --dataset /tmp/v5_frozen_V5-079.json
```

Review and benchmark artefacts share `UPLOAD_DIR` with the Human Review uploads, so the
`/uploads` static mount refuses the `history` and `v5-review` trees (`PRIVATE_UPLOAD_TREES` in
`app/main.py`): review sheets, frozen labels, post contents and the paid-call history are not
reachable on a public route, while ordinary uploads still are. The frozen labels are never
part of the C4 request - `build_messages` takes the post text only, and the expected answer is
read solely to score the answer that comes back.

## 3. Gate and compatibility

* `record_developer_confirmation` requires every one of the twelve fields to be answered and
  the closed vocabularies to be used (`RELEVANT`/`IRRELEVANT`/`UNDETERMINED`,
  `POSSIBLE`/`NEEDS_CONTEXT`/`NONE`, and the five C4 anchor classes).
* `confirmed_value` reads the latest developer confirmation first, then an adjudication, then
  two agreeing reviewers. The pipeline never fills a value itself.
* `review_problems` and `confirmation_problems` accept one attested developer confirmation.
  They still require the old two-reviewer evidence when no developer confirmation exists, and
  they require the independent second review for a materially ambiguous post.
* `freeze_post` checks the post's own words before freezing: a place, regency, date, anchor
  value or province the post does not establish is refused. The frozen record keeps the
  reviewer(s), basis, evidence, ambiguity state and grounding checks.
* `validate_dataset` now recognises a **per-post** frozen record, so a confirmed V5-079 can be
  frozen and re-read while the other 149 posts stay pending.
* The C4 canary reads either a dataset-level freeze or the one post's own frozen record.

## 4. Test results

```
tests/test_v5_developer_confirmation_20261225.py      22 passed (new)
with test_v5_ground_truth_freeze, test_v5_review_workflow,
test_v5_079_ground_truth_preparation, test_ai_test_set_v5,
test_c4_canary, test_c4_contract, test_c4_integration,
test_event_anchor_regression, test_c3_integration      316 passed, 12 warnings
```

Re-run after the wording correction in this milestone: `freeze_ground_truth` now states the
single-developer rule explicitly, and the canary's blocked reason no longer says
"two-reviewer". The single-reviewer behaviour itself is covered by
`test_one_developer_confirmation_settles_a_post_without_a_second_reviewer`,
`test_a_developer_confirmed_dataset_freezes_with_its_own_source` and
`test_material_ambiguity_requires_a_second_independent_review`, all passing.

The new checks cover: one developer settles a post; a proposal alone is never a confirmation;
an unattested or incomplete answer is refused; identity, evidence and history survive a
revision; a material ambiguity needs a genuinely different reviewer; the old two-reviewer
records still freeze; a mixed dataset records both sources; the V5-079 sheet is complete,
empty and in the calibration group; the script writes outside the repo and refuses the
holdout; all 30 calibration sheets are prepared; a filled V5-079 sheet freezes and opens the
canary; an untouched sheet is refused; a flagged sheet records the confirmation but waits for
the second review; the canary still refuses the unconfirmed committed post; and the canary
report keeps province, geographic-role, event-anchor and classification results apart.

These are offline checks. They say nothing about model accuracy.

## 5. C4 canary readiness

Preflight on the committed dataset, nothing sent:

```
status                 BLOCKED_GROUND_TRUTH_NOT_CONFIRMED
contract               LAYER1_20261225_COMPACT_5
prompt_version         LAYER1_PROMPT_20261225_8
context_contract       PHASE1_CONTEXT_20261225_C4
resolver               BAWASLU_GEO_RESOLVER_20261225_1
anchor_vocabulary      C4_EVENT_ANCHOR_20261225_1
schema_mode            STRICT_JSON_SCHEMA
identifier_drift       {}
preflight_problems     []
strict_schema_problems []
max_provider_requests  1
retries                false
fallback               false
phase2_enabled         false
calibration 30 / holdout 120 (holdout neither packetised nor evaluated)
```

The guard reads the objects a request would actually use, not the constants alone. A mismatch
aborts before the provider call.

A **tooling dry run** with test labels in `/tmp` (not a human confirmation, not the committed
dataset) produced:

```
POST_FROZEN  source SINGLE_DEVELOPER_CONFIRMATION  reviewers ["tooling-dry-run"]  canary_ready true
READY_NOT_SENT  (the same one-request plan, still nothing sent)
```

The committed dataset was re-read afterwards: V5-079 remains `PENDING`, `expected: {}`, no
confirmation history, dataset `ground_truth: null`. The dry-run artifacts are not a ground truth.

The canary report now exposes a `views` block that keeps **province**, **geographic role**,
**event anchor** and **classification** (relevance, violation screening) apart, alongside the
raw and validated interpretations, correct/incorrect rejections, retained ambiguity, evidence
and cost.

## 6. V5 preparation

* The 150 posts, their selection, fingerprints and empty expectations are unchanged; only the
  workflow status metadata was updated. **150 posts**, **30 calibration**, **120 holdout**,
  disjoint and preserved.
* Developer sheets were prepared for **all 30 calibration posts**:
  `/data/uploads/v5-review/v5_developer_calibration_index.json` lists each key, stratum, sheet
  paths, confirmation status and post length. All 30 are `PENDING`.
* The 120 holdout posts were not included in any packet and were not read for labelling.
* No benchmark was run and no API call was made.

## 7. Preservation

Changed this milestone:

* `backend/app/ai_test_set_v5_20261225.py` — confirmation model, history, ambiguity gate,
  compatibility, summary.
* `backend/app/ai_test_set_v5_review_20261225.py` — developer sheet, confirm/freeze path,
  per-post gate.
* `backend/app/ai_test_set_v5_spec_20261225.json` — review rule and status text; the selection
  and the 150 posts are unchanged.
* `backend/scripts/prepare_v5_review.py` — developer sheets, batch preparation, confirm,
  second review, freeze.
* `backend/scripts/c4_canary.py` — the `views` block, and the blocked reason now names the
  single-developer confirmation instead of a two-reviewer record.
* `docs/review/V5-079_developer_review.md` / `.json` — new; a copy of the generated sheet so it
  can be read and filled in the editor.
* `backend/scripts/build_v5_dataset.py` — the status string it writes.
* `backend/tests/test_v5_developer_confirmation_20261225.py` — new; and one status assertion in
  `test_ai_test_set_v5_20261225.py`.

Untouched: `PHASE1_CONTEXT_20261225_C4`, `LAYER1_20261225_COMPACT_5`,
`LAYER1_PROMPT_20261225_8`, `BAWASLU_GEO_RESOLVER_20261225_1`, C1/C2/C3, the C4 contract and
execution modules, existing benchmarks, historic results and usage accounting, the CI-bot
release manifests and failed-run diagnostics, and the Human Review module.

## 8. Remaining limitations and decisions requiring approval

1. **V5-079 is not confirmed.** The developer must fill the sheet; the tool cannot invent the
   answer. Until then the canary stays `BLOCKED_GROUND_TRUTH_NOT_CONFIRMED`.
2. **Completeness is structural, not semantic.** The gate requires every field to be answered
   with a valid vocabulary, but a deliberate empty answer that is valid for that field cannot be
   detected. The grounding check refuses invented places, dates, anchor values and provinces; it
   cannot detect an omission.
3. **Identity is an attestation.** A second reviewer using a different name could still be the
   same person; there is no identity-provider check. The module only refuses the same recorded
   name.
4. **The developer sheet shows the agent proposal by default**, clearly separated and marked as
   a non-confirmation. This can anchor a reviewer. `--no-proposal` produces a proposal-free
   sheet, and the blind second-review sheet is always proposal-free.
5. **One post is not a benchmark.** The canary measures V5-079 only. The full V5 evaluation
   remains blocked until every post is confirmed and the dataset-level ground truth is frozen.
6. **The paid request needs two explicit actions:** the canary's
   `--authorize-paid-request` flag and your separate authorisation. Neither has happened.
7. **The V5 specification's provenance fields still name the C3-era pair**
   (`LAYER1_20261225_COMPACT_4`, `PHASE1_CONTEXT_20261225_C3`, `LAYER1_PROMPT_20261225_7`).
   They record how the posts were selected and were intentionally not rewritten; the canary
   pins the live C4 pair.
8. **Decisions for you:** confirm V5-079; decide whether a materially ambiguous post needs one
   independent reviewer (current) or two; decide whether developer sheets should show the agent
   proposal by default; and authorise the single paid C4 request once V5-079 is frozen.
