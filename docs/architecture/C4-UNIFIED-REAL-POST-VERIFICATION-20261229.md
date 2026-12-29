# C4 unified assessment — real-post verification (20261229)

This round answers one question the previous report left open: does the unified C4 assessment
run end to end on **real posts**, or only on hand-authored fixtures? It does, on three real
posts whose provider answers were recorded during the authorised 2026-12-28 paid batch. No
paid request was made in this round, no prompt, schema, validator, cache identity or frozen
reference was changed, and nothing was written to the database.

## 1. Where the real inputs come from

| Input | Source | Nature |
| --- | --- | --- |
| Post text | `backend/app/ai_test_set_v5_dataset.json` (committed) | Real V5 calibration posts |
| C4 wire answer | `/data/uploads/history/ai_assessment_diagnostics.jsonl` (durable store, private) | Complete JSON a paid provider returned for that same post |
| Candidate registry | `watchlist_items` rows of `type='Candidate'` (local replica of the deployment) | Officer-approved registry, 6 rows |
| Geographic registry | `backend/app/geography.py` + `geography_aliases_20261225.json` | Bundled administrative registry |

The three answers were matched to their posts by SHA-256 of the post text, so the pair in the
fixture is exactly the pair the paid run used. They are copied verbatim into
`backend/tests/fixtures/c4_real_provider_answers_20261229.json` under
`C4_REAL_PROVIDER_ANSWERS_20261229_1`, marked
`RECORDED_PAID_PROVIDER_OUTPUT_NOT_GROUND_TRUTH`. The fixture carries **no post text of its
own**: the post is always read from the committed dataset, so the two cannot drift apart.

These are model outputs, not human labels. A replay proves the pipeline works on real input;
it is not accuracy evidence, it is not a benchmark, and it is not a comparison against a
frozen reference.

## 2. How the replay reaches the pipeline

`backend/app/assessment_c4_replay_20261229.py` calls
`assessment_layer1_c4_20261225.run(post, send, candidates=…, …)` — the same function a paid
round calls. Everything except the network is the production path:

1. `build_messages` assembles the real C4 prompt (criteria, violation types, anchor/role/date
   notes, wire schema).
2. The replay sender enforces the same message contract as the deployment sender: a different
   system prompt or a user message without the `contract: PHASE1_CONTEXT_20261225_C4` line is
   refused, so an answer can never be attributed to a prompt that was not assembled.
3. `validate_phase1_c4` validates the answer against the wire contract, including verbatim
   quote support, the anchor checks, the date checks and the geographic-role checks.
4. `normalise` builds the reconciliation layer.
5. `_unified` assembles `C4_UNIFIED_ASSESSMENT_20261229_2` and attaches it to the run.

Reproduce it:

```
docker compose … exec -T api sh -c 'cd /workspace/backend && \
  python -m scripts.c4_unified_replay_20261229 --summary'
```

## 3. Results, per real post

| Post | Relevance | Evidence kinds | Geography | Screening | Outcome | Review | Phase 2 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| V5-103 | RELEVANT (ER YES, BR NO) | 4 ALLEGATION, 8 ABSENT | 73 South Sulawesi, `73.02 Kabupaten Bulukumba`, INCIDENT_LOCATION, REGISTRY_DERIVED | NEEDS_CONTEXT (1 type undetermined, no category) | UNRESOLVED (screening) | none; no shortlisted type, so no authorization can apply | SKIPPED |
| V5-043 | RELEVANT (ER YES, BR YES) | 3 EXPLICIT, 9 ABSENT | 33 Central Java, `33.22 Kabupaten Semarang`, INSTITUTIONAL_JURISDICTION | NONE (no category, reason recorded) | SUPPORTED | none | SKIPPED |
| V5-096 | RELEVANT (ER YES, BR NO) | 4 EXPLICIT, 8 ABSENT | 31 DKI Jakarta (PUBLISHER), 61 West Kalimantan (MENTION_ONLY) | POSSIBLE → V10 | SUPPORTED | HR02 **pending authorization** | ELIGIBLE → P203 |

Complete records: `docs/architecture/samples/c4-real-v5-103-20261229.json`,
`…-v5-043-20261229.json`, `…-v5-096-20261229.json`.

Three behaviours worth naming:

* **V5-103 is the "evidence supports it, but the post does not characterise it" case.** The
  four allegation-bearing criteria are marked `ALLEGATION` rather than `EXPLICIT`, one type
  stays undetermined, and the record says `NEEDS_CONTEXT` instead of "no violation". The
  essential gap is `screening.types.V21`; it is recorded, not turned into a review reason,
  because no review matter has been authorized.
* **V5-043 is the complete non-violation example.** Every screening question is answered
  negatively, `no_category_reason` says why, and nothing is escalated.
* **V5-096 is the shortlisted-type case.** A category is possible, so HR02 is raised as
  `PENDING_AUTHORIZATION` with the approval code it needs; supplying an authorized matter
  through the caller turns it into an HR02 recommendation, and nothing else changes.
  `automatic_referral` stays false and no review task is created.

## 4. Registry compatibility

