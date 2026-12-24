# C4 event understanding: typed anchor, deterministic checks, readiness report

Milestone: a focused, offline C4 revision of the Phase 1 context contract, so the
substantive electoral matter is named and typed instead of being confused with the activity
that reported it. **No paid request was sent, nothing was deployed, no operational path was
replaced and Phase 2 stays disabled.** C1, C2 and C3 are untouched.

## 1. Versions

| Item | C3 (unchanged) | C4 (new) |
| --- | --- | --- |
| Wire contract | `PHASE1_CONTEXT_20261225_C3` | `PHASE1_CONTEXT_20261225_C4` |
| Contract | `LAYER1_20261225_COMPACT_4` | `LAYER1_20261225_COMPACT_5` |
| Prompt | `LAYER1_PROMPT_20261225_7` | `LAYER1_PROMPT_20261225_8` |
| Resolver | `BAWASLU_GEO_RESOLVER_20261225_1` | `BAWASLU_GEO_RESOLVER_20261225_1` (same code) |
| Aliases | `BAWASLU_GEO_ALIASES_20261225_1` | `BAWASLU_GEO_ALIASES_20261225_1` |
| Anchor vocabulary | — | `C4_EVENT_ANCHOR_20261225_1` |

New modules: `backend/app/assessment_context_c4_20261225.py` (contract, schema, validator),
`backend/app/assessment_layer1_c4_20261225.py` (execution, sender, `preflight()`).
New fixtures and tests: `backend/tests/fixtures/c4_event_anchor_regression_20261225.json`,
`backend/tests/test_c4_contract_20261225.py`, `backend/tests/test_c4_canary_20261225.py`,
`backend/tests/test_v5_ground_truth_freeze_20261225.py`.
New script: `backend/scripts/c4_canary.py` (prepared, not sent).

`ai_test_set_v1.py` routing is **not** changed: C4 is not selectable by the pipeline yet, so
no operational run can pick it up by accident.

## 2. Prompt and schema changes

The C4 request keeps the compact answer shape (`contract`, `states`, `others`, `support`,
`context`) and changes only the context block:

* `context.event_anchor` is `{value, quote, anchor_class, reported_via}` or `null`.
* `context.anchor_status` is `ANCHORED`, `NO_QUALIFYING_SUBSTANTIVE_EVENT` or `UNRESOLVED`.
* `context.anchor_note` is a short reason (possibly empty).
* `context.dates[].kind` gains `STATEMENT_DATE` next to C3's `INCIDENT_DATE`, `EVENT_DATE`,
  `HEARING_DATE`, `PUBLICATION_DATE`, `OTHER_DATE`.
* `context.incident_date` (C1/C2) stays removed, as in C3.

The prompt adds one instruction block, `ANCHOR_NOTE`, before C3's role/date/province blocks.
It defines the anchor as the substantive electoral matter, forbids a communication activity
as the anchor, requires `reported_via` to name the activity a matter was reported through,
and states that a general election mention, a future election year, a slogan or a grievance
about standards is never an anchor. The compact system prompt's quoting sentence is swapped
(not duplicated) to name `anchor_class` and `reported_via`, and the module fails loudly at
import if that shared sentence changes.

`preflight()` reads back the objects a request would actually use - the schema contract enum,
the anchor-class enum (strict and non-strict), the anchor-status enum, the date-kind enum, the
assembled prompt (contract line plus every note) and the resolver/alias/anchor-vocabulary
versions - and reports every mismatch. It currently reports `problems: []`.

## 3. Event-anchor classes

| Class | What it names | Example |
| --- | --- | --- |
| `PROPOSED_ELECTORAL_ACTION` | An action that is proposed, planned, recommended or potential and has **not happened**. | A `saran perbaikan` recommending a repeat vote at three polling stations (V4-01) |
| `FORMAL_ELECTORAL_ADMIN_EVENT` | A formal electoral-administration event that happened or was decided. | A voter-list (`DPT`) determination in an open plenary; a coordination meeting |
| `NAMED_ELECTORAL_EVENT_REFERENCE` | An electoral event named by name that the post is about. | `Debat publik Pilkada Serentak 2024` |
| `REPORTED_ALLEGED_CONDUCT` | Conduct the post reports or alleges, including conduct a court ruled on. Reported, never proven by the answer. | `dugaan pembagian uang kepada peserta kampanye` |
| `NO_QUALIFYING_SUBSTANTIVE_EVENT` | Nothing in the post is a substantive electoral event. The anchor is `null`. | General criticism; a publication announcement |

A typed anchor object may carry only the first four; `NO_QUALIFYING_SUBSTANTIVE_EVENT` is
expressed by `event_anchor: null` plus that `anchor_status`. Communication activities stay in
`context.activities` (`PUBLIC_STATEMENT`, `MEETING`, ...) exactly as in C3 - the press
conference is recorded there, and the matter it reported is the anchor.

