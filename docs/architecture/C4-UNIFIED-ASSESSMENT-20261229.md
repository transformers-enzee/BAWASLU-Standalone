# C4 unified AI assessment — full functional framework implementation (20261229)

Bulk implementation of the standalone BAWASLU AI Assessment pipeline on
`feat/dev1-intelligence-engine`. The single-layer architecture, the C4 wire contract, the
prompt, the cache identity and every frozen reference are unchanged: the new capability is a
deterministic, versioned layer that reads one validated C4 answer and produces one unified
record.

No paid provider request was made, no frozen reference was edited, no holdout post was used,
no Human Review module was touched, and nothing is deployed.

## 1. Before and after, per framework area

| Area | Before | After |
|---|---|---|
| A. Phase 1 face-value relevance (ER01–ER06, BR01–BR06) | Implemented: twelve criteria, verbatim quote each, three-state OR classification, tolerant downgrade of an unsupported YES | **Reused unchanged**, plus a per-criterion evidence kind (EXPLICIT / ALLEGATION / OPINION / BACKGROUND / INSUFFICIENT / ABSENT) in the unified record |
| B. Geographic identification | Implemented: province and kabupaten/kota, six roles, explicit vs registry-derived provenance, ambiguity, multiple provinces | **Reused unchanged**, plus a per-post registry hint that explains an unresolved mention whose registry row carries the other type (Bulukumba) without inventing a mapping |
| C. Candidate identification and involvement | `CandidateResolver` existed with identity statuses and a role vocabulary, wired into the v13 pipeline only. C4 wrote `candidates: []`; the C3 "C4 actor block" was reserved and never built | **Implemented**: candidate block with registry identity, aliases and nicknames, ambiguity, multiple candidates, and seven evidence-gated involvement roles |
| D. Potential-violation screening | Implemented: 24 named types × four screening questions, V99 catch-all, five per-type states, POSSIBLE/NEEDS_CONTEXT/NONE fold that ran only in scripts | **Wired into the record**, and extended by a versioned successor fold so a type the answer marked NEEDS_CONTEXT is not read as "no evidence of a violation" |
| E. Evidence, confidence, uncertainty, review | Quote validation and states existed; there was **no** confidence field and **no** HR01–HR03 taxonomy anywhere in the repository | **Implemented**: claim status (allegation / reported finding / reported event, never verified), an `unknowns` list naming every unsettled field, and standalone HR01/HR02/HR03 recommendations |

Audit detail that shaped the work:

* Relevance is asked for all twelve criteria on every post by
  `assessment_layer1_c4_20261225.build_messages`; `classify_relevance`
  (`assessment_methodology_20261207.py`) is the single OR rule. A YES whose quote cannot be
  located is downgraded to UNDETERMINED by the tolerant path every operational caller uses.
* Geography resolves through `geography_resolution_20261225.py` against `regions.json`
  (38 provinces, 514 regencies) plus `geography_aliases_20261225.json`.
* `screen_status` (`assessment_phase1_contract_20261207.py`) produces five per-type states;
  `derive` (`c4_screening_derivation_20261228.py`) folds them to three.
* No dapil entity, no confidence field, no review-reason taxonomy existed.

## 2. Files changed

New:

* `backend/app/assessment_candidate_involvement_20261229.py` — the candidate block.
* `backend/app/assessment_unified_c4_20261229.py` — the unified record, evidence kinds, the
  successor screening fold, claim status, review recommendations, validators.
* `backend/scripts/c4_unified_assessment.py` — offline end-to-end CLI.
* `backend/tests/fixtures/c4_unified_fixtures_20261229.json` — 15 synthetic cases.
* `backend/tests/test_c4_unified_assessment_20261229.py` — 32 tests.

Modified (one file, additive):

* `backend/app/assessment_context_c4_20261225.py` — `validate_phase1_c4` takes an optional
  `answers` out-parameter and fills it with the twelve validated criterion answers. The
  returned record is byte-for-byte the same shape; the parameter exists because the assessment
  block keeps criterion *states* only, and the unified record must show the evidence.

Untouched, verified by `git diff --stat`: the prompt (`LAYER1_PROMPT_20261225_10`), the wire
contract (`PHASE1_CONTEXT_20261225_C4`), the cache identity
(`AI_TEST_SET_C4_CACHE_20261228_4`), `c4_screening_derivation_20261228.py`, the calibration
module, the canary script and every frozen reference.

