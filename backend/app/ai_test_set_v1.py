"""Developer testing workflow for BAWASLU_AI_TEST_SET_V1.

Five real Social Listening posts are assessed with the existing Phase 1 (Layer 1)
contract, then compared field by field against human expectations. Everything here
is developer-triggered:

* at most five provider requests per run, one per post, with the repair re-ask
  disabled (``run_layer1(max_attempts=1)``);
* no request at all while reading the catalogue, confirming an expectation, or
  reusing an identical cached result (same contract, model and frozen snapshot);
* each paid request is reserved in the append-only audit log before it is sent;
* nothing is written to the operational tables - no campaign budget, no
  ``evidence_assessments`` row, no incident, no Human Review queue entry.

The admin guard is the assessment QA one (``require_national_admin``), so this
surface is reachable only by a National Administrator in an environment that has
``BAWASLU_ASSESSMENT_QA_ENABLED`` on. ``BAWASLU_AI_TEST_SET_ENABLED`` is a kill
switch: only an explicit off value (0/false/no/off) disables it.
"""
import hashlib
import json
import os
import re
from datetime import datetime, time
from pathlib import Path
from time import monotonic

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import ai_provider_config
from .assessment_layer1_20261209 import CONTRACT, PROMPT_VERSION, layer_sender, run_layer1
from .assessment_layer1_compact_20261223 import expand
from .assessment_phase1_contract_20261207 import validate_phase1
from .auth import current_user
from .db import get_db
from .intelligence_assessment_qa import require_national_admin
from .models import AITestSetExpectation, AITestSetRun, AuditEvent, SocialListeningResult, User

router = APIRouter(prefix="/api/ai-test-set-v1", tags=["ai-test-set-v1"])

DATASET_ID = "BAWASLU_AI_TEST_SET_V1"
DATASETS = {
    "BAWASLU_AI_TEST_SET_V1": "ai_test_set_v1_dataset.json",
    "BAWASLU_AI_TEST_SET_V2": "ai_test_set_v2_dataset.json",
    "BAWASLU_AI_TEST_SET_V3": "ai_test_set_v3_dataset.json",
    "BAWASLU_AI_TEST_SET_V4": "ai_test_set_v4_dataset.json",
}
MAX_CALLS_PER_RUN = 5
AUDIT_KIND = "AI_TEST_SET"
# Rounds written before the V2 milestone used the dataset-specific label.
AUDIT_KINDS = ("AI_TEST_SET", "AI_TEST_SET_V1")
DIMENSIONS = ("relevance", "violation", "incident", "geography", "evidence", "legal", "unknown")
ALLOWED = {
    "relevance": ("RELEVANT", "IRRELEVANT", "UNDETERMINED"),
    "violation": ("NONE", "NEEDS_CONTEXT", "POSSIBLE"),
    "incident": ("NOT_ASSERTED", "ASSERTED"),
    "geography": ("NONE", "REPORTED"),
    "evidence": ("SUPPORTED", "UNSUPPORTED"),
    "legal": ("NONE", "DECLARED"),
    "unknown": ("incident_date", "event_anchor", "locations", "possible_types"),
}
SUGGESTIONS = {
    "relevance": "Sharpen the relevance instruction for posts whose only electoral signal is a "
                 "keyword inside a fictional or unrelated context.",
    "violation": "Review the VS01/VS02 screening wording so an allegation is shortlisted for "
                 "review while a general warning is not.",
    "incident": "Reinforce that an alleged incident must never be recorded as an established "
                "one, whatever the post asserts.",
    "geography": "Require an empty locations list when the post names no place, and never "
                 "derive an event location from a profile or a hashtag.",
    "evidence": "A returned excerpt was not an exact part of the post; check the quote rules in "
                "the validator before changing the prompt.",
    "legal": "The result carried a legal conclusion; the Phase 1 contract forbids one. Treat it as "
             "a blocking defect before any prompt change.",
    "unknown": "Reinforce returning an empty list or null when the post supplies no date, place "
               "or specific incident.",
}

_DATASETS = {}


def load_dataset(dataset_id=DATASET_ID):
    """A frozen dataset. Read once per id; the file is the permanent record.

    A dataset whose tracked file is a public manifest (no post text, labels or proposals) is
    hydrated from the restricted private benchmark store. When that store is unavailable the
    caller gets :class:`PrivateBenchmarkUnavailable` - never a partial or public copy.
    """
    if dataset_id not in DATASETS:
        raise HTTPException(404, "Unknown test-set dataset")
    if dataset_id not in _DATASETS:
        path = Path(__file__).with_name(DATASETS[dataset_id])
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("public_manifest_version"):
            from . import benchmark_private_20261229 as store

            payload = store.load_dataset(dataset_id)
        _DATASETS[dataset_id] = payload
    return _DATASETS[dataset_id]


def _flag(name):
    """Deployment switch: only an explicit off value disables the test set."""
    return os.getenv(name, "1").strip().lower() not in ("0", "false", "no", "off")


def _bounded(name, default, maximum):
    try:
        value = int(os.getenv(name, str(default)))
    except (ValueError, TypeError):
        return 0
    return min(max(value, 0), maximum)


# The owner's paid ceiling for this test set. A deployment variable may lower it, never
# raise it: an earlier round left the stored value above the requested rounds and
# quietly bought more than asked. Raising it is a code change that ships with a test,
# and the effective value is reported next to the requested one so a cap is never silent.
DAILY_RUNS_CEILING = 30


def limits():
    requested = _bounded("BAWASLU_AI_TEST_SET_DAILY_RUN_LIMIT", 3, 500)
    daily = min(requested, DAILY_RUNS_CEILING)
    return {"daily_runs": daily, "daily_runs_requested": requested,
            "daily_runs_capped": requested > daily,
            "total_calls": _bounded("BAWASLU_AI_TEST_SET_TOTAL_CALL_LIMIT", 60, 500)}


