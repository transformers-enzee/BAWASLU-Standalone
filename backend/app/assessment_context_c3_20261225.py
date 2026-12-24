"""C3 development baseline: geographic roles, typed dates and a derived geography block.

A separate baseline, not a patch. C1 and C2 stay exactly as they are, and nothing here is
wired into ``assessment_layer1_20261209``: a run has to select this pair explicitly.

    wire contract   PHASE1_CONTEXT_20261225_C3
    contract        LAYER1_20261225_COMPACT_4
    prompt          LAYER1_PROMPT_20261225_7

What C3 changes, and only this:

* **Six geographic roles** instead of five. ``AFFECTED_LOCATION`` is new: a place affected
  by a proposed, planned or potential electoral action. It keeps such a place as geography
  without implying the action happened, which is the V4-01 failure. ``INCIDENT_LOCATION``,
  ``ACTIVITY_LOCATION`` and ``INSTITUTIONAL_JURISDICTION`` replace ``INCIDENT``,
  ``ACTIVITY`` and ``ORGANIZATION``; ``MENTION_ONLY`` and ``PUBLISHER`` are unchanged.
  No role states or implies that alleged conduct is proven.
* **Typed dates.** ``context.dates`` is a list of ``{value, quote, kind}`` with ``kind`` one
  of INCIDENT_DATE, EVENT_DATE, PUBLICATION_DATE, HEARING_DATE, OTHER_DATE, so a press
  conference, a hearing and an incident are never the same field. Numeric dates are read
  day-first (``29/9/2026`` is 29 September 2026), as Indonesian sources write them.
* **A derived geography block.** Every reported place is resolved by
  :mod:`geography_resolution_20261225` and the provinces are bucketed by role, with the
  attribution basis (EXPLICIT / REGISTRY_DERIVED / UNKNOWN) recorded per place. A province
  the post never states is never reported as explicit.

Phase 2 stays disabled: the result carries no plan and no permission.
"""
import copy
import re
from datetime import date

from .assessment_contextual_phase1_20261207 import CLUE_TYPES, MAX_CLUES
from .assessment_layer1_compact_20261223 import (
    COMPACT_CONTRACT as WIRE_CONTRACT_C1, expand, wire_schema as wire_schema_c1,
)
from .assessment_phase1_contract_20261207 import _diag, _object, validate_phase1
from .geography_resolution_20261225 import ALIAS_VERSION, RESOLVER_VERSION, attribute_geography
from .incident_context_v13 import ACTIVITY_TYPES

WIRE_CONTRACT = "PHASE1_CONTEXT_20261225_C3"
COMPACT_CONTRACT = "LAYER1_20261225_COMPACT_4"
PROMPT_VERSION = "LAYER1_PROMPT_20261225_7"
CONTEXT_CONTRACT = WIRE_CONTRACT

ROLE_ORDER = ("INCIDENT_LOCATION", "AFFECTED_LOCATION", "ACTIVITY_LOCATION",
              "INSTITUTIONAL_JURISDICTION", "MENTION_ONLY", "PUBLISHER")
DATE_KINDS = ("INCIDENT_DATE", "EVENT_DATE", "PUBLICATION_DATE", "HEARING_DATE", "OTHER_DATE")
# Reserved for the C4 actor block. Declared here so the vocabulary is fixed and reviewable;
# it is deliberately absent from the C3 wire schema until candidate extraction is built.
ACTOR_INVOLVEMENT = ("MENTIONED", "EVENT_PARTICIPANT", "ALLEGED_CONDUCT")

MAX_LOCATIONS = 20
MAX_ACTIVITIES = 20
MAX_DATES = 10

MONTHS = {"januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6,
          "juli": 7, "agustus": 8, "september": 9, "oktober": 10, "november": 11,
          "desember": 12, "january": 1, "february": 2, "march": 3, "may": 5, "june": 6,
          "july": 7, "august": 8, "october": 10, "december": 12}

ROLE_NOTE = (
    "GEOGRAPHIC ROLES (context.locations[].role)\n"
    "- INCIDENT_LOCATION: where a specific reported incident is said to have happened. It "
    "does not establish that the conduct occurred or that anyone is guilty.\n"
    "- AFFECTED_LOCATION: a place affected by a proposed, planned, recommended or potential "
    "electoral action, including one that has not happened. Keep it: an action that has not "
    "taken place does not remove the places it would affect. It is not an incident location.\n"
    "- ACTIVITY_LOCATION: where an electoral or institutional activity happened - a meeting, "
    "a press conference, a campaign event.\n"
    "- INSTITUTIONAL_JURISDICTION: the jurisdiction of an institution named in the post. It "
    "never establishes where an incident occurred.\n"
    "- MENTION_ONLY: a place named in passing, with no role in the event.\n"
    "- PUBLISHER: the location of the account or publisher, never incident geography.\n"
    "- Every location needs a mention copied from the post and a quote that contains it. The "
    "province field is the province name only when the quote itself names it, otherwise \"\"."
)

