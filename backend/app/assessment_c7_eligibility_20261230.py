"""C7 enrichment eligibility: which contextual gaps are worth authorized research, and why.

Enrichment is not a sweep. A missing field is only a candidate when three things hold at once: the
record actually lacks the value, the post describes something an authoritative source could record
(a hearing, a proceeding, an official finding), and the gap is material to how the post would be
read. Everything else is skipped with a code that says which test failed, so a reader can see that
the engine considered it and declined.

The rules are deterministic and read only the consolidated record and the post text. No model, no
network, no provider: :func:`plan` decides what *may* be researched, and it executes nothing.

Two refusals are deliberate:

* a venue the post already states is never re-researched - the source is better evidence than any
  reference;
* the incident jurisdiction is only researched to *disambiguate* a place the post already names and
  R02 cannot attribute. C7 never invents a location for an incident the post does not place.

``C7_ELIGIBILITY_20261230_1``.
"""
import re

from . import assessment_c7_contract_20261230 as c7
from . import assessment_c7_geography_20261230 as geo

VERSION = "C7_ELIGIBILITY_20261230_1"

# A body whose own records could establish where an event happened or what it decided.
INSTITUTION_MARKERS = (r"\bmahkamah konstitusi\b", r"\bmahkamah agung\b", r"\bpengadilan negeri\b",
                       r"\bpengadilan tinggi\b", r"\bpengadilan\b", r"\bkomisi pemilihan umum\b",
                       r"\bkpu\b", r"\bbawaslu\b", r"\bdpr\b", r"\bdprd\b", r"\bdkpp\b",
                       r"\bkementerian\b", r"\bpemerintah\b")

# An official process with a document behind it.
PROCESS_MARKERS = (r"\bsidang\b", r"\bpersidangan\b", r"\bputusan\b", r"\bperkara\b",
                   r"\bgugatan\b", r"\bpermohonan\b", r"\blaporan\b", r"\bpenyidikan\b",
                   r"\bhasil pemeriksaan\b")


def _has(text, patterns):
    return any(re.search(pattern, text or "", re.IGNORECASE) for pattern in patterns)


def _institutions(text):
    """The bodies the post names, in the order they first appear."""
    found = []
    for pattern in INSTITUTION_MARKERS:
        match = re.search(pattern, text or "", re.IGNORECASE)
        if match and match.group(0).lower() not in [row.lower() for row in found]:
            found.append(match.group(0))
    return found


def _row(target, status, code, detail, *, query="", material=False, anchor_tokens=()):
    return {"target": target, "field": c7.TARGETS[target]["field"], "status": status,
            "code": code, "detail": detail, "query": query, "material": material,
            "anchor_tokens": list(anchor_tokens), "retrieval_required": status == c7.ELIGIBLE,
            "provider_calls_required": False}


def _roles(places):
    return [str(row.get("role") or "").upper() for row in places]


def _location_event(final, places, event, post):
    """A hearing or event the post describes, with no venue stated anywhere."""
    target = "LOCATION_EVENT"
    if set(_roles(places)) & {geo.HEARING_VENUE, geo.ACTIVITY_LOCATION} or any(
            geo.venue_shaped(row.get("quote") or "") for row in places):
        return _row(target, c7.SKIPPED, "VENUE_ALREADY_STATED",
                    "the post itself says where the event took place")
    if not _has(post, geo.PROCEEDING_MARKERS):
        return _row(target, c7.SKIPPED, "NOT_ENRICHABLE",
                    "the post describes no hearing or proceeding whose venue a record could hold")
    bodies = _institutions(post)
    anchor = str(((event.get("anchor") or {}).get("value")) or "").strip()
    if not bodies:
        return _row(target, c7.SKIPPED, "NO_AUTHORITATIVE_BODY",
                    "no institution is named, so no official record could be looked for")
    tokens = [bodies[0]] + ([anchor] if anchor else [])
    query = " ".join(tokens)
    return _row(target, c7.ELIGIBLE, "EVENT_VENUE_UNSTATED",
                "the post describes a proceeding by %s without stating where it was held"
                % bodies[0], query=query, material=True, anchor_tokens=tokens)


def _incident_jurisdiction(final, places, event, post):
    """Disambiguation only: the post names the incident place and R02 cannot attribute it."""
    target = "LOCATION_INCIDENT_JURISDICTION"
    reading = geo.attribution(places)
    if reading.get("attribution") != "UNRESOLVED_MULTIPLE_OR_ABSENT":
        return _row(target, c7.SKIPPED, "ALREADY_ATTRIBUTED",
                    "the record already attributes the incident to %s" % reading.get("province"))
    roles = _roles(places)
    incident = [row for row in places
                if str(row.get("role") or "").upper() in geo.ATTRIBUTABLE_ROLES
                or str(row.get("role") or "").upper() == geo.MENTION_ONLY]
    if not incident:
        return _row(target, c7.SKIPPED, "NO_INCIDENT_PLACE",
                    "the post names no place for the reported incident, so none may be inferred")
    if all(str(row.get("role") or "").upper() in geo.NON_ATTRIBUTABLE_ROLES
           for row in incident) and not any(geo.venue_shaped(row.get("quote") or "")
                                            for row in incident):
        return _row(target, c7.SKIPPED, "NO_INCIDENT_PLACE",
                    "every place in the record is a venue, an office or a mention")
    mention = incident[0].get("mention")
    if any(geo.venue_shaped(row.get("quote") or "") for row in incident
           if row.get("mention") == mention):
        return _row(target, c7.SKIPPED, "VENUE_IS_NOT_AN_INCIDENT",
                    "the only place named is where a proceeding was held, which is not where the "
                    "alleged conduct happened")
    return _row(target, c7.ELIGIBLE, "ADMIN_ATTRIBUTION_AMBIGUOUS",
                "the post names %r and the R02 inventory cannot attribute it" % (mention,),
                query=str(mention or ""), material=True, anchor_tokens=[str(mention or "")])


