"""Private V6 calibration review package: exposure screening, selection and proposed references.

The V6 calibration batch must be made of posts that have **never** appeared in V4 or V5, in a
public dataset, in a provider evaluation or in an existing fixture. This module does that
screening, records why a post was refused, and assembles the review package - and it never
writes post text into the repository.

What it does, and what it deliberately does not:

* **Exposure screening, deterministically.** :func:`exposed_corpus` reads the V4 and V5 private
  datasets and returns their content fingerprints, result ids and texts. :func:`screen` refuses
  a post whose fingerprint or result id is there, whose text is a near-duplicate of one of them,
  a post an assessment already touched, or a post without the metadata a review needs.
* **Selection by case class, one post each.** :func:`select` takes at most one post per case
  class the milestone names and reports the classes it could not fill, so a shortage is a
  reported fact rather than a substituted example.
* **Proposed references, never confirmed ones.** :func:`proposed_package` marks every proposed
  value ``PROPOSED_AI_ASSISTED`` and the reviewer ``PROPOSED_REVIEWER_PENDING_CONFIRMATION``.
  Nothing here can produce ``HUMAN_CONFIRMED``: only the developer sets that, and
  :func:`validate_package` refuses a package that claims it.
* **Private from the first write.** :func:`write_private` refuses any path inside the repository
  and writes owner-only files, so no calibration text can be committed.

``BAWASLU_V6_CALIBRATION_20261229_1``.
"""
import hashlib
import json
import os
from pathlib import Path

from . import benchmark_private_20261229 as store

CALIBRATION_VERSION = "BAWASLU_V6_CALIBRATION_20261229_1"
EXPOSURE_VERSION = "BAWASLU_V6_EXPOSURE_SCREEN_20261229_1"
DATASET_ID = "BAWASLU_AI_TEST_SET_V6"
STORE_PACKAGE_PATH = "review/v6_calibration_proposed_package.json"

PROPOSED = "PROPOSED_AI_ASSISTED"
REVIEWER = "Bryan"
REVIEWER_STATUS = "PROPOSED_REVIEWER_PENDING_CONFIRMATION"
HUMAN_CONFIRMED = "HUMAN_CONFIRMED"
PENDING = "PENDING_DEVELOPER_CONFIRMATION"

# The five case classes the milestone asks for, in the order the package presents them.
CASE_CLASSES = {
    "CANDIDATE_SUPPORTED": "a named registered candidate with supported involvement",
    "CANDIDATE_NOT_INVOLVED": "a candidate named but not involved in any wrongdoing",
    "R03_CATEGORY": "a specific source-supported R03 potential violation",
    "AMBIGUOUS_ALLEGATION": "a generic allegation that needs context before any category",
    "MULTI_GEOGRAPHY_OR_ALIAS": "several geographic roles, or a difficult candidate alias",
}

# Every field a reviewer must be able to confirm for a calibration post.
REFERENCE_FIELDS = (
    "relevance", "geography", "province_regency", "candidate_identity", "screening",
    "r03_categories", "claim_attribution", "dates", "unknowns", "phase2", "human_review",
)

# Datasets whose posts are already in the public repository tree. V1-V3 carry their result ids
# and content fingerprints inline, so they are read from the checkout; V4 and V5 are manifests
# whose authoritative copies live in the private store.
PUBLIC_DATASETS = {
    "BAWASLU_AI_TEST_SET_V1": "ai_test_set_v1_dataset.json",
    "BAWASLU_AI_TEST_SET_V2": "ai_test_set_v2_dataset.json",
    "BAWASLU_AI_TEST_SET_V3": "ai_test_set_v3_dataset.json",
}
BACKEND = Path(__file__).resolve().parent

MIN_LENGTH = 200
MAX_LENGTH = 1200
LANGUAGES = ("id", "en", "ms")
SHINGLE_SIZE = 5
NEAR_DUPLICATE_THRESHOLD = 0.5


