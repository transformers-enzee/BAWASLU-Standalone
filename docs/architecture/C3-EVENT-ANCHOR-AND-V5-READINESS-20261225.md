# C3 event-anchor analysis, offline regression and V5 review readiness

Milestone: explain the one V4-01 mismatch without another paid request, add the offline
regression the anchor rule was missing, prove province attribution stays safe when a post
names several places, and put the 150-post V5 review round on a two-person footing.

**No paid request, no Phase 2 activation, no deployment, no operational path change.**
C3 keeps `PHASE1_CONTEXT_20261225_C3` / `LAYER1_20261225_COMPACT_4` /
`LAYER1_PROMPT_20261225_7` / `BAWASLU_GEO_RESOLVER_20261225_1`; C1 and C2 are untouched.

## 1. Event-anchor root cause (Task 1)

Recorded V4-01 answer (restricted diagnostic record, one authorized canary):

| Field | Recorded value |
| --- | --- |
| `context.event_anchor` | `"jumpa pers"` (quote: `saat jumpa pers bersama awak media di Kantor Bawaslu Kabupaten Padang Pariaman`) |
| `context.activities` | one row, `jumpa pers`, `PUBLIC_STATEMENT` |
| `context.dates` | `20/2/2024` → `EVENT_DATE` |
| `context.locations` | 3 × `AFFECTED_LOCATION` (the TPS), 1 × `ACTIVITY_LOCATION` (press venue), 1 × `INSTITUTIONAL_JURISDICTION` |
| `states` | `ER01 Y`, `BR01 Y`, `BR05 Y`, `BR06 Y` (Bawaslu institutional communication) |
| validator diagnostic | `C3_ANCHOR_REJECTED — event anchor is too short to name an event` |

Classified with the new taxonomy (`event_anchor_taxonomy_20261225`): the anchor is
`REPORTING_OR_COMMUNICATION_ACTIVITY`, not anchorable. The press conference is the act of
reporting the PSU recommendation, and the model had already recorded it correctly as an
`activity` - it then reused the same sentence as the anchor.

Where the defect sits, in order of weight:

1. **The prompt never defines what the anchor refers to.** `SYSTEM_PROMPT_COMPACT` and
   `INTERPRETATION_NOTE` constrain the anchor only as *a quote that must be verbatim*
   ("an incident_date or event_anchor value must be a verbatim substring of its quote"), and
   `INTERPRETATION_NOTE` says a factual statement "may carry a date or an event anchor"
   without saying which event that is. C3's own `ROLE_NOTE` / `DATE_NOTE` / `PROVINCE_NOTE`
   add no anchor rule at all. Nothing tells the model to prefer the substantive matter over
   the activity that reported it, and nothing forbids a communication activity.
2. **The representation cannot tell the two apart.** `event_anchor` is a bare
   `{value, quote}` pair with no event class, while `activities[]` already carries a typed
   `activity_type`. A press conference is therefore representable as an anchor and as an
   activity in the same answer, with no field that distinguishes "the event" from "the
   reporting of the event".
3. **Normalisation is not the cause.** The date was typed `EVENT_DATE` (not
   `INCIDENT_DATE`), the three TPS came back as `AFFECTED_LOCATION`, the institution as
   `INSTITUTIONAL_JURISDICTION`. Those are the right shapes; the anchor alone was wrong.
4. **Deterministic validation neither caused nor cured it.** `_anchor_row` enforces a
   12-character floor. `"jumpa pers"` is 10 characters, so it was dropped - by length, not
   by meaning. `"jumpa pers bersama awak media"` (29 characters, same wrong anchor) passes
   the same validator; `test_the_frozen_length_rule_is_not_a_semantic_guard` pins exactly
   that. Loosening the floor would therefore accept more wrong anchors, and tightening it
   would refuse short correct ones.

Consequence of the dropped anchor: with no anchor, no incident date and no possible
violation, the comparison recorded `incident: NOT_ASSERTED` against the expected `ASSERTED`.
The other seven dimensions matched because they never depended on the anchor.

**Verdict: primarily a prompt defect, reinforced by the anchor's representation. Validation
is a mask, not the fix, and it must not be loosened.**

## 2. Offline event-anchor regression (Task 2)