DATE_NOTE = (
    "DATES (context.dates[])\n"
    "- One entry per date the post states, as {value, quote, kind}. value is copied from the "
    "post and is part of quote; quote is copied from the post.\n"
    "- kind is INCIDENT_DATE only when the post dates the incident itself. A press conference, "
    "a meeting, a hearing or a publication date is EVENT_DATE, HEARING_DATE or "
    "PUBLICATION_DATE, and must never be reported as the incident date.\n"
    "- Numeric dates are read day first: 29/9/2026 is 29 September 2026. Keep the post's own "
    "form in value. Do not add a day, a month or a year the post does not state.\n"
    "- An approximate date (a month with a year, or a year alone) is reported as the post "
    "states it and never claims to fix the day."
)

PROVINCE_NOTE = (
    "PROVINCE\n"
    "- Do not guess a province. Leave province \"\" when the quote does not name it; the "
    "resolver derives it from a Kabupaten/Kota when the registry supports that, and reports "
    "it as derived, not as stated.\n"
    "- When a post genuinely concerns several provinces, report every place. Do not choose one."
)


def identifiers():
    return {"contract": COMPACT_CONTRACT, "wire_contract": WIRE_CONTRACT,
            "prompt_version": PROMPT_VERSION, "resolver": RESOLVER_VERSION,
            "aliases": ALIAS_VERSION}


def system_prompt(base=""):
    """The C3 instruction blocks. ``base`` keeps a caller's own system prompt first."""
    blocks = "\n\n".join((ROLE_NOTE, DATE_NOTE, PROVINCE_NOTE))
    return (base + "\n\n" + blocks).strip() if base else blocks


def wire_schema(strict=False):
    """The C3 wire schema: the compact schema with C3 roles and typed dates."""
    schema = copy.deepcopy(wire_schema_c1(strict))
    schema["properties"]["contract"]["enum"] = [WIRE_CONTRACT]
    context = schema["properties"]["context"]
    properties = context["properties"]
    properties.pop("incident_date", None)
    properties["locations"]["items"]["properties"]["role"]["enum"] = sorted(ROLE_ORDER)
    properties["dates"] = {"type": "array", "items": _object(
        {"value": {"type": "string"}, "quote": {"type": "string"},
         "kind": {"type": "string", "enum": sorted(DATE_KINDS)}})}
    required = [key for key in context.get("required") or list(properties) if key != "incident_date"]
    if "dates" not in required:
        required.append("dates")
    context["required"] = required
    return schema


def strict_wire_schema():
    return wire_schema(strict=True)


def expand_c3(parsed, diagnostics=None):
    """C3 wire answer -> canonical object, reusing the compact expansion for the answers."""
    if not isinstance(parsed, dict) or parsed.get("contract") != WIRE_CONTRACT:
        raise ValueError("Wrong C3 contract")
    body = dict(parsed)
    body["contract"] = WIRE_CONTRACT_C1
    canonical = expand(body, diagnostics)
    canonical["contract"] = WIRE_CONTRACT
    canonical["context"] = parsed.get("context")
    return canonical


# --- dates ---------------------------------------------------------------------------

def _day(year, month, day):
    try:
        return {"iso": date(year, month, day).isoformat(), "precision": "DAY"}
    except ValueError:
        return None


def parse_source_date(value, quote):
    """A source-verbatim date -> {iso, precision}, or None.

    Numeric forms are read **day first** (``29/9/2026``), the Indonesian convention; the
    contract states it so a reading is never guessed silently. Only a form the post writes
    is accepted - no relative dates, no month-name guessing, no filler day.
    """
    text = str(value or "").strip()
    if not text or not isinstance(quote, str) or text not in quote:
        return None
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text)
    if match:
        return _day(int(match[1]), int(match[2]), int(match[3]))
    match = re.fullmatch(r"(\d{1,2})\s*[/-]\s*(\d{1,2})\s*[/-]\s*(\d{4})", text)
    if match:
        return _day(int(match[3]), int(match[2]), int(match[1]))
    match = re.fullmatch(r"(\d{1,2})\s+([A-Za-z\u00C0-\u024F]+)\s+(\d{4})", text)
    if match:
        month = MONTHS.get(match[2].casefold())
        return _day(int(match[3]), month, int(match[1])) if month else None
    match = re.fullmatch(r"([A-Za-z\u00C0-\u024F]+)\s+(\d{4})", text)
    if match:
        month = MONTHS.get(match[1].casefold())
        return {"iso": "%04d-%02d" % (int(match[2]), month), "precision": "MONTH"} if month else None
    match = re.fullmatch(r"(\d{4})", text)
    if match:
        return {"iso": match[1], "precision": "YEAR"}
    return None


