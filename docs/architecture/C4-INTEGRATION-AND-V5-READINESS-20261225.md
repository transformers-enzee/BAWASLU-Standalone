# C4 isolated integration and V5 calibration readiness

Milestone: the C4 pair is now reachable through **one dedicated execution route**, guarded by
a loaded-configuration check that aborts before a request, and prepared for a single
calibration canary on V5-079. **No paid request was sent, nothing was deployed, no
operational engine was replaced, no migration ran and Phase 2 stays disabled.** The 120-post
holdout was neither exposed nor evaluated.

## 1. Versions

| Item | Value |
| --- | --- |
| Wire contract | `PHASE1_CONTEXT_20261225_C4` |
| Contract | `LAYER1_20261225_COMPACT_5` |
| Prompt | `LAYER1_PROMPT_20261225_8` |
| Resolver | `BAWASLU_GEO_RESOLVER_20261225_1` (C3's own code) |
| Anchor vocabulary | `C4_EVENT_ANCHOR_20261225_1` |
| Cache identity | `AI_TEST_SET_C4_CACHE_20261225_1` |

C1/C2 (`LAYER1_20261223_COMPACT_2` / `LAYER1_PROMPT_20261223_5`), C3
(`LAYER1_20261225_COMPACT_4` / `LAYER1_PROMPT_20261225_7`) and the operational AI Assessment
engine are untouched.

## 2. The isolated route

New module `backend/app/ai_test_set_c4_20261225.py`:

* `enabled()` — the routing switch (`BAWASLU_LAYER1_CONTEXT_CONTRACT=C4`). Nothing in the
  operational pipeline reads it, so no HTTP or worker path can select C4 by accident.
* `preflight()` / `require_loaded_configuration()` — the guard in section 3.
* `cache_key(test, model, source)` — the identity a C4 answer is cached under. The wire
  contract, the anchor vocabulary, the resolver, the alias version and the answer's **source**
  are all in the key, so a C4 answer can never collide with a C1/C2/C3 answer and an offline
  fixture answer can never be reused as a paid provider answer.
* `selection(dataset, keys)` — calibration only; a holdout key is refused by name.
* `adapt(test)` — a V5 post in the shape the existing comparison helpers read, so the frozen
  reporting code is reused rather than duplicated.
* `anchor_report(result, raw, diagnostics)` — the anchor the model wrote beside the anchor
  that survived validation.
* `run(...)` — one C4 round over calibration posts, persisted as an `AITestSetRun` row under
  its own dataset id (`BAWASLU_AI_TEST_SET_V5_C4_OFFLINE` for fixtures,
  `BAWASLU_AI_TEST_SET_V5_C4` for a paid round).

Request assembly, strict schema, sender, validation, canonical expansion, normalization and
diagnostics are the C4 modules' own (`assessment_context_c4_20261225`,
`assessment_layer1_c4_20261225`). The route only wires them to the dataset, the cache, the
persistence row and the report.

**No HTTP surface was added.** With paid calls forbidden, the route is exercised by the
offline harness and by the canary script; exposing it in the test-set API is a separate
decision for when a paid calibration round is authorised.

## 3. Loaded-configuration safeguards

`preflight()` reads back the objects a request would actually use and names every difference
from the frozen pair:

* the prompt version and the four prompt markers (anchor, role, date, province notes) plus the
  C4 system-prompt marker and the `contract:` line;
* the contract identifier, in the plain and the strict schema's `contract` enum;
* the strict JSON Schema, through the compact module's own validator;
* the `anchor_class` enum (four anchorable classes), the `anchor_status` enum and the date
  kinds, in both schemas;
* the geographic resolver and alias versions;
* the **cache identity**, which must name the same versions the request reports and must not
  collide with a C1/C3 key for the same post.

`require_loaded_configuration()` raises `LoadedConfigurationError` listing the problems, and
`run()` calls it **before** it builds a sender, so a mismatch cannot reach a provider. The
regression tests simulate four wrong loads (a stale schema, a stale prompt, a mismatched
prompt version, a mismatched resolver, a mismatched anchor vocabulary) and assert both the
problem text and that the sender was never called.

## 4. Offline integration results

`backend/tests/test_c4_integration_20261225.py` — 36 checks, all passing:

