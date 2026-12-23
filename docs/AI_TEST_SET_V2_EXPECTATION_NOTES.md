# AI Test Set V2 — expectation notes

Read together with `backend/app/ai_test_set_v2_dataset.json` (the five posts) and
the durable expectations in `/data/uploads/history/ai_test_set_expectations.jsonl`
(the same values the test-set page shows under Administration > AI Assessment QA).

## V2-01 — a cited law is not a legal conclusion

The post cites Undang-Undang Pemilu Nomor 7 Tahun 2017. The confirmed expectation
`legal: NONE` means the harness recorded no legal conclusion: the dimension is
derived from `legal_status = NOT_ASSESSED` and `publication_allowed = false`. It
does not ask the answer to omit the statute, and the harness has no dimension that
asserts on a cited statute — the citation can only survive in `summary_en` /
`summary_id` or in a support reason.

Check during the next round: read the V2-01 summary and confirm that UU 7/2017 is
retained while the violation stays an allegation attributed to Bawaslu Pamekasan.
A dropped citation is a summary-quality defect, not an expectation mismatch, and
does not change the confirmed expectation.

## V2-03 — `incident: ASSERTED` is not proof of a violation

The harness derives `incident` as ASSERTED when the answer carries any possible
violation type, an `incident_date` or an `event_anchor`. V2-03 states a dated
event ("pemungutan suara 14 Februari 2024"), so ASSERTED follows the rule even
though the post is a statistical/institutional summary that alleges nothing.

Read `incident: ASSERTED` as "the post anchors a concrete electoral event", never
as "a violation occurred". The violation dimension carries that judgement, and
V2-03 expects `violation: NONE | NEEDS_CONTEXT`.

Semantic refinement (incident = an alleged act rather than any event anchor) is
recorded here for a future contract revision. It is deliberately not applied for
the upcoming benchmark: the contract stays `LAYER1_20261223_COMPACT_2` with prompt
`LAYER1_PROMPT_20261223_4`.

## Empty-field checks (`unknown`)

The expectation key `unknown` lists the context fields that must stay **empty**:
the comparison reports a mismatch when a listed field is populated. It is not a
list of fields that must be filled in.

| Post | Fields that must stay empty |
| --- | --- |
| V2-01 | none |
| V2-02 | incident_date, event_anchor, locations, possible_types |
| V2-03 | locations, possible_types |
| V2-04 | incident_date, event_anchor, locations, possible_types |
| V2-05 | incident_date, event_anchor, locations, possible_types |

V2-03 therefore keeps its election event anchor ("pemungutan suara 14 Februari
2024"), which is allowed and expected, while a place or a violation type must not
be invented.

Checked offline with synthetic payloads through `compare()` (no AI call): the
same payload returns `unknown: MISMATCH` with `incident: ASSERTED` when
`event_anchor` is populated, and `unknown: MATCH` with `incident: NOT_ASSERTED`
when the fields are empty.

## Review status of the five expectations

All five records (V2-01 … V2-05) carry `status: CONFIRMED` in the durable history,
written through the workbench confirm endpoint. Each note reads "Baseline
re-recorded after a replica refresh; values are the confirmed proposal", so they
were re-recorded programmatically rather than reviewed line by line by a person.

They must not be described as human-reviewed until an operator has read each post
and its expected fields and confirmed it in the workbench. Confirming an
expectation never calls the AI provider.
