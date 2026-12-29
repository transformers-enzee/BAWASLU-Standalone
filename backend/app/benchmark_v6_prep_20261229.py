"""Private V6 evaluation dataset preparation. Offline; no provider request, no repository write.

V5 cannot serve as an unseen benchmark any more: its posts and V5-079 labels were public in this
repository's history (``docs/architecture/BENCHMARK-DATA-PROTECTION-20261229.md``). V6 therefore
starts from a **new** pool that was never exported, is stored privately from the first write, and
publishes only keyed identifiers and content digests.

What this module provides, and what it deliberately does not:

* **Preparation, not collection.** :func:`prepare` takes an already-collected pool and assigns
  keys, splits it, and computes digests. It never queries a provider or the deployment database.
* **Private from the first write.** :func:`write_private` refuses any path inside the repository
  and writes with owner-only permissions, so no V6 post text can be committed by accident.
* **No automatic ground truth.** :func:`reference_package` produces a *blank* review package:
  every confirmation field is empty and the status is ``PENDING_INDEPENDENT_CONFIRMATION``. Only
  a reviewer fills it in.
* **Keyed public projection.** :func:`public_manifest` carries a keyed ``public_id`` and keyed
  ``content_digest`` per post - the same construction V5 uses - so the manifest can be published
  without carrying content, length beyond a coarse bucket, or a join key back to the real dataset.
* **Coverage, not accuracy.** :func:`coverage_report` checks that the set contains the case
  classes the evaluation needs (R01 candidate identity, R02 geography, R03 categories, clean
  cases, ambiguous cases, multiple candidates and places, several platforms, Indonesian and
  English). It says nothing about model quality.

``BAWASLU_V6_PREP_20261229_1``.
"""
import hashlib
import json
import os
from pathlib import Path

from . import benchmark_private_20261229 as store
from .assessment_methodology_20261207 import VIOLATIONS

PREP_VERSION = "BAWASLU_V6_PREP_20261229_1"
DATASET_ID = "BAWASLU_AI_TEST_SET_V6"
SPEC_VERSION = "BAWASLU_AI_TEST_SET_V6_SPEC_20261229_1"
DATASET_VERSION = 6
PUBLIC_MANIFEST_VERSION = store.PUBLIC_MANIFEST_VERSION
STORE_DATASET_PATH = "datasets/ai_test_set_v6_dataset.json"
STORE_MEMBERSHIP_PATH = "membership/v6.json"

PENDING = "PENDING_INDEPENDENT_CONFIRMATION"
REVIEW_FIELDS = ("relevance", "candidates", "geography", "violation_types", "evidence")

# The case classes a credible first calibration batch must cover, and the minimum count each
# needs. A dimension with no post is a gap the report names; it is never silently satisfied.
CASE_CLASSES = {
    "CANDIDATE_SUPPORTED": "a named registered candidate with supported involvement",
    "CANDIDATE_NOT_INVOLVED": "a candidate named but not involved in the alleged wrongdoing",
    "R03_CATEGORY": "a supported potential-violation category from R03",
    "AMBIGUOUS_ALLEGATION": "an allegation that needs context before any category",
    "MULTI_GEOGRAPHY_OR_ALIAS": "several geographic references, or a difficult candidate alias",
}
COVERAGE_PLAN = {
    "CANDIDATE_SUPPORTED": 1,
    "CANDIDATE_NOT_INVOLVED": 1,
    "R03_CATEGORY": 1,
    "AMBIGUOUS_ALLEGATION": 1,
    "MULTI_GEOGRAPHY_OR_ALIAS": 1,
    "NO_VIOLATION": 1,
    "MULTIPLE_CANDIDATES": 1,
    "MULTIPLE_GEOGRAPHY": 1,
    "PLATFORMS": 2,
    "LANGUAGES": 2,
}


def _sha(*parts):
    return hashlib.sha256("\x1f".join(str(part) for part in parts).encode("utf-8")).hexdigest()