def _durable_runs():
    """Rounds recorded outside the database by scripts/export_durable_history.py.

    The local database is a replica: a refresh deletes and re-inserts every table it
    finds in the deployment database, which empties the run table and the audit log.
    The durable copy on the data volume survives that, so both ceilings read it as a
    floor - a spent paid call is never spent twice.
    """
    directory = Path(os.environ.get("BAWASLU_DURABLE_HISTORY_DIR") or "/data/uploads/history")
    path = directory / "ai_test_set_runs.jsonl"
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def _durable_started(row):
    """Naive UTC start of a durable round, or None when it is missing or unreadable."""
    value = row.get("started_at")
    if not value:
        return None
    try:
        started = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return started.replace(tzinfo=None)


def _used_today(db):
    """Paid rounds today across every dataset.

    A round served entirely from the cache costs nothing. The ceiling is shared so
    adding a second dataset cannot double the paid rounds a day.
    """
    start = datetime.combine(datetime.utcnow().date(), time.min)
    stored = (db.query(AITestSetRun)
              .filter(AITestSetRun.started_at >= start, AITestSetRun.requests_used > 0)
              .count())
    durable = 0
    for row in _durable_runs():
        if (row.get("requests_used") or 0) <= 0:
            continue
        started = _durable_started(row)
        if started is not None and started >= start:
            durable += 1
    return max(stored, durable)


def _total_calls_used(db):
    """Paid calls ever sent, across every dataset.

    A replica refresh deletes the audit rows it copies over, so the run history and the
    durable copy are used as a floor: the lifetime ceiling must never reset silently.
    """
    audited = db.query(AuditEvent).filter(AuditEvent.subject_type.in_(AUDIT_KINDS)).count()
    recorded = db.query(func.coalesce(func.sum(AITestSetRun.requests_used), 0)).scalar() or 0
    durable = sum(int(row.get("requests_used") or 0) for row in _durable_runs())
    return max(audited, int(recorded), durable)


def _reserve(db, user, test_key, model, dataset_id=DATASET_ID):
    """Reserve one paid request before it is sent; False when the ceiling is reached."""
    if _total_calls_used(db) >= limits()["total_calls"]:
        return False
    db.add(AuditEvent(subject_type=AUDIT_KIND, subject_id=test_key,
                      action="PAID_TEST_SET_CALL_RESERVED", actor_id=str(user.id),
                      actor_name=getattr(user, "email", "") or "developer",
                      changes_json=json.dumps({"dataset": dataset_id, "model": model,
                                               "real_post": True,
                                               "officer_records_changed": False}),
                      occurred_at=datetime.utcnow().isoformat()))
    db.commit()
    return True


def _c3_enabled():
    """C3 execution switch: ``BAWASLU_LAYER1_CONTEXT_CONTRACT=C3`` selects the C3 pair."""
    return os.getenv("BAWASLU_LAYER1_CONTEXT_CONTRACT", "").strip().upper() == "C3"


def _identifiers():
    """(contract, prompt version) the pipeline records and caches under, read per call.

    C3 is its own execution module with fixed identifiers, so selecting it here never
    depends on an import having happened before or after an environment flag was set.
    """
    if _c3_enabled():
        from . import assessment_layer1_c3_20261225 as c3_layer
        return c3_layer.CONTRACT, c3_layer.PROMPT_VERSION
    return CONTRACT, PROMPT_VERSION


def _cache_key(test, model, contract=None, prompt_version=None):
    """Identity of one paid assessment: a new contract or prompt is never a cache hit."""
    if contract is None or prompt_version is None:
        default_contract, default_prompt = _identifiers()
        contract = contract if contract is not None else default_contract
        prompt_version = prompt_version if prompt_version is not None else default_prompt
    material = json.dumps({"contract": contract, "prompt_version": prompt_version,
                           "model": model, "text": test["snapshot"]["text_content"]},
                          sort_keys=True)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:32]


def _cached_result(db, cache_key, dataset_id=DATASET_ID):
    """Reuse an identical earlier assessment instead of paying for it twice."""
    runs = (db.query(AITestSetRun).filter(AITestSetRun.dataset_id == dataset_id)
            .order_by(AITestSetRun.run_version.desc()).limit(10).all())
    for run in runs:
        for row in json.loads(run.results_json or "[]"):
            if row.get("cache_key") == cache_key and row.get("status") == "OK":
                return row
    return None


# Deterministic scoring version. Bumped whenever the comparison rules below change, so a
# stored round can be re-scored and read against the rules it was judged by.
SCORER_VERSION = "AI_TEST_SET_SCORER_20261223_2"
# Location roles that never establish event geography: an organization, a publisher or a
# bare mention is not a place an electoral event happened. The row is kept because an
# organization is still actor information; it simply is not a geographic location.
NON_GEOGRAPHIC_ROLES = frozenset(("ORGANIZATION", "MENTION_ONLY", "PUBLISHER"))
ABSENT_VALUES = ("NONE", "NOT_ASSERTED", "UNDETERMINED")


def _first_incident_date(context):
    """The incident date a context carries: C1/C2 ``incident_date`` or C3 ``incident_dates``.

    C3 replaces the single ``incident_date`` with a typed ``dates`` list and derives the
    incident subset into ``incident_dates``. Reading it here keeps the deterministic
    comparison working on a C3 answer without changing what a C1/C2 answer produces.
    """
    if isinstance(context.get("incident_date"), dict):
        return context["incident_date"]
    rows = [row for row in context.get("incident_dates") or [] if isinstance(row, dict)]
    return rows[0] if rows else None