`backend/tests/fixtures/event_anchor_regression_20261225.json` holds six synthetic fixtures;
`backend/tests/test_event_anchor_regression_20261225.py` runs them offline. They are marked
`SYNTHETIC_FIXTURE_NOT_ACCURACY_EVIDENCE`: the posts are written for the suite and the C3
context blocks are hand-written, so a pass proves the validator, the date typing, the role
mapping and the taxonomy behave as specified - never that a model anchors events well.

| Key | Case | Anchored | Must not anchor | Dates kept out of `incident_dates` |
| --- | --- | --- | --- | --- |
| EA-01 | Press conference reporting a potential PSU | the PSU recommendation at three TPS (`SUBSTANTIVE_ELECTORAL_MATTER`) | `jumpa pers` | `20/2/2024` (EVENT_DATE) |
| EA-02 | Ordinary Bawaslu coordination meeting, no misconduct | the meeting (`INSTITUTIONAL_ADMINISTRATIVE_ACTIVITY`) | - | `4/3/2024` (EVENT_DATE) |
| EA-03 | Formal voter-list determination (DPT) | the determination, not the plenary (`SUBSTANTIVE_ELECTORAL_MATTER`) | `rapat pleno terbuka` | `21/6/2023` (EVENT_DATE) |
| EA-04 | General electoral criticism | nothing (`null`) | `Pemilu kita makin jauh dari harapan` | - |
| EA-05 | Future-election discussion | a generic reference, refused as an anchor (`GENERIC_ELECTORAL_REFERENCE`) | - | `2029` (OTHER_DATE) |
| EA-06 | Court hearing reporting earlier conduct | the alleged conduct (`ALLEGED_INCIDENT_OR_CONDUCT`) | `Sidang lanjutan` | `7/9/2023` (HEARING_DATE); `12 April 2023` **is** the incident date |

Findings:

- Every fixture's expected anchor carries the class the fixture declares, and the class
  decides anchorability: a reporting activity and a generic reference are never anchorable,
  while a meeting is (it is the only event the post reports).
- No fixture date crosses into `incident_dates`. The hearing fixture keeps two dates apart:
  the conduct date becomes `2023-04-12`, the hearing date stays `HEARING_DATE`.
- A null anchor validates cleanly (EA-04), so criticism needs no invented event.
- The frozen validator refuses EA-05's generic anchor - for the length reason, not the
  semantic one. The fixture records the class so the refusal is never mistaken for a rule
  that would accept a generic anchor once it is spelled out.

## 3. Province attribution safety (Task 3)

`backend/tests/test_province_attribution_safety_20261225.py` covers the six requested
scenarios against the frozen resolver. All pass:

| Scenario | Result |
| --- | --- |
| Several provinces in one post | both preserved (`13`, `33`), `multi_province` true, neither picked |
| Incident and affected in different provinces | `event_provinces ["32"]`, `affected_provinces ["33"]`, no crossover |
| Institution in one province, incident in another | `jurisdiction_provinces ["51"]`, `event_provinces ["33"]` |
| Unresolved place in a two-province post | stays `UNKNOWN`, no province inherited from either |
| Kabupaten/Kota aliases | `Kab. Padang Pariaman` → 13.05, `Solo` → Kota Surakarta (33), `Padang Pariaman` never becomes Kota Padang |
| Ambiguous village/district names | `Kecamatan Sukaraja` (no registry row) → `UNKNOWN`; a quote naming two provinces → `MULTIPLE_PROVINCES`, no province |
| No supported geography | every bucket empty, `unknown_locations` lists the place, no province invented |

Each resolved place keeps `mention`, `quote`, `role`, `basis`, `evidence_source` and
`candidates`, so a reviewer can always see why a province was reported. A province is never
assigned across unrelated event contexts: the post-level scan only fills a place's province
when the post establishes exactly one province.

## 4. V5 human review readiness (Task 4)

The 150-post dataset is unchanged (`ai_test_set_v5_dataset.json`, structurally valid, no
problem from `validate_dataset`). The review round now runs on a deterministic calibration
subset:

- `review_subset()` selects **30 posts** by stable hash, allocated 7 / 8 / 5 / 6 / 4 across
  `PROVINCE_EXPLICIT` / `REGENCY_RESOLUTION` / `MULTI_OR_AMBIGUOUS` / `ROLE_COVERAGE` /
  `NO_GEOGRAPHY_OR_OUT_OF_SCOPE`, so every stratum is met at least once.
