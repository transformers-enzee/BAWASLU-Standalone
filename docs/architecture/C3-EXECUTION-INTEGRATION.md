# C3 execution integration and offline verification

Milestone: wire the frozen C3 baseline into the AI assessment pipeline and prove it end to
end offline. **No paid request, staging deployment, production deployment or Phase 2
activation is part of this milestone.**

## 1. Versions this milestone executes

| Item | Identifier |
| --- | --- |
| Wire contract | `PHASE1_CONTEXT_20261225_C3` |
| Contract | `LAYER1_20261225_COMPACT_4` |
| Prompt | `LAYER1_PROMPT_20261225_7` |
| Resolver | `BAWASLU_GEO_RESOLVER_20261225_1` |
| Aliases | `BAWASLU_GEO_ALIASES_20261225_1` |

## 2. Integration changes

New:

- `backend/app/assessment_layer1_c3_20261225.py` — the C3 execution module. It owns the
  request assembly, the C3 wire schema (strict and non-strict), the validator dispatch
  (`validate_phase1_c3`), the canonical expansion (`expand_c3`), normalisation into the
  reconciliation shape, the provider sender and a `preflight()` guard.
- `backend/scripts/c3_canary.py` — the prepared one-request live canary (see §7).
- `backend/app/ai_test_set_v5_20261225.py` and `backend/app/ai_test_set_v5_spec_20261225.json`
  — the V5 unseen-post evaluation preparation (see §8).
- `backend/tests/test_c3_integration_20261225.py`, `backend/tests/test_ai_test_set_v5_20261225.py`.

Changed (additive, C1/C2 paths untouched):

- `backend/app/ai_test_set_v1.py` — reads the pipeline identifiers per call
  (`_identifiers()`), routes a C3 run through the C3 module, records and caches under the C3
  pair, aborts before a paid call when `c3_layer.preflight()` reports a problem, and reads
  C3 typed dates in the deterministic comparison and extraction metrics.
- `backend/app/ai_test_set_geography_20261225.py` — adds `province_coverage` to the
  aggregate report (identification coverage kept apart from precision/recall).

**C1 and C2 are unchanged.** `backend/app/assessment_layer1_20261209.py`,
`backend/app/assessment_context_c2_20261223.py` and `backend/app/assessment_contextual_phase1_20261207.py`
were not modified. The shared layer still reports
`identifiers(True, True) == (COMPACT_3, PROMPT_6)` and
`identifiers(True, False) == (COMPACT_2, PROMPT_5)`; a regression test pins both.

### Why the Group A import-order defect cannot recur

The Group A round set `BAWASLU_LAYER1_CONTEXT_CONTRACT=C2` **after** the layer module had
already frozen its mode into module constants, so the request, the schema and the validator
stayed on C1 while the run record named C2. C3 avoids that class of defect entirely:

- The C3 execution module is **unconditionally C3** — it never reads a mode switch and never
  freezes one at import. There is no flag whose timing could disagree with the loaded
  contract.
- `c3_layer.preflight()` reads the objects a request would actually use — the schema's
  contract enum, the assembled prompt (contract line, role/date/province notes, C3 system
  wording) and the resolver version — and reports every mismatch.
- `run_test_set` calls `preflight()` before the first paid call and raises if it reports a
  problem; the canary aborts before sending on any identifier drift.

## 3. Geographic intelligence output (Task 2)

The C3 `context.geography` block preserves six separate categories and never collapses them:

| Category | Field |
| --- | --- |
| Incident locations and provinces | `event_provinces` + rows with role `INCIDENT_LOCATION` |
| Affected locations and provinces | `affected_provinces` + role `AFFECTED_LOCATION` |
| Institutional jurisdictions | `jurisdiction_provinces` + role `INSTITUTIONAL_JURISDICTION` |
| Activity locations | `activity_provinces` + role `ACTIVITY_LOCATION` |
| Contextual mentions | role `MENTION_ONLY` (kept in `provinces[].roles`, in no bucket) |
| Unresolved / ambiguous | `unknown_locations`, and per-row `ambiguity` (`AMBIGUOUS_REGENCY`, `MULTIPLE_PROVINCES`) |

Rules enforced by `geography_resolution_20261225` and re-checked by the integration tests:

- **Province is the primary output.** A province is reported only when the source supports
  it: `EXPLICIT` when the quote names it, `REGISTRY_DERIVED` when a Kabupaten/Kota row in the
  registry names it, `UNKNOWN` otherwise.
- **Every attribution keeps its evidence and basis.** Each resolved location carries
  `mention`, `quote`, `basis`, `derived_from` (`ROW_LEVEL` / `POST_LEVEL`), `candidates` and
  `evidence_source` (`MENTION` / `QUOTE`).
