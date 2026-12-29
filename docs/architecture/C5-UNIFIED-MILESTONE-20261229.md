# C5 unified assessment: milestone record (29 December 2026)

The C5 successor engine is implemented, exercised end to end offline, and documented. Every
part of it runs in the repository's own test and runner paths; **no provider request was made,
no frozen C4 reference was touched, no holdout post was used, nothing was deployed and nothing
is served through a route.** The C4 prompt, wire contract, cache identity and validator stay
exactly as they were, so a stored C4 answer keeps its contract.

## 1. What C5 adds, and what it deliberately does not

C4 can read a post's relevance, event, geography and 24-type screening. Three things it has no
field for are the reason a C4 record could not name a person or interpret a claim:

| Block | What the model supplies | What the backend decides |
| --- | --- | --- |
| `actors` | the people the post names, the verbatim excerpt, the role/office the post states, the relationship it reads | canonical identity from the officer-approved registry; whether the relationship is supported by that excerpt |
| `type_claims` | one source-supported proposal per violation type, the reported act, and the nature of the statement that carried it | the type's status, its uncertainty reason, and whether the proposal is independent of C4's own screening |
| `confidence` | the model's own confidence per block | nothing: it is recorded, never promoted into a finding |

Three authorities stay apart and are never merged: the model reads the post, the backend
resolves identity, the backend validates the relationship. A person named in a post is never an
alleged actor by proximity; an unsupported conduct role is downgraded and the downgrade is
recorded with its reason.

## 2. Components and versions

| Component | Version | Module |
| --- | --- | --- |
| Wire contract | `PHASE1_CONTEXT_20261229_C5` | `backend/app/assessment_c5_contract_20261229.py` |
| Contract | `C5_CONTRACT_20261229_2` | same |
| Prompt | `LAYER1_PROMPT_20261229_11` | `backend/app/assessment_layer1_c5_20261229.py` |
| Adapter C5→C4 | `C5_TO_C4_ADAPTER_20261229_2` | contract module |
| Adapter C4→C5 | `C4_TO_C5_COMPATIBILITY_20261229_1` | contract module |
| Actor resolution | `C5_ACTOR_RESOLUTION_20261229_1` | `backend/app/assessment_c5_actors_20261229.py` |
| Claim interpretation | `C5_CLAIM_INTERPRETATION_20261229_1` | `backend/app/assessment_c5_violations_20261229.py` |
| Unified record | `C5_UNIFIED_ASSESSMENT_20261229_1` | `backend/app/assessment_unified_c5_20261229.py` |
| Evaluation store | `C5_EVALUATION_STORE_20261229_1` | `backend/app/assessment_c5_persistence_20261229.py` |
| Offline runner | — | `backend/scripts/c5_unified_assessment.py` |

The C4 pipeline underneath is unchanged: the frozen validator
(`PHASE1_CONTEXT_20261225_C4`), the unified C4 assembler
(`C4_UNIFIED_ASSESSMENT_20261229_2`), the candidate registry matching, the geography resolver,
the HR01–HR03 recommendations and the Phase 2 plan all run as before. C5 wraps them.

A stored C4 answer still runs through C5 — through the explicit compatibility adapter — and
comes back `C4_COMPATIBILITY_ONLY` with its actor and claim blocks `NOT_ASSESSED`. A C4 result
is never silently presented as a fully assessed C5 record.

## 3. The pipeline

```
post text ─► C5 prompt (C4 prompt + actor/claim/confidence notes)
          ─► wire validation (C5 blocks) ─► C5→C4 adapter ─► frozen C4 validator
          ─► deterministic corrections, screening derivation, geography, candidates
          ─► actor block (registry identity + relationship validation)
          ─► claim block (nature → status, independent vs C4 shortlist)
          ─► merged screening ─► HR01–HR03 ─► Phase 2 plan ─► unified record
```

`assessment_layer1_c5_20261229.run` is the function a paid round would call; the offline
replay sender replaces only the provider call, so prompt assembly, both validators, the
corrections and the assembler are the production paths.

## 4. Worked examples (synthetic posts, mocked answers)

Three complete records are produced by running **synthetic** posts and mocked C5 answers -
`backend/tests/fixtures/c5_pipeline_fixtures_20261229.json` and
`c4_unified_pipeline_fixtures_20261229.json` - through the production runner.
`backend/tests/test_c5_examples_20261229.py` regenerates each record and asserts it equals the
committed file, so an example can never drift from the code that produced it. **These
demonstrate pipeline behaviour, not model accuracy.**

