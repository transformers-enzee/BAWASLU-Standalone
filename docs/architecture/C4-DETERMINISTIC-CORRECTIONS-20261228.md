# C4 deterministic corrections after Calibration Batch 1

`feat/dev1-intelligence-engine` only. No provider request was made for this change, no prompt,
wire schema or reference label was touched, and no historical run record was rewritten.

## 1. What the batch exposed

Batch 1 (`C4_INDEPENDENT_CALIBRATION_20261228_1`) sent one paid request each for V5-103,
V5-043 and V5-096 and scored **17 of 21** comparable fields. The model's own answers were
better than that: four deterministic problems in the pipeline, not in the model, accounted
for the difference.

| Problem | Versioned as | Where |
| --- | --- | --- |
| A reported storming of a Bawaslu office was not a conduct cue | `C4_ANCHOR_CHECKS_20261228_4` | `assessment_context_c4_20261225` |
| An undecided screening question was folded to a cleared `NONE` | `C4_SCREENING_DERIVATION_20261228_1` | `c4_screening_derivation_20261228` |
| Dates compared as an ordered list | `C4_COMPARISON_20261228_3` | `c4_comparison_20261228` |
| A location row was dropped when its province was not verbatim | `C4_GEO_CHECKS_20261228_2` | `assessment_context_c4_20261225` |

The test-set cache identity moves to `AI_TEST_SET_C4_CACHE_20261228_3`, because an answer
validated under the earlier checks must not be reused under these.

## 2. The corrections

### 2.1 Physical conduct (`C4_ANCHOR_CHECKS_20261228_4`)

`CLASS_SUPPORTED_BY_EVIDENCE` read only the abstract conduct vocabulary (`dugaan`, `suap`,
`melanggar`, …), so V5-103's anchor - *"Ratusan massa menyerbu kantor Bawaslu Kabupaten
Bulukumba"* - had no cue and was rejected, although the model had read the sentence correctly.

`PHYSICAL_CONDUCT_VERBS` (`menyerbu`, `menyerang`, `menggempur`) is now a second way to support
`REPORTED_ALLEGED_CONDUCT`, and only when **all** of these hold:

* the text carries electoral or BAWASLU scope (the existing `ELECTORAL_SCOPE_CUES`);
* the same clause names a physical venue (`kantor`, `gedung`, `tps`, …), so "menyerang
  kebijakan pemilu" stays criticism;
* the verb matches as a whole word, so "menyerbukan" never counts;
* the clause is not topic-framed (`seminar`, `pelatihan`, …);
* no negator and no hypothetical marker (`akan`, `jika`, `seandainya`, …) stands in the same
  six-token window the negation rule already uses, so a quoted or planned storming is not a
  reported one.

The check reads the context block only. Screening is untouched, so accepting an anchor cannot
change a violation answer, and the storming is never merged with the separate alleged Pilkada
violation the crowd was protesting.

### 2.2 Screening derivation (`C4_SCREENING_DERIVATION_20261228_1`)

The canary folded the contract's per-criterion states into one label by looking for a literal
`NEEDS_CONTEXT` state, which the C4 contract cannot emit (its states are YES, NO, UNDETERMINED
and NOT_APPLICABLE). V5-103's V21 (threats or intimidation against voters) was UNDETERMINED and
collapsed to `NONE` - a cleared post.

The fold is now explicit and versioned:

* `POSSIBLE` - the answer screened at least one type as possible; never inferred from an
  undecided question;
* `NEEDS_CONTEXT` - nothing possible, the post is electorally relevant, and at least one
  criterion is UNDETERMINED;
* `NONE` - every applicable criterion answered negatively.

An UNDETERMINED on an irrelevant post is not a potential violation, and NOT_APPLICABLE never
is. V5-043 stays `NONE` because its answer has no possible type and no undecided criterion.

### 2.3 Date comparison (`C4_COMPARISON_20261228_3`)

`dates` compared as a serialised list, so V5-096's two identical entries in the other order
were a mismatch. The collection is now compared as a multiset of `(value, kind)` pairs: order
never decides, multiplicity is preserved, a different kind for the same value is a mismatch,
and values are compared as written, so a partial date is never read as a fuller one and two
dates never match because their years agree.