- The other **120 posts are the untouched holdout** for the independent final evaluation.
- `scripts/prepare_v5_review.py` writes the packet outside the repository
  (`/data/uploads/v5-review/`), refuses to write inside it, sends no provider request, and
  leaves the committed dataset byte-identical (pinned by a test).

Reviewers confirm six fields: explicit geographic mentions, registry-derived province,
Kabupaten/Kota, geographic roles, incident versus affected geography, and correct UNKNOWN
outcomes. Two different people fill slots A and B; the module refuses the same person twice,
records every difference with both values **and** the agent proposal, and keeps an
adjudication as a separate attributed record that never rewrites the disagreement.
`review_problems()` still reports all 150 posts as awaiting reviewers - the gate that blocks
a paid V5 run, as intended.

## 5. Proposed changes that need a new C3 version (not applied)

These are proposals only. C3 stays frozen until they are approved and versioned:

1. **Prompt (`LAYER1_PROMPT_20261225_8`)**: state what the anchor refers to - the electoral
   matter or event the post is about - and that a press conference, press release, interview
   or media statement is the *reporting* of an event and belongs in `context.activities[]`,
   never in `event_anchor`. Say explicitly that a generic electoral reference is not an
   anchor and that `null` is correct when the post reports no event.
2. **Representation (`PHASE1_CONTEXT_20261225_C4`, `LAYER1_20261225_COMPACT_5`)**: add
   `anchor_class` with the taxonomy's enum, and one cross-field rule: the anchor quote may
   not be identical to a `PUBLIC_STATEMENT` activity quote. Keep the anchor nullable and
   keep every existing field.
3. **Validation**: replace the 12-character floor with meaning-based checks - class must be
   anchorable, the anchor may not duplicate a communication activity, and the value must
   carry content beyond the class cue. Do not widen the validator to accept generic text.
4. **Re-baseline**: the `incident` dimension changes once anchors are correct, so the V4
   comparison must be re-run under the new pair with the old results kept as history.

## 6. Recommendation for the next paid step

One **unseen-post C3 pilot**, after the anchor change is approved and versioned:

- one post that is not in V1-V5, strict JSON Schema, `max_attempts=1`, no retry, no
  fallback, Phase 2 disabled, its own dataset id for usage accounting;
- success criteria fixed in advance: the anchor class is anchorable, the anchor is not a
  communication activity, no reporting date reaches `incident_dates`, and the `incident`
  dimension matches the reviewed expectation;
- no V5 run until that pilot passes - V5 costs 150 paid assessments and must not be spent
  before the anchor rule is shown to hold on a post the model has never seen.

## 7. Repository hygiene (Task 5)

The previous changeset carried nine tracked `.pyc` files (six under `backend/app/__pycache__`,
three under `backend/tests/__pycache__`). They are now removed from tracking and a root
`.gitignore` covers `__pycache__/`, `*.py[cod]` and `.pytest_cache/` so they cannot return.
No source file, dataset or historical assessment artifact was deleted. 1 006 other `.pyc`
files remain tracked from earlier work; they predate this changeset and are reported, not
touched here.

## 8. Versions and history preserved (Task 6)

Unchanged and pinned by tests: the C1/C2 baselines and their identifiers, the C3 wire
contract / prompt / resolver / alias versions, the V4 Group A configuration audit, the
recorded canary raw and validated results, the durable usage accounting, and the operational
assessment path (`assessment_layer1_20261209`). The new taxonomy is a separate, versioned
analysis module and is asserted **not** to be imported by any frozen contract module.

## 9. Tests run

```
python -m pytest tests/test_event_anchor_regression_20261225.py \
    tests/test_province_attribution_safety_20261225.py \
    tests/test_v5_review_workflow_20261225.py -q                    -> 77 passed
python -m pytest tests/test_c3_integration_20261225.py \
    tests/test_geography_c3_20261225.py tests/test_ai_test_set_v5_20261225.py \
    tests/test_ai_test_set_v1.py tests/test_context_c2_20261223.py \
    tests/test_assessment_layer1_compact_20261223.py \
    tests/test_v4_c2_benchmark_20261223.py \
    tests/test_ai_test_set_v4_20261223.py -q                       -> 157 passed
```

No paid request was made, no V5 assessment was run, and nothing was deployed.