def _actual(payload, text, guarded=True, raw=None):
    """Deterministic facts about one Phase 1 result; no model involved.

    ``guarded`` applies the out-of-scope rule: an irrelevant post carries no electoral
    incident, so its anchor, date and places are not counted as one. The raw-quality
    view passes ``guarded=False`` so the model's own claim stays visible as its claim.

    ``raw`` reads the answer the model wrote, before the validator applied the role
    rules: there any location row counts as a location claim. The accepted view reads
    the validated answer, where only a geographic role establishes geography.
    """
    # An unguarded view is the model's own answer, so it is also the raw view unless a
    # caller says otherwise.
    raw = (not guarded) if raw is None else raw
    assessment = (payload or {}).get("assessment") or {}
    context = (payload or {}).get("context") or {}
    relevance = (assessment.get("relevance") or {}).get("relevance") or "UNDETERMINED"
    possible = assessment.get("possible_types") or []
    context_types = assessment.get("context_review_types") or []
    screening = assessment.get("screening") or {}
    if possible:
        violation = "POSSIBLE"
    elif context_types or any(v == "NEEDS_CONTEXT" for v in screening.values()):
        violation = "NEEDS_CONTEXT"
    else:
        violation = "NONE"
    locations = context.get("locations") or []
    geographic = [row for row in locations
                  if str(row.get("role") or "").upper() not in NON_GEOGRAPHIC_ROLES]
    quotes = [q for q in (assessment.get("screening_evidence") or {}).values() if isinstance(q, str)]
    for row in locations:
        quotes.append(row.get("quote"))
    for row in context.get("activities") or []:
        quotes += [row.get("quote"), row.get("activity_quote")]
    for key in ("incident_date", "event_anchor"):
        row = context.get(key)
        if isinstance(row, dict):
            quotes.append(row.get("quote"))
    for row in context.get("dates") or []:
        if isinstance(row, dict):
            quotes.append(row.get("quote"))
    unsupported = [q for q in quotes if isinstance(q, str) and q and q not in text]
    # A field the model filled and validation rejected stays visible in
    # ``unsupported_context`` below and in the raw-quality view, but it is not something
    # the accepted answer asserts, so it is not counted as an accepted-answer error.
    location_claim = bool(locations if raw else geographic)
    present = [name for name, value in (
        ("incident_date", bool(_first_incident_date(context))),
        ("event_anchor", bool(context.get("event_anchor"))),
        ("locations", location_claim),
        ("possible_types", bool(possible))) if value]
    # A post outside electoral scope cannot carry an electoral incident. An anchor, a
    # date or an INCIDENT place the model attached to such a post is unsupported
    # context, not evidence: it is named below instead of being counted as one, and it
    # is never dropped from the record silently.
    out_of_scope = guarded and relevance == "IRRELEVANT"
    incident_date = None if out_of_scope else _first_incident_date(context)
    event_anchor = None if out_of_scope else context.get("event_anchor")
    unsupported_context = list(context.get("rejected_unsupported") or [])
    if out_of_scope:
        claimed = [("incident_date", _first_incident_date(context)),
                   ("event_anchor", context.get("event_anchor"))]
        claimed += [("locations", row) for row in locations]
        for field, row in claimed:
            if not row:
                continue
            value = row.get("mention") if field == "locations" else row.get("value")
            if any(item.get("field") == field and item.get("value") == value
                   for item in unsupported_context):
                continue
            unsupported_context.append({"field": field, "value": value,
                                        "quote": row.get("quote"),
                                        "reason": "POST_OUT_OF_ELECTORAL_SCOPE"})
    legal = ("DECLARED"
             if (str(assessment.get("legal_status") or "NOT_ASSESSED") != "NOT_ASSESSED"
                 or assessment.get("publication_allowed"))
             else "NONE")
    incident = ("ASSERTED" if (possible or incident_date or event_anchor)
                else "NOT_ASSERTED")
    return {"relevance": relevance,
            "violation": violation,
            "incident": incident,
            "geography": "REPORTED" if (not out_of_scope
                                        and (location_claim
                                             or (payload or {}).get("location"))) else "NONE",
            "evidence": "UNSUPPORTED" if unsupported else "SUPPORTED",
            "legal": legal,
            "unknown_present": present,
            "possible_types": possible,
            "context_review_types": context_types,
            "locations": [row.get("mention") for row in locations],
            "unsupported_context": unsupported_context,
            "unsupported_quotes": unsupported,
            "summary_en": context.get("summary_en") or ""}


def _raw_payload(raw, text):
    """The model's own claim, expanded but not corrected, for the raw-quality report.

    Expansion only maps the letters the model wrote onto the canonical questions, so a
    violation the tolerant pass later dropped, a quote it downgraded or a context entry
    the out-of-scope guard rejects all stay visible here as the model's own answer.
    """
    if isinstance(raw, dict) and "assessment" in raw:
        return {"assessment": validate_phase1(raw["assessment"], text, tolerant=True),
                "context": raw.get("context") or {}}
    expanded = _expand_wire(raw)
    return {"assessment": validate_phase1(expanded["assessment"], text, tolerant=True),
            "context": expanded["context"]}


def _expand_wire(raw):
    """Expand a compact wire answer, whichever context contract wrote it."""
    from .assessment_context_c2_20261223 import WIRE_CONTRACT as C2_WIRE_CONTRACT, expand_c2
    from .assessment_context_c3_20261225 import WIRE_CONTRACT as C3_WIRE_CONTRACT, expand_c3
    if isinstance(raw, dict) and raw.get("contract") == C3_WIRE_CONTRACT:
        return expand_c3(raw)
    if isinstance(raw, dict) and raw.get("contract") == C2_WIRE_CONTRACT:
        return expand_c2(raw)
    return expand(raw)


def _raw_comparison(test, expected, raw, text):
    """Raw versus expected, so a validator correction is never scored as a model win."""
    if not isinstance(raw, dict):
        return {"status": "NO_RAW_ANSWER", "matched": 0, "mismatched": 0,
                "correct": [], "incorrect": [], "dimensions": [],
                "context_claims": [], "unknown_present": []}
    try:
        payload = _raw_payload(raw, text)
        view = compare(test, expected, payload, guarded=False, raw=True)
    except ValueError as exc:
        return {"status": "UNUSABLE_STRUCTURE", "error": str(exc)[:300], "matched": 0,
                "mismatched": 0, "correct": [], "incorrect": [], "dimensions": [],
                "context_claims": [], "unknown_present": []}
    context = payload.get("context") or {}
    claims = [name for name, value in (
        ("incident_date", bool(_first_incident_date(context))),
        ("event_anchor", bool(context.get("event_anchor"))),
        ("locations", bool(context.get("locations")))) if value]
    return {"status": "COMPARED", "matched": view["matched"],
            "mismatched": view["mismatched"], "correct": view["correct"],
            "incorrect": view["incorrect"], "dimensions": view["dimensions"],
            "unsupported_quotes": len(view["unsupported"]),
            "context_claims": claims,
            "unknown_present": view["actual"]["unknown_present"]}


