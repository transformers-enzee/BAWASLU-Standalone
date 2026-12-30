"""Executable, targeted Phase 2: P201-P204 as one conditional continuation of the same engine.

Phase 1 ends with a plan. This module is the part the framework always described and the
repository never had: the plan is *executed*, field by field, against the validated Phase 1
record, and nothing else is touched.

The order is the milestone's order, and each step can stop the next one:

1. **Material uncertainty detection** - :mod:`assessment_c6_contract_20261230` lists the
   uncertainties the plan marked eligible plus an unresolved candidate identity the post itself
   can settle. A post with no material uncertainty never reaches a provider.
2. **Authorization** - every correction, deterministic or model-produced, needs an established
   Phase 2 authorization. P203 additionally needs the detailed-violation scope approval, and a
   ``PRODUCTION`` classification mode needs its own classification authorization.
3. **Evidence availability** - a field with no additional evidence is deferred, not re-asked.
4. **Targeted registry/reference retrieval** - an exact registry alias, or a reference the
   registry does not carry, is resolved here with no provider call at all.
5. **Targeted AI assessment** - one request per trigger, never per field, never a second full
   pass. The request names the exact fields, their Phase 1 values and the registry definitions
   that apply.
6. **Structured response validation** - every delta is checked against the field its trigger
   owns, a verbatim source excerpt, the registry and the value vocabulary. An unsupported
   correction is rejected with a reason and never applied.
7. **Field-level delta** - only validated deltas leave this module. Consolidation applies them.

Guarantees this module keeps:

* no retry, no repair message, no fallback model, one attempt per request id;
* a request budget shared with Phase 1 (Phase 1 makes no request in the offline path, and the
  budget block says how many of its own the caller spent);
* a technical error is recorded as a technical error - never as a negative finding, and never as
  an empty answer that quietly means "nothing found";
* diagnostics carry digests, field names and status codes, never post text;
* ``real_provider`` is false for every mocked or authored sender, so an offline run can never be
  read as a live result.

``C6_PHASE2_EXECUTION_20261230_1``.
"""
import json
import re

from . import assessment_c6_contract_20261230 as contract
from . import assessment_registry_identity_20261230 as registry_identity
from .assessment_layer1_20261209 import _json_content
from .assessment_methodology_20261207 import VIOLATIONS

DEFAULT_MAX_REQUESTS = 4
MAX_REQUESTS_CEILING = 8

SYSTEM_PROMPT = """You are the targeted Phase 2 continuation of one BAWASLU AI Assessment.
Phase 1 already produced a validated record. You are not a second assessment: you correct only
the named fields, and only from evidence the post itself contains.

Rules:
- Return corrections only for the listed target fields. Any other field is rejected.
- Every correction needs an evidence_quote that is a verbatim slice of the post. A paraphrase
  is rejected. If the post does not contain the fact, return the field under "unresolved".
- Relevance criteria are YES, NO or UNDETERMINED, decided against the criterion's own registry
  definition. A keyword alone never establishes relevance.
- A person is matched only to a registry identity whose name or alias appears in the evidence
  quote. Never invent a relationship, an involvement role or a responsibility.
- A place role is one of INCIDENT_LOCATION, AFFECTED_LOCATION, ACTIVITY_LOCATION,
  INSTITUTIONAL_JURISDICTION, MENTION_ONLY, PUBLISHER, PUBLISHER_LOCATION, ELECTION_LOCATION,
  HISTORICAL_OFFICE, HEARING_VENUE, INSTITUTION_NAME.
  An institution's own name is never a geographic location of conduct. A place where a hearing,
  trial or proceeding was held is HEARING_VENUE, never INCIDENT_LOCATION: the venue of a
  proceeding is not where the alleged conduct happened.
- A violation type must be one of the R03 codes supplied. V99 is allowed only with a stated
  taxonomy_gap. One correction per code. This is a screening proposal, never a legal finding.
- A reference is VERIFIED only from a record the registry carries, named in provenance. If the
  registry does not carry it, answer UNRESOLVED. Never fabricate a verification.
- Confidence is HIGH, MEDIUM, LOW or NOT_APPLICABLE.
Return one JSON object and nothing else."""

RULE = ("a Phase 2 delta must name a field its trigger owns, quote the post verbatim, agree "
        "with the registry and stay inside the value vocabulary; anything else is rejected")


