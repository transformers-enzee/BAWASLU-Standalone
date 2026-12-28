# C4 canary — V5-079 first live result (2026-12-28)

One authorised paid provider request, sent inside the Base44 development environment on
`feat/dev1-intelligence-engine`. No prompt, schema, validator, resolver or frozen reference
was changed. No retry was attempted, and no further paid request was made.

## Run facts

| Item | Value |
| --- | --- |
| Result | `C4_CANARY_CONFIRMED` (schema-clean, validated, one attempt) |
| Provider requests | 1 (`attempts: 1`), HTTP 200, no retry, no fallback |
| Contract / prompt | `LAYER1_20261225_COMPACT_5` / `LAYER1_PROMPT_20261225_8` |
| Wire contract / resolver | `PHASE1_CONTEXT_20261225_C4` / `BAWASLU_GEO_RESOLVER_20261225_1` |
| Anchor vocabulary / schema | `C4_EVENT_ANCHOR_20261225_1` / `STRICT_JSON_SCHEMA` |
| Duration | 20,697 ms |
| Tokens | 6,618 input, 2,438 output (9,056 total), reported by the provider |
| Cost | `NOT_REPORTED_BY_PROVIDER` — no billed amount claimed |
| Phase 2 | disabled (`phase2_plan: null`, `phase2_enabled: false`) |
| Paid-call counters | lifetime 43 → 44 of 60; daily rounds 0 → 1 of 30 |
| Durable run row | `BAWASLU_AI_TEST_SET_V5_C4_CANARY` v1, `requests_used: 1` |
| Preserved record | `/data/uploads/v5-review/c4_canary_V5-079_20261228.json` (private, 11,173 bytes) |

### Diagnostics gap (recorded, not fixed)

`BAWASLU_ASSESSMENT_DIAGNOSTICS` is off by default, so `assessment_diagnostics.record()`
returned `None` and `diagnostics_file` is null: the **complete raw JSON answer was not
persisted**. What survives is the canary record's condensed `raw_interpretation` (anchor,
locations, dates), the diagnostics list, the six anchor checks and the validated `actual`.
Enabling that switch is a configuration change, not a C4 change, and is recommended before
the next paid run.

## Field-by-field against the frozen reference (12 fields)

| # | Field | Frozen expected | Raw AI | Validated | Result |
| --- | --- | --- | --- | --- | --- |
| 1 | `explicit_geographic_mentions` | `Jawa Timur VI`, `Jakarta` | same two mentions | same two mentions | **MATCH** |
| 2 | `registry_derived_province` | 35 EXPLICIT, 31 EXPLICIT | — | `provinces` 31+35, both `EXPLICIT` | **MATCH** |
| 3 | `kabupaten_kota` | `{}` (none named) | no kabupaten mentioned | no kabupaten recorded | **MATCH** (consistent) |
| 4 | `geographic_roles` | `Jawa Timur VI` AFFECTED, `Jakarta` ACTIVITY | `Jawa Timur VI` INCIDENT, `Jakarta` ACTIVITY | unchanged | **MISMATCH** |
| 5 | `incident_vs_affected_geography` | incident `[]`, affected `[Jawa Timur VI]` | — | `event_provinces` `["35"]`, `affected_provinces` `[]` | **MISMATCH** |
| 6 | `event_anchor_class` | `REPORTED_ALLEGED_CONDUCT` | `FORMAL_ELECTORAL_ADMIN_EVENT` | `UNRESOLVED` (rejected) | **MISMATCH** |
| 7 | `event_anchor_value` | "melakukan perbuatan yang melanggar tata cara prosedur dan mekanisme …" | "KPU terbukti melakukan pelanggaran" | null | **MISMATCH** |
| 8 | `relevance` | `RELEVANT` | — | `RELEVANT` | **MATCH** |
| 9 | `violation_screening` | `POSSIBLE` | ER03 `YES` (quote not verbatim) | `POSSIBLE`; ER03 `UNDETERMINED` | **MATCH** |
| 10 | `dates` | `Rabu, 20 Maret 2024` EVENT_DATE + `Selasa` HEARING_DATE | `20 Maret 2024` EVENT_DATE only | unchanged | **MISMATCH** |
| 11 | `unknown_outcome` | provinces `[]`, unknown fields `kabupaten_kota`, `incident_location`, `incident_date` | — | `false` | **MISMATCH by flag — comparison artefact** |
| 12 | `unresolved_ambiguity` | reviewer free-text note | — | not exposed in the record | **NOT SCORED** |