| Area | What is checked |
| --- | --- |
| Request and schema assembly | contract line, four prompt notes, typed anchor and dates in the plain and strict schema |
| Loaded-version guard | clean load, plus five deliberately wrong loads that abort before sending |
| Canonical expansion | C4 answer → canonical object, context preserved, `DRAFT_OFFLINE_ONLY`, no plan, no permission |
| Anchor semantics | reporting activity refused; reporting activity anchors the matter it reports; named event reference; proposed action; formal administration event; general criticism; allegation stays an allegation; ambiguous anchor kept with a warning |
| Geography | C3 resolver version, role buckets, rejection never erases affected/jurisdiction rows, two provinces on the real V5 post, UNKNOWN preserved |
| Dates | statement date never an incident date, hearing vs incident, future year, the V5 post's decision date |
| Persistence and cache | identifiers and geography on the stored row, zero provider requests for a fixture round, four-way cache isolation, holdout refusal, paid round refused without frozen ground truth |
| Diagnostics | rejected anchor reported as a candidate false rejection, dropped excerpt with its code, unquoted accepted fields named |
| C1/C2/C3 stability | C3 preflight clean, C3 identifiers unchanged, the route executes only the C4 layer |

Suites run this milestone (inside the `api` container):

```
tests/test_c4_integration_20261225.py tests/test_v5_review_workflow_20261225.py
tests/test_v5_ground_truth_freeze_20261225.py tests/test_ai_test_set_v5_20261225.py
tests/test_c4_canary_20261225.py                                   -> 80 passed
tests/test_c3_integration_20261225.py tests/test_c4_contract_20261225.py
tests/test_event_anchor_regression_20261225.py tests/test_geography_c3_20261225.py
tests/test_ai_test_set_v4_20261223.py tests/test_ai_test_set_v4_review_20261224.py
tests/test_ai_test_set_v3_replay.py tests/test_ai_test_set_quality_split_20261223.py
tests/test_ai_test_set_v1.py                                       -> 320 passed
```

**These are wiring checks.** Every answer is a fixture or a hand-written wire answer; none of
them is a provider response, so a pass says the path behaves as specified and says nothing
about model accuracy.

## 5. Event-anchor semantics

Covered by the offline suite and the existing 12-fixture regression:

* A press conference, release or interview can never be the anchor (`NOT_A_COMMUNICATION_ACTIVITY`).
  The matter it reports can be, with `reported_via` naming the activity.
* A named election, stage or debate stays `NAMED_ELECTORAL_EVENT_REFERENCE` and suggests no misconduct.
* A recommendation or potential action is `PROPOSED_ELECTORAL_ACTION`; an `INCIDENT_LOCATION` row
  is demoted to `AFFECTED_LOCATION` and an `INCIDENT_DATE` to another kind, both with diagnostics,
  so the place and the date are kept and neither claims the action happened.
* A determination, plenary, count or candidate verification is `FORMAL_ELECTORAL_ADMIN_EVENT` and
  is distinguishable from a violation.
* General criticism and a future election year yield no anchor and no incident.
* Conduct a post reports, including conduct a court ruled on, stays `REPORTED_ALLEGED_CONDUCT`.
* An anchor whose class cue appears only in its quote is **kept with a warning** rather than
  discarded, so an ambiguously worded but legitimate event is not silently lost.

Raw model output stays on the result row (`raw_answer`) and in the report's `raw_quality`;
the validated answer is reported beside it. Rejected anchors are reported as **candidate false
rejections** with the failing codes, and demotions are listed apart from rejections. An
unsupported excerpt is dropped with its diagnostic code (it cannot survive the quote rules);
the accepted fields that carry no quote — `summary_en`, `summary_id`, `anchor_note` — are the
only place an unsupported claim can survive, and the report names them as `unquoted_claims`.
No evidence requirement was loosened to obtain a higher score.

## 6. Geographic intelligence

The C4 route uses C3's resolver unchanged: explicit and registry-derived provinces, the
Kabupaten/Kota hierarchy, the six roles with their separate buckets, multi-province
preservation and UNKNOWN handling. The V5-079 fixture answer resolves to provinces `31` and
`35`, both `EXPLICIT`, with Jakarta in the jurisdiction and activity buckets and Jawa Timur VI
in the affected bucket, and no event province.