# --- authorization and budget ------------------------------------------------------------------

def authorization_block(authorization, *, classification_mode=None,
                        classification_authorization=None):
    """What the caller authorized, stated explicitly. Nothing is inferred from the post."""
    established = (isinstance(authorization, dict)
                   and bool(str(authorization.get("matter_id") or "").strip())
                   and bool(str(authorization.get("approved_by") or "").strip()))
    detailed = bool(established and authorization.get("detailed_violation_scope"))
    mode = (classification_mode or (authorization or {}).get("classification_mode")
            or "EVALUATION")
    classified = (isinstance(classification_authorization, dict)
                  and bool(str(classification_authorization.get("approved_by") or "").strip())
                  and bool(str(classification_authorization.get("matter_id") or "").strip()))
    if authorization and authorization.get("classification_authorization"):
        classified = classified or bool(
            str((authorization.get("classification_authorization") or {}).get(
                "approved_by") or "").strip())
    return {
        "required": contract.AUTHORIZATION_REQUIRED,
        "established": established,
        "matter_id": authorization.get("matter_id") if established else None,
        "approved_by": authorization.get("approved_by") if established else None,
        "detailed_violation_scope": {"required": contract.P203_SCOPE_REQUIRED,
                                     "established": detailed},
        "classification": {"mode": mode, "authorized": bool(classified),
                           "restricted": mode == "PRODUCTION"},
        "paid_provider_request_authorized": False,
        "basis": ("the caller supplied an approved matter; this milestone makes no paid "
                  "request" if established else "no Phase 2 authorization was supplied"),
    }


def _budget(value):
    value = value or {}
    maximum = int(value.get("max_requests", DEFAULT_MAX_REQUESTS))
    if maximum < 0 or maximum > MAX_REQUESTS_CEILING:
        raise ValueError("Phase 2 request budget must be between 0 and %d" % MAX_REQUESTS_CEILING)
    spent = int(value.get("phase1_requests", 0) or 0)
    return {"max_requests": maximum, "phase1_requests": spent, "phase2_requests": 0,
            "requests_used": spent, "remaining": max(0, maximum - spent),
            "rule": "one request per trigger, no retry, shared with the Phase 1 budget"}


# --- prompt ------------------------------------------------------------------------------------

def delta_schema():
    """The response shape, small enough that a model cannot pad it with prose."""
    return {
        "contract": contract.DELTA_CONTRACT,
        "trigger": "P201|P202|P203|P204",
        "deltas": [{"field": "one of the target fields", "value": "the corrected value",
                    "evidence_quote": "verbatim post excerpt",
                    "justification": "one sentence tying the quote to the value",
                    "confidence": "HIGH|MEDIUM|LOW|NOT_APPLICABLE"}],
        "unresolved": [{"field": "a target field", "reason": "why the post cannot settle it"}],
    }


def _definitions(trigger, rows, snapshot):
    """The registry definitions the request may rely on - never an invented definition."""
    lines = []
    if trigger == "P201":
        for code in sorted({row["field"].split(".")[2] for row in rows}):
            record = (snapshot.get("criteria") or {}).get(code) or {}
            lines.append("- %s %s: %s" % (code, record.get("label", ""),
                                          record.get("definition", "")))
    elif trigger == "P203":
        for code in sorted({row["field"].split(".")[2] for row in rows}):
            record = ((snapshot.get("R03") or {}).get("records") or {}).get(code) or {}
            lines.append("- %s %s: %s (Excluded: %s)" % (
                code, record.get("label", ""), record.get("definition", ""),
                record.get("exclusion", "")))
    elif trigger == "P204":
        for code in sorted({row["field"].split(".")[1] for row in rows}):
            found = False
            for registry in ("R04", "R06", "R03"):
                record = ((snapshot.get(registry) or {}).get("records") or {}).get(code)
                if record:
                    lines.append("- %s %s (%s): %s" % (
                        code, record.get("label", ""), registry,
                        record.get("definition", "")))
                    found = True
                    break
            if not found:
                lines.append("- %s: the registry does not carry this reference" % code)
    else:
        lines.append("- R01 candidate registry: a person is matched only by a name or alias "
                     "the registry carries")
        lines.append("- R02 geographic registry: a place role comes from the mention's own "
                     "clause, and an institution name is not a location")
    return "\n".join(lines)