# --- context -------------------------------------------------------------------------

def _text(value, max_length=1200):
    if not isinstance(value, str) or not value.strip() or len(value) > max_length:
        raise ValueError("Missing or excessive text")
    return value


def _quoted(value, source):
    if _text(value) not in source:
        raise ValueError("Exact original source excerpt required")
    return value


def _location_row(row, source):
    if not isinstance(row, dict):
        raise ValueError("location row must be an object")
    unexpected = sorted(set(row) - {"mention", "quote", "role", "province"})
    if unexpected:
        raise ValueError("unexpected location fields: " + ", ".join(unexpected))
    mention = _text(row.get("mention"))
    quote = _quoted(row.get("quote"), source)
    if mention not in quote:
        raise ValueError("mention must be a verbatim part of its quote")
    role = row.get("role")
    if role not in ROLE_ORDER:
        raise ValueError("unknown geographic role: %r" % (role,))
    province = row.get("province") or ""
    if not isinstance(province, str) or (province and province not in quote):
        raise ValueError("province must be empty or a verbatim part of its quote")
    return {"mention": mention, "quote": quote, "role": role, "province": province}


def _activity_row(row, source):
    if not isinstance(row, dict):
        raise ValueError("activity row must be an object")
    unexpected = sorted(set(row) - {"mention", "quote", "activity_type", "activity_quote"})
    if unexpected:
        raise ValueError("unexpected activity fields: " + ", ".join(unexpected))
    mention = _text(row.get("mention"))
    quote = _quoted(row.get("quote"), source)
    if mention not in quote:
        raise ValueError("activity mention must be a verbatim part of its quote")
    activity_type = row.get("activity_type")
    if activity_type not in ACTIVITY_TYPES:
        raise ValueError("unknown activity type: %r" % (activity_type,))
    detail = row.get("activity_quote")
    if not isinstance(detail, str) or detail not in quote or len(detail.strip()) < 8:
        raise ValueError("activity_quote must be a verbatim part of its quote")
    return {"mention": mention, "quote": quote, "activity_type": activity_type,
            "activity_quote": detail}


def _date_row(row, source):
    if not isinstance(row, dict):
        raise ValueError("date row must be an object")
    unexpected = sorted(set(row) - {"value", "quote", "kind"})
    if unexpected:
        raise ValueError("unexpected date fields: " + ", ".join(unexpected))
    quote = _quoted(row.get("quote"), source)
    value = _text(row.get("value"))
    if value not in quote:
        raise ValueError("date value must be a verbatim part of its quote")
    kind = row.get("kind")
    if kind not in DATE_KINDS:
        raise ValueError("unknown date kind: %r" % (kind,))
    parsed = parse_source_date(value, quote)
    if parsed is None:
        raise ValueError("date value is not a day, a month with a year, or a year: %r" % (value,))
    return {"value": value, "quote": quote, "kind": kind, **parsed}


def _anchor_row(row, source):
    if row is None:
        return None
    if not isinstance(row, dict):
        raise ValueError("event_anchor must be an object or null")
    unexpected = sorted(set(row) - {"value", "quote"})
    if unexpected:
        raise ValueError("unexpected event_anchor fields: " + ", ".join(unexpected))
    quote = _quoted(row.get("quote"), source)
    value = _text(row.get("value"))
    if value not in quote:
        raise ValueError("event anchor value must be a verbatim part of its quote")
    if len(" ".join(value.split())) < 12:
        raise ValueError("event anchor is too short to name an event")
    return {"value": value, "quote": quote}


