"""C2 context contract: approximate dates, event-associated dates, and V99 kept out of
the violation shortlist. No provider or database IO.

C2 keeps the C1 compact wire format (one letter per answer, a support list, a context
block) and changes only what the V3-01 investigation showed was lossy:

* ``incident_date`` is an object ``{value, quote, about}``. The value may be an exact day,
  a month with a year, or a year alone; the precision and the ISO form are derived by
  :mod:`incident_date_precision_20261223`, and an approximate date never claims to
  establish when the event happened. ``about`` names the claimed event the date belongs
  to, so a publication date or an unrelated contextual date cannot become the incident
  date.
* A date that cannot be validated is dropped **with its reason named** in diagnostics
  (``INCIDENT_DATE_DROPPED``), instead of only incrementing an unnamed counter.
* The registry's fallback category (V99) stays in ``screening`` but is never added to
  ``possible_types``: the V01-V24 registry decides screened violation types, and an
  uncovered institutional or security concern is reported as ``unclassified_conduct``
  rather than as a potential electoral violation.

Everything else - relevance criteria, the four screening questions, the support list, the
context rows and the Phase 2 plan - is validated by the same C1 code, so the canonical
shape is unchanged apart from the additive date keys and ``unclassified_conduct``.
"""
import copy

from .assessment_contextual_phase1_20261207 import (
    CONTEXT_CONTRACT as CONTEXT_CONTRACT_C1,
    _validate_context, note_reference_without_conduct, prepare_phase2,
    reject_out_of_scope_context,
)
from .assessment_layer1_compact_20261223 import (
    COMPACT_CONTRACT as WIRE_CONTRACT_C1, expand, wire_schema as wire_schema_c1,
)
from .assessment_phase1_contract_20261207 import _diag, _keys, _object, validate_phase1
from .incident_context_v13 import norm
from .incident_date_precision_20261223 import parse_precision, uncertainty_before

WIRE_CONTRACT = "PHASE1_CONTEXT_20261223_C2"
CONTEXT_CONTRACT = WIRE_CONTRACT

DATE_NOTE = (
    "DATES AND EVENTS (incident_date)\n"
    "- incident_date is null unless the post dates a specific claimed event. A publication "
    "date, a meeting date or an unrelated contextual date is not an incident date.\n"
    "- Otherwise return {\"value\", \"quote\", \"about\"}: value is the date exactly as the post "
    "writes it and a verbatim part of quote; quote is a verbatim part of the POST; about is the "
    "verbatim span of the POST naming the claimed event the date belongs to (the same text as "
    "the event_anchor value when there is one).\n"
    "- value may be an exact day (\"2023-09-11\" or \"11 September 2023\"), a month with a year "
    "(\"September 2023\") or a year alone (\"2023\"). Never add a day the post does not state.\n"
    "- Keep the post's own uncertainty words in quote, for example \"minimal sejak september "
    "2023\". An approximate date does not establish when the event happened: report it as the "
    "post states it.\n"
    "- The fallback category is answered by the others block and never becomes a violation type; "
    "a concern no listed type covers is recorded by others and left unclassified."
)


def wire_schema(strict=False):
    """The C2 wire schema: the C1 compact schema with the date row extended."""
    schema = copy.deepcopy(wire_schema_c1(strict))
    schema["properties"]["contract"]["enum"] = [WIRE_CONTRACT]
    date_row = _object({"value": {"type": "string"},
                        "quote": {"type": "string"},
                        "about": {"type": "string"}})
    schema["properties"]["context"]["properties"]["incident_date"] = {
        "anyOf": [date_row, {"type": "null"}]}
    return schema


def strict_wire_schema():
    return wire_schema(strict=True)


def expand_c2(parsed, diagnostics=None):
    """C2 wire answer -> canonical object, reusing the C1 expansion for every other block."""
    if not isinstance(parsed, dict) or parsed.get("contract") != WIRE_CONTRACT:
        raise ValueError("Wrong compact contract")
    body = dict(parsed)
    body["contract"] = WIRE_CONTRACT_C1
    canonical = expand(body, diagnostics)
    canonical["contract"] = CONTEXT_CONTRACT
    canonical["context"] = parsed.get("context")
    return canonical