def build_messages(view, trigger, rows, snapshot=None):
    """The targeted request: the fields, their Phase 1 values, the registry, then the post."""
    snapshot = snapshot or view["registry"]
    fields = "\n".join("- %s (Phase 1 value: %s)" % (row["field"], row.get("phase1_value"))
                       for row in rows)
    user = (
        "contract: %s\n\n" % contract.DELTA_CONTRACT
        + "trigger: %s\n\n" % trigger
        + "PHASE 1 -> PHASE 2 INTERFACE: %s\n\n" % view["interface"]
        + "TARGET FIELDS\n%s\n\n" % fields
        + "REGISTRY DEFINITIONS\n%s\n\n" % _definitions(trigger, rows, snapshot)
        + "RULES\n%s\n\n" % contract.RULE
        + "RESPONSE SCHEMA\n%s\n\n" % json.dumps(delta_schema(), separators=(",", ":"))
        + "POST\n%s" % view["source"]["text"]
    )
    return [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user}]


# --- delta validation --------------------------------------------------------------------------

MONTHS = {"januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6,
          "juli": 7, "agustus": 8, "september": 9, "oktober": 10, "november": 11,
          "desember": 12}


def normalize_date(value):
    """An ISO date for an explicit Indonesian or ISO date, else ``None``. Never guesses."""
    text = str(value or "").strip()
    iso = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", text)
    if iso:
        return text
    match = re.match(r"^(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})$", text)
    if not match:
        return None
    month = MONTHS.get(match.group(2).lower())
    if not month:
        return None
    return "%s-%02d-%02d" % (match.group(3), month, int(match.group(1)))


def _reject(code, detail, delta=None):
    return {"code": code, "detail": detail,
            "field": (delta or {}).get("field"), "value": (delta or {}).get("value")}