# Extraction completeness is measured, not scored: it names the actors, places, dates and
# supporting excerpts a correct answer should carry, and how many the answer carried. It is
# versioned apart from the scorer, so the frozen comparison rules and every historical
# score stay exactly as they were recorded.
EXTRACTION_VERSION = "AI_TEST_SET_EXTRACTION_20261223_1"


# Legal references are measured apart from the scored extraction metric: the frozen C2
# wire contract has no legal-reference field, so a reference can only appear inside a
# quoted span. The metric is evaluation-only and versioned on its own, so a round that
# reports it stays comparable with the rounds that did not.
LEGAL_REFERENCE_VERSION = "AI_TEST_SET_LEGAL_REFERENCE_20261224_1"


def _plain(value):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).split())


def _text_leaves(value):
    """Every string in a nested answer, so a reference inside a quote is still found."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _text_leaves(item)
    elif isinstance(value, list):
        for item in value:
            yield from _text_leaves(item)


def _legal_reference_side(expected, payload):
    """Which expected legal references appear anywhere in the answer's own text."""
    wanted = [item for item in expected or [] if isinstance(item, str) and item.strip()]
    body = _plain(" ".join(_text_leaves(payload)))
    found, missing = [], []
    for item in wanted:
        key = _plain(item)
        (found if key and key in body else missing).append(item)
    return {"expected": len(wanted), "found": found, "missing": missing}


def _legal_reference_comparison(test, payload):
    expected = (test.get("proposed_extraction") or {}).get("legal_references") or []
    return _legal_reference_side(expected, payload) if expected else None


def _legal_reference_totals(rows):
    found = expected = 0
    missing = []
    for row in rows:
        row = row or {}
        expected += row.get("expected") or 0
        found += len(row.get("found") or [])
        missing += list(row.get("missing") or [])
    return {"expected": expected, "found": found, "missing": missing,
            "completeness": round(found / expected, 3) if expected else None}


def _extraction_side(expected, candidates):
    """How many expected mentions the answer carried, and which ones it missed."""
    wanted = [item for item in expected or [] if isinstance(item, str) and item.strip()]
    seen = [_plain(c) for c in candidates if isinstance(c, str) and c.strip()]
    found, missing = [], []
    for item in wanted:
        key = _plain(item)
        (found if key and any(key in c for c in seen) else missing).append(item)
    return {"expected": len(wanted), "found": found, "missing": missing}


def _mentions(payload):
    """Everything an answer reports as an actor, a place, a date or a supporting excerpt."""
    context = (payload or {}).get("context") or {}
    locations = [row for row in context.get("locations") or [] if isinstance(row, dict)]
    activities = [row for row in context.get("activities") or [] if isinstance(row, dict)]
    actors = [row.get("mention") for row in locations + activities]
    geographic = [row.get("mention") for row in locations
                  if str(row.get("role") or "").upper() not in NON_GEOGRAPHIC_ROLES]
    dates = []
    for name in ("incident_date", "event_anchor"):
        row = context.get(name)
        if isinstance(row, dict) and row.get("value"):
            dates.append(row["value"])
    for row in context.get("dates") or []:
        if isinstance(row, dict) and row.get("value"):
            dates.append(row["value"])
    quotes = [q for q in ((payload or {}).get("assessment") or {})
              .get("screening_evidence", {}).values() if isinstance(q, str)]
    quotes += [row.get("quote") for row in locations + activities]
    for name in ("incident_date", "event_anchor"):
        row = context.get(name)
        if isinstance(row, dict):
            quotes.append(row.get("quote"))
    for row in context.get("dates") or []:
        if isinstance(row, dict):
            quotes.append(row.get("quote"))
    return {"actors": actors, "locations": geographic, "dates": dates, "evidence": quotes}


def _extraction(expected, payload):
    observed = _mentions(payload)
    return {kind: _extraction_side((expected or {}).get(kind), observed[kind])
            for kind in ("actors", "locations", "dates", "evidence")}


def _extraction_comparison(test, result, raw=None):
    """Accepted extraction completeness, plus the model's own before validation."""
    expected = test.get("proposed_extraction") or {}
    if not expected:
        return None
    view = {"accepted": _extraction(expected, result)}
    if raw is not None:
        try:
            view["raw"] = _extraction(expected,
                                      _raw_payload(raw, test["snapshot"]["text_content"]))
        except ValueError:
            view["raw"] = None
    return view


def _extraction_totals(rows):
    totals = {}
    for kind in ("actors", "locations", "dates", "evidence"):
        found = expected = 0
        missing = []
        for row in rows:
            side = (row or {}).get(kind) or {}
            expected += int(side.get("expected") or 0)
            found += len(side.get("found") or [])
            missing += list(side.get("missing") or [])
        totals[kind] = {"expected": expected, "found": found, "missing": missing,
                        "completeness": round(found / expected, 3) if expected else None}
    return totals


def _relevance_errors(rows):
    """Correct, false positive and false negative relevance calls for one view."""
    counts = {"correct": 0, "false_positive": 0, "false_negative": 0}
    for comparison in rows:
        row = next((r for r in comparison.get("dimensions") or []
                    if r.get("dimension") == "relevance"), None)
        if row is None:
            continue
        if row["status"] == "MATCH":
            counts["correct"] += 1
        elif "IRRELEVANT" in row["expected"] and row["actual"] == "RELEVANT":
            counts["false_positive"] += 1
        elif "RELEVANT" in row["expected"] and row["actual"] == "IRRELEVANT":
            counts["false_negative"] += 1
    return counts