## 4. Canonical expansion and validator behaviour

`validate_phase1_c4` expands the wire answer through the existing compact expansion, validates
the assessment unchanged, then validates the context:

1. **Row validation** - every quote verbatim in the post, every mention inside its quote,
   every date parseable (day-first for numeric forms), every anchor class in the vocabulary.
   The C3 12-character anchor floor is **gone**; a rejected row is kept as a diagnostic, not
   silently dropped.
2. **Deterministic anchor checks** (`anchor_checks`), each with its own verdict:

   | Check | Fails when |
   | --- | --- |
   | `EXACT_SOURCE_SUPPORT` | (recorded evidence) value ⊂ quote ⊂ post |
   | `VALID_ANCHOR_CLASS` | the class is outside the four anchorable classes |
   | `NOT_A_COMMUNICATION_ACTIVITY` | the anchor value names the reporting act (press conference, press release, interview, publication release) |
   | `CLASS_SUPPORTED_BY_EVIDENCE` | no cue for the declared class in the value; **WARN** when the cue appears only in the quote |
   | `NOT_A_GENERIC_REFERENCE` | the value names an election only (election word + year/filler) |
   | `REPORTED_VIA_MATCHES_ACTIVITY` | `reported_via` names no recorded activity; **WARN** when a reporting activity exists but the anchor does not link it |

   A `FAIL` rejects the anchor: it moves to `rejected_unsupported` with the failing codes, the
   status becomes `UNRESOLVED`, and the diagnostic `C4_ANCHOR_REJECTED` names every code.
   A `WARN` keeps the anchor and records what a reviewer should read.
3. **Date demotion** (the row is kept, its kind changes, `demoted_from` records the original):
   a statement cue in the date's quote → `STATEMENT_DATE`; a court-proceeding cue →
   `HEARING_DATE`; a bare election reference → `OTHER_DATE`; a date under a
   `PROPOSED_ELECTORAL_ACTION` anchor → `OTHER_DATE`. Diagnostics:
   `C4_STATEMENT_DATE_AS_INCIDENT`, `C4_HEARING_DATE_AS_INCIDENT`,
   `C4_GENERIC_REFERENCE_DATE`, `C4_PROPOSED_ACTION_INCIDENT_DATE`.
4. **Role demotion**: under a `PROPOSED_ELECTORAL_ACTION` anchor an `INCIDENT_LOCATION` becomes
   `AFFECTED_LOCATION` (`role_demoted_from` recorded, diagnostic
   `C4_PROPOSED_ACTION_INCIDENT_LOCATION`). A proposed action affects a place; it does not
   happen there. `normalise()` therefore yields `location: None` for such a post.
5. **Status contradictions** are reported, never trusted: `ANCHORED` with a null anchor
   becomes `NO_QUALIFYING_SUBSTANTIVE_EVENT`, and an anchor given with
   `NO_QUALIFYING_SUBSTANTIVE_EVENT` keeps the anchor and records
   `C4_ANCHOR_STATUS_CONTRADICTION`.
6. An electorally irrelevant post still moves its places, dates and anchor to
   `rejected_unsupported` and anchors nothing (C3 parity).

**What this cannot do.** These are cue-based guards against failures already seen. They cannot
judge whether an anchor is semantically right, cannot understand a sentence that uses no cue,
and cannot decide whether an alleged act occurred. An ambiguous post is reported as
`UNRESOLVED` with its codes; that is the honest outcome, not a verdict. A longer anchor is not
more valid than a short one: the communication, generic-reference and class checks decide, and
the regression proves the old length floor accepts the wrong anchor at 29 characters while a
correct 10-character anchor was refused.

## 5. Offline regression results

Twelve synthetic fixtures (`c4_event_anchor_regression_20261225.json`,
`evidence_status: SYNTHETIC_FIXTURE_NOT_ACCURACY_EVIDENCE`), all with posts and hand-written
answers; no provider is called.