def _validate_delta(delta, trigger, rows, view, candidate_rows, snapshot, seen_codes):
    """One delta against its trigger, its evidence, the registry and the value vocabulary."""
    if not isinstance(delta, dict):
        return None, _reject("INVALID_DELTA", "a delta must be an object")
    field = delta.get("field")
    if not isinstance(field, str) or not contract.field_owned(trigger, field):
        return None, _reject("FIELD_NOT_OWNED", "%r is not a field %s owns" % (field, trigger),
                             delta)
    targeted = {row["field"] for row in rows}
    if field not in targeted:
        return None, _reject("FIELD_NOT_TARGETED",
                             "%r is not one of the fields this request targets" % field, delta)
    value = delta.get("value")
    quote = delta.get("evidence_quote")
    source = view["source"]["text"]
    confidence = str(delta.get("confidence") or "LOW").upper()
    if confidence not in contract.CONFIDENCE:
        return None, _reject("INVALID_CONFIDENCE", "%r is not a confidence value" % confidence,
                             delta)
    canonical_name = None
    unresolved_value = value in ("UNRESOLVED", contract.NOT_FOUND)
    if not unresolved_value:
        if not isinstance(quote, str) or not quote.strip():
            return None, _reject("MISSING_EVIDENCE", "a correction needs an evidence quote",
                                 delta)
        if quote not in source:
            return None, _reject("QUOTE_NOT_IN_SOURCE",
                                 "the evidence quote is not a verbatim slice of the post", delta)

    if trigger == "P201":
        criterion = field.split(".")[2]
        if value not in contract.CRITERION_STATES:
            return None, _reject("INVALID_VALUE", "%r is not a criterion state" % (value,),
                                 delta)
        if (view["relevance"]["criteria"].get(criterion) or {}).get("state") != contract.UNDETERMINED:
            return None, _reject("CRITERION_ALREADY_DECIDED",
                                 "%s is not UNDETERMINED in Phase 1" % criterion, delta)
    elif trigger == "P202":
        parts = field.split(".")
        if field == "event.anchor":
            if not isinstance(value, str) or not value.strip():
                return None, _reject("INVALID_VALUE", "an anchor needs a value", delta)
            if value not in quote:
                return None, _reject("EVIDENCE_MISSING_VALUE",
                                     "the quote does not carry the anchor value", delta)
        elif field == "event.dates":
            if not normalize_date(value):
                return None, _reject("DATE_NOT_NORMALIZABLE",
                                     "%r is not an explicit calendar date" % (value,), delta)
            if value not in quote:
                return None, _reject("EVIDENCE_MISSING_VALUE",
                                     "the quote does not carry the date", delta)
        elif parts[2] == "identity":
            mention = parts[1]
            ids = {row.get("id") for row in candidate_rows or () if row.get("id")}
            if value != "UNRESOLVED" and value not in ids:
                return None, _reject("IDENTITY_NOT_IN_REGISTRY",
                                     "%r is not an R01 candidate id" % (value,), delta)
            if value != "UNRESOLVED":
                candidate = next(row for row in candidate_rows if row.get("id") == value)
                names = [candidate.get("name")] + list(candidate.get("aliases") or [])
                if not any(isinstance(name, str) and name.lower() in quote.lower()
                           for name in names):
                    return None, _reject("IDENTITY_EVIDENCE_MISMATCH",
                                         "the quote names no registry identity for %r" % value,
                                         delta)
                ambiguous = [row.get("id") for row in candidate_rows or ()
                             if row.get("id") != value
                             and any(isinstance(name, str) and name.lower() in quote.lower()
                                     for name in [row.get("name")]
                                     + list(row.get("aliases") or []))]
                if ambiguous:
                    return None, _reject("IDENTITY_EVIDENCE_AMBIGUOUS",
                                         "the quote also names %s, so it does not settle the "
                                         "identity" % ", ".join(sorted(str(item)
                                                                      for item in ambiguous)),
                                         delta)
                if mention.lower() not in source.lower():
                    return None, _reject("EVIDENCE_MISSING_MENTION",
                                         "the mention is not in the post", delta)
                canonical_name = candidate.get("name")
        elif parts[2] == "involvement":
            if value not in contract.ROLES:
                return None, _reject("INVALID_ROLE", "%r is not an involvement role" % (value,),
                                     delta)
            if parts[1].lower() not in quote.lower():
                return None, _reject("EVIDENCE_MISSING_MENTION",
                                     "the quote does not name the person", delta)
        else:
            if value not in contract.GEOGRAPHY_ROLES:
                return None, _reject("INVALID_ROLE", "%r is not a geographic role" % (value,),
                                     delta)
            if parts[1].lower() not in source.lower():
                return None, _reject("EVIDENCE_MISSING_MENTION",
                                     "the place is not named in the post", delta)
            if parts[1].lower() not in quote.lower():
                return None, _reject("EVIDENCE_MISSING_MENTION",
                                     "the quote does not name the place", delta)
    elif trigger == "P203":
        code = field.split(".")[2]
        if code not in VIOLATIONS:
            return None, _reject("CATEGORY_OUTSIDE_R03", "%r is not an R03 code" % (code,), delta)
        if value not in contract.SCREENING_STATES:
            return None, _reject("INVALID_VALUE", "%r is not a screening state" % (value,), delta)
        if code == "V99" and not str(delta.get("taxonomy_gap") or "").strip():
            return None, _reject("V99_WITHOUT_TAXONOMY_GAP",
                                 "V99 needs a stated taxonomy gap", delta)
        if code in seen_codes:
            return None, _reject("DUPLICATE_CATEGORY",
                                 "%s was already proposed in this execution" % code, delta)
        if (view["screening"]["types"].get(code) or {}).get("status") == value:
            return None, _reject("NO_CHANGE", "%s already carries %s" % (code, value), delta)
    else:
        if value not in contract.REFERENCE_STATES:
            return None, _reject("INVALID_VALUE", "%r is not a reference state" % (value,), delta)
        if value == contract.VERIFIED:
            provenance = delta.get("provenance") or {}
            registry = provenance.get("registry")
            record_id = provenance.get("record_id")
            if registry not in contract.REGISTRY_IDS or not contract.reference_record(
                    registry, record_id, snapshot):
                return None, _reject("REFERENCE_NOT_IN_REGISTRY",
                                     "the registry carries no %r record %r"
                                     % (registry, record_id), delta)

    accepted = {"field": field, "value": value,
                "evidence_quote": quote if isinstance(quote, str) else "",
                "justification": str(delta.get("justification") or "")[:400],
                "confidence": confidence, "trigger": trigger, "source": "AI"}
    if trigger == "P202" and field.split(".")[2:] == ["identity"] and canonical_name:
        accepted["canonical_name"] = canonical_name
    if delta.get("taxonomy_gap"):
        accepted["taxonomy_gap"] = str(delta["taxonomy_gap"])[:400]
    if delta.get("provenance"):
        accepted["provenance"] = {key: delta["provenance"].get(key)
                                  for key in ("registry", "record_id", "effective_from")}
    return accepted, None