## 3. New components

* `candidate_block(source, result, candidate_rows=..., stream=..., channel=...)` — identity
  through `CandidateResolver`; roles through `involvement_roles`.
* `involvement_roles(mention, source, result)` — roles from the clause that names the person,
  gated on the answer's own evidence.
* `evidence_kind(state, quote)`, `claim_status(context)`, `fold_screening(assessment)`,
  `review_block(...)`, `unknowns(...)`, `registry_hint(mention)`.
* `assemble(result, source, candidates=..., answers=...)` and
  `assess(source, parsed, candidate_rows=..., ...)` — the pipeline entry.
* `validate_unified(record)` and `validate_candidate_block(block)` — refuse placeholders.

## 4. Version identifiers

| Identifier | Value |
|---|---|
| Unified record contract | `C4_UNIFIED_ASSESSMENT_20261229_1` |
| Candidate involvement | `C4_CANDIDATE_INVOLVEMENT_20261229_1` (`BAWASLU_CANDIDATE_INVOLVEMENT_C4_20261229_1`) |
| Criterion evidence kinds | `C4_EVIDENCE_KIND_20261229_1` |
| Screening fold (successor) | `C4_SCREENING_DERIVATION_20261229_2` |
| Screening fold (base, unchanged) | `C4_SCREENING_DERIVATION_20261228_1` |
| Review recommendations | `C4_REVIEW_RECOMMENDATION_20261229_1` |
| C4 wire contract (unchanged) | `PHASE1_CONTEXT_20261225_C4` |
| C4 prompt (unchanged) | `LAYER1_PROMPT_20261225_10` |

The unified record is additive: a stored C4 answer keeps its own contract, and
`record["versions"]["c4_wire"]` names it. Nothing is re-keyed, so a historical run, preflight
or benchmark cannot be read as a new-identity answer.

## 5. End-to-end walkthrough

From `backend`, inside the API container:

```bash
python -m scripts.c4_unified_assessment /tmp/unified_input.json --summary
python -m scripts.c4_unified_assessment /tmp/unified_input.json      # the whole record
```

`/tmp/unified_input.json` is `{"post": "...", "answer": {...C4 wire answer...},
"candidates": [...], "stream": "SOCIAL_LISTENING"}`. The path is:

1. `validate_phase1_c4` — expand the wire answer, validate the twelve criteria and 24 screening
   types against the source, reject unsupported quotes, derive geography, run the anchor and
   geographic-role checks.
2. `candidate_block` — resolve registry mentions, then derive involvement from the validated
   activity rows, anchor and screening evidence.
3. `assemble` — relevance with evidence kinds, event and claim status, geography, screening
   fold, review recommendations, unknowns, versions.
4. `validate_unified` — refuse a YES without a source excerpt, a possible type without evidence,
   an unexplained review reason, or a record that claims publication or a finding.

No provider is called and nothing is persisted.

## 6. Example output (UF-10, synthetic)

Post: *"Dalam kampanye di Kota Surabaya, Budi Santoso diduga menjanjikan uang kepada peserta
yang hadir."*

```
contract: C4_UNIFIED_ASSESSMENT_20261229_1
relevance: RELEVANT (ER YES, BR NO, pending none)
evidence kinds: {'EXPLICIT': 1, 'ALLEGATION': 1, 'OPINION': 0, 'BACKGROUND': 0, 'INSUFFICIENT': 0, 'ABSENT': 10}
event: NO_QUALIFYING_SUBSTANTIVE_EVENT / NO_EVENT_REPORTED
geography: East Java['ACTIVITY_LOCATION']
candidates: Budi Santoso [MATCHED, ALLEGED_ACTOR]
screening: POSSIBLE -> V08
review: HR03
unknowns: 1
```

The record behind it carries, among others: `screening.types.V08.evidence =
"Budi Santoso diduga menjanjikan uang kepada peserta yang hadir"`, the candidate's three roles
each with the clause that supports them, `review.reasons[0].fields =
["screening.possible_types"]`, `legal_status: NOT_ASSESSED`, `violation_established: false`.

## 7. Geography