* `Kabupaten Bulukumba` resolves to `73.02` in the bundled registry, whose own row names
  province `73` (Sulawesi Selatan). The post-level answer says `kantor Bawaslu Kabupaten
  Bulukumba`; the resolver attributes province 73 with basis `REGISTRY_DERIVED` and keeps the
  regency code, and the test asserts the registry row itself.
* `Kota Bulukumba` is *not* mapped onto the kabupaten: the registry has no such city, and the
  record reports the unresolved mention with the registry row that does exist
  (`assessment_outcome_c4_20261229.registry_hint`), so the discrepancy is visible per post.
* The candidate registry snapshot is read from `watchlist_items` (`registry_snapshot()` in
  `assessment_candidate_involvement_20261229`), so a run records `registry_row_count: 6`
  instead of `NO_REGISTRY_SNAPSHOT`. Nothing is created, merged or written.

## 5. Which components are genuinely connected

| Component | State |
| --- | --- |
| Twelve ER/BR criteria with per-criterion evidence kind | Connected; asserted on all three real posts |
| Event anchor, dates, activities, rejected records | Connected; anchor ANCHORED on V5-103/V5-096, NO_QUALIFYING on V5-043 |
| Geography identification and province attribution | Connected; 73/73.02, 33/33.22, 31+61 on real posts |
| Screening fold over all 25 types | Connected; NEEDS_CONTEXT, NONE and POSSIBLE all produced by real answers |
| Candidate identity resolution (registry, aliases) | Connected; MATCHED for real posts V5-001/004/006/007, NO_CANDIDATE for the three replayed posts |
| Candidate involvement roles | Connected in code and exercised by the synthetic matrix, **not** exercised on a real post (see §7) |
| Outcome statuses and roll-up | Connected; SUPPORTED and UNRESOLVED both produced |
| HR01–HR03 recommendations | HR02 connected end to end on a real post; HR01/HR03 connected in code, only exercised by the synthetic matrix |
| Phase 2 planning P201–P204 | Connected; SKIPPED and ELIGIBLE (P203) produced; nothing executed |
| Unified record assembly and versions | Connected; every record carries all versions |
| Reconciliation layer attachment | Connected; `layer.candidates` and `layer.critical_missing` come from the record |
| Persistence and an officer-facing route for the record | **Not implemented** (unchanged) |
| Human Review module integration | **Not implemented by design**; every record says so |

## 6. Which components remain unimplemented or only simulated

1. **Unregistered-person extraction** — `NOT_IMPLEMENTED` on every candidate block. Deterministic
   matching can only find registered names, approved aliases and verified ballot references;
   free-form person extraction needs the model actor block the C4 prompt does not request.
2. **Candidate involvement on real posts** — the roles are derived from the answer's own
   evidence, and no recorded real answer names a registered candidate. Closing this needs one
   authorised paid request on a post that names a registered candidate; it is not a code gap.
3. **HR01 and HR03 on real posts** — none of the three recorded answers carries a rejected
   unsupported record (HR01) or an authorised matter with a shortlisted type plus an essential
   gap (HR03). Both are wired into the same review block and covered by the synthetic matrix.
4. **Dapil/constituency as an entity**, and the unnamed four kabupaten/kota of Jawa Timur VI,
   cannot be represented by the current extraction contract; that is a schema decision.
5. **Concatenated hashtags** (`#BawasluGunungkidul`) are still not resolved to a place.
6. **Persistence and serving** — the record is returned on the run and written to the sample
   files, not stored in a table or served by a route.

## 7. Model-contract gaps this round confirmed

* The wire schema has no actor block, so candidate identification is deterministic-only.
* The answer may describe conduct without characterising it (V5-103): the pipeline records
  `NEEDS_CONTEXT`, but it cannot recover which category the conduct would fall under.
* `anchor_checks` can reject a class the answer asserted; the rejection is a diagnostic, not an
  `rejected_unsupported` record, so it raises no HR01. That is current behaviour, unchanged
  here and recorded as a limitation rather than silently "fixed".
* `unknown_outcome` remains a measurement artefact (known from the V5-079 canary).

## 8. Tests

New: `backend/tests/test_c4_unified_real_posts_20261229.py` (15 tests) — provenance, per-post
end-to-end run, Bulukumba registry mapping, the three screening outcomes, the authorized HR02
path, the sender contract, the explained empty candidate block, candidate identity on real
posts, version coverage, layer attachment, and that the fixture carries no post text.

Focused C4 suites: 345 passed (`test_c4_unified_assessment_20261229`,
`test_c4_unified_pipeline_20261229`, `test_c4_offline_calibration_20261228`,
`test_c4_integration_20261225`, `test_c4_contract_20261225`). Full backend suite result is
recorded in the session report.

## 9. Readiness recommendation

The unified assessment is ready for **offline review and specification sign-off**: every
component the milestone names is assembled from one validated answer, on real posts, with the
framework's HR codes and the P201–P204 planning rules, and nothing is published or referred
automatically. It is **not** ready for an accuracy claim, for Human Review integration, or for
being served to officers: those need (a) one authorised paid batch that measures the candidate
and involvement layer on posts that name registered candidates, (b) the prompt-level actor
block decision, and (c) a persistence/route decision.