- **Contextual geography never becomes incident geography.** Only `INCIDENT_LOCATION` fills
  `event_provinces`, and `normalise()` derives the reconciliation location from that bucket
  alone.
- **An unresolved location does not invalidate supported provinces.** Each place resolves
  independently; an unknown village is listed in `unknown_locations` while the provinces the
  post does support remain.

## 4. Date attribution review (Task 3)

**Finding: the C3 date contract already supports the distinction; no schema change is
needed.** `context.dates` is a typed list of `{value, quote, kind}` with
`kind ∈ {INCIDENT_DATE, EVENT_DATE, PUBLICATION_DATE, HEARING_DATE, OTHER_DATE}`, and the
validator derives `incident_dates` from `INCIDENT_DATE` rows only. A date attached to a
reported administrative activity (a press conference, a hearing, a publication) is
`EVENT_DATE` / `HEARING_DATE` / `PUBLICATION_DATE` and can never appear in `incident_dates`.

For V4-01 the press-conference date `20/2/2024` is classified `EVENT_DATE`; the post dates
the administrative activity, not the alleged action, so `incident_dates` is empty and the
event anchor stays `potensi untuk di lakukan …`. The system does not invent an incident date.
This is pinned by `test_a_press_conference_date_is_an_event_date_never_an_incident_date` and
`test_an_incident_date_is_kept_when_the_post_dates_the_incident`.

## 5. End-to-end offline tests (Task 4)

`backend/tests/test_c3_integration_20261225.py` covers, with recorded posts and synthetic C3
answers (never as model-accuracy evidence):

- actual loaded prompt and schema identifiers (`preflight`);
- strict structured-output schema generation (`validate_strict_schema` returns no problems);
- C3-to-canonical conversion (`expand_c3` → `validate_phase1_c3`);
- geographic registry resolution (province-first, registry-derived, multi-province, unknown);
- date parsing and attribution;
- validation of unsupported fields (extra location field, quote outside the source, date
  quote outside the source — dropped with `C3_*_REJECTED` diagnostics);
- database serialization and persistence (a C3 run persists the C3 identifiers, the raw
  answer and the derived geography);
- cache isolation across C1, C2 and C3 (`_cache_key` differs for all three pairs);
- reporting and diagnostic compatibility (`compare`, `_raw_comparison`,
  `_extraction_comparison` run on a C3 result).

The existing frozen C1/C2 regression suites also pass unchanged: `test_context_c2_20261223`,
`test_assessment_layer1_compact_20261223`, `test_assessment_layer1_compact_20261223_regression`,
`test_assessment_layer1_20261209`, `test_geography_c3_20261225`, `test_ai_test_set_v1`,
`test_v4_c2_benchmark_20261223`.

## 6. Remaining issues and limitations

- These are **integration checks**, not independent model-accuracy evidence. The answers are
  fixtures; a pass says the wiring is correct, never that the model extracts geography well.
- C3 execution is selected by `BAWASLU_LAYER1_CONTEXT_CONTRACT=C3` for the test-set engine,
  or by calling `assessment_layer1_c3_20261225` directly. The operational assessment path
  (`assessment_layer1_20261209`) still runs C1/C2 unless that path is explicitly switched; C3
  is not deployed to any operational surface by this milestone.
- The V5 dataset is a specification, not a populated set: 150 unseen posts must be curated
  and human-labelled from the collection corpus before any run.

## 7. Prepared C3 live canary (Task 5)

`backend/scripts/c3_canary.py` prepares one paid request and does not send it until
authorized:

```
docker compose ... exec -T api python scripts/c3_canary.py                       # plan only
docker compose ... exec -T api python scripts/c3_canary.py --authorize-paid-request
```

- Preflight inspects the loaded prompt, the schema contract enum, the context version and the
  resolver version; any drift aborts before sending.
- Strict JSON Schema, one request maximum, no retry, no fallback, Phase 2 disabled.
- Dedicated dataset id `BAWASLU_AI_TEST_SET_V4_C3_CANARY` for durable usage accounting.
- Preserves the restricted diagnostic record and reports tokens, duration, provider status and
  the geography summary.

**Recorded run (2026-12-24, one authorized request on V4-01, 913 characters).** Preflight
reported the loaded pair `PHASE1_CONTEXT_20261225_C3` / `LAYER1_20261225_COMPACT_4` /
`LAYER1_PROMPT_20261225_7` / `BAWASLU_GEO_RESOLVER_20261225_1`, the strict schema enum
`[PHASE1_CONTEXT_20261225_C3]`, no identifier drift and no preflight problem; the outgoing body
advertised `json_schema` with `strict: true`, `seed: 7` and `max_completion_tokens: 16000`.