Reused: six roles, explicit vs registry-derived provenance, incident/affected/activity/
jurisdiction buckets, multiple provinces, ambiguity values, the publisher-tie and dateline
checks. The unified record copies the block unchanged.

Limitations, unchanged by this milestone:

* No dapil entity. A constituency resolves only through a province name inside it; there is no
  dapil code, no dapil→regency map, and `resolve_place("Dapil 3")` is UNKNOWN.
* `MENTION_ONLY` and `PUBLISHER` fill no province bucket, so a post whose only place is a
  dateline has an empty bucket set.
* A row's `province` hint overrides a contradicting registry row silently.
* The `POST_LEVEL` fallback emits no diagnostic.
* **Bulukumba.** `regions.json` has `73.02 Kabupaten Bulukumba` in South Sulawesi and no
  `Kota Bulukumba` (Bulukumba is a kabupaten). A post writing "Kota Bulukumba" therefore
  resolves to nothing: the full alias `kabupaten bulukumba` does not appear in the mention, and
  the short alias `bulukumba` only matches a mention that *is* the alias. The mention stays
  unresolved - mapping
  a city mention onto a kabupaten would invent a place - and the unified record now attaches a
  `registry_hint` naming `73.02 / province 73` and stating that no mapping was invented. No
  registry mapping was modified.

## 8. Candidate identification

Implemented: registry identity (canonical name, approved aliases and nicknames, verified
contest ballot references, registered accounts), multiple candidates per post, ambiguity with
the possible ids, and identity statuses MATCHED / AMBIGUOUS / INFERRED / MIXED / UNIDENTIFIED /
UNREGISTERED / NO_CANDIDATE.

Involvement roles, all evidence-gated and each carrying its quote:

| Role | Evidence required |
|---|---|
| `MENTIONED` | the registry name appears in the post |
| `ACTIVITY_PARTICIPANT` | the name is inside a validated activity quote |
| `AFFECTED_INDIVIDUAL` | an affected cue shares the clause |
| `ALLEGED_ACTOR` | an allegation cue shares the clause, the name precedes it, and the clause is the anchor, a screening quote that made a type possible, or carries a conduct word |
| `SUBJECT_OF_ALLEGATION` | the clause alleges something about the candidate but the actor test fails |
| `SUBJECT_OF_CRITICISM` | a criticism cue shares the clause |
| `SUBJECT_OF_DISCUSSION` | a discussion cue shares the clause and no allegation does |

A name in one clause never inherits an allegation in another (UF-15). `roles_are_model_asserted`
is false and `involvement_legally_verified` is false.

Limitations:

* A person who is not in the registry and is not referred to indirectly is not extracted at
  all: deterministic matching cannot find unregistered names, and the C4 prompt requests no
  actor block. Every block records `unregistered_person_extraction: NOT_IMPLEMENTED`.
* A new nickname that is not an approved alias is not matched; the v13 alias-proposal review
  remains the only path for adding one.
* Involvement is a cue-and-clause reading, not parsing. A passive construction that puts the
  name after the cue yields SUBJECT_OF_ALLEGATION, not ALLEGED_ACTOR.
* Candidate official-account and about-candidate posts are supported as input streams
  (`input_stream`), and a registered, evidence-linked account can resolve a candidate, but no
  live page or collection job was integrated.

## 9. Violation screening

Reused: 24 named types, the four screening questions, the V99 catch-all answered by the
`others` block, five per-type states, per-type evidence, `legal_status: NOT_ASSESSED`.