def validate_response(parsed, trigger, rows, view, candidate_rows=(), snapshot=None):
    """A parsed Phase 2 answer -> accepted deltas and rejected corrections. Never raises."""
    snapshot = snapshot or view["registry"]
    if not isinstance(parsed, dict):
        return {"status": "INVALID_RESPONSE", "code": "NOT_AN_OBJECT",
                "detail": "the answer is not a JSON object", "deltas": [], "rejected": [],
                "unresolved": []}
    if parsed.get("contract") != contract.DELTA_CONTRACT:
        return {"status": "INVALID_RESPONSE", "code": "WRONG_CONTRACT",
                "detail": "expected %s" % contract.DELTA_CONTRACT, "deltas": [],
                "rejected": [], "unresolved": []}
    if parsed.get("trigger") != trigger:
        return {"status": "INVALID_RESPONSE", "code": "WRONG_TRIGGER",
                "detail": "expected %s" % trigger, "deltas": [], "rejected": [],
                "unresolved": []}
    deltas = parsed.get("deltas")
    if deltas is None:
        deltas = []
    if not isinstance(deltas, list):
        return {"status": "INVALID_RESPONSE", "code": "DELTAS_NOT_A_LIST",
                "detail": "deltas must be a list", "deltas": [], "rejected": [],
                "unresolved": []}
    accepted, rejected, seen_codes = [], [], set()
    for delta in deltas:
        value, rejection = _validate_delta(delta, trigger, rows, view, candidate_rows,
                                           snapshot, seen_codes)
        if rejection:
            rejected.append(rejection)
            continue
        if value["field"].startswith("screening.types."):
            seen_codes.add(value["field"].split(".")[2])
        accepted.append(value)
    unresolved = [row for row in parsed.get("unresolved") or [] if isinstance(row, dict)]
    return {"status": "OK", "code": None, "detail": None, "deltas": accepted,
            "rejected": rejected, "unresolved": unresolved}


# --- execution ---------------------------------------------------------------------------------

def _deterministic_deltas(rows, view, candidate_rows, snapshot):
    """Registry-first resolutions: an exact alias, or a reference the registry does not carry."""
    deltas, skipped = [], []
    source = view["source"]["text"]
    for row in rows:
        if not row.get("deterministic"):
            continue
        if row["field"].startswith("candidates.") and row["field"].endswith(".identity"):
            candidate_id = row.get("deterministic_value")
            candidate = next((item for item in candidate_rows or ()
                              if item.get("id") == candidate_id), None)
            names = [candidate.get("name")] + list(candidate.get("aliases") or []) if candidate \
                else []
            quote = next((name for name in names
                          if isinstance(name, str) and name.lower() in source.lower()), None)
            if not quote:
                skipped.append({"code": "DETERMINISTIC_EVIDENCE_ABSENT",
                                "detail": "the registry name is not in the post",
                                "field": row["field"]})
                continue
            deltas.append({"field": row["field"], "value": candidate_id,
                           "evidence_quote": quote,
                           "justification": "an exact registry alias names one candidate",
                           "confidence": contract.HIGH, "trigger": "P202",
                           "source": "DETERMINISTIC"})
        elif row["field"].startswith("reference.") and row["field"].endswith(".status"):
            deltas.append({"field": row["field"], "value": contract.UNRESOLVED,
                           "evidence_quote": "",
                           "justification": "the registry carries no record for this reference, "
                                            "so the claim stays unresolved",
                           "confidence": contract.NOT_APPLICABLE, "trigger": "P204",
                           "source": "DETERMINISTIC"})
    return deltas, skipped