Provider status 200 on the first attempt, 20.8 s, 5 691 input / 2 361 output tokens, schema
mode `STRICT_JSON_SCHEMA`. Geography: province 13 Sumatera Barat, basis `REGISTRY_DERIVED`
(the `#sumbar` hashtag did **not** upgrade it to `EXPLICIT`), `affected_provinces ["13"]`,
`event_provinces []`, no unknown locations. The three TPS came back as `AFFECTED_LOCATION`,
the Bawaslu jurisdiction as `INSTITUTIONAL_JURISDICTION`, the press-conference venue as
`ACTIVITY_LOCATION`. The date `20/2/2024` was typed `EVENT_DATE` (`2024-02-20`, precision
`DAY`), so `incident_dates` stayed empty.

Two fields were discarded by validation: the `BR05` support quote was not verbatim (it
inserted "Kabupaten") and was downgraded to `UNDETERMINED`, and the model's `event_anchor`
("jumpa pers") was rejected as too short to name an event. With no anchor, no incident date
and no possible violation, the comparison records `incident: NOT_ASSERTED` against the
expected `ASSERTED` - the one mismatch of the seven dimensions. The anchor choice itself was
the semantic miss the V4-01 review note warned about: the event is the PSU recommendation, not
the press conference that reported it.

## 8. V5 evaluation preparation (Task 6)

`ai_test_set_v5_spec_20261225.json` defines the approved 150-post dataset
(`PROPOSED_AWAITING_TWO_HUMAN_REVIEWERS`) and `scripts/build_v5_dataset.py` populates it from
the development corpus. Strata, assigned by the post's own text and disjoint:

| Stratum | Target | Case it tests |
| --- | --- | --- |
| `PROVINCE_EXPLICIT` | 35 | A province named outright: attribution must stay `EXPLICIT` |
| `REGENCY_RESOLUTION` | 40 | Kabupaten/Kota only: province must be `REGISTRY_DERIVED` |
| `MULTI_OR_AMBIGUOUS` | 25 | Two or more provinces: every one preserved, none picked |
| `ROLE_COVERAGE` | 30 | Places in two or more roles (incident / affected / activity / institutional) |
| `NO_GEOGRAPHY_OR_OUT_OF_SCOPE` | 20 | 12 electoral with no place, 8 outside electoral scope |

Selection is deterministic (stable hash of seed and post). A post is refused when its content
fingerprint matches a V1-V4 post, and when it is a near-duplicate: text normalised to
lower-case words with URLs, mentions and hashtags removed, compared at 0.90 similarity against
every V1-V4 post and every post already selected. The build records its own exclusion counts.

Review is two independent people, not one. `blank_review()` creates slots A and B;
`record_review()` fills one slot at a time and refuses the same person twice;
`_refresh_status()` compares the two label sets only after both are recorded and turns every
difference into a disagreement row keeping both values and the agent proposal;
`record_adjudication()` closes a disagreement with an attributed, separate record and never
rewrites the row. `validate_dataset()` checks structure, `review_problems()` is the paid-run
gate, and `ready_to_run()` requires both.

The report separates geographic identification coverage, province precision, province recall,
correct UNKNOWN handling, geographic-role accuracy and registry-derived attribution. A post
with no identifiable geography is counted under UNKNOWN handling and is **not** a
province-extraction failure. No V5 assessment has been run.

## 9. Decisions taken and what is still open

Settled by the owner (2026-12-24):

1. **Operational switch: not approved.** C3 does not replace C1/C2 on
   `assessment_layer1_20261209`, which stays untouched. C3 must first demonstrate strict-schema
   provider compatibility, correct parsing and normalisation, geographic attribution and
   province resolution, reliable evidence validation, and acceptable performance on
   independently labelled unseen posts.
2. **Canary: V4-01, one request, executed.** Strict schema, no retry, no fallback, Phase 2
   disabled; result recorded in section 7. A previously seen post does not count toward V5
   accuracy.
3. **V5 corpus and review.** The existing development corpus supplies the posts; two
   independent reviewers label them and every disagreement is kept.

Still open:

1. **Who reviews.** Two named reviewers must fill slots A and B; the module refuses the same
   person twice, and no run is possible until every post has both.
2. **V5 authorization.** The 150 paid assessments remain unapproved. A run needs the dataset
   gate (`ready_to_run`) to pass first.
3. **Next C3 step.** Whether to re-run a canary on an unseen post, or go straight to V5, is
   undecided - the recorded canary lost the incident assertion, so a second canary would test
   the anchor rule before any V5 spend.

The anchor diagnosis, its offline regression suite, the province attribution safety checks and
the V5 review readiness are recorded in
`docs/architecture/C3-EVENT-ANCHOR-AND-V5-READINESS-20261225.md`. That milestone changed no
contract: C3 still runs the identifiers above.
