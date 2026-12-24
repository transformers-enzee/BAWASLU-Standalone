"""V5 evaluation preparation: stratified sampling, evidence checks and disagreement records.

This module prepares the V5 unseen-post dataset and its reporting. It never invents a
post, never calls a provider and never runs the benchmark: it samples a human-supplied
pool, refuses a dataset that is not fully evidenced or human-reviewed, and keeps every
agent/human disagreement instead of resolving it silently.

The metrics themselves live in :mod:`ai_test_set_geography_20261225` and are versioned
apart from the seven general assessment dimensions, so province performance is never
folded into them. A post with no identifiable geography is reported under UNKNOWN
handling and is never counted as a province-extraction failure.
"""
import copy
import hashlib
import json
from pathlib import Path

DATASET_ID = "BAWASLU_AI_TEST_SET_V5"
SPEC_VERSION = "AI_TEST_SET_V5_SPEC_20261225_1"
TARGET_SIZE = 150
REVIEW_STATUSES = ("PENDING", "CONFIRMED", "DISAGREEMENT")


def load_spec(path=None):
    path = Path(path) if path else Path(__file__).with_name(
        "ai_test_set_v5_spec_20261225.json")
    return json.loads(Path(path).read_text(encoding="utf-8"))


def strata(spec=None):
    return [row["id"] for row in (spec or load_spec())["strata"]]


def _fingerprint(test):
    return str((test.get("snapshot") or {}).get("content_fingerprint") or "").strip()


def _hash(*parts):
    return hashlib.sha256("\x1f".join(str(part) for part in parts).encode("utf-8")).hexdigest()


def stratified_sample(pool, per_stratum, spec=None, seed=0, exclude_fingerprints=()):
    """Deterministic stratified sample of a human-supplied pool.

    ``per_stratum`` maps a stratum id to how many posts it needs. Each stratum is ordered
    by a stable hash of (seed, key), so the same pool and seed always produce the same
    sample without relying on dict order. Source evidence travels with the post: the
    returned rows are the pool's own snapshot objects, unchanged.
    """
    known = set(strata(spec))
    excluded = {str(item) for item in exclude_fingerprints if str(item).strip()}
    buckets = {name: [] for name in per_stratum if name in known}
    for test in pool or []:
        name = str(test.get("stratum") or "")
        if name not in buckets:
            continue
        fingerprint = _fingerprint(test)
        if not fingerprint or fingerprint in excluded:
            continue
        buckets[name].append(test)
    chosen, shortages = [], {}
    for name, want in per_stratum.items():
        if name not in buckets:
            shortages[name] = {"wanted": int(want), "available": 0}
            continue
        rows = sorted(buckets[name], key=lambda t: _hash(seed, name, t.get("key") or ""))
        take = rows[:max(0, int(want))]
        chosen.extend(take)
        if len(take) < want:
            shortages[name] = {"wanted": int(want), "available": len(take)}
    total = sum(int(want) for want in per_stratum.values())
    return {"dataset_id": DATASET_ID, "spec_version": SPEC_VERSION, "seed": seed,
            "strata": {name: int(want) for name, want in per_stratum.items()},
            "tests": chosen, "shortages": shortages,
            "complete": not shortages and len(chosen) == total}


def _geography_proposal(test):
    proposed = (test.get("proposed_expected") or {}).get("geography")
    return isinstance(proposed, dict) and ("provinces" in proposed or "unknown" in proposed)


def validate_dataset(dataset, spec=None, exclude_fingerprints=()):
    """Every reason a V5 dataset is not ready for an independent province benchmark.

    An empty list means the dataset is populated, every post carries source evidence and a
    human-review record, expectations are proposals only, and the strata are covered. It
    says nothing about model accuracy.
    """
    spec = spec or load_spec()
    known = set(strata(spec))
    excluded = {str(item) for item in exclude_fingerprints if str(item).strip()}
    problems = []

    def bad(path, problem):
        problems.append({"path": path, "problem": problem})

    if dataset.get("dataset_id") != DATASET_ID:
        bad("dataset_id", "expected %s" % DATASET_ID)
    tests = dataset.get("tests")
    if not isinstance(tests, list) or not tests:
        bad("tests", "no posts: the dataset is a specification, not a populated set")
        tests = []
    seen = set()
    per_stratum = {name: 0 for name in known}
    for index, test in enumerate(tests):
        path = "tests[%d]" % index
        key = str(test.get("key") or "").strip()
        if not key:
            bad(path, "missing key")
        elif key in seen:
            bad(path, "duplicate key %s" % key)
        seen.add(key)
        stratum = str(test.get("stratum") or "")
        if stratum not in known:
            bad(path, "unknown stratum %r" % stratum)
        else:
            per_stratum[stratum] += 1
        snapshot = test.get("snapshot") or {}
        if not str(snapshot.get("text_content") or "").strip():
            bad(path, "missing source text")
        if not str(snapshot.get("canonical_url") or "").startswith("http"):
            bad(path, "missing canonical_url source evidence")
        fingerprint = _fingerprint(test)
        if not fingerprint:
            bad(path, "missing content_fingerprint source evidence")
        elif fingerprint in excluded:
            bad(path, "post repeats a V1-V4 fingerprint")
        if test.get("expected"):
            bad(path, "expected must stay empty until a human confirms it")
        if not _geography_proposal(test):
            bad(path, "proposed_expected.geography is required")
        review = test.get("human_review") or {}
        if review.get("status") not in REVIEW_STATUSES:
            bad(path, "human_review.status must be one of %s" % ", ".join(REVIEW_STATUSES))
        if not str(review.get("reviewer") or "").strip():
            bad(path, "human_review.reviewer is required")
        for row in review.get("disagreements") or []:
            for field in ("reviewer", "field", "agent_value", "reviewer_value"):
                if field not in row:
                    bad(path, "disagreement row missing %s" % field)
    for name, count in per_stratum.items():
        if tests and count == 0:
            bad("strata.%s" % name, "stratum has no posts")
    return problems


def record_disagreement(test, reviewer, field, agent_value, reviewer_value, note=""):
    """Append a human/agent disagreement to a test's review record. Append only.

    The agent's proposal is kept beside the human value, so a later reader sees both the
    disagreement and who recorded it. The review status becomes DISAGREEMENT.
    """
    if not str(reviewer or "").strip() or not str(field or "").strip():
        raise ValueError("A disagreement needs a reviewer and a field")
    updated = copy.deepcopy(test)
    review = updated.setdefault("human_review", {})
    review["status"] = "DISAGREEMENT"
    review["reviewer"] = reviewer
    review.setdefault("disagreements", []).append(
        {"reviewer": reviewer, "field": field, "agent_value": agent_value,
         "reviewer_value": reviewer_value, "note": note})
    return updated


def summary(dataset):
    """Coverage of a V5 dataset: posts, strata and review state. No scoring."""
    tests = dataset.get("tests") or []
    per_stratum = {name: 0 for name in strata()}
    statuses = {name: 0 for name in REVIEW_STATUSES}
    disagreements = 0
    for test in tests:
        name = str(test.get("stratum") or "")
        if name in per_stratum:
            per_stratum[name] += 1
        status = str((test.get("human_review") or {}).get("status") or "")
        if status in statuses:
            statuses[status] += 1
        disagreements += len((test.get("human_review") or {}).get("disagreements") or [])
    return {"dataset_id": dataset.get("dataset_id"), "spec_version": SPEC_VERSION,
            "posts": len(tests), "target_size": TARGET_SIZE,
            "per_stratum": per_stratum, "review_status": statuses,
            "disagreements": disagreements}
