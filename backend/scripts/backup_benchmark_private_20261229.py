#!/usr/bin/env python3
"""Encrypted, reproducible off-platform backup of the restricted benchmark store.

What it guarantees
------------------
* **Authenticated encryption before anything leaves the host.** The store is streamed through
  ``tar`` into ``openssl cms -encrypt -aes-256-gcm`` - an AEAD mode, so a modified archive fails
  to decrypt instead of restoring silently. No plaintext archive is ever written to disk.
* **Independent key management.** A recipient certificate encrypts; the matching private key
  decrypts. Encryption therefore needs only the public certificate, and the private key can be
  held off this host entirely. The key pair lives beside the store, never inside it, so it is
  never inside an archive.
* **A manifest with identities, checksums and a backup version**, plus the plaintext-tar digest,
  so two runs can be compared even though ciphertext is randomised.
* **A tested restore.** ``restore`` decrypts into an isolated destination, compares every
  artifact digest, and only then reports success.

Nothing prints key material or record content: the report carries counts, digests of the
archive, and the certificate fingerprint.

Typical use (inside the api container)::

    python scripts/backup_benchmark_private_20261229.py init-key
    python scripts/backup_benchmark_private_20261229.py backup
    python scripts/backup_benchmark_private_20261229.py verify
    python scripts/backup_benchmark_private_20261229.py restore --dest /tmp/restore-check
    python scripts/backup_benchmark_private_20261229.py status

``BENCHMARK_BACKUP_20261229_1``.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app import benchmark_private_20261229 as store  # noqa: E402

BACKUP_VERSION = "BENCHMARK_BACKUP_20261229_1"
ENCRYPTION = "openssl cms -encrypt -aes-256-gcm (AEAD, DER)"
DEFAULT_KEYS = "/data/uploads/history/backup-keys"
DEFAULT_OUT = "/data/uploads/history/backup-outbox"
CERT_NAME = "benchmark-backup-cert.pem"
KEY_NAME = "benchmark-backup-key.pem"
TRANSFER_STATE = "NOT_PERFORMED"
TRANSFER_NOTE = ("No off-platform destination or transfer is configured or authorised. The "
                 "archive in the outbox is a local proof of the workflow, not an off-site copy.")


class BackupError(RuntimeError):
    """The backup could not be produced or verified."""


def keys_dir(path=None):
    return Path(path or DEFAULT_KEYS)


def out_dir(path=None):
    return Path(path or DEFAULT_OUT)


def cert_path(keys=None):
    return keys_dir(keys) / CERT_NAME


def key_path(keys=None):
    return keys_dir(keys) / KEY_NAME


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def cert_fingerprint(cert=None):
    """The certificate's SHA-256 fingerprint: public, safe to record and compare."""
    result = subprocess.run(
        ["openssl", "x509", "-in", str(cert_path(cert)), "-noout", "-fingerprint",
         "-sha256"], capture_output=True, text=True)
    if result.returncode != 0:
        raise BackupError("the recipient certificate could not be read")
    return result.stdout.strip().split("=", 1)[-1].replace(":", "").lower()


def init_key(keys=None, bits=3072):
    """Create the recipient key pair once. Never overwrite an existing one."""
    directory = keys_dir(keys)
    if cert_path(keys).is_file() or key_path(keys).is_file():
        return {"created": False, "keys": str(directory),
                "certificate_sha256": cert_fingerprint(keys)}
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    result = subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:%d" % int(bits), "-sha256",
         "-keyout", str(key_path(keys)), "-out", str(cert_path(keys)), "-days", "3650",
         "-nodes", "-subj", "/CN=bawaslu-benchmark-backup"],
        capture_output=True, text=True)
    if result.returncode != 0:
        raise BackupError("the recipient key pair could not be created")
    os.chmod(key_path(keys), 0o600)
    os.chmod(cert_path(keys), 0o600)
    return {"created": True, "keys": str(directory),
            "certificate_sha256": cert_fingerprint(keys)}


