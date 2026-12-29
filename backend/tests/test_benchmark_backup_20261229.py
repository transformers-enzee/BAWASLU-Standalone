"""The encrypted off-platform backup workflow, proved end to end on an isolated destination.

These tests never contact a remote host and never print record content. They check the four
properties the milestone requires: the archive is encrypted before it leaves the store, a
modified archive fails authentication instead of restoring, a restore reproduces every artifact
byte for byte in an isolated directory, and no plaintext or key material is left behind.
"""
import json
import shutil
from pathlib import Path

import pytest

from app import benchmark_private_20261229 as store

BACKEND = Path(__file__).resolve().parents[1]
SCRIPT = BACKEND / "scripts" / "backup_benchmark_private_20261229.py"

if not store.available():  # pragma: no cover - environment
    pytest.skip("private benchmark store unavailable", allow_module_level=True)

import importlib.util  # noqa: E402


def backup_module():
    spec = importlib.util.spec_from_file_location("backup_benchmark_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def workspace(tmp_path_factory):
    """One key pair and one archive, reused by every test in the module."""
    module = backup_module()
    root = tmp_path_factory.mktemp("backup")
    keys = root / "keys"
    out = root / "outbox"
    module.init_key(keys, bits=2048)
    made = module.backup(keys=keys, out=out)
    return {"module": module, "root": root, "keys": keys, "out": out, "made": made}


def manifest_of(workspace):
    return json.loads(Path(workspace["made"]["manifest"]).read_text(encoding="utf-8"))


def test_the_archive_covers_every_artifact_in_the_store(workspace):
    recorded = {row["path"] for row in manifest_of(workspace)["artifacts"]}
    on_disk = {str(path.relative_to(store.directory()))
               for path in store.directory().rglob("*") if path.is_file()}
    assert recorded == on_disk


def test_the_manifest_carries_a_backup_version_and_checksums(workspace):
    payload = manifest_of(workspace)
    assert payload["backup_version"] == workspace["module"].BACKUP_VERSION
    assert payload["archive"]["ciphertext_sha256"]
    assert payload["archive"]["plaintext_tar_sha256"]
    assert payload["encryption"]["recipient_certificate_sha256"]
    assert payload["encryption"]["private_key_in_archive"] is False
    assert payload["transfer"]["state"] == "NOT_PERFORMED"


def test_the_ciphertext_carries_no_plaintext(workspace):
    blob = Path(workspace["made"]["backup"]).read_bytes()
    assert b"text_content" not in blob
    assert b"canonical_url" not in blob
    text = next(iter(store.texts().values()))
    assert " ".join(text.split())[:60].encode("utf-8") not in blob


def test_the_private_key_is_never_inside_the_archive(workspace):
    destination = workspace["root"] / "inspect"
    workspace["module"].restore(keys=workspace["keys"], dest=destination,
                                 out=workspace["out"])
    names = [str(path.relative_to(destination)) for path in destination.rglob("*")]
    assert not [name for name in names if name.endswith(".pem")]
    assert not [name for name in names if "backup-key" in name]
    shutil.rmtree(destination)


def test_a_modified_archive_fails_authentication(workspace):
    module = workspace["module"]
    source = Path(workspace["made"]["backup"])
    tampered_dir = workspace["root"] / "tampered"
    tampered_dir.mkdir()
    tampered = tampered_dir / source.name
    payload = bytearray(source.read_bytes())
    payload[len(payload) // 2] ^= 0xFF
    tampered.write_bytes(bytes(payload))
    manifest = json.loads(Path(workspace["made"]["manifest"]).read_text(encoding="utf-8"))
    manifest["archive"]["ciphertext"] = tampered.name
    manifest["archive"]["ciphertext_sha256"] = module._sha256_file(tampered)
    (tampered_dir / source.name.replace(".tar.cms", ".manifest.json")).write_text(
        json.dumps(manifest), encoding="utf-8")
    with pytest.raises(module.BackupError):
        module.verify(keys=workspace["keys"], ciphertext=tampered)


def test_a_restore_reproduces_the_store_in_an_isolated_destination(workspace):
    destination = workspace["root"] / "restored"
    report = workspace["module"].restore(keys=workspace["keys"], dest=destination,
                                 out=workspace["out"])
    assert report["verified"] is True
    assert report["artifacts"] == len(manifest_of(workspace)["artifacts"])
    for row in manifest_of(workspace)["artifacts"]:
        restored = destination / row["path"]
        assert restored.is_file(), row["path"]
        assert restored.stat().st_size == row["bytes"], row["path"]
        assert workspace["module"]._sha256_file(restored) == row["sha256"], row["path"]
    assert (destination / "manifest.json").is_file()
    shutil.rmtree(destination)


def test_verification_leaves_no_plaintext_directory_behind(workspace):
    import tempfile

    before = {path.name for path in Path(tempfile.gettempdir()).glob("benchmark-restore-*")}
    report = workspace["module"].verify(keys=workspace["keys"], out=workspace["out"])
    after = {path.name for path in Path(tempfile.gettempdir()).glob("benchmark-restore-*")}
    assert report["verified"] is True
    assert after == before


def test_the_workflow_refuses_a_destination_inside_the_store(workspace):
    module = workspace["module"]
    with pytest.raises(module.BackupError):
        module.backup(keys=workspace["keys"], out=store.directory() / "inside")
    with pytest.raises(module.BackupError):
        module.restore(keys=workspace["keys"], dest=store.directory(),
                       out=workspace["out"])


def test_status_reports_the_transfer_as_not_performed(workspace):
    report = workspace["module"].status(keys=workspace["keys"], out=workspace["out"])
    assert report["off_platform_transfer"] == "NOT_PERFORMED"
    assert report["keys"]["private_key_inside_store"] is False
    assert report["backups"] == 1
    assert report["latest"]["restore_verified"] in (True, False)
