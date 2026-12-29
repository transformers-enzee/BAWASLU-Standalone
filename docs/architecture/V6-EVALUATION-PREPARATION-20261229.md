# V6 evaluation preparation (29 December 2026)

V5 can no longer serve as an unseen benchmark: its posts and the V5-079 labels were public in
this repository's history (`BENCHMARK-DATA-PROTECTION-20261229.md` §4, §7). V6 starts from a new
pool, is private from the first write, and publishes only keyed identifiers and digests.

This document describes the infrastructure. **No V6 post has been collected, inspected or
selected.** Every test runs on an authored synthetic pool
(`backend/tests/fixtures/v6_prep_synthetic_pool_20261229.json`), whose provenance block records
`provider_requests_made: 0` and `real_posts_used: 0`.

## 1. What was built

`backend/app/benchmark_v6_prep_20261229.py`, `BAWASLU_V6_PREP_20261229_1`:

| Function | What it does | What it refuses |
| --- | --- | --- |
| `prepare(pool, calibration, holdout, seed, directory)` | assigns `V6-###` keys, splits deterministically, computes fingerprints and keyed public ids | a duplicate post, a split larger than the pool |
| `validate_dataset(dataset)` | disjoint split, known keys, R03-only categories, 16-hex public ids, 64-hex fingerprints | any category outside R03 |
| `coverage_report(dataset)` | per-dimension coverage against `COVERAGE_PLAN` | — (reports gaps, never fills them) |
| `calibration_batch(dataset, size, seed)` | one post per case class, deterministic, calibration side only | a holdout post entering a batch |
| `reference_package(dataset, keys)` | blank private review package, status `PENDING_INDEPENDENT_CONFIRMATION` | pre-filled labels (every field starts `null`) |
| `public_manifest(dataset)` | keyed `public_id` + keyed `content_digest` + `length_bucket` | content, labels, fingerprints, join keys |
| `write_private(dataset, directory)` | writes `datasets/ai_test_set_v6_dataset.json` and `membership/v6.json` at mode `0600` | any path inside the repository (`SystemExit`) |
| `load_private(directory)` | reads the private dataset back and re-validates it | a store without a V6 dataset |

Identity construction is the store's own: `public_id = HMAC(key, "public-id|dataset|key")[:16]`
and `content_digest = HMAC(key, "content|dataset|fingerprint")[:32]`, with the key held only in
`identifiers/identifiers.key` under the private store. A published manifest therefore carries no
text, no exact length and nothing that joins back to the collected pool.

## 2. Coverage the evaluation needs

`COVERAGE_PLAN` names a minimum for each dimension. A dimension with no post is reported as a
gap; it is never silently treated as satisfied.

| Dimension | Minimum | Why |
| --- | --- | --- |
| `CANDIDATE_SUPPORTED` | 1 | R01 identity resolution with supported involvement |
| `CANDIDATE_NOT_INVOLVED` | 1 | a named candidate who is not the wrongdoer |
| `R03_CATEGORY` | 1 | a supported category from the registry |
| `AMBIGUOUS_ALLEGATION` | 1 | `NEEDS_CONTEXT`, not a guessed category |
| `MULTI_GEOGRAPHY_OR_ALIAS` | 1 | R02 roles and a difficult alias |
| `NO_VIOLATION` | 1 | a clean post that must stay clean |
| `MULTIPLE_CANDIDATES` | 1 | more than one identity in one post |
| `MULTIPLE_GEOGRAPHY` | 1 | more than one place in one post |
| `PLATFORMS` | 2 | not a single-platform benchmark |
| `LANGUAGES` | 2 | Indonesian and English |

The synthetic fixture meets every dimension; removing the ambiguous posts makes
`coverage_report` return `ok: false` with `AMBIGUOUS_ALLEGATION: {required: 1, actual: 0}`,
which the tests assert.

## 3. Reference-package schema

`reference_package()` produces one case per calibration key:

```json
{
  "key": "V6-001", "public_id": "<16 hex>", "text": "<private source text>",
  "platform": "X", "language": "id",
  "confirmation": {"relevance": null, "candidates": null, "geography": null,
                   "violation_types": null, "evidence": null},
  "reviewer": null, "confirmed_at": null, "status": "PENDING_INDEPENDENT_CONFIRMATION"
}
```

Rules the schema encodes:

* nothing is pre-filled, so a confirmed label can only come from a reviewer;
* `violation_types` accepts only R03 codes (`validate_dataset` refuses anything else);
* an empty `violation_types` list is a valid confirmation - "no violation" is a label, not a gap;
* `reviewer` and `confirmed_at` make the confirmation attributable;
* the package is written to the private store, never tracked.

## 4. Tests

`backend/tests/test_benchmark_v6_prep_20261229.py`, **16 passed**, on the synthetic pool only:

* determinism and a disjoint split; a different seed reorders the pool;
* duplicate post refused; oversized split refused;
* every post carries a 16-hex keyed id and a 64-hex fingerprint, all distinct;
* the coverage plan is met by the synthetic pool, and a removed case class is reported as a gap;
* a category outside R03 is refused;
* writing into the repository raises `SystemExit`;
* the private write is `0600` for both files and round-trips through `load_private`;
* a store without a V6 dataset raises `PrivateBenchmarkUnavailable`;
* the public manifest contains no text, no fingerprint, no labels and no join keys;
* the reference package is blank and `PENDING_INDEPENDENT_CONFIRMATION`;
* the first batch is five posts, five case classes, calibration side only, and a holdout post
  cannot enter it.

## 5. What needs approval before collection

1. **Source pool** - which sources and what collection window (proposal: posts collected after
   2026-12-29, or a source never used by V1-V5).
2. **Reviewer** - who confirms the labels independently, and how their identity is recorded.
3. **Split sizes** - the module accepts any sizes; V5 used 30/120. The first batch is five posts
   by design, so the calibration side should stay small until the first paid round is reviewed.
4. **Storage destination** - `/data/uploads/history/benchmark-private` is the sandbox store and
   its mirror is on the same filesystem; the encrypted off-platform export is still outstanding
   (`BENCHMARK-DATA-PROTECTION-20261229.md` §9.3).

Until those are approved, no post is collected and no content enters the repository.