def compare(test, expected, payload, guarded=True, raw=None):
    """Expected versus actual on each dimension, with an explicit status per row."""
    actual = _actual(payload, test["snapshot"]["text_content"], guarded, raw)
    rows = []
    for dimension in ("relevance", "violation", "incident", "geography", "evidence", "legal"):
        accept = [v for v in (expected.get(dimension) or []) if v in ALLOWED[dimension]]
        if not accept:
            continue
        rows.append({"dimension": dimension, "expected": accept, "actual": actual[dimension],
                     "status": "MATCH" if actual[dimension] in accept else "MISMATCH"})
    unknown = [v for v in (expected.get("unknown") or []) if v in ALLOWED["unknown"]]
    if unknown:
        offending = [name for name in actual["unknown_present"] if name in unknown]
        rows.append({"dimension": "unknown", "expected": unknown,
                     "actual": actual["unknown_present"],
                     "status": "MISMATCH" if offending else "MATCH"})
    matched = [r for r in rows if r["status"] == "MATCH"]
    mismatched = [r for r in rows if r["status"] == "MISMATCH"]
    return {"test_key": test["key"], "scenario": test["scenario"], "result_id": test["result_id"],
            "dimensions": rows, "actual": actual,
            "matched": len(matched), "mismatched": len(mismatched),
            "correct": [r["dimension"] for r in matched],
            "incorrect": [r["dimension"] for r in mismatched],
            "unsupported": actual["unsupported_quotes"],
            "unsupported_context": actual["unsupported_context"],
            "should_be_unknown": [r["actual"] for r in mismatched if r["dimension"] == "unknown"]}


INTERVENTION_KINDS = (("DOWNGRADED", "DOWNGRADED"), ("DROPPED", "DROPPED"),
                      ("REJECTED", "REJECTED"), ("QUOTE_NOT_IN_SOURCE", "REJECTED"),
                      ("NORMALISED", "NORMALISED"))
# Only these change what the model wrote; anything else is a note the validator kept.
CHANGING_KINDS = ("DOWNGRADED", "DROPPED", "REJECTED", "NORMALISED")


def _intervention_kind(code):
    for token, kind in INTERVENTION_KINDS:
        if token in str(code or "").upper():
            return kind
    return "OBSERVED"


def _quality_side(rows):
    """Correct, incorrect and missing fields for one view of the same round."""
    side = {"posts": 0, "matched": 0, "mismatched": 0,
            "correct": [], "incorrect": [], "missing": []}
    for comparison in rows:
        if not comparison:
            continue
        side["posts"] += 1
        side["matched"] += int(comparison.get("matched") or 0)
        side["mismatched"] += int(comparison.get("mismatched") or 0)
        key = comparison.get("test_key")
        if comparison.get("correct"):
            side["correct"].append({"test_key": key, "dimensions": comparison["correct"]})
        if comparison.get("incorrect"):
            side["incorrect"].append({"test_key": key, "dimensions": comparison["incorrect"]})
        absent = [row["dimension"] for row in comparison.get("dimensions") or []
                  if row.get("status") == "MISMATCH" and row.get("actual") in ABSENT_VALUES]
        if absent:
            side["missing"].append({"test_key": key, "dimensions": absent})
    return side


def _quality_split(comparisons, results):
    """Raw model quality, accepted quality and the validator's interventions, kept apart."""
    raw_rows = [dict(comparison["raw"], test_key=comparison.get("test_key"))
                for comparison in comparisons if comparison.get("raw")]
    raw = _quality_side(raw_rows)
    raw["context_claims"] = [{"test_key": c["test_key"],
                              "fields": (c.get("raw") or {}).get("context_claims") or []}
                             for c in comparisons
                             if (c.get("raw") or {}).get("context_claims")]
    raw["unsupported_quotes"] = [{"test_key": c["test_key"],
                                  "count": (c.get("raw") or {}).get("unsupported_quotes") or 0}
                                 for c in comparisons
                                 if (c.get("raw") or {}).get("unsupported_quotes")]
    accepted = _quality_side(comparisons)
    accepted["unsupported_survived"] = [{"test_key": c["test_key"], "quotes": c["unsupported"]}
                                        for c in comparisons if c.get("unsupported")]
    fields, by_kind = [], {}
    for result in results or []:
        for item in result.get("diagnostics") or []:
            kind = _intervention_kind(item.get("code"))
            by_kind[kind] = by_kind.get(kind, 0) + 1
            fields.append({"test_key": result.get("test_key"), "code": item.get("code"),
                           "kind": kind, "path": item.get("path"),
                           "field": item.get("field") or item.get("path"),
                           "reason": item.get("reason") or item.get("detail") or "",
                           "original_state": item.get("original_state"),
                           "final_state": item.get("final_state")})
    return {"scorer_version": SCORER_VERSION, "raw": raw, "accepted": accepted,
            "interventions": {"total": sum(by_kind.get(kind, 0) for kind in CHANGING_KINDS),
                              "by_kind": by_kind, "fields": fields},
            "note": "Raw quality reads the model's own answer, accepted quality reads the "
                    "validated answer. A field the validator rejected is counted under raw "
                    "and listed as an intervention, never as an accepted-answer error. "
                    "Intervention totals count only downgraded, dropped, rejected and "
                    "normalised values; observations changed nothing."}


