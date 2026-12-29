# Benchmark data protection and repository exposure remediation (29 December 2026)

Owner decision: **approved** to remove protected holdout text, benchmark labels, AI-generated
reference proposals and private evaluation records from publicly tracked files. This document is
the inventory, the record of what was sanitized, the private-storage verification, the remaining
Git-history exposure, the prevention controls and the follow-ups that still need the repository
owner.

Nothing here rewrites history, changes `main` or staging, makes a provider request, alters a
frozen reference, or changes a historical model result. Every affected file has an authoritative
private copy taken **before** the repository was changed.

## 1. Exposure inventory (pre-remediation)

Post counts are exact: a protected post was counted when its normalised text (first 45
characters) appeared in the tracked file.

| File | Posts | Data categories | Introduced by |
| --- | --- | --- | --- |
| `backend/app/ai_test_set_v5_dataset.json` | 150 (120 holdout) | protected post text, AI reference proposals (`proposed_expected`), reviewer slots, source URLs, author handles, timestamps, result ids | `a84cd6ff`, `586be271` |
| `backend/app/ai_test_set_v4_dataset.json` | 15 (1 shared with the V5 holdout) | post text, proposals, expected answers, developer review, source identifiers | `49f43db3` |
| `frontend/src/demo/currentSnapshot.js` | 60 (47 holdout) | post text, handles, timestamps, source links | `452b1714` and earlier demo snapshots |
| `frontend/public/demo/smart-radar.html` | 12 (11 holdout) | post text in a static page | demo snapshot commits |
| `frontend/public/demo/watchlist.html` | 12 (11 holdout) | post text in a static page | demo snapshot commits |
| `frontend/public/demo/snapshot-bridge.js` | 9 (6 holdout) | post text, source links | demo snapshot commits |
| `docs/review/ground_truth/V5-079_durable_ground_truth.json` | 1 confirmed post | human-confirmed ground truth, full post text | `e3cd686e` |
| `docs/review/V5-079_developer_review.json`, `.md` | 1 confirmed post | review sheet with the post and every confirmed label | `e3cd686e` |
| `docs/AI_TEST_SET_V4_PROPOSALS.md` | 15 | every V4 post with its agent proposals and rationale | `49f43db3` |
| `backend/tests/fixtures/c4_real_provider_answers_20261229.json` | 3 calibration | recorded **paid provider answers** | `621d6b13` |
| `backend/tests/fixtures/c4_real_text_candidate_fixtures_20261229.json` | 3 calibration | post excerpts + authored C4 answers | `d26fef40` |
| `backend/tests/fixtures/c5_real_text_candidate_fixtures_20261229.json` | 3 calibration | post excerpts + authored C5 answers | `4dee57cb` |
| `backend/tests/fixtures/v5_079_c4_offline_answer_20261225.json` | 1 | authored C4 answer for the canary post | earlier V5 work |
| `docs/architecture/samples/c4-real-v5-{043,096,103}-20261229.json`, `c4-example-b-real-v5-043-20261229.json`, `c5-example-{a,b,c}-real-*-20261229.json` | 6 | generated evaluation records carrying real post text and answers | `621d6b13`, `4dee57cb`, this branch |
| `backend/tests/test_c4_deterministic_corrections_20261228.py` | 1 calibration | a real post quoted inside a test | C4 work |

### Data categories, and what stays public

| Category | Where it lives now |
| --- | --- |
| **Protected post text** (150 V5 + 15 V4 posts) | private store only |
| **Benchmark membership** (which key is calibration, which is holdout) | private store only; the public tree keeps keys and strata but never the assignment |
| **AI reference proposals** (`proposed_expected`) | private store only |
| **Human-confirmed ground truth** (V5-079) | private store only |
| **Recorded paid provider answers** | private store only |
| **Generated evaluation records with real text** | private store only; the tracked examples are synthetic |
| **Source identifiers** (canonical URL, result id, handle, timestamp) | removed from the tracked manifests |
| **Raw provider diagnostics** | already outside the repository (`/data/uploads/history`) and refused by the uploads route |
| Dataset identity: keys, strata, content fingerprints, seed, versions, aggregate selection counts | **public** - needed for code, splits and CI, and they cannot reconstruct a post |
| Contracts, prompts, validators, synthetic fixtures | **public** |

## 2. Private artifact preservation (done before any repository change)

Location, inside the application's durable volume and outside the checkout:

```
/data/uploads/history/benchmark-private/            0700 directories, 0600 files
    manifest.json                                   digests, membership, provenance, commit
    datasets/  fixtures/  samples/  review/  demo/  docs/
```