| Case | Boundary it tests | Result |
| --- | --- | --- |
| EA-01 | Press conference reporting a potential action (V4-01's shape) | anchor `PROPOSED_ELECTORAL_ACTION`, press date `STATEMENT_DATE`, no incident date |
| EA-02 | Ordinary Bawaslu coordination meeting | anchor `FORMAL_ELECTORAL_ADMIN_EVENT`, no incident geography or date |
| EA-03 | Voter-list determination in a plenary | anchor is the determination, the plenary stays an activity |
| EA-04 | General political criticism | null anchor, `NO_QUALIFYING_SUBSTANTIVE_EVENT` |
| EA-05 | Future election reference (`Pemilu 2029`) | null anchor, year typed `OTHER_DATE`, never an incident date |
| EA-06 | Court hearing reporting earlier conduct | anchor `REPORTED_ALLEGED_CONDUCT`; conduct `INCIDENT_DATE`, hearing `HEARING_DATE` |
| EA-07 | Potential action claimed as an incident | `INCIDENT_LOCATION` → `AFFECTED_LOCATION`, `INCIDENT_DATE` → `STATEMENT_DATE`, both diagnosed |
| EA-08 | Press conference offered as the anchor | anchor refused (`NOT_A_COMMUNICATION_ACTIVITY`), status `UNRESOLVED` |
| EA-09 | Named electoral event (a debate) | anchor `NAMED_ELECTORAL_EVENT_REFERENCE`, not treated as a generic reference |
| EA-10 | Court finding | anchor is the conduct it ruled on; ruling date is the proceeding date |
| EA-11 | Class the evidence does not support | anchor refused (`CLASS_SUPPORTED_BY_EVIDENCE`), status `UNRESOLVED` |
| EA-12 | Publication announcement | null anchor, release date `PUBLICATION_DATE` |

Additional unit checks in the same suite: the communication check refuses a short and a long
reporting anchor alike; `Pemilu 2029` fails the generic-reference check while a named debate
passes; `reported_via` must name a recorded activity; a class cue only in the quote is a
warning, not a rejection; the C4 anchor row accepts a 10-character anchor that C3's frozen
floor refuses; status contradictions are reported; the out-of-scope path anchors nothing;
`phase2_plan` is `null` and `phase2_enabled` is `false`.

Runs: `tests/test_c4_contract_20261225.py` → **130 passed**;
`tests/test_c4_canary_20261225.py` → **6 passed**;
`tests/test_v5_ground_truth_freeze_20261225.py` → **11 passed**.

**These are development regressions, not independent model-accuracy evidence.** The answers
are fixtures written by hand, so a pass says the contract and the checks behave as specified.

## 6. Evidence that C3 geography did not regress

C4 imports C3's roles and the same resolver, and changes none of them:

* The C4 schema carries the same six roles, asserted equal to `c3.ROLE_ORDER`
  (`INCIDENT_LOCATION`, `AFFECTED_LOCATION`, `ACTIVITY_LOCATION`, `INSTITUTIONAL_JURISDICTION`,
  `MENTION_ONLY`, `PUBLISHER`).
* For **every one of the twelve fixtures**, the C4 answer's `geography.provinces`
  (code + `EXPLICIT`/`REGISTRY_DERIVED` basis), `unknown_locations`, `multi_province` and
  `post_provinces` are asserted equal to `assessment_context_c3_20261225.attribute_geography`
  run on the same rows and post. The only geographic difference C4 can introduce is the
  documented proposed-action role demotion, which moves a place from the incident bucket to
  the affected bucket and never changes its province or attribution basis.
* Direct checks: several provinces are preserved together (`33` and `51`) with an unresolved
  place kept as UNKNOWN; an explicit province is never reported as registry-derived.
* `geo.RESOLVER_VERSION` is still `BAWASLU_GEO_RESOLVER_20261225_1`; the C3 suite, the C3
  integration suite, the C3 geography suite and the C3 anchor-regression suite all still pass
  unchanged. The eight C4/C3/V5 suites together: **272 passed** (147 new, 125 existing).

Branch note, measured: the full backend suite reports `4965 passed, 8 failed, 15 errors`. The
eight failures (Dania PDF/BPS extraction, Gate-1 compact workbench, inbox routing and queue
pagination) and the fifteen PostgreSQL-activation errors reproduce on the pristine branch HEAD
with this milestone's files stashed, so they are not caused by C4; they are recorded here
rather than fixed inside an offline revision.

## 7. V5 human labelling progress

Unchanged selection, now with an explicit split and a freeze gate:

* 150 posts, strata `PROVINCE_EXPLICIT` 35, `REGENCY_RESOLUTION` 40, `MULTI_OR_AMBIGUOUS` 25,
  `ROLE_COVERAGE` 30, `NO_GEOGRAPHY_OR_OUT_OF_SCOPE` 20.
* `v5.split()` → **30 calibration / 120 holdout**, deterministic, disjoint, and together the
  whole dataset (`preserved: true`). The holdout is never discussed in the calibration round.
* `v5.ALL_REVIEW_FIELDS` keeps geography first (`explicit_geographic_mentions`,
  `registry_derived_province`, `kabupaten_kota`, `geographic_roles`,
  `incident_vs_affected_geography`, `unknown_outcome`) and adds the secondary labels
  (`relevance`, `event_anchor_class`, `event_anchor_value`, `violation_screening`).
* `record_review(..., basis="HUMAN_INDEPENDENT")` records the reviewer's own attestation.
  `confirmation_problems()` refuses a review that is not attested, a field only one reviewer
  filled, and any open disagreement without an adjudication. `freeze_ground_truth()` refuses
  everything short of that and writes a versioned block
  (`AI_TEST_SET_V5_GROUND_TRUTH_20261225_1`) with the two reviewers' basis, the 30/120 split
  and the frozen timestamp. `validate_dataset()` refuses an `expected` value that is not the
  confirmed reviewer value, so a frozen set cannot be edited afterwards.
* **A model proposal is never a confirmation**: `proposed_expected.geography` stays a
  proposal, and the freeze reads only reviewer labels and adjudications.

Current state, measured: `status: PROPOSED_AWAITING_DEVELOPER_CONFIRMATION`, 150 posts
`PENDING`, 0 developer confirmations, 0 reviewers recorded, 0 disagreements, 0 adjudications,
`ground_truth: NOT_FROZEN`, `ready_to_run: false`. The gate reports one blocking row per post
(`awaiting reviewer A, B`). No human labels exist yet, so nothing can be frozen and no paid
evaluation may be scored. One authorised developer confirmation now settles a post; a second
independent review is required only for a post explicitly flagged as materially ambiguous.

## 8. Prepared one-request canary

`backend/scripts/c4_canary.py` is prepared and **has not been run with authorisation**:

* one request, `max_attempts=1`, no repair re-ask, no seed retry, no mode fallback, strict
  schema forced, Phase 2 disabled;
* the post must come from the V5 **calibration** subset; a holdout key is refused
  (`HOLDOUT_POST`) before anything else;
* the post must carry a **frozen human ground truth** (one authorised developer confirmation,
  or two independent reviewers for a materially ambiguous post). Without it the script prints
  `BLOCKED_GROUND_TRUTH_NOT_CONFIRMED` and sends nothing;
* the preflight guard aborts on any identifier drift; the paid call joins the existing daily
  and lifetime ceilings and the durable usage history under
  `BAWASLU_AI_TEST_SET_V5_C4_CANARY`;
* the comparison it will report is deterministic: provinces, geographic roles, anchor class,
  unknown outcome and relevance, each `MATCH` / `MISMATCH` / `NO_GROUND_TRUTH`.

Observed now, inside the API container:

```
python scripts/c4_canary.py                      -> NO_POST_SELECTED (exit 2)
python scripts/c4_canary.py --key V5-079         -> BLOCKED_GROUND_TRUTH_NOT_CONFIRMED (exit 2)
python scripts/c4_canary.py --key V5-001         -> HOLDOUT_POST (exit 2)
plan: split 30/120 preserved, identifier drift {}, preflight problems []
```

`V5-079` is the first calibration post (`MULTI_OR_AMBIGUOUS`, 1,896 characters). It is the
prepared canary candidate; it becomes sendable only after its ground truth is confirmed and
frozen, and only with `--authorize-paid-request`.

## 9. Remaining design and compatibility concerns

1. **Cue-based class support is a guard, not understanding.** `CLASS_SUPPORTED_BY_EVIDENCE`
   will reject a correctly classed anchor whose wording uses no listed cue, and will accept a
   wrongly classed one whose wording happens to contain one. The rejection is reported as
   `UNRESOLVED` rather than guessed, but the class vocabulary may need more cues after the
   first reviewed canary.
2. **`reported_via` is only checked for existence.** The validator confirms the mention is a
   recorded activity; it cannot confirm the activity actually carried that matter.
3. **The proposed-action demotion is class-driven.** A post that reports both a proposed remedy
   and a genuine separate incident should anchor `REPORTED_ALLEGED_CONDUCT`; if the model
   anchors the proposal instead, the incident place and date are demoted (kept, but no longer
   incident evidence). The diagnostic makes this visible; the prompt states the preference.
4. **`STATEMENT_DATE` is new in C4.** Any reader of C3 dates that switches to C4 must accept the
   sixth kind. `ai_test_set_v1._first_incident_date` reads only `INCIDENT_DATE` and is
   unaffected, but the C4 path is not routed through the pipeline, so nothing else reads it yet.
5. **C4 is not wired into `ai_test_set_v1` routing.** Selecting it for an operational run, a
   benchmark or a comparison needs its own versioned decision; today only the canary script and
   the tests execute it.
6. **Semantic correctness is still unmeasured.** Nothing in this milestone says whether C4
   extracts better than C3: no paid request was made, and the fixtures are synthetic.
7. **The V5 holdout is untouched by construction.** Any future change to the split, the fields
   or the strata invalidates the frozen version and needs a new one.
