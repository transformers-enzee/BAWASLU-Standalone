"""Restricted private benchmark storage: the only reader of protected post text and labels.

The public repository keeps a **manifest** of the evaluation datasets - keys, strata,
content fingerprints and the dataset's own metadata - and nothing that would let a reader
reconstruct a protected post or read its label. The authoritative records live here, outside
the repository, in an owner-only directory the application never serves:

    /data/uploads/history/benchmark-private/          (0600 files, 0700 directories)
        manifest.json                                 digests, membership, provenance
        datasets/ai_test_set_v5_dataset.json          the full V5 dataset
        datasets/ai_test_set_v4_dataset.json          the full V4 dataset
        fixtures/…, samples/…, review/…, demo/…       the other preserved artifacts

Every reader goes through this module. It has three rules, and no fourth:

* **No silent fallback.** When the store is absent, the module raises
  :class:`PrivateBenchmarkUnavailable`. It never falls back to a public copy, because a public
  copy of protected holdout data does not exist any more - and if one reappears, that is a
  privacy defect, not a source of data.
* **Integrity is checked, not assumed.** The dataset a caller gets must match the digest the
  public manifest recorded for it, and every key must be present on both sides. A mismatch is
  an error, never a partial answer.
* **Membership is preserved, not published.** The calibration/holdout split is stored here so a
  run can enforce it; the public tree only carries the strata, never which post is holdout.

``BENCHMARK_PRIVATE_STORE_20261229_1``.
"""
import hashlib
import json
import os
from pathlib import Path

STORE_VERSION = "BENCHMARK_PRIVATE_STORE_20261229_1"
PUBLIC_MANIFEST_VERSION = "BENCHMARK_PUBLIC_MANIFEST_20261229_1"
ENV_DIR = "BAWASLU_PRIVATE_BENCHMARK_DIR"
DEFAULT_DIR = "/data/uploads/history/benchmark-private"

BACKEND = Path(__file__).resolve().parent
PUBLIC_MANIFESTS = {
    "BAWASLU_AI_TEST_SET_V5": BACKEND / "ai_test_set_v5_dataset.json",
    "BAWASLU_AI_TEST_SET_V4": BACKEND / "ai_test_set_v4_dataset.json",
}
STORE_DATASETS = {
    "BAWASLU_AI_TEST_SET_V5": "datasets/ai_test_set_v5_dataset.json",
    "BAWASLU_AI_TEST_SET_V4": "datasets/ai_test_set_v4_dataset.json",
}


class PrivateBenchmarkUnavailable(RuntimeError):
    """The restricted store, or one artifact in it, is not available to this process."""


class PrivateBenchmarkIntegrityError(RuntimeError):
    """The private artifact does not match the digest the public manifest recorded."""


def directory(override=None):
    return Path(override or os.getenv(ENV_DIR) or DEFAULT_DIR)


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def manifest(override=None):
    path = directory(override) / "manifest.json"
    if not path.is_file():
        raise PrivateBenchmarkUnavailable(
            "the private benchmark store is not available at %s; set %s to its directory"
            % (directory(override), ENV_DIR))
    return json.loads(path.read_text(encoding="utf-8"))


def available(override=None):
    try:
        manifest(override)
    except PrivateBenchmarkUnavailable:
        return False
    return True


def artifact(relative, override=None):
    """One preserved file from the store, as bytes, refusing a path that escapes it."""
    root = directory(override).resolve()
    path = (root / str(relative)).resolve()
    if root not in path.parents and path != root:
        raise PrivateBenchmarkUnavailable("artifact path escapes the private store: %r"
                                          % (relative,))
    if not path.is_file():
        raise PrivateBenchmarkUnavailable("private artifact is missing: %s" % relative)
    return path.read_bytes()


def artifact_json(relative, override=None):
    return json.loads(artifact(relative, override).decode("utf-8"))


