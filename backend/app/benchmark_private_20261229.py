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
        history/…                                     paid runs, usage and C4 diagnostics
        identifiers/identifiers.key                   the public-identifier HMAC key
        identifiers/index.json                        public id -> key, per dataset

Every reader goes through this module. It has three rules, and no fourth:

* **No silent fallback.** When the store is absent, the module raises
  :class:`PrivateBenchmarkUnavailable`. It never falls back to a public copy, because a public
  copy of protected holdout data does not exist any more - and if one reappears, that is a
  privacy defect, not a source of data.
* **Integrity is checked, not assumed.** The dataset a caller gets must match the digest the
  public manifest recorded for it, and every key must be present on both sides. A mismatch is
  an error, never a partial answer.
* **Membership is preserved, not published.** The calibration/holdout split is stored here so a
  run can enforce it; the public tree only carries strata and opaque identifiers, never which
  post is holdout.

Public identifiers (manifest version 2) are keyed digests, not the record's own key or content
fingerprint: the tree names a post without letting anyone join it to the previously exposed
dataset. The HMAC key lives only in this store.

``BENCHMARK_PRIVATE_STORE_20261229_2``.
"""
import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path

STORE_VERSION = "BENCHMARK_PRIVATE_STORE_20261229_2"
PUBLIC_MANIFEST_VERSION = "BENCHMARK_PUBLIC_MANIFEST_20261229_2"
PUBLIC_MANIFEST_VERSION_V1 = "BENCHMARK_PUBLIC_MANIFEST_20261229_1"
IDENTIFIER_VERSION = "BENCHMARK_PUBLIC_IDENTIFIERS_20261229_1"
IDENTIFIER_INDEX = "identifiers/index.json"
IDENTIFIER_KEY = "identifiers/identifiers.key"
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


# --- public identifiers: keyed digests, never the record's own identifiers ------------------

def identifier_key_bytes(override=None):
    """The HMAC key that turns a real key or fingerprint into a publishable identifier."""
    path = directory(override) / IDENTIFIER_KEY
    if not path.is_file():
        raise PrivateBenchmarkUnavailable(
            "the public-identifier key is missing (%s); run "
            "scripts/build_public_identifiers_20261229.py" % path)
    raw = path.read_text(encoding="utf-8").strip()
    if len(raw) < 64:
        raise PrivateBenchmarkIntegrityError("the public-identifier key is too short")
    return bytes.fromhex(raw)


def identifier_key_id(override=None):
    """A short, non-secret label for the key, so a manifest names which key made it."""
    return hashlib.sha256(identifier_key_bytes(override)).hexdigest()[:16]


def _keyed(kind, dataset_id, value, override=None):
    message = ("%s|%s|%s" % (kind, dataset_id, value)).encode("utf-8")
    return hmac.new(identifier_key_bytes(override), message, hashlib.sha256).hexdigest()


def public_identifier(dataset_id, key, override=None):
    """The publishable id for a post key: 16 hex characters, not invertible."""
    return _keyed("public-id", dataset_id, key, override)[:16]


def content_digest(dataset_id, fingerprint, override=None):
    """The publishable digest for a content fingerprint: 32 hex characters, not invertible."""
    return _keyed("content", dataset_id, fingerprint, override)[:32]


def length_bucket(length):
    """A coarse size band: exact length is a join key against the exposed dataset."""
    size = int(length or 0)
    if size <= 0:
        return "unknown"
    low = (size // 200) * 200
    return "%d-%d" % (low, low + 199)


def identifier_index(dataset_id=None, override=None):
    """The public id -> key mapping, which only this store holds."""
    payload = artifact_json(IDENTIFIER_INDEX, override)
    if dataset_id is None:
        return payload
    try:
        return payload["datasets"][dataset_id]
    except KeyError:
        raise PrivateBenchmarkUnavailable("no identifier index for %r" % (dataset_id,))


def hydrate(public, dataset_id, override=None):
    """Merge the authoritative records into a public manifest, refusing any mismatch.

    The public manifest decides *which* posts exist and in what order; the private store
    supplies the record for each of them. A public id the store does not know, a digest that
    does not match, or a key present on one side only is an error: a dataset that is half
    public and half private is never assembled.
    """
    private = dataset(dataset_id, override)
    recorded = (public.get("private_store") or {}).get("sha256")
    if recorded and _sha256(directory(override) / STORE_DATASETS[dataset_id]) != recorded:
        raise PrivateBenchmarkIntegrityError(
            "the private %s dataset is not the one this public manifest was derived from"
            % dataset_id)
    by_key = {str(test.get("key")): test for test in private.get("tests") or []}
    version = public.get("public_manifest_version")
    if version == PUBLIC_MANIFEST_VERSION:
        entries = {row["public_id"]: row
                   for row in identifier_index(dataset_id, override)["entries"]}
        public_ids = [str(test.get("public_id")) for test in public.get("tests") or []]
        unknown = sorted(set(public_ids) - set(entries))
        if unknown:
            raise PrivateBenchmarkIntegrityError(
                "the public manifest names identifiers the store does not hold (%s)"
                % (unknown[:5],))
        if {row["key"] for row in entries.values()} != set(by_key):
            raise PrivateBenchmarkIntegrityError(
                "public and private membership disagree for %s" % dataset_id)
        chosen = []
        for test in public.get("tests") or []:
            entry = entries[str(test.get("public_id"))]
            full = by_key[entry["key"]]
            fingerprint = (full.get("snapshot") or {}).get("content_fingerprint") or ""
            expected = (test.get("snapshot") or {}).get("content_digest")
            actual = content_digest(dataset_id, fingerprint, override)
            if expected != actual or entry.get("content_digest") != actual:
                raise PrivateBenchmarkIntegrityError(
                    "content digest mismatch at %s" % entry["key"])
            chosen.append(full)
    elif version in (None, PUBLIC_MANIFEST_VERSION_V1):
        public_keys = [str(test.get("key")) for test in public.get("tests") or []]
        if set(public_keys) != set(by_key):
            missing = sorted(set(public_keys) - set(by_key))
            extra = sorted(set(by_key) - set(public_keys))
            raise PrivateBenchmarkIntegrityError(
                "public and private membership disagree (missing %s, unexpected %s)"
                % (missing[:5], extra[:5]))
        chosen = []
        for test in public.get("tests") or []:
            full = by_key[str(test.get("key"))]
            expected = (test.get("snapshot") or {}).get("content_fingerprint")
            actual = (full.get("snapshot") or {}).get("content_fingerprint")
            if expected and actual and expected != actual:
                raise PrivateBenchmarkIntegrityError(
                    "content fingerprint mismatch at %s" % test.get("key"))
            chosen.append(full)
    else:
        raise PrivateBenchmarkIntegrityError(
            "unknown public manifest version: %r" % (version,))
    merged = {key: value for key, value in private.items() if key != "tests"}
    merged["tests"] = chosen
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


# --- store maintenance: digests are recomputed from the bytes, never trusted -----------------

def store_files(override=None):
    """Every file in the store except the manifest itself, as store-relative paths."""
    root = directory(override)
    return sorted(str(path.relative_to(root)) for path in root.rglob("*")
                  if path.is_file() and path.name != "manifest.json")


def seal_permissions(override=None):
    """Restore the store's owner-only modes: every directory 0700, every file 0600.

    An artifact copied into the store by hand arrives with the caller's umask, so the store
    becomes readable by others; the verifier treats that as an integrity problem, and this is
    the same walk it performs, applied as a repair instead of a report.
    """
    root = directory(override)
    directories = files = 0
    for path in root.rglob("*"):
        if not path.stat().st_mode & 0o077:
            continue
        os.chmod(path, 0o700 if path.is_dir() else 0o600)
        if path.is_dir():
            directories += 1
        else:
            files += 1
    if root.stat().st_mode & 0o077:
        os.chmod(root, 0o700)
        directories += 1
    return {"directories": directories, "files": files}


def refresh_manifest(mirror=None, override=None):
    """Recompute every artifact digest, preserving the store's own provenance fields.

    New files are added, changed files get their new digest, and a row whose file is gone is
    kept only when it is marked ``retired`` - so a deleted artifact stays visible in the
    record instead of silently disappearing.
    """
    root = directory(override)
    current = manifest(override)
    known = {row["store_path"]: row for row in current.get("files") or []}
    rows = []
    for relative in store_files(override):
        path = root / relative
        row = dict(known.get(relative) or {})
        row["store_path"] = relative
        row.setdefault("source_path", relative)
        row["bytes"] = path.stat().st_size
        row["sha256"] = _sha256(path)
        if mirror is not None:
            mirrored = Path(mirror) / relative
            row["backup_sha256"] = _sha256(mirrored) if mirrored.is_file() else None
        rows.append(row)
    for relative, row in sorted(known.items()):
        if relative not in {item["store_path"] for item in rows}:
            retired = dict(row, retired=True)
            rows.append(retired)
    current["store_version"] = STORE_VERSION
    current["files"] = rows
    path = root / "manifest.json"
    path.write_text(json.dumps(current, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)
    # Recording new artifacts also restores the store's owner-only modes, so a hand-made copy
    # can never leave the store readable by others once it is recorded.
    seal_permissions(override)
    return current


def sync_mirror(mirror, override=None):
    """Refresh the second on-host copy so both copies carry the same bytes.

    A second copy on the same host and filesystem is a convenience mirror, not disaster
    recovery; the encrypted off-platform backup is the only independent copy.
    """
    source = directory(override)
    target = Path(mirror)
    if not target.is_dir():
        return {"synced": 0, "mirror": str(target), "present": False}
    count = 0
    for path in source.rglob("*"):
        if not path.is_file():
            continue
        destination = target / path.relative_to(source)
        destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not destination.is_file() or destination.read_bytes() != path.read_bytes():
            destination.write_bytes(path.read_bytes())
            count += 1
        os.chmod(destination, 0o600)
    os.chmod(target, 0o700)
    return {"synced": count, "mirror": str(target), "present": True}


def new_identifier_key(override=None):
    """Create the public-identifier key once; never overwrite an existing one."""
    path = directory(override) / IDENTIFIER_KEY
    if path.is_file():
        return False
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    path.write_text(secrets.token_hex(32) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)
    return True


def verify(override=None):
    """Problems with the store: a missing file, a changed file, or a broken membership."""
    problems = []
    try:
        recorded = manifest(override)
    except PrivateBenchmarkUnavailable as exc:
        return [str(exc)]
    for row in recorded.get("files") or []:
        if row.get("retired"):
            continue
        path = directory(override) / row["store_path"]
        if not path.is_file():
            problems.append("missing: %s" % row["store_path"])
        elif _sha256(path) != row["sha256"]:
            problems.append("changed: %s" % row["store_path"])
    if len(recorded.get("membership", {}).get("calibration") or []) != 30:
        problems.append("calibration membership is not 30 posts")
    if len(recorded.get("membership", {}).get("holdout") or []) != 120:
        problems.append("holdout membership is not 120 posts")
    try:
        for dataset_id in sorted(STORE_DATASETS):
            entries = identifier_index(dataset_id, override)["entries"]
            keys = {row["key"] for row in entries}
            private_keys = {str(test.get("key")) for test in dataset(dataset_id, override)["tests"]}
            if keys != private_keys:
                problems.append("identifier index does not cover %s" % dataset_id)
    except PrivateBenchmarkUnavailable as exc:
        problems.append(str(exc))
    return problems
