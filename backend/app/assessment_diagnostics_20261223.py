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
        for key in ("detail", "value", "normalised"):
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


def record(*, source, contract, prompt_version, schema_mode, ok, error=None, detail=None,
           raw=None, validated=None, diagnostics=None):
    """Append one diagnostic line. Returns where it went, or None when disabled."""
    if not enabled():
        return None
    rejected, normalised = _fields(diagnostics)
    entry = {"recorded_at": datetime.utcnow().isoformat(),
             "contract": contract, "prompt_version": prompt_version,
             "schema_mode": schema_mode, "ok": bool(ok),
             "error": error, "detail": detail,
             "post_sha256": hashlib.sha256((source or "").encode("utf-8")).hexdigest(),
             "post_chars": len(source or ""),
             "raw": raw, "validated": validated,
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
    return {"file": str(path), "bytes": len(line.encode("utf-8"))}