def _tar_arguments(root):
    """A deterministic tar stream: same bytes for the same store, run after run."""
    return ["tar", "-C", str(root), "--sort=name", "--mtime=@0", "--owner=0", "--group=0",
            "--numeric-owner", "--format=gnu", "-cf", "-", "."]


def _encrypt(store_root, destination, cert):
    """Stream tar into CMS/AES-256-GCM. Returns the plaintext-tar digest; writes no plaintext."""
    tar = subprocess.Popen(_tar_arguments(store_root), stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE)
    cms = subprocess.Popen(
        ["openssl", "cms", "-encrypt", "-aes-256-gcm", "-binary", "-outform", "DER",
         "-out", str(destination), str(cert)],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    digest = hashlib.sha256()
    try:
        while True:
            chunk = tar.stdout.read(1 << 20)
            if not chunk:
                break
            digest.update(chunk)
            cms.stdin.write(chunk)
    finally:
        cms.stdin.close()
    cms_error = cms.stderr.read().decode("utf-8", "ignore")
    tar_error = tar.stderr.read().decode("utf-8", "ignore")
    if tar.wait() != 0:
        raise BackupError("the archive could not be built: %s" % tar_error.strip()[:200])
    if cms.wait() != 0:
        raise BackupError("the archive could not be encrypted: %s" % cms_error.strip()[:200])
    return digest.hexdigest()


def _decrypt(ciphertext, key, destination):
    """Stream the archive out through the private key into a directory."""
    decrypt = subprocess.Popen(
        ["openssl", "cms", "-decrypt", "-binary", "-inform", "DER", "-in", str(ciphertext),
         "-inkey", str(key)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    extract = subprocess.Popen(["tar", "-x", "-C", str(destination), "-f", "-"],
                               stdin=decrypt.stdout, stdout=subprocess.DEVNULL,
                               stderr=subprocess.PIPE)
    decrypt.stdout.close()
    extract_error = extract.stderr.read().decode("utf-8", "ignore")
    decrypt_error = decrypt.stderr.read().decode("utf-8", "ignore")
    if decrypt.wait() != 0:
        raise BackupError("the archive failed authentication or decryption: %s"
                          % decrypt_error.strip()[:200])
    if extract.wait() != 0:
        raise BackupError("the archive could not be extracted: %s" % extract_error.strip()[:200])


def _artifacts(root):
    rows = []
    for path in sorted(Path(root).rglob("*")):
        if path.is_file():
            rows.append({"path": str(path.relative_to(root)),
                         "bytes": path.stat().st_size,
                         "sha256": _sha256_file(path)})
    return rows


def backup(keys=None, out=None, override=None):
    """Produce one encrypted archive plus its manifest, and verify the ciphertext digest."""
    if not cert_path(keys).is_file():
        raise BackupError("no recipient certificate at %s; run init-key first"
                          % cert_path(keys))
    store_root = store.directory(override)
    target = out_dir(out)
    if store_root.resolve() in target.resolve().parents or target.resolve() == store_root.resolve():
        raise BackupError("refusing to write a backup inside the benchmark store")
    if BACKEND.parent.resolve() in target.resolve().parents:
        raise BackupError("refusing to write a backup inside the repository")
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(target, 0o700)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    name = "benchmark-private-%s" % stamp
    ciphertext = target / (name + ".tar.cms")
    plaintext_digest = _encrypt(store_root, ciphertext, cert_path(keys))
    os.chmod(ciphertext, 0o600)
    payload = {"backup_version": BACKUP_VERSION, "created_at": datetime.now(
                   timezone.utc).isoformat(),
               "source": {"store": str(store_root),
                          "store_version": store.manifest(override).get("store_version"),
                          "files": len(store.manifest(override).get("files") or [])},
               "encryption": {"scheme": ENCRYPTION,
                              "recipient_certificate_sha256": cert_fingerprint(keys),
                              "private_key_in_archive": False},
               "archive": {"ciphertext": ciphertext.name,
                           "ciphertext_bytes": ciphertext.stat().st_size,
                           "ciphertext_sha256": _sha256_file(ciphertext),
                           "plaintext_tar_sha256": plaintext_digest},
               "artifacts": _artifacts(store_root),
               "restore": {"verified": False, "verified_at": None},
               "transfer": {"state": TRANSFER_STATE, "note": TRANSFER_NOTE}}
    manifest_path = target / (name + ".manifest.json")
    manifest_path.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    os.chmod(manifest_path, 0o600)
    if _sha256_file(ciphertext) != payload["archive"]["ciphertext_sha256"]:
        raise BackupError("the written ciphertext does not match its recorded digest")
    return {"backup": str(ciphertext), "manifest": str(manifest_path),
            "ciphertext_bytes": payload["archive"]["ciphertext_bytes"],
            "ciphertext_sha256": payload["archive"]["ciphertext_sha256"],
            "plaintext_tar_sha256": plaintext_digest,
            "artifacts": len(payload["artifacts"]),
            "recipient_certificate_sha256": payload["encryption"][
                "recipient_certificate_sha256"]}


def _manifest_for(ciphertext=None, manifest=None, out=None):
    if manifest:
        return Path(manifest), json.loads(Path(manifest).read_text(encoding="utf-8"))
    if ciphertext:
        path = Path(ciphertext)
        candidate = path.with_name(path.name.replace(".tar.cms", "") + ".manifest.json")
        return candidate, json.loads(candidate.read_text(encoding="utf-8"))
    latest = sorted(out_dir(out).glob("*.manifest.json"))
    if not latest:
        raise BackupError("no backup manifest in %s" % out_dir(out))
    return latest[-1], json.loads(latest[-1].read_text(encoding="utf-8"))


def verify(keys=None, ciphertext=None, manifest=None, override=None, out=None):
    """Decrypt to a throwaway directory, compare every digest, then remove it."""
    manifest_path, payload = _manifest_for(ciphertext, manifest, out)
    archive = manifest_path.with_name(payload["archive"]["ciphertext"])
    if not archive.is_file():
        raise BackupError("the archive named by the manifest is missing")
    if _sha256_file(archive) != payload["archive"]["ciphertext_sha256"]:
        raise BackupError("the ciphertext digest does not match the manifest")
    if not key_path(keys).is_file():
        raise BackupError("no private key at %s: only the ciphertext digest can be checked"
                          % key_path(keys))
    workdir = Path(tempfile.mkdtemp(prefix="benchmark-restore-"))
    try:
        _decrypt(archive, key_path(keys), workdir)
        problems = _compare(workdir, payload["artifacts"], override)
        if problems:
            raise BackupError("restore verification failed: %s" % "; ".join(problems[:5]))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    payload["restore"] = {"verified": True,
                          "verified_at": datetime.now(timezone.utc).isoformat()}
    manifest_path.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    os.chmod(manifest_path, 0o600)
    return {"manifest": str(manifest_path), "archive": str(archive),
            "artifacts_verified": len(payload["artifacts"]),
            "ciphertext_sha256": payload["archive"]["ciphertext_sha256"],
            "plaintext_tar_sha256": payload["archive"]["plaintext_tar_sha256"],
            "verified": True, "temporary_directory_removed": not workdir.exists()}


def _compare(root, recorded, override=None):
    """Every recorded artifact present and byte-identical, and nothing unexpected."""
    problems = []
    for row in recorded:
        path = Path(root) / row["path"]
        if not path.is_file():
            problems.append("missing after restore: %s" % row["path"])
        elif _sha256_file(path) != row["sha256"]:
            problems.append("changed after restore: %s" % row["path"])
    expected = {row["path"] for row in recorded}
    for path in Path(root).rglob("*"):
        if path.is_file() and str(path.relative_to(root)) not in expected:
            problems.append("unexpected after restore: %s" % path.relative_to(root))
    return problems


def restore(keys=None, dest=None, ciphertext=None, manifest=None, override=None, out=None):
    """Restore into an isolated, empty destination and verify it before reporting success."""
    manifest_path, payload = _manifest_for(ciphertext, manifest, out)
    archive = manifest_path.with_name(payload["archive"]["ciphertext"])
    target = Path(dest)
    if target.exists() and any(target.iterdir()):
        raise BackupError("the restore destination is not empty: %s" % target)
    if target.resolve() == store.directory(override).resolve():
        raise BackupError("refusing to restore over the live benchmark store")
    if BACKEND.parent.resolve() in target.resolve().parents:
        raise BackupError("refusing to restore inside the repository")
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(target, 0o700)
    _decrypt(archive, key_path(keys), target)
    problems = _compare(target, payload["artifacts"], override)
    if problems:
        raise BackupError("restore verification failed: %s" % "; ".join(problems[:5]))
    for path in target.rglob("*"):
        os.chmod(path, 0o700 if path.is_dir() else 0o600)
    return {"restored_to": str(target), "artifacts": len(payload["artifacts"]),
            "verified": True,
            "ciphertext_sha256": payload["archive"]["ciphertext_sha256"]}


def status(keys=None, out=None):
    """What exists, without touching the archive."""
    target = out_dir(out)
    manifests = sorted(target.glob("*.manifest.json")) if target.is_dir() else []
    latest = None
    if manifests:
        payload = json.loads(manifests[-1].read_text(encoding="utf-8"))
        latest = {"manifest": str(manifests[-1]),
                  "created_at": payload.get("created_at"),
                  "ciphertext": payload["archive"]["ciphertext"],
                  "ciphertext_sha256": payload["archive"]["ciphertext_sha256"],
                  "plaintext_tar_sha256": payload["archive"]["plaintext_tar_sha256"],
                  "artifacts": len(payload.get("artifacts") or []),
                  "restore_verified": bool((payload.get("restore") or {}).get("verified")),
                  "transfer": payload.get("transfer") or {}}
    return {"backup_version": BACKUP_VERSION,
            "keys": {"directory": str(keys_dir(keys)),
                     "certificate_present": cert_path(keys).is_file(),
                     "private_key_present": key_path(keys).is_file(),
                     "certificate_sha256": (cert_fingerprint(keys)
                                            if cert_path(keys).is_file() else None),
                     "private_key_inside_store": False},
            "outbox": str(target), "backups": len(manifests), "latest": latest,
            "off_platform_transfer": TRANSFER_STATE, "note": TRANSFER_NOTE}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init-key", help="create the recipient key pair once")
    init.add_argument("--keys", default=DEFAULT_KEYS)
    init.add_argument("--bits", type=int, default=3072)
    make = sub.add_parser("backup", help="encrypt the store into the outbox")
    make.add_argument("--keys", default=DEFAULT_KEYS)
    make.add_argument("--out", default=DEFAULT_OUT)
    check = sub.add_parser("verify", help="decrypt and compare every artifact")
    check.add_argument("--keys", default=DEFAULT_KEYS)
    check.add_argument("--ciphertext")
    check.add_argument("--manifest")
    check.add_argument("--out", default=DEFAULT_OUT)
    put = sub.add_parser("restore", help="restore into an isolated destination")
    put.add_argument("--keys", default=DEFAULT_KEYS)
    put.add_argument("--dest", required=True)
    put.add_argument("--ciphertext")
    put.add_argument("--manifest")
    put.add_argument("--out", default=DEFAULT_OUT)
    state = sub.add_parser("status", help="report keys, backups and transfer state")
    state.add_argument("--keys", default=DEFAULT_KEYS)
    state.add_argument("--out", default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    if args.command == "init-key":
        report = init_key(args.keys, args.bits)
    elif args.command == "backup":
        report = backup(args.keys, args.out)
    elif args.command == "verify":
        report = verify(args.keys, args.ciphertext, args.manifest, out=args.out)
    elif args.command == "restore":
        report = restore(args.keys, args.dest, args.ciphertext, args.manifest, out=args.out)
    else:
        report = status(args.keys, getattr(args, "out", DEFAULT_OUT))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