def _provider_call(trigger, rows, view, send, budget, seen, snapshot, candidate_rows):
    """Exactly one targeted request. No retry, no repair message, no fallback."""
    request = {"request_id": contract.request_id(
        view["digest"], trigger, (view["registry"].get("R03") or {}).get("version")),
        "trigger": trigger, "prompt_version": contract.PROMPT_VERSION,
        "fields": [row["field"] for row in rows], "status": None, "provider_status": None,
        "attempts": 0}
    if request["request_id"] in seen:
        request["status"] = "DUPLICATE_REQUEST"
        return {"status": "DUPLICATE_REQUEST", "request": request, "deltas": [],
                "rejected": [], "unresolved": [], "error": None}
    if budget["remaining"] <= 0:
        return {"status": contract.BUDGET_EXHAUSTED, "request": request, "deltas": [],
                "rejected": [], "unresolved": [], "error": None}
    if send is None:
        return {"status": contract.UNAVAILABLE, "request": request, "deltas": [],
                "rejected": [], "unresolved": [],
                "error": {"code": "NO_PROVIDER", "detail": "no Phase 2 sender is configured"}}
    seen.add(request["request_id"])
    messages = build_messages(view, trigger, rows, snapshot)
    budget["requests_used"] += 1
    budget["phase2_requests"] += 1
    budget["remaining"] = max(0, budget["max_requests"] - budget["requests_used"])
    request["attempts"] = 1
    try:
        raw = send(messages)
    except Exception as exc:  # a provider failure is technical, never a finding
        request["status"] = "TECHNICAL_ERROR"
        return {"status": contract.TECHNICAL_ERROR, "request": request, "deltas": [],
                "rejected": [], "unresolved": [],
                "error": {"code": type(exc).__name__, "detail": str(exc)[:300]}}
    request["provider_status"] = getattr(send, "last_status", None)
    choices = raw.get("choices") if isinstance(raw, dict) else None
    choice = (choices or [{}])[0] if isinstance(choices, list) else {}
    content = (choice.get("message") or {}).get("content") if isinstance(choice, dict) else None
    try:
        body = _json_content(content) if isinstance(content, str) else content
        parsed = json.loads(body) if isinstance(body, str) else body
    except (TypeError, ValueError) as exc:
        request["status"] = "UNPARSEABLE_RESPONSE"
        return {"status": contract.TECHNICAL_ERROR, "request": request, "deltas": [],
                "rejected": [], "unresolved": [],
                "error": {"code": "UNPARSEABLE_RESPONSE", "detail": str(exc)[:200]}}
    validated = validate_response(parsed, trigger, rows, view, candidate_rows, snapshot)
    request["status"] = validated["status"]
    validated["request"] = request
    validated["error"] = (None if validated["status"] == "OK"
                          else {"code": validated["code"], "detail": validated["detail"]})
    return validated