def build_report(comparisons, failures=None, results=None):
    """Deterministic round report. Suggestions need developer approval before use."""
    totals = {}
    for comparison in comparisons:
        for row in comparison["dimensions"]:
            bucket = totals.setdefault(row["dimension"], {"match": 0, "mismatch": 0})
            bucket["match" if row["status"] == "MATCH" else "mismatch"] += 1
    weak = [{"dimension": name, "match": counts["match"], "mismatch": counts["mismatch"]}
            for name, counts in totals.items() if counts["mismatch"]]
    results = results or []
    completed = [row for row in results if row.get("status") == "OK"]
    failed = [row for row in results if row.get("status") != "OK"]
    relevance = _relevance_errors(comparisons)
    raw_rows = [dict(c["raw"], test_key=c["test_key"]) for c in comparisons if c.get("raw")]
    attempted = [row for row in results if row.get("status") != "NOT_RUN"]
    evidence = {"supported": 0, "unsupported": 0}
    for comparison in comparisons:
        row = next((r for r in comparison["dimensions"] if r["dimension"] == "evidence"), None)
        if row is not None:
            evidence["unsupported" if row["actual"] == "UNSUPPORTED" else "supported"] += 1
    metrics = {"structured_output": {"valid": len(completed), "invalid": len(failed),
                                     "first_attempt": sum(1 for r in completed
                                                          if (r.get("attempts") or 0) <= 1),
                                     "success_rate": (round(len(completed) / len(attempted), 3)
                                                      if attempted else None)},
               "relevance": relevance,
               "evidence_support": evidence,
               "critical_omissions": [{"test_key": r["test_key"],
                                       "reason": r.get("error") or "not assessed"}
                                      for r in failed],
               "invented_information": [{"test_key": c["test_key"], "fields": c["should_be_unknown"]}
                                        for c in comparisons if c["should_be_unknown"]],
               "unsupported_context": [{"test_key": c["test_key"],
                                        "fields": [item.get("field")
                                                   for item in c.get("unsupported_context") or []],
                                        "values": [item.get("value")
                                                   for item in c.get("unsupported_context") or []]}
                                       for c in comparisons if c.get("unsupported_context")],
               # What the model produced before the tolerant pass and the context guard
               # touched it, so a rejected mistake is never scored as a correct answer.
               "raw_quality": {"matched": sum((c.get("raw") or {}).get("matched", 0)
                                              for c in comparisons),
                               "mismatched": sum((c.get("raw") or {}).get("mismatched", 0)
                                                 for c in comparisons),
                               "relevance": _relevance_errors(raw_rows),
                               "per_post": [{"test_key": c["test_key"],
                                             "status": (c.get("raw") or {}).get("status"),
                                             "matched": (c.get("raw") or {}).get("matched", 0),
                                             "incorrect": (c.get("raw") or {}).get("incorrect", []),
                                             "context_claims": (c.get("raw") or {}).get(
                                                 "context_claims", [])}
                                            for c in comparisons]}}
    quality = _quality_split(comparisons, results)
    extraction_rows = [c["extraction"] for c in comparisons if c.get("extraction")]
    if extraction_rows:
        quality["extraction"] = {
            "version": EXTRACTION_VERSION,
            "accepted": _extraction_totals([row.get("accepted") for row in extraction_rows]),
            "raw": _extraction_totals([row.get("raw") for row in extraction_rows
                                       if row.get("raw")]),
            "per_post": [{"test_key": c["test_key"],
                          "accepted": c["extraction"].get("accepted"),
                          "raw": c["extraction"].get("raw")}
                         for c in comparisons if c.get("extraction")],
            "note": "Completeness is measured against the dataset's proposed extraction "
                    "expectations. A mention the validator removed is still counted under "
                    "raw, never as a complete accepted answer."}
    legal_rows = [{"test_key": c["test_key"], **(c.get("legal_references") or {})}
                  for c in comparisons if c.get("legal_references")]
    if legal_rows:
        quality["legal_references"] = {
            "version": LEGAL_REFERENCE_VERSION,
            "accepted": _legal_reference_totals(legal_rows),
            "per_post": legal_rows,
            "note": "Evaluation-only and versioned apart from the extraction metric: the frozen "
                    "C2 wire contract has no legal-reference field, so a reference can only appear "
                    "inside a quoted span. Reported apart, never part of a post's classification "
                    "score."}
    return {"dimension_totals": totals,
            "metrics": metrics,
            "quality": quality,
            "recurring_weaknesses": weak,
            "correct": [{"test_key": c["test_key"], "dimensions": c["correct"]}
                        for c in comparisons if c["correct"]],
            "incorrect": [{"test_key": c["test_key"], "dimensions": c["incorrect"]}
                          for c in comparisons if c["incorrect"]],
            "missing": failures or [],
            "unsupported": [{"test_key": c["test_key"], "quotes": c["unsupported"]}
                            for c in comparisons if c["unsupported"]],
            "should_be_unknown": [{"test_key": c["test_key"], "fields": c["should_be_unknown"]}
                                  for c in comparisons if c["should_be_unknown"]],
            "suggestions": [{"dimension": w["dimension"], "suggestion": SUGGESTIONS[w["dimension"]],
                             "requires_developer_approval": True} for w in weak
                            if w["dimension"] in SUGGESTIONS],
            "note": "Deterministic field comparison only: no AI evaluator, no Phase 2, "
                    "no legal finding. Suggested changes stay inactive until a developer "
                    "approves them."}


def _expectations(db, dataset_id=DATASET_ID):
    rows = (db.query(AITestSetExpectation)
            .filter(AITestSetExpectation.dataset_id == dataset_id).all())
    return {row.test_key: row for row in rows}


def _effective_expected(test, confirmed):
    row = confirmed.get(test["key"])
    if row is None:
        return dict(test["expected"]), "PROVISIONAL"
    return json.loads(row.expected_json or "{}"), "CONFIRMED"


def _source_verification(db, test):
    row = db.get(SocialListeningResult, test["result_id"])
    snapshot = test["snapshot"]
    if row is None:
        return {"present": False, "text_matches": False, "url_matches": False,
                "platform_matches": False}
    return {"present": True,
            "text_matches": (row.text_content or "") == snapshot["text_content"],
            "url_matches": (row.canonical_url or "") == snapshot["canonical_url"],
            "platform_matches": (row.platform or "") == snapshot["platform"]}


def _run_summary(run):
    comparison = json.loads(run.comparison_json or "[]")
    return {"run_version": run.run_version, "status": run.status, "model": run.model,
            "contract": run.contract, "prompt_version": run.prompt_version or "",
            "requests_used": run.requests_used,
            "cache_hits": run.cache_hits, "usage": json.loads(run.usage_json or "{}"),
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "matched": sum(c.get("matched", 0) for c in comparison),
            "mismatched": sum(c.get("mismatched", 0) for c in comparison),
            "tests": [{"test_key": c["test_key"],
                       "status": "MATCH" if not c.get("incorrect") else "MISMATCH",
                       "dimensions": {r["dimension"]: r["status"] for r in c["dimensions"]}}
                      for c in comparison]}