def _sha(*parts):
    return hashlib.sha256("\x1f".join(str(part) for part in parts).encode("utf-8")).hexdigest()


def _words(text):
    return " ".join((text or "").lower().split())


def shingles(text, size=SHINGLE_SIZE):
    """Word shingles, so a near-duplicate is a similarity rather than an exact match."""
    words = _words(text).split()
    if len(words) < size:
        return {" ".join(words)} if words else set()
    return {" ".join(words[index:index + size]) for index in range(len(words) - size + 1)}


def similarity(left, right):
    """Jaccard overlap of two texts' shingles."""
    a, b = shingles(left), shingles(right)
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


def harvest(dataset, source, fingerprints, result_ids, texts):
    """Collect one dataset's fingerprints, result ids and texts into the exposure sets."""
    rows = dataset.get("tests") or dataset.get("items") or dataset.get("cases") or []
    for row in rows:
        snapshot = row.get("snapshot") or {}
        fingerprint = snapshot.get("content_fingerprint")
        if fingerprint:
            fingerprints.add(fingerprint)
        text = snapshot.get("text_content") or snapshot.get("text")
        if text:
            texts.append(text)
        result_id = row.get("result_id") or (row.get("source") or {}).get("result_id")
        if result_id not in (None, ""):
            result_ids.add(str(result_id))
    return {"dataset_id": dataset.get("dataset_id"), "rows": len(rows), "source": source}


def exposed_corpus(directory=None):
    """Fingerprints, result ids and texts of every dataset that must not reappear in V6.

    Three sources, because a post can be exposed in three places: the private store (V4, V5),
    the tracked public datasets (V1-V3, which carry their own ids and fingerprints) and the
    texts of both, which the near-duplicate check compares against.
    """
    fingerprints, result_ids, texts, datasets = set(), set(), [], []
    for dataset_id, name in PUBLIC_DATASETS.items():
        path = BACKEND / name
        if not path.exists():
            continue
        datasets.append(harvest(json.loads(path.read_text(encoding="utf-8")),
                                "PUBLIC_REPOSITORY", fingerprints, result_ids, texts))
    for dataset_id in ("BAWASLU_AI_TEST_SET_V5", "BAWASLU_AI_TEST_SET_V4"):
        try:
            data = store.dataset(dataset_id, override=directory)
        except store.PrivateBenchmarkUnavailable:
            continue
        datasets.append({"dataset_id": dataset_id, "rows": len(data["tests"]),
                         "source": "PRIVATE_STORE"})
        for row in data["tests"]:
            snapshot = row.get("snapshot") or {}
            fingerprint = snapshot.get("content_fingerprint")
            if fingerprint:
                fingerprints.add(fingerprint)
            text = snapshot.get("text_content")
            if text:
                texts.append(text)
            result_id = row.get("result_id") or (row.get("source") or {}).get("result_id")
            if result_id not in (None, ""):
                result_ids.add(str(result_id))
    return {"version": EXPOSURE_VERSION, "fingerprints": fingerprints,
            "result_ids": result_ids, "texts": texts, "datasets": datasets}


def _reject(rejected, row, reason, detail=""):
    rejected.append({"result_id": row.get("result_id"), "reason": reason, "detail": detail})


