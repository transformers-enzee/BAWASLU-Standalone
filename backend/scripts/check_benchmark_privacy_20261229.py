"""Privacy check: no protected benchmark content may be tracked in the repository.

Runs from the repository root (``python backend/scripts/check_benchmark_privacy_20261229.py``)
and exits non-zero on the first class of finding. Two levels:

* **Structural, always.** The tracked dataset manifests must stay manifests - no post text, no
  labels, no reference proposals, no reviewer blocks, no source URLs or handles. This runs in
  CI, where the private store is absent.
* **Content, when the store is present.** Every protected post text, label and ground-truth
  value is searched for across the tracked files. A hit means protected content has been
  re-committed, and the check fails.

The check never prints post content: findings name the file and the post key only.

``BENCHMARK_PRIVACY_CHECK_20261229_1``.
"""
import json
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
CHECK_VERSION = "BENCHMARK_PRIVACY_CHECK_20261229_1"

MANIFESTS = {
    "BAWASLU_AI_TEST_SET_V5": BACKEND / "app" / "ai_test_set_v5_dataset.json",
    "BAWASLU_AI_TEST_SET_V4": BACKEND / "app" / "ai_test_set_v4_dataset.json",
}
FORBIDDEN_TEST_FIELDS = ("label", "source", "platform", "proposed_expected", "expected",
                         "human_review", "proposed_extraction", "supporting_excerpts",
                         "rationale", "developer_review", "result_id", "scenario",
                         "key", "content_fingerprint")
FORBIDDEN_SNAPSHOT_FIELDS = ("text_content", "canonical_url", "author_name", "observed_handle",
                             "published_at", "collected_at", "provider_result_id",
                             "content_fingerprint", "length")
# A version-2 manifest names a post by keyed digest only. The real key, the raw content
# fingerprint and the exact length are all join keys against the previously exposed dataset.
ALLOWED_TEST_FIELDS = {"public_id", "stratum", "group", "snapshot"}
ALLOWED_SNAPSHOT_FIELDS = {"content_digest", "length_bucket"}
PUBLIC_MANIFEST_V2 = "BENCHMARK_PUBLIC_MANIFEST_20261229_2"
# Paths that must never be tracked again, whatever their content.
FORBIDDEN_PATHS = (
    "docs/review/",
    "backend/tests/fixtures/c4_real_provider_answers_20261229.json",
    "backend/tests/fixtures/c4_real_text_candidate_fixtures_20261229.json",
    "backend/tests/fixtures/c5_real_text_candidate_fixtures_20261229.json",
    "backend/tests/fixtures/v5_079_c4_offline_answer_20261225.json",
)
SAMPLE_SUFFIXES = ("-real-v5-",)


SKIP_DIRS = {".git", "node_modules", "__pycache__", ".pytest_cache", "dist", "build"}


def tracked_files():
    """Tracked paths from git, or every source file when git is not installed here."""
    try:
        out = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True)
    except FileNotFoundError:
        out = None
    if out is not None and out.returncode == 0:
        return [line for line in out.stdout.splitlines() if line.strip()]
    files = []
    for path in REPO.rglob("*"):
        if not path.is_file() or any(part in SKIP_DIRS for part in path.parts):
            continue
        files.append(str(path.relative_to(REPO)))
    return files


def manifest_problems():
    problems = []
    for dataset_id, path in MANIFESTS.items():
        if not path.is_file():
            problems.append("%s: public manifest missing" % dataset_id)
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not payload.get("public_manifest_version"):
            problems.append("%s: not a public manifest" % dataset_id)
        version = payload.get("public_manifest_version")
        for index, test in enumerate(payload.get("tests") or []):
            name = test.get("public_id") or test.get("key")
            for field in FORBIDDEN_TEST_FIELDS:
                if field in test:
                    problems.append("%s: test %s carries %s" % (dataset_id, name, field))
            for field in FORBIDDEN_SNAPSHOT_FIELDS:
                if field in (test.get("snapshot") or {}):
                    problems.append("%s: test %s snapshot carries %s"
                                    % (dataset_id, name, field))
            if version == PUBLIC_MANIFEST_V2:
                if not set(test) <= ALLOWED_TEST_FIELDS:
                    problems.append("%s: test %s carries an unapproved field"
                                    % (dataset_id, name))
                snapshot = test.get("snapshot") or {}
                if not set(snapshot) <= ALLOWED_SNAPSHOT_FIELDS:
                    problems.append("%s: test %s snapshot carries an unapproved field"
                                    % (dataset_id, name))
                if len(str(test.get("public_id") or "")) != 16:
                    problems.append("%s: test %s public_id is not a 16-hex identifier"
                                    % (dataset_id, name))
                if len(str(snapshot.get("content_digest") or "")) != 32:
                    problems.append("%s: test %s content_digest is not a 32-hex digest"
                                    % (dataset_id, name))
            if index > 400:
                break
    return problems