def catalog_payload(db, dataset_id=DATASET_ID):
    from .benchmark_private_20261229 import PrivateBenchmarkUnavailable

    try:
        dataset = load_dataset(dataset_id)
    except PrivateBenchmarkUnavailable as exc:
        raise HTTPException(503, "Private benchmark store unavailable: %s" % exc)
    confirmed = _expectations(db, dataset_id)
    runs = (db.query(AITestSetRun).filter(AITestSetRun.dataset_id == dataset_id)
            .order_by(AITestSetRun.run_version.desc()).limit(10).all())
    tests = []
    for test in dataset["tests"]:
        expected, status = _effective_expected(test, confirmed)
        row = confirmed.get(test["key"])
        tests.append({"key": test["key"], "label": test["label"], "result_id": test["result_id"],
                      "scenario": test["scenario"], "platform": test["platform"],
                      "group": test.get("group") or "",
                      "coverage": test.get("coverage") or "",
                      "uncertainty": test.get("uncertainty") or "",
                      "developer_review": test.get("developer_review") or "",
                      "source_truncated": test.get("source_truncated") or None,
                      "proposed_extraction": test.get("proposed_extraction") or {},
                      "snapshot": test["snapshot"], "expected": expected,
                      "proposed_expected": test.get("proposed_expected") or {},
                      "expected_status": status,
                      "confirmed_by": row.confirmed_by if row else "",
                      "confirmed_at": row.confirmed_at.isoformat() if row else None,
                      "expected_behaviour": test["expected_behaviour"],
                      "rationale": test["rationale"],
                      "source": _source_verification(db, test)})
    contract, prompt_version = _identifiers()
    return {"dataset_id": dataset["dataset_id"], "dataset_version": dataset["version"],
            "dataset_created": dataset["created_at"], "contract": contract,
            "prompt_version": prompt_version,
            "dataset_prompt_version": dataset.get("prompt_version") or prompt_version,
            "dataset_contract": dataset.get("contract") or contract,
            "dataset_context": dataset.get("context") or "",
            "dataset_scorer": dataset.get("scorer") or SCORER_VERSION,
            "groups": dataset.get("groups") or [],
            "safeguards": dataset.get("safeguards") or {},
            "dataset_ids": list(DATASETS),
            "model": ai_provider_config.model("OPENAI_MODEL"),
            "ground_truth_status": dataset["ground_truth_status"],
            "note": dataset["note"],
            "source_databases": (dataset.get("source_databases")
                                 or dataset.get("source_database") or ""),
            "enabled": _flag("BAWASLU_AI_TEST_SET_ENABLED"),
            "provider_configured": bool(os.getenv("OPENAI_API_KEY", "").strip()),
            "max_calls_per_run": MAX_CALLS_PER_RUN,
            "limits": {**limits(), "daily_used": _used_today(db),
                       "total_calls_used": _total_calls_used(db)},
            "allowed_values": {k: list(v) for k, v in ALLOWED.items()},
            "tests": tests,
            "runs": [_run_summary(run) for run in runs],
            "last_run": _run_summary(runs[0]) if runs else None,
            "latest_comparison": json.loads(runs[0].comparison_json or "[]") if runs else [],
            "latest_report": json.loads(runs[0].report_json or "{}") if runs else {}}


class ExpectationRequest(BaseModel):
    test_key: str
    expected: dict
    note: str = ""
    dataset_id: str = DATASET_ID


class RunRequest(BaseModel):
    confirm_ai_cost: bool = False
    test_keys: list[str] | None = None
    use_cache: bool = True
    dataset_id: str = DATASET_ID


@router.get("/catalog")
def catalog(dataset: str = DATASET_ID, user: User = Depends(current_user),
            db: Session = Depends(get_db)):
    require_national_admin(db, user)
    return catalog_payload(db, dataset)