def execute(record, *, send=None, authorization=None, candidate_rows=(), budget=None,
            view=None, diagnostics=None, classification_mode=None,
            classification_authorization=None, seen=None):
    """Run the conditional Phase 2 for one validated Phase 1 record. Offline and bounded."""
    view = view or contract.phase1_view(record)
    contract.validate_phase1_view(view)
    rows = contract.uncertainties(record, view=view, candidate_rows=candidate_rows)
    contract.validate_uncertainties(rows)
    auth = authorization_block(authorization, classification_mode=classification_mode,
                               classification_authorization=classification_authorization)
    budget = _budget(budget)
    snapshot = view["registry"]
    diagnostics = list(diagnostics or [])
    seen = set(seen or ())
    accepted, rejected, requests, triggers = [], [], [], []
    unresolved_statements = []

    for trigger in contract.TRIGGER_ORDER:
        group = [row for row in rows if row["trigger"] == trigger]
        if not group:
            continue
        executable = [row for row in group if row["executable"]]
        entry = {"code": trigger, "name": contract.TRIGGERS[trigger],
                 "status": contract.SKIPPED, "reason_code": None, "reason": None,
                 "requests": 0, "accepted": 0, "rejected": 0, "resolution": None,
                 "fields": [row["field"] for row in group]}
        if not executable:
            entry["status"] = group[0]["plan_status"]
            entry["reason_code"] = "NOT_EXECUTABLE_AFTER_PLAN"
            entry["reason"] = group[0].get("reason")
            triggers.append(entry)
            continue
        if not auth["established"]:
            entry.update({"status": contract.NOT_AUTHORIZED,
                          "reason_code": "PHASE2_AUTHORIZATION_MISSING",
                          "reason": "no approved Phase 2 matter was supplied"})
            triggers.append(entry)
            continue
        if trigger == "P203" and not auth["detailed_violation_scope"]["established"]:
            entry.update({"status": contract.DEFERRED,
                          "reason_code": "DETAILED_VIOLATION_SCOPE_NOT_AUTHORIZED",
                          "reason": "P203 needs the detailed-violation scope approval"})
            triggers.append(entry)
            continue
        if (trigger == "P203" and auth["classification"]["restricted"]
                and not auth["classification"]["authorized"]):
            entry.update({"status": contract.DEFERRED,
                          "reason_code": "RESTRICTED_CLASSIFICATION_NOT_AUTHORIZED",
                          "reason": "a production classification needs its own authorization"})
            triggers.append(entry)
            continue
        if trigger == "P203":
            # Phase 1's own record carries the composed snapshot identity (draft.3) and, since
            # the identity reconciliation, the authoritative vocabulary (draft.1). Both resolve
            # to the same vocabulary; an empty or foreign label resolves to neither, and a
            # category decision is then refused instead of run against an unvalidated registry.
            declared = (view["versions"].get("r03_registry_version")
                        or view["versions"].get("registry_version"))
            identity = registry_identity.resolve(declared)
            current = (snapshot.get("R03") or {}).get("version")
            if not identity["compatible"] or identity["version"] != current:
                reason = (identity["reason"] if not identity["compatible"] else
                          "Phase 1 screened against %s and this execution carries %s"
                          % (declared, current))
                entry.update({"status": contract.DEFERRED,
                              "reason_code": identity["reason_code"], "reason": reason})
                diagnostics.append({"code": "C6_PHASE2_REGISTRY_MISMATCH", "trigger": trigger,
                                    "declared": declared, "current": current,
                                    "authoritative": identity["version"],
                                    "detail": reason})
                triggers.append(entry)
                continue

        deterministic_rows = [row for row in executable if row["deterministic"]]
        remaining = [row for row in executable if not row["deterministic"]]
        resolved, skipped = _deterministic_deltas(deterministic_rows, view, candidate_rows,
                                                  snapshot)
        for delta in resolved:
            delta["request_id"] = None
            accepted.append(delta)
            entry["accepted"] += 1
        for item in skipped:
            rejected.append(item)
            entry["rejected"] += 1
        if resolved:
            entry["resolution"] = contract.EXECUTED_DETERMINISTIC
        if remaining:
            outcome = _provider_call(trigger, remaining, view, send, budget, seen, snapshot,
                                     candidate_rows)
            requests.append(outcome["request"])
            entry["requests"] = outcome["request"]["attempts"]
            if outcome["status"] == "OK":
                for delta in outcome["deltas"]:
                    delta["request_id"] = outcome["request"]["request_id"]
                    accepted.append(delta)
                rejected.extend(outcome["rejected"])
                unresolved_statements.extend(outcome.get("unresolved") or [])
                entry["accepted"] += len(outcome["deltas"])
                entry["rejected"] += len(outcome["rejected"])
                entry["status"] = (contract.EXECUTED if outcome["deltas"]
                                   else contract.NO_USEFUL_EVIDENCE)
                entry["reason_code"] = ("TARGETED_CORRECTION_VALIDATED"
                                        if outcome["deltas"] else "NO_USEFUL_EVIDENCE")
                entry["reason"] = ("the targeted answer produced validated corrections"
                                   if outcome["deltas"] else
                                   "the targeted answer produced no correction this record "
                                   "can accept")
            elif outcome["status"] == "DUPLICATE_REQUEST":
                entry["status"] = contract.DEFERRED
                entry["reason_code"] = "DUPLICATE_REQUEST"
                entry["reason"] = "this request id was already executed; it is never retried"
            else:
                entry["status"] = outcome["status"]
                entry["reason_code"] = (outcome.get("error") or {}).get("code")
                entry["reason"] = (outcome.get("error") or {}).get("detail")
                if outcome["status"] == contract.TECHNICAL_ERROR:
                    diagnostics.append({"code": "C6_PHASE2_TECHNICAL_ERROR", "trigger": trigger,
                                        "detail": entry["reason"]})
        elif entry["status"] == contract.SKIPPED:
            entry["status"] = (contract.EXECUTED_DETERMINISTIC if resolved
                               else contract.NO_USEFUL_EVIDENCE)
            entry["reason_code"] = ("REGISTRY_RESOLVED_WITHOUT_PROVIDER" if resolved
                                    else "DETERMINISTIC_EVIDENCE_ABSENT")
            entry["reason"] = ("a registry lookup settled the uncertainty with no provider call"
                               if resolved else
                               "no registry lookup could settle the uncertainty")
        triggers.append(entry)

    statuses = [entry["status"] for entry in triggers if entry["status"] not in
                (contract.SKIPPED, contract.DEFERRED)]
    if not any(row["executable"] for row in rows):
        status = contract.NO_UNCERTAINTY
    elif contract.TECHNICAL_ERROR in statuses and not accepted:
        status = contract.TECHNICAL_ERROR
    elif contract.NOT_AUTHORIZED in statuses and not accepted:
        status = contract.NOT_AUTHORIZED
    elif contract.UNAVAILABLE in statuses and not accepted:
        status = contract.UNAVAILABLE
    elif contract.BUDGET_EXHAUSTED in statuses and not accepted:
        status = contract.BUDGET_EXHAUSTED
    elif accepted and any(entry["rejected"] for entry in triggers):
        status = contract.PARTIAL
    elif accepted:
        status = contract.EXECUTED
    elif rejected:
        status = contract.REJECTED_UNSUPPORTED
    else:
        status = contract.NO_USEFUL_EVIDENCE

    execution = {
        "version": contract.EXECUTION_VERSION,
        "interface": contract.INTERFACE_VERSION,
        "phase1_digest": view["digest"],
        "status": status,
        "mode": "CONDITIONAL_TARGETED_PHASE2",
        "authorization": auth,
        "budget": budget,
        "uncertainties": rows,
        "triggers": triggers,
        "deltas": {"accepted": accepted, "rejected": rejected,
                   "unresolved": unresolved_statements,
                   "accepted_count": len(accepted), "rejected_count": len(rejected)},
        "requests": requests,
        "provider_calls_executed": budget["phase2_requests"],
        "real_provider": False,
        "technical_errors": [row for row in diagnostics
                             if row.get("code") == "C6_PHASE2_TECHNICAL_ERROR"],
        "diagnostics": diagnostics,
        "registry": {"version": (snapshot.get("R03") or {}).get("version"),
                     "status": (snapshot.get("R03") or {}).get("status"),
                     "phase1_registry_version": view["versions"].get("registry_version"),
                     "phase1_r03_registry_version":
                         view["versions"].get("r03_registry_version"),
                     "identity": registry_identity.identity()},
        "rule": contract.RULE,
        "phase1_repeated": False,
        "second_ai_verifier": False,
    }
    validate_execution(execution)
    return execution


