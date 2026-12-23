# Phase 1 V2 development baseline (frozen 2026-12-23)

This records the pair that closed the V2 development and regression milestone. It is
a record, not a switch: nothing here changes what the code does.

| Item | Frozen value |
| --- | --- |
| Contract | `LAYER1_20261223_COMPACT_2` |
| Prompt | `LAYER1_PROMPT_20261223_4` |
| Compact response format | the `LAYER1_20261223_COMPACT_2` wire schema, unchanged |
| Evidence validation | exact-source-excerpt check, unchanged |
| Diagnostic handling | per-post diagnostics and the malformed-letter normalisation, unchanged |
| Phase 1 assessment logic | `backend/app/assessment_layer1_20261209.py`, unchanged |

## The measurement that froze it

One controlled round on the five V2 posts, run 2026-12-23 04:21 UTC
(`BAWASLU_AI_TEST_SET_V2`, run 3):

- 5 of 5 posts assessed, zero technical failures, one provider attempt per post
- 34 of 34 asserted expectation checks matched, zero mismatch, zero invented fields
- 21,297 input tokens, 5,923 output tokens, 55.7 seconds
- Phase 2 disabled; no operational record, Human Review entry or finding created

Earlier rounds on the same five posts, for the record: `LAYER1_PROMPT_20261223_2`
assessed 2 of 5 with three failures and a V2-02 mismatch on violation, incident and
unknown; `LAYER1_PROMPT_20261223_3` with `LAYER1_20261223_COMPACT_1` assessed 4 of 5,
failing V2-01 in validation and repeating the V2-02 mismatch.

## The rule this baseline carries

Do not modify the prompt or the contract unless new evidence demonstrates a defect.
New evidence means an observed failure on a frozen post or on a V3 post whose expected
answer a developer confirmed before the round - not a preference about wording.

## Where the evidence lives

- `backend/app/ai_test_set_v2_dataset.json` - the five frozen posts and their expectations
- `/data/uploads/history/ai_test_set_runs.jsonl` on the app's data volume - every round,
  including this one, outside the repository
- `docs/AI_TEST_SET_V2_EXPECTATION_NOTES.md` - the V2-01 and V2-03 clarifications and
  the meaning of the `unknown` (must stay empty) list
