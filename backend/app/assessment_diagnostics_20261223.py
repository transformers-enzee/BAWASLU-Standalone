"""Restricted diagnostics for development AI assessments. Off unless explicitly enabled.

One JSON line per assessment, written to the durable history directory - outside the
repository and outside the ordinary application logs. The line keeps what a review needs
to explain a result: the raw structured answer, the validated canonical answer, every
rejected or normalised field with its reason, the evidence references, and the prompt and
contract versions that produced it.

The post text itself is not stored: only its SHA-256 and length, so a record can be
matched to a dataset snapshot without copying content into another store. Nothing here is
ever logged, and a failure to write a diagnostic never affects the assessment.
"""
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

DEFAULT_DIR = "/data/uploads/history"
FILE_NAME = "ai_assessment_diagnostics.jsonl"
_REJECTED = ("REJECT", "DROPPED", "UNEXPECTED", "DOWNGRADED")
_NORMALISED = ("NORMALISED", "FILLED", "STRIPPED")
# Bounded retention: the store holds model-produced excerpts, so it keeps a fixed window
# instead of growing without limit. Both bounds are env-overridable.
MAX_ENTRIES = 500
MAX_AGE_DAYS = 30


def enabled():
    return os.getenv("BAWASLU_ASSESSMENT_DIAGNOSTICS", "0").strip().lower() in (
        "1", "true", "yes", "on")


def directory():
    return Path(os.getenv("BAWASLU_DURABLE_HISTORY_DIR") or DEFAULT_DIR)


def _fields(diagnostics):
    rejected, normalised = [], []
    for item in diagnostics or []:
        code = str(item.get("code") or "")
        row = {"code": code, "path": item.get("path")}
        for key in ("detail", "value", "normalised", "field", "reference", "reason",
                    "original_state", "final_state"):
            if item.get(key) not in (None, ""):
                row[key] = item[key]
        if any(token in code for token in _REJECTED):
            rejected.append(row)
        elif any(token in code for token in _NORMALISED):
            normalised.append(row)
    return rejected, normalised


def evidence_refs(validated):
    """Every quote the validated answer relies on, with the field it supports."""
    refs = []
    assessment = (validated or {}).get("assessment") or {}
    for code, quote in (assessment.get("screening_evidence") or {}).items():
        if isinstance(quote, str) and quote:
            refs.append({"field": code, "quote": quote})
    context = (validated or {}).get("context") or {}
    for row in context.get("locations") or []:
        refs.append({"field": "locations." + str(row.get("role")), "quote": row.get("quote")})
    for row in context.get("activities") or []:
        refs.append({"field": "activities." + str(row.get("activity_type")),
                     "quote": row.get("quote")})
    for key in ("incident_date", "event_anchor"):
        row = context.get(key)
        if isinstance(row, dict):
            refs.append({"field": key, "quote": row.get("quote")})
    return refs


def _setting(name, default):
    try:
        return max(1, int(os.getenv(name) or default))
    except ValueError:
        return default


def _prune(path):
    """Keep the newest MAX_ENTRIES lines and drop anything older than MAX_AGE_DAYS."""
    limit = _setting("BAWASLU_ASSESSMENT_DIAGNOSTICS_MAX_ENTRIES", MAX_ENTRIES)
    days = _setting("BAWASLU_ASSESSMENT_DIAGNOSTICS_MAX_AGE_DAYS", MAX_AGE_DAYS)
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    cutoff = datetime.utcnow().timestamp() - days * 86400
    kept = []
    for line in lines[-limit:]:
        try:
            stamp = json.loads(line).get("recorded_at")
            if stamp and datetime.fromisoformat(stamp).timestamp() < cutoff:
                continue
        except (ValueError, TypeError, AttributeError):
            pass
        kept.append(line)
    if len(kept) == len(lines):
        return 0
    temporary = path.with_suffix(path.suffix + ".tmp")
    descriptor = os.open(temporary, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
    try:
        os.write(descriptor, "".join(line + "\n" for line in kept).encode("utf-8"))
    finally:
        os.close(descriptor)
    os.replace(temporary, path)
    return len(lines) - len(kept)


def record(*, source, contract, prompt_version, schema_mode, ok, error=None, detail=None,
           raw=None, validated=None, diagnostics=None, raw_text=None, run_id=None,
           test_key=None, dataset_id=None):
    """Append one diagnostic line. Returns where it went, or None when disabled.

    ``raw`` is the parsed answer and ``raw_text`` the provider's own content string, kept
    beside each other so a reviewer can tell a re-serialisation artefact from a model
    difference. ``run_id``, ``test_key`` and ``dataset_id`` tie the line to the run record
    that produced it, so a raw answer is never an orphan.
    """
    if not enabled():
        return None
    rejected, normalised = _fields(diagnostics)
    entry = {"recorded_at": datetime.utcnow().isoformat(),
             "run_id": run_id, "test_key": test_key, "dataset_id": dataset_id,
             "contract": contract, "prompt_version": prompt_version,
             "schema_mode": schema_mode, "ok": bool(ok),
             "error": error, "detail": detail,
             "post_sha256": hashlib.sha256((source or "").encode("utf-8")).hexdigest(),
             "post_chars": len(source or ""),
             "raw": raw, "raw_text": raw_text, "validated": validated,
             "rejected": rejected, "normalised": normalised,
             "evidence_refs": evidence_refs(validated),
             "diagnostics": list(diagnostics or [])}
    path = directory() / FILE_NAME
    line = json.dumps(entry, ensure_ascii=False, default=str) + "\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Owner-only: the line carries the raw answer and its quotes, so the file is not
        # group- or world-readable like the ordinary usage history beside it.
        descriptor = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
        try:
            os.chmod(path, 0o600)
            os.write(descriptor, line.encode("utf-8"))
        finally:
            os.close(descriptor)
    except OSError:
        return None
    try:
        _prune(path)
    except OSError:
        pass
    return {"file": str(path), "bytes": len(line.encode("utf-8"))}