def _clean_date(row, source, anchor, diagnostics):
    """One validated date row, or None. Raises ValueError with the exact reason."""
    if row is None:
        return None
    if not isinstance(row, dict):
        raise ValueError("incident_date must be an object or null")
    unexpected = sorted(set(row) - {"value", "quote", "about"})
    if unexpected:
        raise ValueError("unexpected incident_date fields: " + ", ".join(unexpected))
    if "value" not in row or "quote" not in row:
        raise ValueError("incident_date needs a value and a quote")
    quote = row["quote"]
    if not isinstance(quote, str) or not quote.strip() or quote not in source:
        raise ValueError("incident_date quote must be an exact part of the post")
    value = row["value"]
    if not isinstance(value, str) or not value.strip():
        raise ValueError("incident_date value must be the date the post states")
    precision, iso, establishes = parse_precision(value, quote)
    about = row.get("about")
    if not isinstance(about, str) or not about.strip():
        _diag(diagnostics, "DATE_WITHOUT_CLAIMED_EVENT", "incident_date",
              "no 'about' span: the date is not tied to a claimed event")
        about = None
    elif about not in source:
        raise ValueError("incident_date about must be a verbatim span of the post")
    elif anchor and norm(about) != norm(anchor.get("value")):
        _diag(diagnostics, "DATE_ANCHOR_MISMATCH", "incident_date",
              "the date names a different event than the event anchor")
    return {"value": value, "quote": quote, "about": about,
            "precision": precision, "iso": iso,
            "uncertainty": uncertainty_before(quote, value),
            "establishes_date": establishes}


def _context_c2(raw_context, source, tolerant, diagnostics):
    """C1 context validation for everything except the date, then the C2 date rule."""
    # Only the contract's own keys: a recorded canonical payload also carries
    # ``incident_geography``, which the context validator derives rather than accepts.
    body = {key: raw_context.get(key) for key in
            ("locations", "activities", "incident_date", "event_anchor",
             "summary_en", "summary_id", "clues")}
    # Recorded canonical rows also carry derived fields (``options``); the contract takes
    # only the reported ones, so replay is not mistaken for a contract violation.
    body["locations"] = [{key: row.get(key) for key in
                          ("mention", "quote", "role", "province")}
                         for row in (body.get("locations") or []) if isinstance(row, dict)]
    body["activities"] = [{key: row.get(key) for key in
                           ("mention", "quote", "activity_type", "activity_quote")}
                          for row in (body.get("activities") or []) if isinstance(row, dict)]
    body["incident_date"] = None
    cleaned = _validate_context(body, source, tolerant, diagnostics)
    try:
        cleaned["incident_date"] = _clean_date(raw_context.get("incident_date"), source,
                                               cleaned.get("event_anchor"), diagnostics)
    except ValueError as exc:
        if not tolerant:
            raise
        _diag(diagnostics, "INCIDENT_DATE_DROPPED", "incident_date", str(exc))
        cleaned["incident_date"] = None
    return cleaned


def _narrow_fallback(assessment):
    """V99 answers the fallback category; it is not a screened violation type."""
    state = (assessment.get("screening") or {}).get("V99")
    assessment["possible_types"] = [code for code in assessment.get("possible_types") or []
                                    if code != "V99"]
    assessment["unclassified_conduct"] = {
        "state": state, "basis": "others", "is_violation": False,
        "note": "Fallback category: the V01-V24 registry decides screened violation types."}
    return assessment


def validate_contextual_phase1_c2(raw, source, cache, tolerant=False, diagnostics=None):
    _keys(raw, ("contract", "assessment", "context"))
    if raw["contract"] != CONTEXT_CONTRACT:
        raise ValueError("Wrong contextual contract")
    assessment = validate_phase1(raw["assessment"], source, tolerant, diagnostics)
    context = _context_c2(raw["context"], source, tolerant, diagnostics)
    context = reject_out_of_scope_context(context, assessment["relevance"]["relevance"],
                                          diagnostics)
    note_reference_without_conduct(context, assessment, diagnostics)
    assessment = _narrow_fallback(assessment)
    result = {"status": "DRAFT_OFFLINE_ONLY", "active": False, "assessment": assessment,
              "context": context,
              "registry_version": cache.identity[0], "registry_digest": cache.identity[1],
              "publication_allowed": False}
    result["phase2_plan"] = prepare_phase2(result, cache)
    return result


def validate_compact_phase1_c2(parsed, source, cache, diagnostics=None):
    """Expand a C2 wire answer and validate it with the C2 rules."""
    diagnostics = diagnostics if diagnostics is not None else []
    return validate_contextual_phase1_c2(expand_c2(parsed, diagnostics), source, cache,
                                         tolerant=True, diagnostics=diagnostics)


def revalidate_c2(payload, source, cache, diagnostics=None):
    """Re-run the C2 context and fallback rules over an already-canonical payload.

    Used to replay recorded V1-V3 answers offline: the assessment block is already
    canonical, so only the context rules and the fallback narrowing are applied again.
    """
    assessment = copy.deepcopy(payload.get("assessment") or {})
    context = _context_c2(payload.get("context") or {}, source, True, diagnostics)
    context = reject_out_of_scope_context(
        context, (assessment.get("relevance") or {}).get("relevance"), diagnostics)
    note_reference_without_conduct(context, assessment, diagnostics)
    return {"assessment": _narrow_fallback(assessment), "context": context,
            "contract": CONTEXT_CONTRACT}