Added: the fold is attached to the record, and extended once. The frozen fold returns NONE when
no type is POSSIBLE and no screening *question* is UNDETERMINED; a type the answer marked
NEEDS_CONTEXT (a specific act described, the post's own support missing) reached neither, and so
was read as "no evidence of a violation". On a relevant post that is the framework's "an
allegation that cannot be properly characterized", so `C4_SCREENING_DERIVATION_20261229_2`
folds it to NEEDS_CONTEXT and names the types. The frozen fold is untouched and still scores the
calibration replays, so no historical label moves.

Limitations:

* No confidence, probability or severity field exists anywhere in the Phase 1 / C4 path; the
  three-state answers are the only certainty signal. None was invented.
* The catch-all's three quotes are validated but not retained per type by the frozen validator,
  so a possible V99 is marked `evidence_source: OTHERS_BLOCK` rather than carrying an empty
  evidence field.
* Screening never establishes a violation and no legal rule is evaluated.

## 10. Human-review recommendations

`review_block` emits standalone HR01 / HR02 / HR03 recommendations with the field, the
candidates, the locations, the excerpts and the unresolved uncertainty, plus the action a human
must take. Triggers: HR01 unresolved candidate identity or attribution; HR02 an undecided
relevance criterion, a NEEDS_CONTEXT screening, an unresolved anchor or an unresolved location;
HR03 at least one possible violation type.

`automatic_referral` and `human_review_module_touched` are false and the validator rejects a
record that sets either. The Human Review module, its queue and its lifecycle are untouched.

**Framework discrepancy.** The finalized framework PDF is not in this repository (`docs/qa`
holds two unrelated QA PDFs) and HR01/HR02/HR03 appear nowhere in code or documentation. The
three codes are therefore declared from the repository's established review semantics and the
record says so: `review.taxonomy_source = DECLARED_PENDING_FRAMEWORK_CONFIRMATION`. If the PDF
defines them differently, `REVIEW_REASONS` is the single place to change.

## 11. Tests

```text
tests/test_c4_unified_assessment_20261229.py                 32 passed
focused C4/C3/geography/anchor/contract suite                816 passed
full backend suite                                           5474 passed, 8 failed, 15 errors, 9 skipped
```

The 8 failures and 15 errors are the previously recorded baseline (inbox/gate1 UI, Dania PDF
extraction, postgres activation). Their counts are identical to the baseline recorded earlier
in this branch, and none of those modules imports the new code (`rg` finds no reference).

The 15 fixtures cover: electoral content without a violation, clear non-electoral content,
wrongdoing with supporting evidence, a vague allegation, multiple candidates, a nickname, a
candidate mentioned without wrongdoing, multiple geographical roles, missing geography, a
candidate and a violation in the same event, training content mentioning violation terms, a
formal administrative action, a truncated post, the Bulukumba registry mismatch, and an
allegation that does not attach to the named candidate.

**These fixtures are not accuracy evidence.** Every C4 answer in them is authored by hand, so a
pass shows the pipeline represents what an answer says, not how well a model reads a post.

## 12. Remaining gaps before the assessment is complete

1. Unregistered-person extraction needs a model actor block (a prompt change, therefore a new
   prompt and cache identity, and a paid evaluation to measure).
2. Dapil/constituency as an entity, and the MENTION_ONLY/PUBLISHER buckets, need a geography
   schema decision.
3. HR01–HR03 need confirmation against the framework PDF text.
4. No confidence calibration: the record reports states and unknowns, not probabilities.
5. No evaluation of the new prompt-independent layer against paid model output; the candidate
   and involvement layer has never been measured on real posts.
6. The unified record is not persisted and no route serves it; wiring it into a stored
   assessment and an officer-facing view is a separate, approval-gated step.

## 13. Addendum — real-post verification (2026-12-29)

`C4-UNIFIED-REAL-POST-VERIFICATION-20261229.md` closes the fixture-only limitation for three
real posts. Their complete paid provider answers were replayed through the real runner
(`assessment_layer1_c4_20261225.run`) by `assessment_c4_replay_20261229`, producing
`NEEDS_CONTEXT`, `NONE` and `POSSIBLE → V10` from real answers, plus an HR02 referral held for
authorization and a P203 Phase 2 plan that is never executed. Status of the gaps above:

* **Gap 3 is closed** — the framework text was supplied (`BAWASLU-AIA-FRAMEWORK-20261221`) and
  the taxonomy in `assessment_review_c4_20261229` quotes it.
* **Gap 5 is partly closed** — candidate *identity* is verified on real posts that name
  registered candidates (V5-001/004/006/007 → MATCHED); candidate *involvement* still has no
  real post to run on, because no recorded answer names a registered candidate. HR01 and HR03
  are likewise exercised only by the synthetic matrix.
* **Gaps 1, 2, 4 and 6 are unchanged.**
* The candidate registry is now wired into the real runners (`registry_snapshot()` in
  `ai_test_set_c4_20261225.run` and `scripts/c4_canary.py`), so a paid round records the
  registry snapshot size instead of `NO_REGISTRY_SNAPSHOT`.
