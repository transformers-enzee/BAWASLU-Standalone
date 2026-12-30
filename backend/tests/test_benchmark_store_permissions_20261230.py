"""The private store must stay owner-only, and recording an artifact must restore that.

The store verification failed on 30 December 2026 because a hand-made backup left
``review/history`` world-readable inside the store. ``seal_permissions`` is the repair and
``refresh_manifest`` applies it whenever new artifacts are recorded, so a copy that arrives with
the caller's umask cannot leave the store readable by others.
"""
import json
import os

from app import benchmark_private_20261229 as store


def _store(root):
    (root / "datasets").mkdir(parents=True)
    (root / "review" / "history").mkdir(parents=True)
    (root / "manifest.json").write_text(
        json.dumps({"store_version": store.STORE_VERSION, "files": []}), encoding="utf-8")
    (root / "datasets" / "a.json").write_text("{}", encoding="utf-8")
    (root / "review" / "history" / "backup.json").write_text("{}", encoding="utf-8")
    for path in root.rglob("*"):
        os.chmod(path, 0o755 if path.is_dir() else 0o644)
    os.chmod(root, 0o755)
    return root


def test_seal_permissions_restores_owner_only_modes(tmp_path):
    root = _store(tmp_path / "store")
    sealed = store.seal_permissions(root)
    assert sealed["directories"] >= 3
    assert sealed["files"] >= 2
    assert not root.stat().st_mode & 0o077
    for path in root.rglob("*"):
        assert not path.stat().st_mode & 0o077, path


def test_recording_new_artifacts_seals_the_store_and_keeps_digests(tmp_path):
    root = _store(tmp_path / "store")
    manifest = store.refresh_manifest(override=root)
    recorded = {row["store_path"]: row for row in manifest["files"]}
    assert {"datasets/a.json", "review/history/backup.json"} <= set(recorded)
    for row in recorded.values():
        assert row["sha256"] == store._sha256(root / row["store_path"])
    for path in root.rglob("*"):
        assert not path.stat().st_mode & 0o077, path
    assert [p for p in store.verify(root) if p.startswith(("missing:", "changed:"))] == []
