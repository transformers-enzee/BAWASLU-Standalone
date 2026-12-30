# C6 parallel completion milestone (30 December 2026)

C6 is complete as an **offline engine**: one callable runner connects Phase 1, the conditional
P201–P204 Phase 2 execution, field-level delta validation and final consolidation, and it is
exercised end to end on authored fixtures with a mocked provider.

**No paid request was made, no frozen reference was changed, no post text is published here, and
nothing was deployed, merged or wired into Human Review.** Model accuracy remains unmeasured —
that is stated once here and repeated where it matters, because an offline engine is not an
accurate engine.

## 1. Phase 1 — implementation and verification

Implemented and offline-verified; details in `C5-PHASE1-READINESS-20261230.md`. Phase 1 produces a
validated C5 record (`C5_CONTRACT_20261229_3`, prompt `LAYER1_PROMPT_20261229_12`) and hands Phase 2
a versioned, digest-protected view (`C6_PHASE1_TO_PHASE2_20261230_1`). A stored C4 answer still runs
through the compatibility adapter.

## 2. Phase 2 — implementation and verification

| Component | Version | Module |
| --- | --- | --- |
| Phase 1→2 interface | `C6_PHASE1_TO_PHASE2_20261230_1` | `backend/app/assessment_c6_contract_20261230.py` |
| Delta contract | `C6_PHASE2_DELTA_20261230_1` | same |
| Phase 2 prompt | `C6_PHASE2_PROMPT_20261230_1` | `backend/app/assessment_phase2_exec_20261230.py` |
| Execution | `C6_PHASE2_EXECUTION_20261230_1` | same |
| Consolidation | `C6_FINAL_CONSOLIDATION_20261230_1` | `backend/app/assessment_consolidation_20261230.py` |
| Runner | `C6_ASSESSMENT_20261230_1` | `backend/app/assessment_c6_runner_20261230.py` |
| Offline CLI | — | `backend/scripts/c6_unified_assessment.py` |

Phase 2 runs only for a material, evidenced uncertainty with an authorization: one request per
trigger, no retry, no repeated Phase 1, no second verifier, and no legal conclusion. A correction
without a verbatim source excerpt is rejected with a reason and never retried. Registry codes are
resolved registry-first; the executable R03 vocabulary is `20261207-draft.1` (`DRAFT_NOT_APPROVED`).

**Registry identity (corrected 2026-12-30).** The sentence above is right about the vocabulary but
it hid a defect. A Phase 1 record also carries the composed review snapshot identity
(`20261207-draft.3`) and each C5 proposal carries the catalog it was labelled from
(`20261207-draft.2`), and the earlier P203 gate compared the snapshot identity to the bundle
version, so a real Phase 1 record always deferred as `REGISTRY_VERSION_MISMATCH`; the traces in
section 4 passed only because their records carried no identity at all. `20261207-draft.1`,
`-draft.2` and `-draft.3` now resolve through `assessment_registry_identity_20261230` to one
authoritative vocabulary, an empty or foreign label is refused, and both phases stamp the same
version. See `docs/architecture/C6-FINAL-VALIDATION-GATE-20261230.md` §1.

The runner is the only supported entry point: `runner.assess(...)` calls the Phase 1 assembler, the
contract view, the Phase 2 executor and the consolidator in that order, and `runner.validate(...)`
re-checks both the execution and the consolidated record. Phase 2 is **not** claimed complete on
the strength of mocked component tests alone — section 4 shows the whole path running through the
CLI.

## 3. P201–P204 individual status

Each trigger was executed individually through the CLI with an authored answer, no network:

| Trigger | Trace | Outcome |
| --- | --- | --- |
| P201 relevance ambiguity | `P201` | `EXECUTED`, 1 request, `relevance.criteria.ER01.state` `UNDETERMINED` → `YES`, final category `ELECTORAL` |
| P202 candidate identity | `P202-identity` | `EXECUTED`, 1 request, identity `AMBIGUOUS` → `MATCHED` (`C-PL-01`), no unregistered person promoted |
| P202 geographic attribution | `P202-geography` | `EXECUTED`, 1 request, `Desa Sukamaju` `MENTION_ONLY` → `INCIDENT_LOCATION`, both provincial offices kept as institutional jurisdiction |
| P203 R03 type refinement | `P203` | `EXECUTED`, 1 request, `screening.types.V20` `POSSIBLE` → `NEEDS_CONTEXT` |
| P204 material reference | `P204` | `EXECUTED`, 2 requests, `reference.V08.status` → `VERIFIED` with provenance `{registry: R03, record_id: V08}` |

Unavailable and unauthorized paths are covered by tests: `send=None` reports `UNAVAILABLE` with
zero calls, and no authorization reports `NOT_AUTHORIZED` with zero calls.

## 4. Unified runner execution evidence

Three shapes, run through `python -m scripts.c6_unified_assessment <input> --summary`:

```
A-sufficient:  phase1 ASSESSED_C5 | relevance RELEVANT | screening NONE
               plan SKIPPED | phase2 NO_UNCERTAINTY | requests 0 | calls 0
               final 0 changes, 0 rejected

B-authorized:  phase1 ASSESSED_C5 | relevance RELEVANT | screening POSSIBLE -> V08
               plan ELIGIBLE (P203) | phase2 EXECUTED | requests 1 | calls 1
               authorization established (approved_by OFFLINE_TEST_AUTHORIZATION,
                 detailed violation scope established, paid request authorized: false)
               final 1 change: screening.types.V08 'POSSIBLE' -> 'NEEDS_CONTEXT' (P203)

C-unsupported: phase1 ASSESSED_C5 | relevance RELEVANT | screening POSSIBLE -> V08
               plan ELIGIBLE (P203) | phase2 REJECTED_UNSUPPORTED | requests 1 | calls 1
               rejected screening.types.V08: QUOTE_NOT_IN_SOURCE
               final 0 changes, 1 rejected, Phase 1 value V08 still stands
```

Every trace reported `real_provider: false`, `phase1_repeated: false`, `second_ai_verifier: false`,
and a budget of 4 requests with `requests_used` never above the triggers planned.

## 5. Delta validation and consolidation evidence

- Accepted deltas are applied field by field; the Phase 1 value is preserved beside the correction
  as `phase1_state` / `phase1_role`, so the final record shows both.
- Rejected deltas keep their reason code (`QUOTE_NOT_IN_SOURCE`, `FIELD_NOT_TARGETED`) and leave the
  Phase 1 assessment intact; the field is listed as unresolved.
- Unresolved fields are carried to the final record rather than silently dropped
  (`event.dates`, `candidates.unregistered_person_extraction`, `geography.unknown_locations`).
- Every final record uses only registry codes and registry candidate ids, and diagnostics and
  request records carry no post text.

## 6. Tests and regression results

Focused C5/C6/V6/privacy run: **452 passed, 0 failed** (`test_assessment_relevance_20261230`,
`test_c6_contract_20261230`, `test_c6_phase2_execution_20261230`, `test_c6_integration_20261230`,
`test_c6_relevance_semantics_20261230`, the four `test_v6_*` suites, the three benchmark V6/backup
suites, `test_benchmark_privacy_20261229`, and the nine `test_c5_*` suites).

Per suite: relevance 12, C6 relevance semantics 38, C6 contract 15, Phase 2 execution 20, C6
integration 18, V6 criteria 24, V6 reference builder 9, V6 reference rules 18, V6 review 24,
privacy 19 (+2 new store-permission tests), V6 calibration 20, V6 prep 16, backup 9, C5 contract 25,
C5 unified pipeline 72.

Full backend suite: **6034 passed, 8 failed, 15 errors, 9 skipped, 142 subtests passed** in 204.74s.
All 23 non-passing items are pre-existing baseline gaps, not C6 regressions:

| Item | Count | Cause |
| --- | --- | --- |
| `test_dania_*` (reliability 2002, statistical render 2005, statistical sources 2004) | 3 failed | `pdftotext` (poppler-utils) is not installed in this image |
| `test_gate1_*`, `test_inbox_human_*` source-text assertions | 5 failed | the tests assert earlier frontend source in `Inbox.jsx`, `GovernanceReview.jsx`, `InboxHumanReview.jsx` and `base44Client.js`; none of those files is touched by this milestone |
| `test_dev1_postgres_activation.py` | 15 errors | gated suite: "Explicit disposable loopback CI database required" |

## 7. Privacy and store integrity

The outstanding failure was real, not cosmetic: the private store's `review/history` directory had
been created world-readable (`0755`) by a hand-made backup, so the store was readable by others
while the three backup files themselves were `0600`. The manifest was not violated — all 126
recorded artifacts were present and hash-correct — but the new artifacts were unrecorded.

Fixed at the cause:

- `seal_permissions()` restores owner-only modes (directories `0700`, files `0600`) and runs from
  `refresh_manifest()`, so recording artifacts also repairs the store.
- The V6 package writers now create and chmod their directories `0700`, matching the store's own
  convention, instead of inheriting the caller's umask.
- `refresh_manifest()` recorded the 11 previously unrecorded artifacts (the three pre-C6 backups and
  the V6 review/package files); the manifest now covers **136** files with recomputed digests, and
  the on-host mirror was re-synced.

Result: `scripts/verify_benchmark_store_20261229.py` reports `problems: []`,
`missing_categories: {}`, `permission_problems: []`, `ok: true`. Nothing was suppressed, no
historical evidence was deleted and no integrity check was weakened. Two new tests
(`test_benchmark_store_permissions_20261230.py`) fail if a future write leaves the store
group- or world-readable.

The private store is not in Git (`git ls-files` carries no private artifact) and is not served:
`UPLOAD_DIR=/data/uploads` and the `/uploads` route refuses the `history` and `v5-review` trees
with 404.

## 8. Private V6 review artifact

- Path: `/data/uploads/history/benchmark-private/review/v6-review/` (restricted store, not in Git).
- Bundle: `v6-calibration-review.json`, `v6-calibration-review.html`, `history.jsonl`, all `0600` in
  a `0700` tree.
- Revision **7**, review version `BAWASLU_V6_REVIEW_20261230_3`, calibration
  `BAWASLU_V6_CALIBRATION_20261230_2`, criteria `BAWASLU_V6_CRITERIA_PROPOSAL_20261230_2`, 5 cases.
- Digest: the bundle's recorded package digest matches the on-disk package byte for byte, and its
  supersession block names the revision-6 package digest, which differs from revision 7. The
  history log holds 7 rows, ending with revision 7.
- Status: `reference_status: PROPOSED_AI_ASSISTED`, `package_status:
  PENDING_DEVELOPER_CONFIRMATION`, reviewer `PROPOSED_REVIEWER_PENDING_CONFIRMATION`, 80 attention
  items pending. No decision was imported, nothing was confirmed and nothing was frozen.

## 9. Remaining unimplemented functionality

- No persistence of consolidated records and no officer-facing route (deliberately out of scope).
- No Human Review integration.
- No live-model calibration, so no accuracy, no error-rate and no cost figure.
- No independent off-platform backup destination or key management.
- The Render build-label discrepancy (`render.yaml` targets `main`; the image bakes
  `BAWASLU_BUILD_COMMIT=unknown`) is untouched and out of scope here.

## 10. Blockers before authorized live-model calibration

1. Explicit authorization for paid provider requests, with a stated budget and a named approver.
2. Confirmed calibration posts and confirmed reference labels — the five V6 references are still
   proposed and the developer review is unanswered.
3. An approved R03 registry; the registry in use is `DRAFT_NOT_APPROVED`.
4. A confirmed private diagnostics and persistence destination, so a run leaves complete raw
   records (the first V5-079 canary lost its raw JSON because diagnostics were off).
5. Acceptance of the one-request, no-retry policy for the calibration round.
6. A decision on Git-history exposure and repository visibility for the earlier benchmark material.
7. Provider credentials and quota confirmed in the deployment environment, not in the repository.
