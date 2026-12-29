# C4 unified assessment — milestone completion and end-to-end verification (20261229)

This round closes the unified AI Assessment milestone on `feat/dev1-intelligence-engine`. It
adds no provider request, changes no prompt, wire schema, cache identity, frozen reference or
historical record, and touches no Human Review module.

**The runtime wiring the milestone asked for was already present** in
`assessment_candidate_involvement_20261229.py`, `assessment_unified_c4_20261229.py`,
`assessment_outcome_c4_20261229.py`, `assessment_review_c4_20261229.py`,
`assessment_phase2_plan_c4_20261229.py` and `scripts/c4_unified_assessment.py`. What was
missing was proof on **real post text** that the wiring produces nonempty candidate and
category output, and two complete example records. That is what this round adds:

| File | Change |
| --- | --- |
| `backend/tests/fixtures/c4_real_text_candidate_fixtures_20261229.json` | New. Real committed post text + authored C4 answers + controlled registry fixture |
| `backend/tests/test_c4_unified_real_text_candidates_20261229.py` | New. 10 tests driving real text through the production runner |
| `docs/architecture/samples/c4-example-a-real-v5-125-20261229.json` | New. Example A record, produced by the standalone runner |
| `docs/architecture/samples/c4-example-b-real-v5-043-20261229.json` | New. Example B record, produced by the standalone runner |
| `docs/architecture/C4-UNIFIED-MILESTONE-COMPLETION-20261229.md` | This report |

No application source file was modified.

## 1. Pipeline execution path

One call, traced through the code that runs (`assessment_layer1_c4_20261225.run`):

1. **Prompt assembly** — `build_messages` composes `SYSTEM_PROMPT` plus a user payload carrying
   the `contract: PHASE1_CONTEXT_20261225_C4` line, the twelve criteria, the 24 named violation
   types plus `V99`, and the anchor/role/date notes.
2. **Provider call** — `send(messages)`. Offline this is the replay sender
   (`assessment_c4_replay_20261229.replay_sender`), which refuses any message set that is not
   the real prompt, so a fixture answer can never be attributed to a prompt that was not
   assembled.
3. **Wire validation** — `validate_phase1_c4` checks every criterion state, every screening
   letter and every supporting quote against the source text, and fills the `answers`
   out-parameter the unified record needs for evidence.
4. **Deterministic corrections** — `assessment_context_c4_20261225` normalises dates, resolves
   geography against the bundled administrative registry and validates the event anchor.
5. **Candidate block** — `assessment_candidate_involvement_20261229.candidate_block` resolves
   registry identities (`CandidateResolver`) and derives involvement roles from the answer's own
   validated evidence plus the clause the name appears in.
6. **Assembly** — `assessment_unified_c4_20261229.assemble` builds `relevance_block`
   (12 criteria + evidence kind), `screening_block` (fold + per-type evidence and claim status),
   `claim_status`, `missing_information`, `review_block` (HR01–HR03), `plan` (P201–P204) and
   `outcome_block`, then `validate_unified` refuses any placeholder.
7. **Attachment** — the runner returns the record as `out["unified"]` beside the unchanged C4
   layer output; `assess_or_fail` records a technical failure instead of losing a post.

The standalone runner `scripts/c4_unified_assessment.py` calls `unified.assess` for the same
assembly without the runner wrapper; both paths were exercised this round.

## 2. Component status

