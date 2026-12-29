"""Evaluation-only persistence for complete C5 assessment records. Restricted, idempotent.

A C5 record has to be preservable for controlled development evaluation, and it must not become
a product surface while it is. This store is the whole of that:

* it lives **outside the repository**, in the durable history directory beside the existing
  diagnostics, and every file is created owner-only (``0600``);
* it is **off unless explicitly enabled** (``BAWASLU_C5_EVALUATION_PERSISTENCE``), like the
  diagnostics store it sits beside, so no ordinary run writes anything;
* it is **idempotent**: the run identity is derived from the record's own versions, the source
  fingerprint, the raw answer and the registry digest, so re-saving the same run rewrites
  nothing and a different answer can never overwrite an earlier one;
* it is **never served**: no route, no Command Center panel, no Human Review task. This module
  has no caller in the application - only the offline runner and the tests.

The post text is not copied: the record keeps the text in memory, the store keeps its SHA-256
and length plus the raw model answer and the validated output, which is what an evaluation has
to reproduce. The stored record separates the eight things a reviewer must be able to tell
apart: the source identity, the raw response, the validated structure, the registry-derived
additions, the identity decisions, the category proposals, the diagnostics and unresolved
evidence, and the contract and configuration versions with the Human Review status.

``C5_EVALUATION_STORE_20261229_1``.
"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

STORE_VERSION = "C5_EVALUATION_STORE_20261229_1"
DEFAULT_DIR = "/data/uploads/history/c5-evaluation"
INDEX_NAME = "c5_evaluation_index.jsonl"
ENABLE_ENV = "BAWASLU_C5_EVALUATION_PERSISTENCE"


def enabled():
    return os.getenv(ENABLE_ENV, "0").strip().lower() in ("1", "true", "yes", "on")


def directory(override=None):
    return Path(override or os.getenv("BAWASLU_C5_EVALUATION_DIR") or DEFAULT_DIR)


def run_identity(record, raw=None):
    """The idempotent identity of one assessment run.

    It is a digest of what produced the record - contract and prompt versions, the source
    fingerprint, the raw answer and the registry digest - so the same run always maps to the
    same id and a changed answer maps to a different one.
    """
    versions = record.get("versions") or {}
    payload = {
        "store": STORE_VERSION,
        "unified": versions.get("unified"),
        "c5_contract": versions.get("c5_contract"),
        "c5_prompt": versions.get("c5_prompt"),
        "actor_resolution": versions.get("actor_resolution"),
        "claim_interpretation": versions.get("claim_interpretation"),
        "source_sha256": (record.get("source") or {}).get("sha256"),
        "registry_digest": versions.get("registry_digest"),
        "raw": raw,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                                     default=str).encode("utf-8")).hexdigest()[:32]


def _identity_decisions(record):
    actors = record.get("actors") or {}
    return {"decisions": actors.get("candidate_decisions") or [],
            "unresolved": actors.get("unresolved") or [],
            "deterministic_candidates": [
                {"candidate_id": row.get("candidate_id"),
                 "canonical_name": row.get("canonical_name"),
                 "identity_status": row.get("identity_status"),
                 "primary_role": row.get("primary_role")}
                for row in (record.get("candidates") or {}).get("candidates") or []],
            "registry_row_count": actors.get("registry_row_count"),
            "registry_provenance": actors.get("registry_provenance")}


def _proposals(record):
    claims = record.get("violation_claims") or {}
    return {"status": claims.get("status"),
            "possible_types": claims.get("possible_types") or [],
            "needs_context_types": claims.get("needs_context_types") or [],
            "proposals": claims.get("proposals") or [],
            "rejected": claims.get("rejected") or [],
            "agreement_with_c4": claims.get("agreement_with_c4"),
            "restricted_classification": claims.get("restricted_classification")}


def _unresolved(record):
    actors = record.get("actors") or {}
    claims = record.get("violation_claims") or {}
    return {"unknowns": record.get("unknowns") or [],
            "critical_missing": record.get("critical_missing") or [],
            "actor_unresolved": actors.get("unresolved") or [],
            "claims_without_support": [row["code"] for row in claims.get("proposals") or []
                                       if row.get("status") != "POSSIBLE"],
            "rejected_claims": claims.get("rejected") or [],
            "unresolved_event_references": [
                {"mention": row["mention"], "ref": row["event"]["ref"]}
                for row in actors.get("actors") or []
                if row["event"]["status"] == "UNRESOLVED_REFERENCE"]}


def package(record, *, raw=None, run_id=None, test_key=None, dataset_id=None,
            recorded_by="OFFLINE_EVALUATION"):
    """The complete, separable evaluation record for one run."""
    return {
        "store_version": STORE_VERSION,
        "run_id": run_id or run_identity(record, raw),
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "recorded_by": recorded_by,
        "test_key": test_key,
        "dataset_id": dataset_id,
        "status": record.get("status"),
        "c5_status": record.get("c5_status"),
        "source_identity": {
            "sha256": (record.get("source") or {}).get("sha256"),
            "length": (record.get("source") or {}).get("length"),
            "input_stream": (record.get("source") or {}).get("input_stream"),
            "test_key": test_key, "dataset_id": dataset_id,
            "text_stored": False,
            "note": "the post text stays out of this store; its fingerprint identifies it",
        },
        "raw_model_response": raw,
        "validated_output": record,
        "registry_derived_additions": {
            "registry_row_count": (record.get("actors") or {}).get("registry_row_count"),
            "registry_provenance": (record.get("actors") or {}).get("registry_provenance"),
            "canonical_candidate_ids": (record.get("actors") or {}).get(
                "canonical_candidate_ids") or [],
            "geography": record.get("geography"),
        },
        "candidate_identity_decisions": _identity_decisions(record),
        "violation_category_proposals": _proposals(record),
        "validation_diagnostics": {
            "diagnostics": record.get("diagnostics") or [],
            "rejected": (record.get("violation_claims") or {}).get("rejected") or [],
        },
        "unresolved_evidence": _unresolved(record),
        "versions": record.get("versions") or {},
        "human_review_recommendation_status": {
            "review_required": (record.get("review") or {}).get("review_required"),
            "reasons": [row.get("code") for row in (record.get("review") or {}).get("reasons")
                        or []],
            "pending_authorization": [row.get("code") for row in
                                      (record.get("review") or {}).get(
                                          "pending_authorization") or []],
            "automatic_referral": (record.get("review") or {}).get("automatic_referral"),
            "review_task_created": (record.get("review") or {}).get("review_task_created"),
        },
    }


def save(record, *, raw=None, run_id=None, test_key=None, dataset_id=None,
         override_directory=None, force=False):
    """Write one evaluation record. Returns where it went, or None when the store is off.

    A second save of the same identity rewrites nothing unless ``force`` is set, so an
    evaluation run is idempotent and a replayed record cannot overwrite a different one.
    """
    # Off by default. An explicit directory is the caller asking for that one record - the
    # offline runner and the tests - so it does not need the deployment switch.
    if not force and not enabled() and not override_directory:
        return None
    payload = package(record, raw=raw, run_id=run_id, test_key=test_key,
                      dataset_id=dataset_id)
    target_dir = directory(override_directory)
    path = target_dir / ("c5_evaluation_%s.json" % payload["run_id"])
    if path.exists() and not force:
        return {"written": False, "path": str(path), "run_id": payload["run_id"],
                "reason": "the same run identity is already stored"}
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(target_dir, 0o700)
        line = json.dumps(payload, ensure_ascii=False, default=str, sort_keys=True)
        descriptor = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
        try:
            os.chmod(path, 0o600)
            os.write(descriptor, line.encode("utf-8"))
        finally:
            os.close(descriptor)
        index = target_dir / INDEX_NAME
        entry = {"run_id": payload["run_id"], "recorded_at": payload["recorded_at"],
                 "test_key": test_key, "dataset_id": dataset_id,
                 "c5_status": payload["c5_status"],
                 "source_sha256": payload["source_identity"]["sha256"],
                 "review_required": payload["human_review_recommendation_status"][
                     "review_required"]}
        with open(index, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        os.chmod(index, 0o600)
    except OSError:
        return None
    return {"written": True, "path": str(path), "run_id": payload["run_id"]}


def read(run_id, override_directory=None):
    """One stored evaluation record by id, or None."""
    path = directory(override_directory) / ("c5_evaluation_%s.json" % run_id)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def list_runs(override_directory=None):
    """Every stored run's index entry, oldest first."""
    index = directory(override_directory) / INDEX_NAME
    if not index.exists():
        return []
    return [json.loads(line) for line in index.read_text(encoding="utf-8").splitlines()
            if line.strip()]


__all__ = ["STORE_VERSION", "DEFAULT_DIR", "INDEX_NAME", "ENABLE_ENV", "enabled",
           "directory", "run_identity", "package", "save", "read", "list_runs"]
