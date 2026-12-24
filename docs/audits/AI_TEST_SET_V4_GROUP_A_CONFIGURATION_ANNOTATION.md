# Audit annotation — AI test set V4, Group A configuration mismatch

Annotation ID: `AI_TEST_SET_V4_GROUP_A_CONFIG_ANNOTATION_20261224_1`
Applies to: dataset `BAWASLU_AI_TEST_SET_V4`, run version **1**, started 2026-12-24T01:40:04Z,
five posts V4-01…V4-05
Status: **APPEND-ONLY**. This file records a finding about an existing record. It does not
edit, replace or re-score that record, and later annotations must be added below the rule
rather than by changing text above it.

---

## 1. What the run was meant to measure

| Item | Intended |
|---|---|
| Contract identifier | `LAYER1_20261223_COMPACT_3` |
| Wire contract | `PHASE1_CONTEXT_20261223_C2` |
| Prompt | `LAYER1_PROMPT_20261223_6` |
| Schema | strict JSON Schema, contract enum `PHASE1_CONTEXT_20261223_C2` |
| Date rules | C2: `incident_date` is `{value, quote, about}`; an approximate date never establishes when an event happened |

## 2. What the run actually loaded and used

| Item | Actual |
|---|---|
| Contract identifier | `LAYER1_20261223_COMPACT_2` |
| Wire contract | `PHASE1_CONTEXT_20261223_C1` |
| Prompt | `LAYER1_PROMPT_20261223_5` (the C1 compact prompt; the C2 date block was absent) |
| Schema | strict JSON Schema, contract enum `PHASE1_CONTEXT_20261223_C1` |
| Validator | `validate_compact_phase1` (C1 compact), not the C2 validator |
| Recorded in the run row | `LAYER1_20261223_COMPACT_3` / `LAYER1_PROMPT_20261223_6` — **does not match what ran** |

## 3. Why the harness recorded the wrong identifiers

1. `app/assessment_layer1_20261209.py` reads its mode **once, at import**, into the module
   constants `COMPACT`, `C2`, `CONTRACT` and `PROMPT_VERSION`; `SYSTEM_PROMPT`,
   `layer1_schema()` and `build_messages()` all branch on those constants.
2. `backend/scripts/v4_c2_benchmark.py` imported `app.ai_test_set_v1` (which imports that
   module) in `main()` **before** `_prepare()` set `BAWASLU_LAYER1_CONTEXT_CONTRACT=C2`.
3. The api service already exports `BAWASLU_LAYER1_COMPACT_CONTRACT=1` and leaves the C2
   flag unset, so the constants froze at COMPACT_2 / C1 / PROMPT_5.
4. `_prepare()` validated the configuration with the env-reading **functions**
   (`_compact_enabled`, `_context_c2_enabled`, `identifiers`), which returned the C2 pair
   because the flags had just been set. The plan printed and drift-checked C2 while the
   request, the schema and the validator used C1.
5. Nothing compared the printed identifiers with the constants the layer actually froze,
   so the mismatch was recorded as if it were a match.

## 4. Evidence

| Check | Result |
|---|---|
| `contract` field inside the stored raw V4-01 answer | `PHASE1_CONTEXT_20261223_C1` |
| `validate_compact_phase1_c2(raw, source, …)` on that answer | `ValueError: Wrong compact contract` |
| `validate_compact_phase1(raw, source, …)` on that answer | accepted; diagnostics identical to the recorded ones (`QUOTE_NOT_IN_SOURCE`, `YES_DOWNGRADED_TO_UNDETERMINED`, `CONTEXT_ENTRIES_DROPPED 1`, `INCIDENT_REFERENCE_WITHOUT_CONDUCT`) |
| Fresh import of the layer with the container's default environment | `COMPACT=True C2=False CONTRACT=LAYER1_20261223_COMPACT_2 PROMPT=LAYER1_PROMPT_20261223_5` |
| `layer1_schema()` contract enum in that process | `['PHASE1_CONTEXT_20261223_C1']` |

## 5. Which historical comparisons remain valid

Valid as **C1 compact / PROMPT_5** results, and unchanged:

* the seven dimension comparisons (relevance, violation, incident, geography, evidence,
  legal, unknown) and their per-post matches and mismatches;
* the raw-versus-validated split and every validator intervention;
* evidence support, unsupported-quote and context-claim findings;
* the extraction metric `AI_TEST_SET_EXTRACTION_20261223_1` and the legal-reference metric
  `AI_TEST_SET_LEGAL_REFERENCE_20261224_1`;
* request count (5), cache hits (0), token counts, per-post durations, and the absence of
  retries, fallback and Phase 2 activity;
* the strict-schema mechanism itself (provider-enforced, never degraded) — but for the C1
  schema, not the C2 one.

## 6. Which C2 claims must be withdrawn

1. Any statement that Group A **exercised** `PHASE1_CONTEXT_20261223_C2`, `COMPACT_3` or
   `PROMPT_20261223_6`. It did not; the run row's identifiers describe the intent only.
2. Any conclusion about **C2 date behaviour**: approximate dates (month + year, year alone),
   the `about` span, `INCIDENT_DATE_DROPPED`, and "an approximate date never establishes
   when an event happened" were never applied. The V4-01 press-conference date was dropped
   by the C1 `source_date` rule (which accepts only an ISO day or `d Month yyyy`), not by C2.
3. Any conclusion about **PROMPT_6 wording** or about the C2 role/date instruction block.
4. Any comparison presented as "the frozen C2 pair scored X on Group A".

## 7. What was deliberately not changed

The stored raw answers, accepted answers, comparison, report, usage figures, timestamps and
actor of run 1 are untouched. No re-run was performed. V4 Groups B and C remain frozen and
unconfirmed.

## 8. Corrective action taken

* `v4_c2_benchmark.py` now selects the mode before importing any app module, reads the
  mode the layer actually froze (contract id, prompt version, context, schema contract
  enum, and two prompt markers) and **aborts before the database and every paid path** when
  any of them differs from the frozen pair.
* `backend/tests/test_v4_c2_benchmark_20261223.py` pins the ordering in a fresh process and
  deliberately reproduces the mismatch: it freezes C1 first, stubs the paid entry point to
  raise, and asserts the run aborts with `did not load the frozen mode` and never reaches
  that stub.
* The C3 development baseline (`PHASE1_CONTEXT_20261225_C3` / `LAYER1_20261225_COMPACT_4` /
  `LAYER1_PROMPT_20261225_7`) is versioned separately; it is not a correction of this run.

## 9. Addendum rule

Append only. A later finding gets a new section with its own date and identifier; the text
above is evidence of what was true on 2026-12-24 and is not edited afterwards.