def _fingerprint(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def prepare(pool, calibration=5, holdout=0, seed=0, directory=None):
    """Assign keys and split a collected pool. Writes nothing.

    ``pool`` rows carry ``content_fingerprint``, ``text``, ``platform``, ``language``,
    ``case_class`` and whatever reviewer-facing metadata the collector recorded. The split is
    deterministic in ``seed`` and disjoint; the calibration side comes first.
    """
    _require(isinstance(pool, (list, tuple)), "the pool must be a list of collected rows")
    _require(calibration >= 0 and holdout >= 0, "split sizes cannot be negative")
    _require(calibration + holdout <= len(pool),
             "the pool holds %d rows, the split asks for %d"
             % (len(pool), calibration + holdout))
    seen, normalized = set(), []
    for row in pool:
        fingerprint = row.get("content_fingerprint") or _fingerprint(row.get("text") or "")
        _require(fingerprint not in seen, "the pool carries a duplicate post")
        seen.add(fingerprint)
        normalized.append(dict(row, content_fingerprint=fingerprint))
    rows = sorted(normalized, key=lambda row: _sha("v6", seed, row["content_fingerprint"]))
    keys = ["V6-%03d" % (index + 1) for index in range(len(rows))]
    calibration_keys = keys[:calibration]
    holdout_keys = keys[calibration:calibration + holdout]
    tests = []
    for key, row in zip(keys, rows):
        tests.append({
            "key": key,
            "content_fingerprint": row["content_fingerprint"],
            "text": row["text"],
            "platform": row.get("platform"),
            "language": row.get("language"),
            "case_class": row.get("case_class"),
            "candidate_refs": list(row.get("candidate_refs") or ()),
            "geo_refs": list(row.get("geo_refs") or ()),
            "violation_types": list(row.get("violation_types") or ()),
            "ambiguous": bool(row.get("ambiguous")),
            "split": "CALIBRATION" if key in calibration_keys else (
                "HOLDOUT" if key in holdout_keys else "UNASSIGNED"),
            "public_id": store.public_identifier(DATASET_ID, key, directory),
        })
    dataset = {
        "dataset_id": DATASET_ID,
        "spec_version": SPEC_VERSION,
        "prep_version": PREP_VERSION,
        "version": DATASET_VERSION,
        "seed": seed,
        "status": "PROPOSED_AWAITING_INDEPENDENT_CONFIRMATION",
        "calibration": calibration_keys,
        "holdout": holdout_keys,
        "tests": tests,
    }
    validate_dataset(dataset)
    return dataset


def validate_dataset(dataset):
    """Structural checks: the split is disjoint, keys are R03, ids are keyed."""
    _require(dataset.get("dataset_id") == DATASET_ID, "not a V6 dataset")
    _require(dataset.get("prep_version") == PREP_VERSION, "unknown preparation version")
    keys = [row["key"] for row in dataset["tests"]]
    _require(len(keys) == len(set(keys)), "duplicate test key")
    calibration, holdout = set(dataset["calibration"]), set(dataset["holdout"])
    _require(not calibration & holdout, "the calibration and holdout sides overlap")
    _require(calibration | holdout <= set(keys), "the split names an unknown key")
    for row in dataset["tests"]:
        for code in row["violation_types"]:
            _require(code in VIOLATIONS, "%s carries a category outside R03: %s"
                     % (row["key"], code))
        _require(len(row["public_id"]) == 16, "%s has no keyed public id" % row["key"])
        _require(len(row["content_fingerprint"]) == 64,
                 "%s has no source-content fingerprint" % row["key"])
    return True


def coverage_report(dataset):
    """Per-dimension coverage against :data:`COVERAGE_PLAN`. Counts, never a quality claim."""
    rows = dataset["tests"]
    classes = [row.get("case_class") for row in rows]
    actual = {
        "CANDIDATE_SUPPORTED": classes.count("CANDIDATE_SUPPORTED"),
        "CANDIDATE_NOT_INVOLVED": classes.count("CANDIDATE_NOT_INVOLVED"),
        "R03_CATEGORY": sum(1 for row in rows if row["violation_types"]),
        "AMBIGUOUS_ALLEGATION": sum(
            1 for row in rows if row.get("ambiguous")
            or row.get("case_class") == "AMBIGUOUS_ALLEGATION"),
        "MULTI_GEOGRAPHY_OR_ALIAS": classes.count("MULTI_GEOGRAPHY_OR_ALIAS"),
        "NO_VIOLATION": sum(1 for row in rows if not row["violation_types"]),
        "MULTIPLE_CANDIDATES": sum(1 for row in rows if len(row["candidate_refs"]) > 1),
        "MULTIPLE_GEOGRAPHY": sum(1 for row in rows if len(row["geo_refs"]) > 1),
        "PLATFORMS": len({row.get("platform") for row in rows if row.get("platform")}),
        "LANGUAGES": len({row.get("language") for row in rows if row.get("language")}),
    }
    dimensions = {}
    for name, required in COVERAGE_PLAN.items():
        count = actual.get(name, 0)
        dimensions[name] = {"required": required, "actual": count, "ok": count >= required}
    return {"plan": dict(COVERAGE_PLAN), "dimensions": dimensions,
            "ok": all(row["ok"] for row in dimensions.values())}


def calibration_batch(dataset, size=5, seed=0):
    """The first live calibration batch: one post per case class, deterministic in ``seed``.

    Only the calibration side is considered; a holdout post can never enter a development batch.
    """
    calibration = [row for row in dataset["tests"] if row["split"] == "CALIBRATION"]
    _require(calibration, "the dataset has no calibration posts")
    chosen, used_classes = [], set()
    for row in sorted(calibration, key=lambda item: _sha("batch", seed, item["key"])):
        if len(chosen) >= size:
            break
        if row.get("case_class") in used_classes:
            continue
        used_classes.add(row.get("case_class"))
        chosen.append(row)
    for row in sorted(calibration, key=lambda item: _sha("batch", seed, item["key"])):
        if len(chosen) >= size:
            break
        if row not in chosen:
            chosen.append(row)
    return {"dataset_id": DATASET_ID, "size": len(chosen), "seed": seed,
            "case_classes": [row.get("case_class") for row in chosen],
            "keys": [row["key"] for row in chosen]}


def reference_package(dataset, keys=None):
    """A blank, private review package: no field is pre-filled and no label is guessed."""
    wanted = set(keys or dataset["calibration"])
    rows = [row for row in dataset["tests"] if row["key"] in wanted]
    return {
        "dataset_id": DATASET_ID,
        "prep_version": PREP_VERSION,
        "status": PENDING,
        "instructions": (
            "Confirm each field independently from the source post. Leave a field null when the "
            "post does not support it; do not infer a category the post does not carry. Record "
            "the exact excerpt for every confirmed item."),
        "cases": [{
            "key": row["key"],
            "public_id": row["public_id"],
            "text": row["text"],
            "platform": row.get("platform"),
            "language": row.get("language"),
            "confirmation": {field: None for field in REVIEW_FIELDS},
            "reviewer": None,
            "confirmed_at": None,
            "status": PENDING,
        } for row in rows],
    }


def public_manifest(dataset):
    """The publishable projection: keyed ids and digests only, no content and no labels."""
    return {
        "manifest_version": PUBLIC_MANIFEST_VERSION,
        "dataset_id": DATASET_ID,
        "spec_version": SPEC_VERSION,
        "version": DATASET_VERSION,
        "prep_version": PREP_VERSION,
        "split": {"calibration": list(dataset["calibration"]),
                  "holdout": list(dataset["holdout"])},
        "tests": [{
            "key": row["key"],
            "public_id": row["public_id"],
            "snapshot": {
                "content_digest": store.content_digest(DATASET_ID,
                                                       row["content_fingerprint"]),
                "length_bucket": store.length_bucket(len(row["text"])),
            },
        } for row in dataset["tests"]],
    }


def _repository_root():
    return Path(__file__).resolve().parents[2]


def write_private(dataset, directory=None):
    """Write the dataset and its membership block into the private store. Never the repository."""
    target = store.directory(directory)
    if target.resolve() == _repository_root() or _repository_root() in target.resolve().parents:
        raise SystemExit("Refusing to write V6 post text into the repository: %s" % target)
    validate_dataset(dataset)
    dataset_path = target / STORE_DATASET_PATH
    membership_path = target / STORE_MEMBERSHIP_PATH
    dataset_path.parent.mkdir(parents=True, exist_ok=True)
    membership_path.parent.mkdir(parents=True, exist_ok=True)
    dataset_path.write_text(json.dumps(dataset, indent=2, ensure_ascii=False), encoding="utf-8")
    membership_path.write_text(json.dumps({
        "dataset_id": DATASET_ID,
        "prep_version": PREP_VERSION,
        "seed": dataset["seed"],
        "calibration": list(dataset["calibration"]),
        "holdout": list(dataset["holdout"]),
    }, indent=2), encoding="utf-8")
    for path in (dataset_path, membership_path):
        os.chmod(path, 0o600)
    return {"dataset": str(dataset_path), "membership": str(membership_path),
            "bytes": dataset_path.stat().st_size,
            "sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest()}


def load_private(directory=None):
    """Read the private V6 dataset back, refusing a store without one."""
    path = store.directory(directory) / STORE_DATASET_PATH
    if not path.exists():
        raise store.PrivateBenchmarkUnavailable(
            "the private V6 dataset is not prepared at %s" % path)
    dataset = json.loads(path.read_text(encoding="utf-8"))
    validate_dataset(dataset)
    return dataset