Score: 5 match, 5 mismatch, 1 artefact, 1 not scored. The canary's own 8-field comparison
reported 4 `MATCH` (provinces, provinces_basis, relevance, violation_screening) and 4
`MISMATCH` (geographic_roles, event_anchor_class, unknown_outcome, dates).

`unknown_outcome` is a measurement limitation, not a model error: the canary reduces it to
"no province identified", so a post with provinces always yields `false` and cannot express
per-field unknowns. `unresolved_ambiguity` is a reviewer note the canary does not compare.

## Raw versus validated

| Dimension | Raw model answer | Deterministic correction | Final |
| --- | --- | --- | --- |
| Event anchor | `FORMAL_ELECTORAL_ADMIN_EVENT`, value "KPU terbukti melakukan pelanggaran", quote verbatim | `CLASS_SUPPORTED_BY_EVIDENCE` FAIL (no formal cue) → `C4_ANCHOR_REJECTED`; quote and class checks otherwise PASS | `UNRESOLVED`, anchor null |
| Violation screening | ER03 `YES` | `QUOTE_NOT_IN_SOURCE` → `YES_DOWNGRADED_TO_UNDETERMINED` | aggregate `POSSIBLE` unchanged |
| Geographic roles | `Jawa Timur VI` INCIDENT, `Jakarta` ACTIVITY | none | unchanged (still wrong on Jawa Timur VI) |
| Dates | one date, weekday dropped | none | unchanged (hearing date still missing) |

Net: validation removed one unsupported formal classification and one ungrounded screening
yes, and changed nothing that requires model judgement. Raw accuracy and validated accuracy
are therefore equal on fields 4, 5, 7 and 10; validation improved fields 6 and 9.

## Errors and likely root causes

1. **Geographic role (fields 4–5).** The post says the alleged inflation hit four unnamed
   kabupaten/kota in dapil Jawa Timur VI; the model placed the incident in the dapil. The
   reference treats the dapil as *affected*, with the incident's own place `UNKNOWN`. Likely
   cause: no rule separating "the district whose votes were affected" from "where the conduct
   happened" when the regencies are unnamed.
2. **Event anchor (fields 6–7).** The model anchored on Bawaslu's adjudicative sentence
   ("KPU terbukti melakukan pelanggaran"), which reads as a formal finding, instead of the
   reported allegation. The vocabulary has no "formal finding of violation" class, and the
   formal cue check correctly refused it; nothing reclassifies a rejected anchor to
   `REPORTED_ALLEGED_CONDUCT` by design.
3. **Dates (field 10).** The hearing weekday "Selasa" was not extracted as `HEARING_DATE`,
   and the event date lost its weekday prefix — extraction incompleteness plus formatting,
   not a classification error.
4. **Grounding.** No validated quote is absent from the post (`unsupported_quotes: []`); the
   one non-verbatim screening quote was caught deterministically, so evidence grounding
   behaved as designed.

## Cost

Tokens only, provider-reported. The adapter returns `cost_status: NOT_REPORTED_BY_PROVIDER`,
so no billed amount is claimed. Illustrative arithmetic at an assumed frontier rate of
$1.25 per million input and $10 per million output: 6,618 × 1.25/10⁶ + 2,438 × 10/10⁶ ≈
$0.0083 + $0.0244 ≈ **$0.033** — an assumption, not a bill.

## Readiness and next action

C4 is technically ready for further calibration: strict schema held, one request, no retry,
grounded quotes, deterministic rejection working. Semantic accuracy on this post is not yet
at reference level, with two systematic weaknesses (incident-versus-affected geography, anchor
selection) that a single post cannot separate from post-specific difficulty.

Recommended next development action, with no paid request and no change to C4 itself: enable
`BAWASLU_ASSESSMENT_DIAGNOSTICS=1` for future runs, then run the existing offline C4 anchor
fixtures and the 30-post calibration subset through the deterministic validator only, to
quantify how often the rejected-anchor path and the dapil/incident role rule fire before
proposing any rule change for approval.