| Component | Status | Evidence |
| --- | --- | --- |
| **A. Phase 1 — face value** | Implemented | 12 criteria with individual state, verbatim quote, reason and evidence kind (`EXPLICIT`, `ALLEGATION`, `OPINION`, `BACKGROUND`, `INSUFFICIENT`, `ABSENT`); overall label by the OR rule. Real post V5-125: ER01/ER03/ER04/BR01 with quotes; V5-043 recorded answer: RELEVANT on its own excerpt |
| **B. Geographic identification** | Implemented | Province + kabupaten/kota, six roles, multiple locations, registry provenance and unresolved mentions. V5-125 → DKI Jakarta (`INSTITUTIONAL_JURISDICTION`, `ACTIVITY_LOCATION`); V5-104 → `Jakarta Pusat` = `31.71` under DKI Jakarta; V5-043 → Central Java; V5-103 (recorded) → Bulukumba `73.02` under South Sulawesi |
| **C. Candidate identification and involvement** | Implemented deterministically; **model actor extraction NOT implemented** | Real text V5-125 → `Gibran Rakabuming Raka` `MATCHED`, `SUBJECT_OF_ALLEGATION`, method `REGISTRY_ALIAS`; V5-104 with the approved alias → `MATCHED` with `SUBJECT_OF_ALLEGATION`, `SUBJECT_OF_CRITICISM`, `SUBJECT_OF_DISCUSSION`; without the alias the same post stays `UNIDENTIFIED` with a stated basis. Roles never assume responsibility from a mention (`roles_are_model_asserted: false`, `involvement_legally_verified: false`) |
| **D. Potential-violation screening** | Implemented | 24 named types + `V99`; `POSSIBLE` / `NEEDS_CONTEXT` / `NONE`; multiple categories; exact excerpts with claim status. V5-125 → `POSSIBLE` V01 + V24; V5-104 → `NEEDS_CONTEXT`; V5-043 → `NONE`; recorded V5-096 → `POSSIBLE` V10 as a reported finding. `violation_established: false` and `legal_classification: NOT_APPLICABLE` on every record |
| **Phase 2 planning** | Implemented | P201–P204 each answer the five required questions; `ELIGIBLE` / `DEFERRED` / `SKIPPED`; `execution_allowed: false`, `provider_calls_executed: 0`, `phase1_repeat: false`, `second_ai_verifier: false` |
| **HR01–HR03** | Implemented | HR01 from material conflicts (scope contradiction, irreconcilable identity, unsupported record, registry inconsistency); HR02 only with a supplied authorization, otherwise `PENDING_AUTHORIZATION`; HR03 only for essential gaps inside that authorized matter; technical failures and noncritical gaps never raise a reason |
| **Persistence / officer route** | Not implemented (out of scope) | The record is returned to the caller only. No table, endpoint or UI serves it, and the Human Review module is neither imported nor written |

## 3. What the existing C4 contract can and cannot supply

1. **Already present and correctly processed** — the twelve relevance criteria with quotes, the
   four screening questions per type, the `others` block, the typed event anchor, the six-role
   geography, dates, activities and rejected-unsupported records.