def screen(rows, exposed, assessed_ids=(), near_duplicates=True):
    """Split collected rows into eligible calibration candidates and recorded refusals."""
    rejected, eligible = [], []
    for row in rows:
        text = (row.get("text") or "").strip()
        if not text:
            _reject(rejected, row, "EMPTY_TEXT")
            continue
        if not MIN_LENGTH <= len(text) <= MAX_LENGTH:
            _reject(rejected, row, "LENGTH_OUT_OF_RANGE", "length %d" % len(text))
            continue
        if (row.get("language") or "") not in LANGUAGES:
            _reject(rejected, row, "LANGUAGE_OUT_OF_SCOPE", str(row.get("language")))
            continue
        if not row.get("result_id") or not row.get("platform") or not row.get("published_at"):
            _reject(rejected, row, "MISSING_METADATA")
            continue
        if str(row["result_id"]) in assessed_ids:
            _reject(rejected, row, "ALREADY_ASSESSED")
            continue
        if str(row["result_id"]) in exposed["result_ids"]:
            _reject(rejected, row, "EXPOSED_RESULT_ID")
            continue
        if row.get("content_fingerprint") in exposed["fingerprints"]:
            _reject(rejected, row, "EXPOSED_FINGERPRINT")
            continue
        if near_duplicates:
            closest = max((similarity(text, other) for other in exposed["texts"]), default=0.0)
            if closest >= NEAR_DUPLICATE_THRESHOLD:
                _reject(rejected, row, "NEAR_DUPLICATE_OF_EXPOSED", "similarity %.2f" % closest)
                continue
        eligible.append(dict(row))
    counts = {}
    for item in rejected:
        counts[item["reason"]] = counts.get(item["reason"], 0) + 1
    return {"version": EXPOSURE_VERSION, "eligible": eligible, "rejected": rejected,
            "counts": {"examined": len(rows), "eligible": len(eligible),
                       "rejected": len(rejected), "by_reason": counts},
            "rule": ("a post is eligible only when no exposed dataset, assessment or "
                     "near-duplicate already holds it")}


def select(eligible, size=5, seed=0):
    """One post per case class, deterministic in ``seed``; shortages are reported, not filled."""
    chosen, shortages = [], []
    ordered = sorted(eligible, key=lambda row: _sha("v6cal", seed, row.get("content_fingerprint")
                                                    or row.get("result_id")))
    for case_class in CASE_CLASSES:
        pool = [row for row in ordered if row.get("case_class") == case_class]
        pick = None
        for row in pool:
            if all(similarity(row["text"], other["text"]) < NEAR_DUPLICATE_THRESHOLD
                   for other in chosen):
                pick = row
                break
        if pick is None:
            shortages.append({"case_class": case_class,
                              "reason": "NO_ELIGIBLE_POST" if not pool
                                        else "ALL_CANDIDATES_NEAR_DUPLICATE",
                              "available": len(pool)})
            continue
        chosen.append(dict(pick))
        if len(chosen) >= size:
            break
    covered = [item["case_class"] for item in chosen]
    return {"version": CALIBRATION_VERSION, "seed": seed, "size": len(chosen),
            "chosen": chosen, "shortages": shortages, "covered": covered,
            "missing": [name for name in CASE_CLASSES if name not in set(covered)]}


def proposed_case(row, proposed, key):
    """One calibration case with its authored proposal, every value marked PROPOSED."""
    return {
        "key": key,
        "public_id": row.get("public_id") or store.public_identifier(
            DATASET_ID, "V6CAL-%s" % row["result_id"]),
        "result_id": row["result_id"],
        "platform": row.get("platform"),
        "language": row.get("language"),
        "published_at": row.get("published_at"),
        "case_class": row.get("case_class"),
        "text": row["text"],
        "screening": row.get("screening") or {},
        "proposed_reference": {
            "status": PROPOSED,
            "provenance": ("AI-assisted proposal written from the post text and the "
                           "deterministic pipeline reads recorded beside it"),
            **{field: proposed.get(field) for field in REFERENCE_FIELDS},
        },
        "confirmation": {field: None for field in REFERENCE_FIELDS},
        "reviewer": {"name": REVIEWER, "status": REVIEWER_STATUS},
        "human_confirmed": False,
        "frozen": False,
        "confirmed_at": None,
    }