def _event_date(final, places, event, post):
    target = "EVENT_DATE"
    if event.get("dates"):
        return _row(target, c7.SKIPPED, "ALREADY_STATED", "the post already dates the event")
    anchor = str(((event.get("anchor") or {}).get("value")) or "").strip()
    if not anchor:
        return _row(target, c7.SKIPPED, "NO_EVENT_ANCHOR",
                    "no anchored event exists, so there is no date to look for")
    return _row(target, c7.ELIGIBLE, "EVENT_DATE_ABSENT",
                "the event %r is anchored but undated" % anchor[:60], query=anchor,
                material=True, anchor_tokens=[anchor])


def _claim_nature(final, places, event, post):
    target = "CLAIM_NATURE"
    needs = (final.get("screening") or {}).get("needs_context_types") or []
    if not needs:
        return _row(target, c7.SKIPPED, "NO_MATERIAL_UNCERTAINTY",
                    "the screening record asks for no further context")
    return _row(target, c7.ELIGIBLE, "CLAIM_NATURE_AMBIGUOUS",
                "the record cannot say whether the report is an allegation or a finding",
                query=" ".join(_institutions(post)[:1]) or "putusan", material=True,
                anchor_tokens=_institutions(post)[:1])


def _identity_alias(final, places, event, post):
    target = "IDENTITY_ALIAS"
    rows = (final.get("candidates") or {}).get("candidates") or []
    unresolved = [row for row in rows if str(row.get("identity_status") or "") != "MATCHED"]
    if not unresolved:
        return _row(target, c7.SKIPPED, "ALREADY_RESOLVED",
                    "every named person and body is resolved against the registry")
    mention = str(unresolved[0].get("observed_identity") or unresolved[0].get("mention") or "")
    return _row(target, c7.ELIGIBLE, "IDENTITY_UNRESOLVED",
                "a named identity is unresolved against the registry", query=mention,
                material=True, anchor_tokens=[mention] if mention else [])


def _official_document(final, places, event, post):
    target = "OFFICIAL_DOCUMENT"
    if final.get("references"):
        return _row(target, c7.SKIPPED, "ALREADY_STATED",
                    "the record already carries a reference for this matter")
    if not _has(post, PROCESS_MARKERS):
        return _row(target, c7.SKIPPED, "NOT_ENRICHABLE",
                    "the post reports no official process that would have a document")
    return _row(target, c7.ELIGIBLE, "NO_REFERENCE_RECORD",
                "the post reports an official process and the record cites no document",
                query=" ".join(_institutions(post)[:1]) or "putusan", material=True,
                anchor_tokens=_institutions(post)[:1])


RULES = {
    "LOCATION_EVENT": _location_event,
    "LOCATION_INCIDENT_JURISDICTION": _incident_jurisdiction,
    "EVENT_DATE": _event_date,
    "CLAIM_NATURE": _claim_nature,
    "IDENTITY_ALIAS": _identity_alias,
    "OFFICIAL_DOCUMENT": _official_document,
}


def plan(consolidated):
    """Every target considered, with the ones worth researching marked ELIGIBLE."""
    final = consolidated.get("final") or {}
    post = str(((consolidated.get("phase1") or {}).get("source") or {}).get("text") or "")
    places = (final.get("geography") or {}).get("locations") or []
    event = final.get("event") or {}
    considered = [RULES[key](final, places, event, post) for key in c7.TARGET_ORDER]
    eligible = [row for row in considered if row["status"] == c7.ELIGIBLE]
    selected = eligible[:c7.MAX_TARGETS]
    deferred = [row for row in eligible[c7.MAX_TARGETS:]]
    for row in deferred:
        row.update(status=c7.DEFERRED, retrieval_required=False,
                   code="BUDGETED_OUT",
                   detail="more gaps are eligible than this plan researches in one pass")
    return {
        "contract": c7.CONTRACT,
        "version": VERSION,
        "interface": c7.INTERFACE_VERSION,
        "targets": considered,
        "eligible": [row["field"] for row in selected],
        "eligible_targets": [row["target"] for row in selected],
        "eligible_count": len(selected),
        "deferred_count": len(deferred),
        "skipped_count": len([row for row in considered if row["status"] == c7.SKIPPED]),
        "max_targets": c7.MAX_TARGETS,
        "execution_allowed": False,
        "retrieval_required": bool(selected),
        "provider_calls_required": False,
        "rule": ("the plan researches nothing by itself; a retrieval needs its own authorization, "
                 "and a gap the post already fills is never researched"),
    }


def validate(plan_block):
    """A plan may not claim to have executed anything."""
    if plan_block.get("execution_allowed"):
        raise ValueError("A C7 plan must not claim execution")
    if plan_block.get("provider_calls_required"):
        raise ValueError("A C7 plan never requires a paid provider call")
    for row in plan_block.get("targets") or []:
        if row.get("field") not in c7.ENRICHABLE_FIELDS:
            raise ValueError("A C7 plan names a field it does not own: %r" % (row.get("field"),))
        if row.get("status") not in (c7.ELIGIBLE, c7.SKIPPED, c7.DEFERRED):
            raise ValueError("Unknown plan status: %r" % (row.get("status"),))
    return plan_block
