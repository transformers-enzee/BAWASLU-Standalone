#!/usr/bin/env python3
"""Publish keyed public identifiers and rewrite the tracked dataset manifests.

Why this exists
---------------
Manifest version 1 published each post's own ``key`` and its raw ``content_fingerprint``
(``sha256(platform|url|text)``). Both are joinable: the split function orders a stratum by
``sha256(seed, stratum, key)``, so the tracked manifest alone reproduced the exact 30/120
calibration/holdout membership, and the raw fingerprint answered "is this post in V5?" for any
post obtained elsewhere. Manifest version 2 publishes keyed digests instead:

* ``public_id`` - ``HMAC(store key, "public-id|<dataset>|<key>")[:16]``
* ``snapshot.content_digest`` - ``HMAC(store key, "content|<dataset>|<fingerprint>")[:32]``
* ``snapshot.length_bucket`` - a coarse size band, because the exact length was a join key

The HMAC key and the public-id -> key index live only in the private store, so the tree still
names and orders every post while nobody can map one back to a real key or to the exposed
dataset. The private loader (``app/benchmark_private_20261229.py``) verifies every digest on
load, and still returns the full record with its real key.

The key is created once and never overwritten; nothing here prints it.

Run inside the api container:

    docker compose … exec -T api sh -c 'cd /workspace/backend && \
        python scripts/build_public_identifiers_20261229.py'
"""
import argparse
import json
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app import benchmark_private_20261229 as store  # noqa: E402

DEFAULT_MIRROR = "/data/uploads/history/benchmark-private-backup-20261229"
NOTE_PUBLIC = (
    "Public manifest: each row names a post by a keyed identifier and a keyed content digest. "
    "The post's own key, text, labels, source identifiers and raw content fingerprint are held "
    "in the restricted private benchmark store and are never published."
)
REDACTED_FIELDS = ("text_content", "canonical_url", "author_name", "observed_handle",
                   "published_at", "collected_at", "provider_result_id", "label",
                   "proposed_expected", "expected", "human_review", "content_fingerprint", "key")


def _private_tests(dataset_id, override=None):
    return {str(test["key"]): test
            for test in store.dataset(dataset_id, override).get("tests") or []}


def build_index(override=None):
    """Write the public id -> key index for every dataset. Idempotent."""
    datasets = {}
    for dataset_id in sorted(store.STORE_DATASETS):
        entries = []
        for key, test in _private_tests(dataset_id, override).items():
            fingerprint = (test.get("snapshot") or {}).get("content_fingerprint") or ""
            entries.append({"public_id": store.public_identifier(dataset_id, key, override),
                            "key": key,
                            "content_digest": store.content_digest(dataset_id, fingerprint,
                                                                   override)})
        entries.sort(key=lambda row: row["public_id"])
        datasets[dataset_id] = {"entries": entries}
    payload = {"index_version": store.IDENTIFIER_VERSION,
               "digest": "HMAC-SHA256", "key_id": store.identifier_key_id(override),
               "key_file": store.IDENTIFIER_KEY, "datasets": datasets}
    path = store.directory(override) / store.IDENTIFIER_INDEX
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    path.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)
    return payload


def rewrite_public(dataset_id, index, override=None):
    """Rewrite one tracked manifest as version 2, preserving its metadata and row order."""
    path = store.PUBLIC_MANIFESTS[dataset_id]
    public = json.loads(path.read_text(encoding="utf-8"))
    by_public = {row["public_id"]: row for row in index["datasets"][dataset_id]["entries"]}
    by_key = {row["key"]: row for row in index["datasets"][dataset_id]["entries"]}
    private = _private_tests(dataset_id, override)
    rows = []
    for test in public.get("tests") or []:
        if "public_id" in test:
            row = by_public[str(test["public_id"])]
        else:
            row = by_key[str(test.get("key"))]
        full = private[row["key"]]
        published = {"public_id": row["public_id"]}
        if "stratum" in test:
            published["stratum"] = test["stratum"]
        if "group" in test:
            published["group"] = test["group"]
        snapshot = full.get("snapshot") or {}
        length = snapshot.get("length") or len(str(snapshot.get("text_content") or ""))
        published["snapshot"] = {
            "content_digest": row["content_digest"],
            "length_bucket": store.length_bucket(length),
        }
        rows.append(published)
    if len(rows) != len(private):
        raise SystemExit("%s: manifest rows (%d) do not cover the private dataset (%d)"
                         % (dataset_id, len(rows), len(private)))
    # Revision metadata names which posts changed: publish the count, keep the detail private.
    revision = public.get("revision")
    if isinstance(revision, dict):
        for field in ("changed", "unrepresentable_expectations", "source_truncated"):
            value = revision.get(field)
            if isinstance(value, dict) and set(value) != {"count"}:
                revision[field] = {"count": len(value)}
    # Group metadata names the group, never its posts: a key list is a join key too.
    groups = [{"id": row.get("id"), "title": row.get("title"),
               "size": row.get("size") or len(row.get("keys") or [])}
              for row in public.get("groups") or []]
    if groups:
        public["groups"] = groups
    public["public_manifest_version"] = store.PUBLIC_MANIFEST_VERSION
    public["private_store"]["store_version"] = store.STORE_VERSION
    public["private_store"]["identifier_key_id"] = index["key_id"]
    public["redacted_fields"] = list(REDACTED_FIELDS)
    public["note_public"] = NOTE_PUBLIC
    public["tests"] = rows
    path.write_text(json.dumps(public, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"dataset_id": dataset_id, "rows": len(rows), "path": str(path)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mirror", default=DEFAULT_MIRROR)
    parser.add_argument("--no-mirror", action="store_true")
    args = parser.parse_args(argv)

    created = store.new_identifier_key()
    index = build_index()
    written = [rewrite_public(dataset_id, index) for dataset_id in sorted(store.STORE_DATASETS)]
    if not args.no_mirror:
        store.sync_mirror(args.mirror)
    store.refresh_manifest(mirror=None if args.no_mirror else args.mirror)
    if not args.no_mirror:
        store.sync_mirror(args.mirror)
    report = {"identifier_version": store.IDENTIFIER_VERSION,
              "key_created": created, "key_id": index["key_id"],
              "index_entries": {name: len(row["entries"])
                                for name, row in index["datasets"].items()},
              "manifests": written, "store_version": store.STORE_VERSION,
              "problems": store.verify()}
    print(json.dumps(report, indent=2))
    return 1 if report["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