| Record | Case | What it shows |
| --- | --- | --- |
| `docs/architecture/samples/c5-example-a-synthetic-v08-20261229.json` | C5-01 | a registered candidate with an explicitly reported event, an `ALLEGATION` claim for `V08` marked `POSSIBLE`, and Phase 2 `ELIGIBLE` with no executable trigger |
| `docs/architecture/samples/c5-example-b-synthetic-hr01-20261229.json` | C5-12 | a material evidence contradiction held for an officer: outcome `CONFLICTING`, `HR01` recommended, Phase 2 deferred |
| `docs/architecture/samples/c5-example-c-synthetic-clean-20261229.json` | C5-06 | a candidate mentioned without wrongdoing: no violation, no review, Phase 2 skipped |

The earlier examples built from real calibration text (V5-028, V5-019, V5-014) were produced and
verified, then moved to the restricted private benchmark store under the 29 December data
protection work - see `BENCHMARK-DATA-PROTECTION-20261229.md`. They are not tracked.

## 5. Test evidence

Run inside the `api` container against the working tree:

```
tests/test_c5_contract_20261229.py                    25 passed
tests/test_c5_actors_20261229.py                      20 passed
tests/test_c5_violations_20261229.py                  23 passed
tests/test_c5_unified_pipeline_20261229.py            72 passed
tests/test_c5_examples_20261229.py                     6 passed   (synthetic examples)
tests/test_c4_unified_real_text_candidates_20261229.py 12 passed
tests/test_benchmark_privacy_20261229.py              15 passed
                                              total  173 passed
```

Re-run after the 29 December data-protection remediation: the same suites plus the C4 unified
pipeline and recorded-replay suites, **254 passed**, with the example and real-text modules now
reading the restricted private store or a synthetic fixture instead of tracked real post text.

Full backend suite, same container:

```
8 failed, 5713 passed, 9 skipped, 15 errors, 142 subtests passed in 207.15s
```

The 8 failures and 15 errors are the recorded pre-existing baseline and none of them touch a C5
module: `poppler-utils` is absent (three `test_dania_*` PDF tests), `BAWASLU_TEST_DATABASE_URL`
is unset (`test_dev1_postgres_activation` errors), and four `test_gate1_*` / `test_inbox_*`
tests assert against frontend sources this work did not change.

No linter is configured in the repository (no ruff/flake8/pyflakes config, none in
`requirements.txt`, none in CI). The C5 modules were checked with `py_compile` and an import of
every module: both clean.

## 6. Paid-call ledger reconciliation

Read read-only from `app.ai_test_set_v1` in the running stack on 2026-12-29:

| Counter | Value |
| --- | --- |
| Lifetime paid calls used | **48 of 60** |
| Daily paid rounds used today | **0 of 30** |

This matches the durable audit and is unchanged by this work: C5 makes no provider call, and
neither do its tests, its examples or its runner. Headroom for a future authorized evaluation
is 12 lifetime calls and 30 today.

## 7. Limits — what is *not* established

* **No accuracy claim.** Every C5 answer used here was authored. Actor extraction and per-type
  claim interpretation have not been exercised on a real model answer, so neither their
  precision nor their failure modes are measured.
* **No live route.** Unified C5 records are not persisted by any request path and not served
  anywhere. The evaluation store is off unless `BAWASLU_C5_EVALUATION_PERSISTENCE` is set, and
  nothing calls it outside the offline runner and tests.
* **Human Review integration is out of scope.** HR01–HR03 recommendations exist in the record;
  no task is created from them and no automated referral is enabled.
* **Registry identity only.** An unregistered person stays `UNREGISTERED`. C5 does not infer
  identity from a description, and no field records affiliation, motive or guilt.
* **`registry_version` / `registry_digest` are empty in these records** because the C4
  validator receives no registry metadata on this path — the same as the C4 examples. A record
  produced with registry metadata populated would carry it.
* **Holdout exposure is unresolved** — see
  `V5-HOLDOUT-EXPOSURE-AUDIT-20261229.md`.

## 8. Data hygiene

Updated by the 29 December 2026 remediation (`BENCHMARK-DATA-PROTECTION-20261229.md`): the
tracked C5 examples are now built from **synthetic** posts and mocked answers, and every fixture
that carried real post text - including the calibration-only real-text fixture described above -
moved to the restricted private benchmark store. The dataset itself is a public manifest with no
post text or labels; readers go through `app/benchmark_private_20261229`.

Holdout posts never enter a development fixture, and that is enforced by
`tests/test_benchmark_privacy_20261229.py` and
`scripts/check_benchmark_privacy_20261229.py`. The earlier V5-125 example stays quarantined
outside the repository; removing files from the tree does not remove them from git history,
which the exposure audit records.