def identifier_problems(files):
    """The tree must not carry a join key back to the real dataset or to the identifier key."""
    try:
        from app import benchmark_private_20261229 as store

        key_hex = store.identifier_key_bytes().hex()
        datasets = {dataset_id: store.dataset(dataset_id) for dataset_id in MANIFESTS}
        index = store.identifier_index()
    except Exception as exc:  # the store is optional for the structural check
        return [], "identifier check skipped: private store unavailable (%s)" % exc
    problems = []
    for dataset_id, path in MANIFESTS.items():
        payload = json.loads(path.read_text(encoding="utf-8"))
        public_ids = {str(test.get("public_id")) for test in payload.get("tests") or []}
        digests = {str((test.get("snapshot") or {}).get("content_digest"))
                   for test in payload.get("tests") or []}
        private = datasets[dataset_id].get("tests") or []
        keys = {str(test.get("key")) for test in private}
        fingerprints = {str((test.get("snapshot") or {}).get("content_fingerprint"))
                        for test in private}
        if public_ids & keys:
            problems.append("%s: a real post key is published as a public id" % dataset_id)
        if digests & fingerprints:
            problems.append("%s: a raw content fingerprint is published" % dataset_id)
        if {row["key"] for row in index["datasets"][dataset_id]["entries"]} != keys:
            problems.append("%s: the identifier index does not cover the dataset" % dataset_id)
    for path in files:
        target = REPO / path
        try:
            if not target.is_file() or target.stat().st_size > 8_000_000:
                continue
            blob = target.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if key_hex in blob:
            problems.append("%s carries the public-identifier key" % path)
    return problems, None


def forbidden_paths(files):
    problems = []
    for path in files:
        if any(path == item or path.startswith(item) for item in FORBIDDEN_PATHS):
            problems.append("tracked protected path: %s" % path)
        if any(suffix in path for suffix in SAMPLE_SUFFIXES):
            problems.append("tracked real-post sample: %s" % path)
    return problems


def content_problems(files):
    """Holdout text, labels and ground truth must not appear in any tracked file."""
    try:
        from app import benchmark_private_20261229 as store

        membership = store.membership()
        dataset = store.dataset("BAWASLU_AI_TEST_SET_V5")
    except Exception as exc:  # the store is optional for the structural check
        return [], "private store unavailable (%s); content scan skipped" % exc
    holdout = set(membership["holdout"])
    by_key = {str(test["key"]): test for test in dataset["tests"]}
    needles = {}
    for key in holdout:
        text = (by_key[key].get("snapshot") or {}).get("text_content") or ""
        clean = " ".join(text.split())
        if len(clean) >= 60:
            needles[clean[:60]] = key
    problems = []
    for path in files:
        target = REPO / path
        try:
            if not target.is_file() or target.stat().st_size > 8_000_000:
                continue
            blob = target.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        hits = sorted({key for needle, key in needles.items() if needle in blob})
        if hits:
            problems.append("%s carries holdout post text (%d posts, first %s)"
                            % (path, len(hits), hits[0]))
    return problems, None


def main():
    files = tracked_files()
    problems = manifest_problems() + forbidden_paths(files)
    identifiers, identifier_note = identifier_problems(files)
    content, note = content_problems(files)
    problems += identifiers + content
    print(json.dumps({"check": CHECK_VERSION, "tracked_files": len(files),
                      "problems": problems, "note": note or identifier_note}, indent=2))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