### 2.4 Province attribution (`C4_GEO_CHECKS_20261228_2`)

A location row was rejected outright when its `province` was not verbatim in its own quote, so
V5-096 lost Pontianak - a mention the model had correctly given `MENTION_ONLY`. Now only the
unsupported province claim is dropped (`C4_PROVINCE_UNSUPPORTED`, a demotion, not a
rejection): the mention, its quote and its role survive, and the frozen resolver attributes the
province with its own provenance. A mention that is not in its quote is still rejected, an
ambiguous place still resolves to no province, and a role is never re-derived from a registry
match.

## 3. Offline replay of Batch 1

`scripts/c4_replay_batch1.py` replays the **stored** provider answers (never a new request),
verifies each against the frozen post's SHA-256, and reports three views per post.

| Post | Original (comparison _2) | Raw model, aligned | Replay (corrected) |
| --- | --- | --- | --- |
| V5-103 | 5 / 7 | 7 / 7 | **7 / 7** |
| V5-043 | 7 / 7 | 7 / 7 | **7 / 7** |
| V5-096 | 5 / 7 | 6 / 7 | **6 / 7** |
| **Batch** | **17 / 21** | **20 / 21** | **20 / 21** |

`unknown_outcome` is `NOT_COMPARABLE` for all three and stays out of every denominator.

Fields the corrected pipeline moved, and why:

* **V5-103 anchor** `UNRESOLVED → ANCHORED` (`REPORTED_ALLEGED_CONDUCT`) - the physical-conduct
  cue; `C4_ANCHOR_REJECTED` no longer fires.
* **V5-103 screening** `NONE → NEEDS_CONTEXT` - the versioned fold.
* **V5-096 dates** mismatch → match - order-independent comparison.
* **V5-096 roles** Pontianak restored; the field still mismatches, because the model labelled
  the dateline `JAKARTA` as `PUBLISHER` where the reference says `MENTION_ONLY`. That is a
  model error and the correction does not hide it.

**The replay is not evidence of model accuracy.** It measures the validator and the comparison
against answers that were already paid for; it cannot make the model better.

## 4. Raw versus validated scoring

The earlier report's "20 of 21 raw" was a hand judgement. The replay computes it properly:
the same seven comparable fields, the same comparison contract, applied to the model's own
answer after only the contract's own decoding of its letters (never the four corrected checks).
That aligned figure is **20 / 21**, and the one miss is V5-096's `JAKARTA: PUBLISHER`.

| Measure | Result |
| --- | --- |
| Raw semantic correctness | 20 / 21 |
| Raw exact-field matches | 20 / 21 |
| Validated exact-field matches, original pipeline | 17 / 21 |
| Validated exact-field matches, corrected pipeline | 20 / 21 |
| Fields degraded by deterministic processing (original) | 3 - V5-103 anchor, V5-103 screening, V5-096 dates |
| Fields degraded by deterministic processing (corrected) | 0 |
| Fields excluded as `NOT_COMPARABLE` | 1 per post - `unknown_outcome` |

## 5. What remains

* **Model-level:** V5-096 `JAKARTA` → `PUBLISHER` instead of `MENTION_ONLY`. A `PUBLISHER`
  role needs a publishing cue and the dateline has none; the warning fired but a warning never
  changes a role.
* **Validator-level:** the `ROLE_UNSUPPORTED` and `INSTITUTION_AS_INCIDENT` checks are still
  warning-only by design, so a wrong role survives them. Making one of them demoting is a
  scoring change that needs its own authorisation.
* **Representation:** `unknown_outcome` remains `NOT_COMPARABLE` until the answer carries a
  per-field unknown list - a schema and prompt change, out of scope here.

No further paid evaluation is justified by this change alone: the corrected pipeline changes no
model answer, and a new paid round would measure the same model. A further batch is worth
running only after the `PUBLISHER`/dateline question has a decided prompt or check, or when a
new set of frozen references is ready.