2. **Recoverable by safe deterministic lookup** — candidate identity (officer-approved registry
   names, aliases, ballot references), involvement roles (clause-scoped cues tied to the
   answer's own evidence), province/kabupaten resolution, the screening fold, outcome, review
   recommendation and the Phase 2 plan.
3. **Requires a successor model field** — free-form actor extraction for people who are not in
   the registry, and a per-type statement of whether the model read conduct as an allegation or
   a finding. `assessment_c5_contract_20261229.py` defines that successor
   (`PHASE1_CONTEXT_20261229_C5`, adapter `C5_TO_C4_ADAPTER_20261229_1`) with `actors`,
   `type_claims` and `confidence`; it is a backwards-compatible adapter only. **No C5 provider
   call has been made, so AI actor identification is NOT YET LIVE-VERIFIED.**

## 4. Scenario coverage

The 13 scenarios the milestone lists are covered by the 22-case synthetic corpus
(`tests/fixtures/c4_unified_pipeline_fixtures_20261229.json`), by the recorded real-post replays
and by the new real-text cases:

| Required scenario | Covering case |
| --- | --- |
| One candidate, incident location, money-politics allegation | PL-03, PL-11 |
| Two candidates, different involvement roles | PL-04 |
| Candidate mentioned without wrongdoing | PL-01, RT-02 |
| Nickname resolved by registry | PL-05, RT-02 (approved alias) |
| Ambiguous nickname unresolved | PL-06 |
| Electoral post with no violation | PL-01, PL-13, V5-043 (recorded) |
| Non-electoral post | PL-02 |
| Several geographic roles | PL-10, RT-01 |
| Unspecified allegation needing context | PL-12, RT-02 |
| Formal administrative announcement | PL-14, V5-043 (recorded) |
| Reported official finding, attribution preserved | PL-15, V5-096 (recorded) |
| Critical missing information justifies authorized review | PL-16, RT-01 with authorization |
| Noncritical missing information, no review | PL-18 |

## 5. The two example records

Both were produced by the standalone runner, not assembled by hand:

```
cd backend
python -m scripts.c4_unified_assessment /tmp/example_a_input.json > \
  ../docs/architecture/samples/c4-example-a-real-v5-125-20261229.json
python -m scripts.c4_unified_assessment /tmp/example_b_input.json > \
  ../docs/architecture/samples/c4-example-b-real-v5-043-20261229.json
```

### Example A — `c4-example-a-real-v5-125-20261229.json`

Post: the committed dataset's V5-125 (real election-dispute report, 1566 chars). Answer:
authored for this test (`AUTHORED_FOR_TEST_NOT_PROVIDER_OUTPUT`). Registry: the recorded
officer-approved snapshot.

| Field | Value | Produced by |
| --- | --- | --- |
| Relevance | `RELEVANT` (ER01, ER03, ER04, BR01) with quotes | Deterministic reading of the answer |
| Candidate | `Gibran Rakabuming Raka`, `MATCHED`, id 3 | Deterministic registry match |
| Involvement | `SUBJECT_OF_ALLEGATION` + `MENTIONED`, quotes from the post | Deterministic cue + clause scoping |
| Geography | DKI Jakarta — `INSTITUTIONAL_JURISDICTION`, `ACTIVITY_LOCATION` | Deterministic registry resolution |
| Screening | `POSSIBLE` V01, V24 with excerpts | Model interpretation, folded deterministically |
| Claim status | `REPORTED_ALLEGATION`, `independently_verified: false` | Deterministic classification of the excerpt |
| Uncertainty | essential gap `event.dates`; `unknowns` list | Deterministic |
| Phase 2 | `ELIGIBLE` P203, target `screening.types.V01/V24`, deferred P202 | Deterministic plan |
| Human Review | `HR02` + `HR03` for matter `MATTER-OFFLINE-EXAMPLE-A` | Deterministic, from the supplied authorization |
| Outcome | `SUPPORTED`; `publication_allowed: false` | Deterministic |

### Example B — `c4-example-b-real-v5-043-20261229.json`

Post: V5-043 (real Bawaslu training announcement). Answer: the **recorded paid provider output**
for that post. Registry: the same snapshot.

| Field | Value | Produced by |
| --- | --- | --- |
| Relevance | `RELEVANT` | Model interpretation, validated deterministically |
| Screening | `NONE`, no possible type, `no_category_reason` recorded | Deterministic fold over the answer |
| Candidate | `NO_CANDIDATE` with its basis (no registered person named) | Deterministic |
| Geography | Central Java — `INSTITUTIONAL_JURISDICTION` | Deterministic resolution |
| Human Review | none; no pending authorization | Deterministic |
| Phase 2 | `SKIPPED` — nothing to continue | Deterministic plan |
| Outcome | `SUPPORTED`; `publication_allowed: false` | Deterministic |

## 6. Verification

| Check | Result |
| --- | --- |
| New real-text tests | 10 passed |
| Focused C4 suite (16 files: contract, corrections, geography, dateline, conduct class, dates, reference limits, calibration, comparison, canary, unified, pipeline, real posts, real text) | 672 passed |
| Full backend regression (`python -m pytest tests -q`) | 5566 passed, 9 skipped, 8 failed, 15 errors — the same pre-existing failures as before this round |

The 8 failures and 15 errors are unrelated to assessment and predate this round: three DANIA
PDF tests need `poppler-utils` in the image, five Gate 1 / Inbox tests assert copy strings in
untouched frontend components, and the fifteen `test_dev1_postgres_activation` errors need
`BAWASLU_TEST_DATABASE_URL` to point at a disposable Postgres. No C4, unified-assessment or
candidate test fails.

## 7. Remaining limitations

- **No model actor block.** Unregistered people are not extracted; every block records
  `unregistered_person_extraction: NOT_IMPLEMENTED`. The C5 successor exists as an adapter only.
- **Involvement roles are cue-based.** An unfamiliar synonym loses a role rather than inventing
  one; the vocabulary is narrow on purpose and unmeasured against a paid run.
- **Claim status is cue-based.** `REPORTED_FINDING` and `REPORTED_ALLEGATION` come from the
  excerpt's own wording, not from a model statement about the statement type.
- **`V99` evidence** comes from the `others` block, whose per-type quote the frozen validator
  does not retain; the row says `evidence_source: OTHERS_BLOCK` instead of showing an empty field.
- **No officer-facing surface.** Unified records are not persisted or served; wiring them to
  Human Review remains a separate, unauthorized change.
- **Accuracy unmeasured.** Every result here is pipeline connectivity and representational
  correctness on real input, not model accuracy, and not a benchmark.

## 8. What remains before standalone AI Assessment is complete

1. A governance decision to authorize the C5 successor contract, then a paid run to populate
   `actors` and `type_claims` and measure them (out of scope here: no provider requests).
2. Persistence and an officer-facing review surface for the unified record.
3. A Human Review integration decision; the module is untouched by design.
4. An evaluation of the cue vocabularies against labelled posts, which needs held-out labels the
   repository does not currently hold.