| Check | Result |
| --- | --- |
| Files preserved | 21 (datasets, fixtures, samples, review, demo, V4 proposals) |
| Digests recorded and re-verified | 21 of 21 match (`sha256`) |
| Second copy | `/data/uploads/history/benchmark-private-backup-20261229` (digests match) |
| Mirror outside the container volume | same tree copied to the sandbox host `/data/uploads/history/benchmark-private` |
| Permissions | `0700` directories, `0600` files, verified by test |
| Served by any route | no - `/uploads` refuses the whole `history` tree (`app/main.py`) |
| Membership preserved | calibration 30, holdout 120, recorded in `manifest.json` |
| Confirmed labels changed | none - byte copies of the tracked files |
| Store self-check | `benchmark_private_20261229.verify()` returns `[]` |

**Limit the owner must close:** both copies live in this sandbox. A sandbox rebuild removes them.
Exporting the store to the organisation's encrypted backup (and rotating it on the evaluation
calendar) is a follow-up action, listed in section 9.

## 3. What was sanitized

| File | Change |
| --- | --- |
| `backend/app/ai_test_set_v5_dataset.json` | replaced with a **public manifest**: dataset metadata + per-post `key`, `stratum`, `snapshot.content_fingerprint`, `snapshot.length`; `private_store` digest recorded. 296 KB → 35 KB |
| `backend/app/ai_test_set_v4_dataset.json` | same treatment (10 KB) |
| `frontend/src/demo/currentSnapshot.js`, `public/demo/*.html`, `public/demo/snapshot-bridge.js` | holdout post text and their source identifiers replaced with synthetic demo copy; layout and record shape preserved |
| `docs/review/**` (ground truth + review sheet) | removed from the tree; preserved privately |
| `docs/AI_TEST_SET_V4_PROPOSALS.md` | removed from the tree; preserved privately |
| real-post fixtures (C4/C5 real-text, recorded provider answers, V5-079 answer) | removed from the tree; preserved privately |
| real-post example records (7) | removed from the tree; preserved privately; three **synthetic** C5 examples committed instead |
| `backend/tests/test_c4_deterministic_corrections_20261228.py` | the quoted real post replaced with synthetic wording carrying the same cues |

### How the code reads protected data now

`backend/app/benchmark_private_20261229.py` is the single reader:

* `load_dataset(id)` hydrates the tracked manifest from the store and verifies both the
  manifest's recorded digest and every key's content fingerprint;
* `texts(id)`, `artifact_json(relative)`, `membership()` expose exactly what a caller needs;
* a missing store raises `PrivateBenchmarkUnavailable`, a changed store raises
  `PrivateBenchmarkIntegrityError`. **There is no fallback to a public copy**, because none
  exists;
* callers updated: `ai_test_set_c4_20261225.load_dataset`, `assessment_c4_replay_20261229`
  (`load`, `dataset_texts`), `ai_test_set_v1.load_dataset` (V4 catalogue, now hydrating, with an
  HTTP 503 when the store is unavailable), `scripts/c4_canary.py`, `scripts/prepare_v5_review.py`,
  `scripts/prepare_c4_calibration_20261228.py`, `scripts/restore_v5_ground_truth.py`,
  `scripts/c4_unified_replay_20261229.py`;
* `scripts/build_v5_dataset.py` now writes to the private store and **refuses** to write a
  dataset containing post text anywhere inside the repository.

## 4. Remaining exposure through Git history

Removing a file does not remove it from history. These commits still contain the material, and
any clone, fork or cache made before this branch's sanitizing commit still has it:

| Commit | What it still carries |
| --- | --- |
| `a84cd6ff`, `586be271` | the full V5 dataset: 150 posts, proposals, source identifiers |
| `49f43db3` | the full V4 dataset and the V4 proposals document |
| `e3cd686e` | V5-079 confirmed ground truth and the developer review sheet |
| `621d6b13`, `d26fef40`, `4dee57cb` | real-post fixtures and generated real-post records |
| the demo snapshot commits (`1ac97e8d`, `27355ebd`, `b7af7b0d`, `c5f33add`, `2cb89182`, `452b1714`, …) | holdout post text inside the demo bundles |

The repository is public, so treat every one of those posts as disclosed. **This branch does not
rewrite history, force-push, or touch `main` or staging**; history cleanup is a separate,
owner-authorised operation (section 9).

## 5. Prevention controls

| Control | Where | What it stops |
| --- | --- | --- |
| Private loader with digest + fingerprint verification | `app/benchmark_private_20261229.py` | silent fallback, a swapped store, a half-private dataset |
| Dataset builder refuses a repository output path | `scripts/build_v5_dataset.py` | re-committing a built dataset |
| Privacy check, structural always + content when the store exists | `scripts/check_benchmark_privacy_20261229.py` | any protected content reappearing in a tracked file |
| Privacy regression suite | `tests/test_benchmark_privacy_20261229.py` | manifest shape, forbidden paths, missing-store behaviour, store permissions, holdout text in fixtures, samples and demo bundles |
| Calibration/holdout enforcement | `benchmark_private.membership()` + the fixture tests | a holdout post entering a development fixture |
| Ignore rules | `.gitignore` | `docs/review/`, real-post fixtures, ground-truth artifacts, `-real-v5-` samples |
| Generated examples are regenerated and compared by test | `tests/test_c5_examples_20261229.py` | an unreviewed generated record drifting into the tree |
| Uploads route refuses the durable tree | `app/main.py` (`PRIVATE_UPLOAD_TREES`) | serving the store over HTTP |