def validate_context_c3(raw_context, source, tolerant=True, diagnostics=None):
    """Validate the C3 context block and derive its geography. No provider involved."""
    if not isinstance(raw_context, dict):
        raise ValueError("context must be an object")
    unexpected = sorted(set(raw_context) - {"locations", "activities", "dates",
                                           "event_anchor", "summary_en", "summary_id",
                                           "clues"})
    if unexpected:
        raise ValueError("unexpected context fields: " + ", ".join(unexpected))

    def keep(name, rows, limit, validator, code):
        if rows is None:
            rows = []
        if not isinstance(rows, list):
            raise ValueError("%s must be a list" % name)
        kept = []
        for row in rows[:limit]:
            try:
                kept.append(validator(row, source))
            except ValueError as exc:
                if not tolerant:
                    raise
                _diag(diagnostics, code, name, exc)
        if len(rows) > limit:
            _diag(diagnostics, code, name, "bounded at %d entries" % limit)
        return kept

    locations = keep("locations", raw_context.get("locations"), MAX_LOCATIONS,
                     _location_row, "C3_LOCATION_REJECTED")
    activities = keep("activities", raw_context.get("activities"), MAX_ACTIVITIES,
                      _activity_row, "C3_ACTIVITY_REJECTED")
    dates = keep("dates", raw_context.get("dates"), MAX_DATES, _date_row, "C3_DATE_REJECTED")
    try:
        anchor = _anchor_row(raw_context.get("event_anchor"), source)
    except ValueError as exc:
        if not tolerant:
            raise
        _diag(diagnostics, "C3_ANCHOR_REJECTED", "event_anchor", exc)
        anchor = None
    clues = raw_context.get("clues") or []
    if not isinstance(clues, list) or len(clues) > MAX_CLUES:
        raise ValueError("Too many retrieval clues")
    kept_clues = []
    for clue in clues:
        try:
            if not isinstance(clue, dict) or set(clue) != {"kind", "quote", "question"}:
                raise ValueError("clue needs exactly kind, quote and question")
            if clue["kind"] not in CLUE_TYPES:
                raise ValueError("Unknown retrieval clue kind")
            _quoted(clue["quote"], source)
            _text(clue["question"], 400)
        except ValueError as exc:
            if not tolerant:
                raise
            _diag(diagnostics, "C3_CLUE_REJECTED", "clues", exc)
            continue
        if clue not in kept_clues:
            kept_clues.append(clue)
    geography = attribute_geography(locations, source)
    incident_dates = [row for row in dates if row["kind"] == "INCIDENT_DATE"]
    return {"locations": locations, "activities": activities, "dates": dates,
            "incident_dates": incident_dates, "event_anchor": anchor,
            "summary_en": _text(raw_context.get("summary_en"), 800),
            "summary_id": _text(raw_context.get("summary_id"), 800),
            "clues": kept_clues, "geography": geography}


def reject_out_of_scope_context(context, relevance, source, diagnostics=None):
    """An electorally irrelevant post cannot report an electoral incident (C2 parity).

    The places, dates and anchor are moved, not deleted: each keeps its value and quote
    under ``rejected_unsupported``, so the QA view still sees what the model claimed while
    nothing downstream reads it as incident information.
    """
    if relevance != "IRRELEVANT":
        return context
    rejected = list(context.get("rejected_unsupported") or [])
    for row in context.get("locations") or []:
        rejected.append({"field": "locations", "value": row.get("mention"),
                         "quote": row.get("quote"), "role": row.get("role"),
                         "reason": "POST_OUT_OF_ELECTORAL_SCOPE"})
    for row in context.get("dates") or []:
        rejected.append({"field": "dates", "value": row.get("value"),
                         "quote": row.get("quote"), "kind": row.get("kind"),
                         "reason": "POST_OUT_OF_ELECTORAL_SCOPE"})
    if context.get("event_anchor"):
        anchor = context["event_anchor"]
        rejected.append({"field": "event_anchor", "value": anchor.get("value"),
                         "quote": anchor.get("quote"),
                         "reason": "POST_OUT_OF_ELECTORAL_SCOPE"})
    if not rejected:
        return context
    context = dict(context, locations=[], dates=[], incident_dates=[], event_anchor=None,
                   geography=attribute_geography([], source),
                   rejected_unsupported=rejected)
    _diag(diagnostics, "C3_CONTEXT_REJECTED_OUT_OF_SCOPE", "context",
          "; ".join(sorted({str(item["field"]) for item in rejected})))
    return context


def validate_phase1_c3(parsed, source, cache=None, diagnostics=None):
    """Expand a C3 wire answer, validate it and derive its geography. Offline only."""
    diagnostics = diagnostics if diagnostics is not None else []
    canonical = expand_c3(parsed, diagnostics)
    assessment = validate_phase1(canonical["assessment"], source, True, diagnostics)
    context = validate_context_c3(canonical["context"], source, True, diagnostics)
    context = reject_out_of_scope_context(
        context, (assessment.get("relevance") or {}).get("relevance"), source, diagnostics)
    identity = getattr(cache, "identity", ("", ""))
    return {"status": "DRAFT_OFFLINE_ONLY", "active": False, "contract": WIRE_CONTRACT,
            "assessment": assessment, "context": context,
            "registry_version": identity[0], "registry_digest": identity[1],
            "publication_allowed": False, "phase2_plan": None, "phase2_enabled": False}