def proposed_package(cases, selection, reviewer=REVIEWER):
    """Assemble the review package a developer confirms in one sitting."""
    return {
        "dataset_id": DATASET_ID,
        "calibration_version": CALIBRATION_VERSION,
        "exposure_version": EXPOSURE_VERSION,
        "status": PENDING,
        "reference_status": PROPOSED,
        "reviewer": {"name": reviewer, "status": REVIEWER_STATUS},
        "instructions": (
            "Confirm each field independently from the post text. A proposed value is an "
            "AI-assisted proposal, not a reference: change it where the post does not support "
            "it, leave a field null where the post does not carry it, and record the exact "
            "excerpt for every confirmed item. Confirming a case is what sets HUMAN_CONFIRMED."),
        "selection": {key: selection[key] for key in
                      ("version", "seed", "size", "covered", "missing", "shortages")},
        "cases": list(cases),
        "provenance": {
            "source": "CAPTURED_SOCIAL_LISTENING_AND_CANDIDATE_LISTENING",
            "collection": "EXISTING_CAPTURED_CORPUS_ONLY",
            "provider_requests_made": 0,
            "holdout_posts_inspected": 0,
            "committed_to_repository": False,
        },
    }


def validate_package(package):
    """Refuse a package that claims a confirmation nobody gave, or carries no evidence."""
    if package.get("dataset_id") != DATASET_ID:
        raise ValueError("not a V6 calibration package")
    if package.get("calibration_version") != CALIBRATION_VERSION:
        raise ValueError("unknown calibration version")
    if package.get("status") == HUMAN_CONFIRMED or package.get("reference_status") == HUMAN_CONFIRMED:
        raise ValueError("this module never produces a confirmed reference")
    if package.get("status") != PENDING or package.get("reference_status") != PROPOSED:
        raise ValueError("a package starts as PROPOSED_AI_ASSISTED and PENDING")
    if package["reviewer"]["status"] == HUMAN_CONFIRMED:
        raise ValueError("the reviewer is a proposal until the developer confirms")
    keys = [case["key"] for case in package["cases"]]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate case key")
    if len(package["cases"]) > 5:
        raise ValueError("the calibration batch holds at most five posts")
    for case in package["cases"]:
        if case.get("human_confirmed") or case.get("frozen"):
            raise ValueError("a proposed case is neither confirmed nor frozen")
        if case["proposed_reference"]["status"] != PROPOSED:
            raise ValueError("every proposed reference is PROPOSED_AI_ASSISTED")
        if set(case["confirmation"]) != set(REFERENCE_FIELDS):
            raise ValueError("every reference field needs an empty confirmation slot")
        if any(value is not None for value in case["confirmation"].values()):
            raise ValueError("nothing may be pre-confirmed")
        if not case.get("text"):
            raise ValueError("a case carries its source text for review")
    if package["selection"]["missing"] and not package["selection"]["shortages"]:
        raise ValueError("a missing case class must state its shortage")
    return True


def _repository_root():
    return Path(__file__).resolve().parents[2]


def write_private(package, directory=None):
    """Write the package into the private store. Never the repository."""
    validate_package(package)
    target = store.directory(directory)
    if target.resolve() == _repository_root() or _repository_root() in target.resolve().parents:
        raise SystemExit("Refusing to write calibration post text into the repository: %s"
                         % target)
    path = target / STORE_PACKAGE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(package, indent=2, ensure_ascii=False), encoding="utf-8")
    os.chmod(path, 0o600)
    return {"path": str(path), "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def load_private(directory=None):
    """Read the package back from the private store, refusing a store without one."""
    path = store.directory(directory) / STORE_PACKAGE_PATH
    if not path.exists():
        raise store.PrivateBenchmarkUnavailable("no calibration package at %s" % path)
    package = json.loads(path.read_text(encoding="utf-8"))
    validate_package(package)
    return package


__all__ = ["CALIBRATION_VERSION", "EXPOSURE_VERSION", "DATASET_ID", "PROPOSED", "PENDING",
           "HUMAN_CONFIRMED", "REVIEWER", "REVIEWER_STATUS", "CASE_CLASSES", "REFERENCE_FIELDS",
           "shingles", "similarity", "exposed_corpus", "screen", "select", "proposed_case",
           "proposed_package", "validate_package", "write_private", "load_private"]