CI environments without the store still run the structural checks and every synthetic test;
tests that need real post text skip with `private benchmark store unavailable` rather than
reading a public copy.

## 6. Test results

Run inside the `api` container against the working tree, no provider request.

**Focused**

```
test_benchmark_privacy_20261229.py + test_benchmark_backup_20261229.py
                                                       28 passed (final commit)
test_benchmark_privacy_20261229.py                     15 passed
test_c5_contract_20261229.py                           25 passed
test_c5_actors_20261229.py                             20 passed
test_c5_violations_20261229.py                         23 passed
test_c5_unified_pipeline_20261229.py                   72 passed
test_c5_examples_20261229.py                            6 passed
test_c4_unified_real_text_candidates_20261229.py       12 passed
test_c4_unified_pipeline_20261229.py + recorded replay  81 passed
                                              total   254 passed
```

The 22 rewritten dataset/fixture modules: **680 passed, 0 skipped** in this sandbox (the store is
present, so no module hit its skip).

**Full backend regression**

```
8 failed, 5742 passed, 9 skipped, 15 errors, 142 subtests passed in 201.81s
```

Re-run on the final commit (`475e392e`). The 8 failures and 15 errors are the recorded pre-existing
baseline, reproduced with their causes checked directly: three `test_dania_*` PDF tests need
`poppler-utils` (`pdftotext` is absent from the `api` container), five `test_gate1_*` /
`test_inbox_*` tests assert strings in React components this work did not touch (the only frontend
file changed is `frontend/src/demo/currentSnapshot.js`, and none of those five tests references
it), and the 15 errors are `test_dev1_postgres_activation` with `BAWASLU_TEST_DATABASE_URL` unset.
The pass count rose from the 5729 baseline with no new failure.

**Privacy checks**

* `scripts/check_benchmark_privacy_20261229.py` over 2 530 tracked files: `problems: []`.
* Independent 80-character overlap scan of every holdout post against the demo bundle, docs,
  fixtures, samples and application code: 0 matches remaining.
* Demo assets: `node --check` clean, both static pages serve HTTP 200 and their embedded JSON
  payloads re-parse, and the repository demo test scripts pass.

## 7. Holdout contamination assessment

* **The V5 holdout must be treated as potentially contaminated** for independent generalisation
  testing: its text and proposals were public in this repository, and every clone or fork made
  before this remediation still has them.
* **The V5-079 canary labels are public** through `e3cd686e`; a model answer tuned to them is
  possible. No historical result is changed by this statement, and no past score is re-labelled.
* **The calibration subset is disclosed too**, so it cannot serve as an unseen set either.
* Existing historical results (V4, V5-079 canary, the C4 calibration batches) are preserved
  unchanged and keep their recorded provenance. Nothing in this remediation re-scores them.
* The original holdout **remains useful as a regression set** on already-recorded answers; it is
  no longer evidence of performance on unseen content.

## 8. Proposal for a fresh independent holdout

Prepared, not executed. No new post content was selected or read in this milestone.

1. **Draw from a new pool** that has never been exported: posts collected after 2026-12-29, or
   from a source not used by V1-V5.
2. **Sample privately** with the existing deterministic sampler
   (`ai_test_set_v5_20261225.stratified_sample`) into a new dataset id
   (`BAWASLU_AI_TEST_SET_V6`), written by `scripts/build_v5_dataset.py`-style tooling directly
   into the private store - never into the repository.
3. **Confirm labels privately** with the existing developer-confirmation workflow, storing the
   review sheets under `/data/uploads/history/benchmark-private/`, not `docs/review/`.
4. **Publish only the manifest**: keys, strata, fingerprints, and the calibration/holdout split
   recorded privately.
5. **Freeze the split** and record its digest in the private manifest before any run.
6. **Evaluate in one round** with the existing canary/runner paths, and report accuracy only
   against the new set, labelled by its dataset id.
7. **Access rule**: only the evaluation owner holds the store; no development fixture, demo
   bundle or documentation may quote a V6 post.

## 9. Remaining actions requiring repository-owner approval

1. **Git history cleanup** - a rewrite of the affected commits (or a fresh repository with a
   new history) is required to remove the material from history. Not performed; needs explicit
   authorisation, collaborator coordination and a fork/cache assessment.
2. **Repository visibility** - making the repository private limits future exposure but does not
   retract what forks and caches already hold.
3. **Durable off-platform backup** of `/data/uploads/history/benchmark-private` (encrypted
   export + rotation), because both current copies live in this sandbox.
4. **Fresh V6 holdout** - approve the pool, the sampling date range and the reviewer.
5. **Retire the exposed V5 canary** - decide whether V5-079 stays as a regression canary or is
   replaced by a V6 post.
6. **Collaborator notice** - anyone with a clone should be told the old history carries holdout
   content.