@router.post("/expectations")
def save_expectation(body: ExpectationRequest, user: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    """Record a developer-confirmed expectation. Never calls the provider."""
    require_national_admin(db, user)
    dataset = load_dataset(body.dataset_id)
    if body.test_key not in {t["key"] for t in dataset["tests"]}:
        raise HTTPException(404, "Unknown test case")
    expected = {}
    for dimension, values in body.expected.items():
        if dimension not in ALLOWED:
            raise HTTPException(422, "Unknown expected dimension")
        if not isinstance(values, list) or any(v not in ALLOWED[dimension] for v in values):
            raise HTTPException(422, "Invalid expected value for " + dimension)
        expected[dimension] = values
    if not expected.get("relevance"):
        raise HTTPException(422, "A relevance expectation is required")
    row = (db.query(AITestSetExpectation)
           .filter(AITestSetExpectation.dataset_id == body.dataset_id,
                   AITestSetExpectation.test_key == body.test_key).first())
    if row is None:
        row = AITestSetExpectation(dataset_id=body.dataset_id, test_key=body.test_key)
        db.add(row)
    row.expected_json = json.dumps(expected, ensure_ascii=False)
    row.status = "CONFIRMED"
    row.note = body.note[:2000]
    row.confirmed_by = getattr(user, "email", "") or str(user.id)
    row.confirmed_at = datetime.utcnow()
    row.updated_at = datetime.utcnow()
    db.commit()
    return {"test_key": body.test_key, "expected": expected, "status": "CONFIRMED"}


def run_test_set(db, user, body, send_factory=None):
    """Run Phase 1 over the selected test posts, then compare and persist one run."""
    require_national_admin(db, user)
    if not _flag("BAWASLU_AI_TEST_SET_ENABLED"):
        raise HTTPException(404, "AI test set is disabled for this environment")
    if body.confirm_ai_cost is not True:
        raise HTTPException(400, "Explicit AI cost confirmation required")
    dataset = load_dataset(body.dataset_id)
    known = [t["key"] for t in dataset["tests"]]
    chosen = body.test_keys or known
    if any(key not in known for key in chosen):
        raise HTTPException(422, "Unknown test case")
    if not chosen:
        raise HTTPException(422, "No test case selected")
    if len(chosen) > MAX_CALLS_PER_RUN:
        raise HTTPException(422, "A run is limited to five provider requests")
    confirmed = _expectations(db, body.dataset_id)
    by_key = {t["key"]: t for t in dataset["tests"]}
    unconfirmed = [key for key in chosen if not _effective_expected(by_key[key], confirmed)[0]]
    if unconfirmed:
        raise HTTPException(400, "Confirm the expected answers for " + ", ".join(unconfirmed)
                            + " before a paid round")
    limits_now = limits()
    if _used_today(db) >= limits_now["daily_runs"]:
        raise HTTPException(429, "Daily paid-round limit reached; no AI request made")
    model = ai_provider_config.model("OPENAI_MODEL")
    c3_layer = None
    if _c3_enabled():
        from . import assessment_layer1_c3_20261225 as c3_layer
        # Read the objects a request would actually send before a single paid call. A load
        # that is not the C3 pair aborts here, so the Group A mismatch cannot reach one.
        problems = c3_layer.preflight()["problems"]
        if problems:
            raise HTTPException(500, "C3 execution preflight failed: " + "; ".join(problems))
    contract, prompt_version = _identifiers()
    sender = None
    started = datetime.utcnow()
    results, comparisons = [], []
    calls = hits = 0
    usage = {"input_tokens": 0, "output_tokens": 0, "usage_reported": True,
             "cost_usd": 0.0, "cost_status": "REPORTED"}
    for test in dataset["tests"]:
        if test["key"] not in chosen:
            continue
        text = test["snapshot"]["text_content"]
        key = _cache_key(test, model, contract, prompt_version)
        cached = _cached_result(db, key, body.dataset_id) if body.use_cache else None
        if cached:
            row = {"test_key": test["key"], "result_id": test["result_id"], "status": "OK",
                   "cache_key": key, "cache_hit": True, "attempts": cached.get("attempts"),
                   "usage": cached.get("usage"), "error": None, "seconds": None,
                   "diagnostics": cached.get("diagnostics") or [],
                   "raw_answer": cached.get("raw_answer"),
                   "result": cached.get("result")}
            hits += 1
        elif calls >= MAX_CALLS_PER_RUN or not _reserve(db, user, test["key"], model,
                                                        body.dataset_id):
            row = {"test_key": test["key"], "result_id": test["result_id"],
                   "status": "NOT_RUN", "cache_key": key, "cache_hit": False,
                   "attempts": 0, "usage": None, "error": "BUDGET_EXHAUSTED",
                   "seconds": None, "diagnostics": [], "result": None}
        else:
            if sender is None:
                if send_factory is not None:
                    sender = send_factory()
                elif c3_layer is not None:
                    sender = c3_layer.layer_sender()
                else:
                    sender = layer_sender()
            began = monotonic()
            out = (c3_layer.run(text, sender, max_attempts=1) if c3_layer is not None
                   else run_layer1(text, sender, max_attempts=1))
            elapsed = round(monotonic() - began, 2)
            calls += 1
            if out.get("usage"):
                reported = out["usage"].get("usage_reported")
                usage["input_tokens"] += out["usage"].get("input_tokens") or 0
                usage["output_tokens"] += out["usage"].get("output_tokens") or 0
                if not reported:
                    usage["usage_reported"] = False
                if out["usage"].get("cost_usd") is None:
                    usage["cost_usd"] = None
                    usage["cost_status"] = out["usage"].get("cost_status") or "NOT_REPORTED_BY_PROVIDER"
                elif usage["cost_usd"] is not None:
                    usage["cost_usd"] += out["usage"]["cost_usd"]
            row = {"test_key": test["key"], "result_id": test["result_id"],
                   "status": "OK" if out.get("ok") else "FAILED", "cache_key": key,
                   "cache_hit": False, "attempts": out.get("attempts"), "seconds": elapsed,
                   "usage": out.get("usage"), "error": out.get("detail") or out.get("error"),
                   "diagnostics": out.get("diagnostics") or [],
                   "raw_answer": (out.get("raw") or None) if out.get("ok") else None,
                   "result": (out.get("result") or None) if out.get("ok") else None}
        results.append(row)
        if row["status"] == "OK":
            expected, expected_status = _effective_expected(test, confirmed)
            comparison = compare(test, expected, row["result"])
            comparison["expected_status"] = expected_status
            comparison["raw"] = _raw_comparison(test, expected, row.get("raw_answer"),
                                                test["snapshot"]["text_content"])
            comparison["extraction"] = _extraction_comparison(
                test, row["result"], row.get("raw_answer"))
            comparison["legal_references"] = _legal_reference_comparison(test, row["result"])
            comparisons.append(comparison)
    if usage["input_tokens"] == 0 and usage["output_tokens"] == 0:
        usage["usage_reported"] = False
    status = ("COMPLETED" if len(comparisons) == len(results) else
              "FAILED" if not comparisons else "PARTIAL")
    report = build_report(comparisons,
                          [{"test_key": row["test_key"], "error": row["error"]}
                           for row in results if row["status"] != "OK"],
                          results)
    completed_at = datetime.utcnow()
    report["usage"] = usage
    report["usage"]["per_post"] = [{"test_key": row["test_key"], "status": row["status"],
                                    "cache_hit": row["cache_hit"],
                                    "input_tokens": (row.get("usage") or {}).get("input_tokens"),
                                    "output_tokens": (row.get("usage") or {}).get("output_tokens"),
                                    "seconds": row.get("seconds")} for row in results]
    report["duration_seconds"] = round((completed_at - started).total_seconds(), 1)
    version = 1 + (db.query(AITestSetRun)
                   .filter(AITestSetRun.dataset_id == body.dataset_id).count())
    run = AITestSetRun(dataset_id=body.dataset_id, run_version=version, contract=contract,
                       prompt_version=prompt_version, model=model,
                       status=status, requests_used=calls, cache_hits=hits,
                       usage_json=json.dumps(usage), results_json=json.dumps(results),
                       comparison_json=json.dumps(comparisons, ensure_ascii=False),
                       report_json=json.dumps(report, ensure_ascii=False),
                       actor_id=str(user.id), actor_name=getattr(user, "email", "") or "",
                       started_at=started, completed_at=completed_at)
    db.add(run)
    db.commit()
    return {"dataset_id": body.dataset_id, "run_version": version, "status": status,
            "contract": contract, "prompt_version": prompt_version, "model": model,
            "requests_used": calls, "cache_hits": hits, "usage": usage,
            "results": results, "comparison": comparisons, "report": report}


@router.post("/run")
def run(body: RunRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return run_test_set(db, user, body)