def dataset(dataset_id, override=None):
    """The authoritative full dataset, verified against the store manifest."""
    if dataset_id not in STORE_DATASETS:
        raise PrivateBenchmarkUnavailable("unknown dataset: %r" % (dataset_id,))
    relative = STORE_DATASETS[dataset_id]
    path = directory(override) / relative
    if not path.is_file():
        raise PrivateBenchmarkUnavailable(
            "the private copy of %s is missing (%s); set %s" % (dataset_id, path, ENV_DIR))
    rows = {row["store_path"]: row for row in manifest(override)["files"]}
    recorded = rows.get(relative, {}).get("sha256")
    if recorded and _sha256(path) != recorded:
        raise PrivateBenchmarkIntegrityError(
            "the private copy of %s does not match the digest recorded at preservation time"
            % dataset_id)
    return json.loads(path.read_text(encoding="utf-8"))


def public_manifest(dataset_id):
    """The tracked manifest: keys, strata and fingerprints, with no protected content."""
    path = PUBLIC_MANIFESTS.get(dataset_id)
    if path is None or not path.is_file():
        raise PrivateBenchmarkUnavailable("no public manifest for %r" % (dataset_id,))
    return json.loads(path.read_text(encoding="utf-8"))


def hydrate(public, dataset_id, override=None):
    """Merge the authoritative records into a public manifest, refusing any mismatch.

    The public manifest decides *which* keys exist; the private store supplies the record for
    each of them. A key present on one side only, or a fingerprint that does not match, is an
    error: a dataset that is half public and half private is never assembled.
    """
    private = dataset(dataset_id, override)
    recorded = (public.get("private_store") or {}).get("sha256")
    if recorded and _sha256(directory(override) / STORE_DATASETS[dataset_id]) != recorded:
        raise PrivateBenchmarkIntegrityError(
            "the private %s dataset is not the one this public manifest was derived from"
            % dataset_id)
    by_key = {str(test.get("key")): test for test in private.get("tests") or []}
    public_keys = [str(test.get("key")) for test in public.get("tests") or []]
    if set(public_keys) != set(by_key):
        missing = sorted(set(public_keys) - set(by_key))
        extra = sorted(set(by_key) - set(public_keys))
        raise PrivateBenchmarkIntegrityError(
            "public and private membership disagree (missing %s, unexpected %s)"
            % (missing[:5], extra[:5]))
    merged = {key: value for key, value in private.items() if key != "tests"}
    merged["tests"] = []
    for test in public.get("tests") or []:
        key = str(test.get("key"))
        full = by_key[key]
        expected = (test.get("snapshot") or {}).get("content_fingerprint")
        actual = (full.get("snapshot") or {}).get("content_fingerprint")
        if expected and actual and expected != actual:
            raise PrivateBenchmarkIntegrityError(
                "content fingerprint mismatch at %s" % key)
        merged["tests"].append(full)
    return merged


def load_dataset(dataset_id, override=None):
    """The full dataset a caller may run on: the public manifest hydrated from the store."""
    return hydrate(public_manifest(dataset_id), dataset_id, override)


def texts(dataset_id="BAWASLU_AI_TEST_SET_V5", override=None):
    """Post text by key, read from the store only."""
    return {str(test["key"]): test["snapshot"]["text_content"]
            for test in dataset(dataset_id, override)["tests"]}


def membership(override=None):
    """The calibration/holdout split recorded privately at preservation time."""
    recorded = manifest(override).get("membership") or {}
    if not recorded.get("calibration") or not recorded.get("holdout"):
        raise PrivateBenchmarkUnavailable("the store records no membership")
    return recorded


def verify(override=None):
    """Problems with the store: a missing file, a changed file, or a broken membership."""
    problems = []
    try:
        recorded = manifest(override)
    except PrivateBenchmarkUnavailable as exc:
        return [str(exc)]
    for row in recorded.get("files") or []:
        path = directory(override) / row["store_path"]
        if not path.is_file():
            problems.append("missing: %s" % row["store_path"])
        elif _sha256(path) != row["sha256"]:
            problems.append("changed: %s" % row["store_path"])
    if len(recorded.get("membership", {}).get("calibration") or []) != 30:
        problems.append("calibration membership is not 30 posts")
    if len(recorded.get("membership", {}).get("holdout") or []) != 120:
        problems.append("holdout membership is not 120 posts")
    return problems