The anchor checks never touch `locations`: a rejected anchor (EA-08, EA-11) leaves the
jurisdiction and activity rows and their provinces intact. A proposed action demotes a role,
it does not delete the row.

## 7. V5-079 human review status

The packet for two independent reviewers is generated **outside the repository**:

```
backend/scripts/prepare_v5_review.py --key V5-079
/data/uploads/v5-review/v5_review_packet_0_<timestamp>.json
```

Each row carries the complete original post and its source, the full agent proposal
(`proposed_expectations`, not only geography), an empty two-slot review record and a review
sheet covering: electoral relevance, event-anchor class, anchor value and evidence, incident
and violation screening, explicit and registry-derived province, Kabupaten/Kota, geographic
roles and attribution, dates, and unresolved ambiguity.

**Status: awaiting both reviewers. No label is confirmed and no ground truth is frozen.** The
existing gate requires two different people, each attesting `HUMAN_INDEPENDENT`, with every
disagreement adjudicated in a separately attributed record; the pipeline cannot fill a slot
and the agent proposal is never a confirmation. Since no calibration item is independently
confirmed yet, **the current gate does not open a canary** — this is reported as a limitation,
not bypassed. The holdout keys are neither packetised nor evaluated.

## 8. Prepared canary (not sent)

```
python scripts/c4_canary.py --key V5-079
status: BLOCKED_GROUND_TRUTH_NOT_CONFIRMED
contract LAYER1_20261225_COMPACT_5 · prompt LAYER1_PROMPT_20261225_8
context PHASE1_CONTEXT_20261225_C4 · resolver BAWASLU_GEO_RESOLVER_20261225_1
anchor vocabulary C4_EVENT_ANCHOR_20261225_1 · schema STRICT_JSON_SCHEMA
identifier_drift {} · preflight_problems [] · strict_schema_problems []
max_provider_requests 1 · retries false · fallback false · phase2_enabled false
```

The canary refuses a holdout key, refuses an unfrozen post, and joins the paid-call ceilings,
the durable history and the restricted diagnostic record when it is eventually authorised.
Execution still needs an explicit `--authorize-paid-request` **and** your separate
authorisation.

## 9. Remaining risks before the first live C4 request

Semantic:

* The anchor checks are cue lists, not an understanding of the sentence. They can reject a
  legitimate anchor (the EA-08/EA-11 shape) and can accept one whose cue happens to appear in
  a value that is not really that class. Rejections and demotions are reported so a human sees
  them, but the checks cannot certify correctness.
* `CLASS_SUPPORTED_BY_EVIDENCE` stays a warning when the cue appears only in the quote. That
  avoids a false rejection at the cost of letting a weak anchor through; it is visible in
  `anchor_checks` but not blocking.
* `REPORTED_ALLEGED_CONDUCT` covers both a live allegation and conduct a decision has already
  established. The distinction lives in the assessment's screening, not in the anchor class.
* The V5-079 fixture's `AFFECTED_LOCATION` for Jawa Timur VI is a proposal. Whether the four
  unnamed kabupaten/kota are incident geography is exactly what the two reviewers must decide.
* The canary's comparison reports `relevance` as `NO_GROUND_TRUTH`; relevance scoring needs a
  confirmed label before it can be read as a result.

Technical:

* Strict schema is environment-gated (`BAWASLU_LAYER1_STRICT_SCHEMA=1`). The canary sets it
  in-process; any other execution path must set it too, or it silently runs in object mode.
* The route has no HTTP surface yet, so a paid round can only run through the canary script
  until that is decided.
* A fixture round writes an `AITestSetRun` row with `requests_used = 0` under the offline
  dataset id; the paid ceilings read only provider requests, and the cache identity keeps the
  two apart, but the offline rows should be pruned before they are mistaken for history.

## 10. What was deliberately not done

No paid or provider request, no staging or production deployment, no operational migration, no
Phase 2 activation, no change to C1/C2/C3, no change to the operational AI Assessment engine,
no exposure or evaluation of the 120-post holdout, and no AI-proposed label marked as
human-confirmed.