def validate_execution(execution):
    """Refuse an execution block that claims a paid call, a retry or an unvalidated correction."""
    if execution.get("version") != contract.EXECUTION_VERSION:
        raise ValueError("Wrong Phase 2 execution version")
    if execution.get("status") not in contract.STATUSES:
        raise ValueError("Invalid Phase 2 execution status")
    if execution.get("real_provider"):
        raise ValueError("This milestone makes no real provider call")
    if execution.get("phase1_repeated") or execution.get("second_ai_verifier"):
        raise ValueError("Phase 2 is a targeted continuation, not a second assessment")
    budget = execution.get("budget") or {}
    if execution.get("provider_calls_executed") != budget.get("phase2_requests"):
        raise ValueError("The executed request count must match the budget")
    for request in execution.get("requests") or []:
        if request.get("attempts") not in (0, 1):
            raise ValueError("One attempt per request, never a retry")
    for delta in (execution.get("deltas") or {}).get("accepted") or []:
        if not contract.field_owned(delta.get("trigger"), delta.get("field")):
            raise ValueError("An accepted delta names a field its trigger does not own")
    if execution.get("status") == contract.NOT_AUTHORIZED:
        if (execution.get("deltas") or {}).get("accepted"):
            raise ValueError("Nothing may be corrected without authorization")
    return True


__all__ = ["DEFAULT_MAX_REQUESTS", "SYSTEM_PROMPT", "RULE", "authorization_block", "delta_schema",
           "build_messages", "normalize_date", "validate_response", "execute",
           "validate_execution"]
