"""C7 enrichment: turn authorized retrieval into findings, or into a recorded refusal.

This is the validation half of the enrichment path, and it is deliberately strict. A retrieved page
is not a finding. To become one it must be complete provenance, must be about *this* event rather
than about the institution in general, must place the event rather than the institution's seat, and
must never assign the role that belongs to alleged conduct.

The four checks that matter most, in the order they run:

1. **Provenance** - url, publisher, publication date, retrieval date, excerpt, subject, digest and
   verification state are all required. A reference missing any of them is rejected, never filled
   in with a default.
2. **Event specificity** - the excerpt must name the body and the event the post describes. A page
   that only establishes where an institution sits is refused as ``INSTITUTION_HEADQUARTERS_ONLY``
   and kept as an ``INFERRED`` hypothesis, never as a verified venue.
3. **Role** - a proceeding's venue is ``HEARING_VENUE``. It can never be ``INCIDENT_LOCATION``, and
   it can never become the incident jurisdiction. A venue answers where a hearing happened; the
   location of an alleged electoral violation is a different question with a different answer.
4. **Agreement** - two authoritative references that disagree produce a conflict and no finding.

Nothing here writes to the assessment. The output is an ``enrichment`` block beside the
consolidated record, and the source-only record is compared before and after to prove it.

``C7_ENRICHMENT_VALIDATION_20261230_1``.
"""
import re
from datetime import datetime

from . import assessment_c7_contract_20261230 as c7
from . import assessment_c7_geography_20261230 as geo

VERSION = "C7_ENRICHMENT_VALIDATION_20261230_1"

EVENT_MARKERS = geo.PROCEEDING_MARKERS + (r"\brapat\b", r"\bkegiatan\b", r"\bacara\b",
                                          r"\bperistiwa\b", r"\bkejadian\b")

OFFICIAL_FINDING_MARKERS = (r"\bputusan\b", r"\bmemutus\b", r"\bterbukti\b", r"\bmengabulkan\b",
                            r"\bmenolak\b", r"\bmenetapkan\b")

ALLEGATION_MARKERS = (r"\bdugaan\b", r"\bdiduga\b", r"\bdilaporkan\b", r"\bdituduh\b",
                      r"\bmenyelidiki\b")

MONTHS = {"januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6, "juli": 7,
          "agustus": 8, "september": 9, "oktober": 10, "november": 11, "desember": 12}


def _has(text, patterns):
    return any(re.search(pattern, text or "", re.IGNORECASE) for pattern in patterns)


def sentences(text):
    return [row.strip() for row in re.split(r"(?<=[.!?])\s+", str(text or "")) if row.strip()]


def venue_clause(excerpt):
    """The sentence that places a proceeding, which is the only sentence a venue may come from."""
    for sentence in sentences(excerpt):
        if geo.venue_shaped(sentence):
            return sentence
    return ""


def event_specific(excerpt, anchor_tokens):
    """Whether the excerpt is about the event the post describes, not about the body in general."""
    text = str(excerpt or "")
    if not text or not anchor_tokens:
        return False, "EVENT_NOT_MATCHED"
    if not any(str(token).lower() in text.lower() for token in anchor_tokens if str(token).strip()):
        return False, "EVENT_NOT_MATCHED"
    if not _has(text, EVENT_MARKERS):
        return False, "EVENT_NOT_MATCHED"
    return True, ""


def _date(excerpt):
    """The first date the excerpt states, as ISO, or an empty string."""
    text = str(excerpt or "")
    match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", text)
    if match:
        return match.group(1)
    match = re.search(r"\b(\d{1,2})\s+(Januari|Februari|Maret|April|Mei|Juni|Juli|Agustus|"
                      r"September|Oktober|November|Desember)\s+(\d{4})\b", text, re.IGNORECASE)
    if match:
        try:
            return datetime(int(match.group(3)), MONTHS[match.group(2).lower()],
                            int(match.group(1))).strftime("%Y-%m-%d")
        except ValueError:
            return ""
    return ""


def _reference(record):
    """The provenance record a finding carries. Built only from the retrieval record."""
    return {"url": record.get("resolved_url") or record.get("url") or "",
            "publisher": record.get("publisher") or "",
            "published_at": record.get("published_at") or "",
            "retrieved_at": record.get("retrieved_at") or "",
            "excerpt": (record.get("excerpt") or "")[:1200],
            "subject": record.get("subject") or "",
            "digest": record.get("digest") or "",
            "document_type": record.get("document_type") or "",
            "verification": c7.VERIFIED}


def _place_in(clause, role, *, province_hint=""):
    """The place one sentence names, read against R02 rather than against a guess."""
    return geo.place_in_clause(clause, role, province_hint=province_hint)


def _location_event(request):
    record = request["reference"]
    excerpt = record.get("excerpt") or ""
    reference = _reference(record)
    ok, why = event_specific(excerpt, request.get("anchor_tokens"))
    if not ok:
        return None, c7.rejected(request["field"], why,
                                 "the reference does not name the event the post describes",
                                 reference=reference), None
    clause = venue_clause(excerpt)
    seat = c7.hypothesis(
        request["field"], "the institution's seat",
        "the only place evidence is the institution's own address, which is not evidence about "
        "this event")
    if not clause:
        if geo.headquarters_shaped(excerpt):
            return None, c7.rejected(
                request["field"], "INSTITUTION_HEADQUARTERS_ONLY",
                "the reference describes where the institution sits, not where this event "
                "happened", reference=reference), seat
        return None, c7.rejected(
            request["field"], "VENUE_NOT_ESTABLISHED",
            "the reference does not say that a hearing or proceeding was held at a place",
            reference=reference), None
    if geo.headquarters_shaped(clause):
        return None, c7.rejected(
            request["field"], "INSTITUTION_HEADQUARTERS_ONLY",
            "the sentence places the proceeding at the institution's own address, so it is not "
            "evidence that this hearing was held there", reference=reference), seat
    place, reading = _place_in(clause, geo.HEARING_VENUE)
    if place is None:
        return None, c7.rejected(
            request["field"], "PLACE_NOT_IN_REFERENCE",
            "the reference names no place the R02 inventory can read", reference=reference), None
    if place["role"] == geo.INCIDENT_LOCATION:
        return None, c7.rejected(
            request["field"], "VENUE_AS_INCIDENT_LOCATION",
            "a venue may never be recorded as the place of the alleged conduct",
            reference=reference), None
    reference["verification"] = (c7.VERIFIED if reading.get("resolved")
                                 else c7.PARTIALLY_VERIFIED)
    note = ("a proceeding venue established by an official reference; it is not the location of "
            "any alleged violation")
    return c7.finding(request["field"], basis=c7.EXTERNALLY_VERIFIED,
                      value=place["canonical_mention"] or place["mention"], role=geo.HEARING_VENUE,
                      place=place, reference=reference, confidence="HIGH", note=note), None, None


def _incident_jurisdiction(request):
    record = request["reference"]
    excerpt = record.get("excerpt") or ""
    reference = _reference(record)
    if geo.venue_shaped(excerpt) and not _has(excerpt, geo.INCIDENT_MARKERS):
        return None, c7.rejected(
            request["field"], "VENUE_AS_JURISDICTION",
            "a hearing venue is not evidence about where an alleged violation happened",
            reference=reference), None
    ok, why = event_specific(excerpt, request.get("anchor_tokens"))
    if not ok:
        return None, c7.rejected(request["field"], why,
                                 "the reference does not name the reported incident",
                                 reference=reference), None
    reading = geo.canonical("", excerpt)
    if not reading.get("resolved"):
        return None, c7.rejected(
            request["field"], "ADMIN_ATTRIBUTION_AMBIGUOUS",
            "R02 still cannot attribute the place unambiguously, so no province is asserted",
            reference=reference), None
    place = geo.place(reading["resolved_mention"], excerpt, geo.INCIDENT_LOCATION)
    reference["verification"] = c7.PARTIALLY_VERIFIED
    return c7.finding(request["field"], basis=c7.EXTERNALLY_VERIFIED,
                      value=place["province"], role=geo.INCIDENT_LOCATION, place=place,
                      reference=reference, confidence="MEDIUM",
                      note="the administrative area of the reported incident, not of any venue"), \
        None, None


def _event_date(request):
    record = request["reference"]
    reference = _reference(record)
    ok, why = event_specific(record.get("excerpt") or "", request.get("anchor_tokens"))
    if not ok:
        return None, c7.rejected(request["field"], why,
                                 "the reference does not name the event the post describes",
                                 reference=reference), None
    value = _date(record.get("excerpt") or "")
    if not value:
        return None, c7.rejected(request["field"], "EVENT_DATE_NOT_IN_REFERENCE",
                                 "the reference states no date for the event",
                                 reference=reference), None
    reference["verification"] = c7.VERIFIED
    return c7.finding(request["field"], basis=c7.EXTERNALLY_VERIFIED, value=value,
                      reference=reference, confidence="HIGH",
                      note="the date the official reference records for this event"), None, None


def _claim_nature(request):
    record = request["reference"]
    excerpt = record.get("excerpt") or ""
    reference = _reference(record)
    ok, why = event_specific(excerpt, request.get("anchor_tokens"))
    if not ok:
        return None, c7.rejected(request["field"], why,
                                 "the reference does not name the reported matter",
                                 reference=reference), None
    finding = _has(excerpt, OFFICIAL_FINDING_MARKERS)
    allegation = _has(excerpt, ALLEGATION_MARKERS)
    if finding == allegation:
        return None, c7.rejected(request["field"], "CLAIM_NATURE_NOT_STATED",
                                 "the reference does not say whether this is a finding or an "
                                 "allegation", reference=reference), None
    value = "OFFICIAL_FINDING" if finding else "ALLEGATION"
    reference["verification"] = c7.VERIFIED
    return c7.finding(request["field"], basis=c7.EXTERNALLY_VERIFIED, value=value,
                      reference=reference, confidence="MEDIUM",
                      note="read from the reference's own wording"), None, None


def _identity_alias(request):
    record = request["reference"]
    reference = _reference(record)
    return None, c7.rejected(
        request["field"], "IDENTITY_NOT_VERIFIABLE_EXTERNALLY",
        "a person's identity is established by the R01 registry, never by a public page",
        reference=reference), None


def _official_document(request):
    record = request["reference"]
    reference = _reference(record)
    ok, why = event_specific(record.get("excerpt") or "", request.get("anchor_tokens"))
    if not ok:
        return None, c7.rejected(request["field"], why,
                                 "the document does not name the matter the post describes",
                                 reference=reference), None
    if not str(record.get("title") or "").strip():
        return None, c7.rejected(request["field"], "DOCUMENT_UNTITLED",
                                 "the reference carries no document title",
                                 reference=reference), None
    value = {"title": str(record.get("title"))[:170],
             "document_type": record.get("document_type") or "",
             "url": reference["url"]}
    reference["verification"] = c7.VERIFIED
    return c7.finding(request["field"], basis=c7.EXTERNALLY_VERIFIED, value=value,
                      reference=reference, confidence="MEDIUM",
                      note="an official document the reported matter is recorded in"), None, None


HANDLERS = {
    "LOCATION_EVENT": _location_event,
    "LOCATION_INCIDENT_JURISDICTION": _incident_jurisdiction,
    "EVENT_DATE": _event_date,
    "CLAIM_NATURE": _claim_nature,
    "IDENTITY_ALIAS": _identity_alias,
    "OFFICIAL_DOCUMENT": _official_document,
}


def _conflicts(findings):
    """Findings that disagree about the same field. All of them are withheld."""
    by_field = {}
    for row in findings:
        key = row["field"]
        value = (row.get("place") or {}).get("canonical_mention") or str(row.get("value"))
        by_field.setdefault(key, []).append((value, row))
    conflicts = []
    for field, rows in by_field.items():
        values = {value for value, _ in rows}
        if len(values) > 1:
            conflicts.append({"field": field, "values": sorted(values),
                              "reason": "authoritative references disagree",
                              "withheld": len(rows)})
    return conflicts


def _provenance(authorization, findings):
    """Who authorized the retrieval, and exactly which references a finding rests on."""
    return {
        "contract": c7.CONTRACT,
        "reference_contract": c7.REFERENCE_VERSION,
        "retrieval": VERSION,
        "authorization": {"matter_id": authorization.get("matter_id"),
                          "approved_by": authorization.get("approved_by"),
                          "allowlist": authorization.get("allowlist")},
        "references": [{"field": row["field"], "url": row["reference"]["url"],
                        "publisher": row["reference"]["publisher"],
                        "published_at": row["reference"]["published_at"],
                        "retrieved_at": row["reference"]["retrieved_at"],
                        "digest": row["reference"]["digest"],
                        "verification": row["reference"]["verification"]}
                       for row in findings],
        "paid_provider_request_authorized": False,
        "live_retrieval_executed": bool(authorization.get("live_retrieval_authorized")),
    }


def enrich(consolidated, plan_block, retrieval, *, reference_date="", diagnostics=None):
    """Validate the retrieved references and produce the enrichment block. Never raises."""
    diagnostics = diagnostics if diagnostics is not None else []
    final = consolidated.get("final") or {}
    before = c7.digest(final)
    places = (final.get("geography") or {}).get("locations") or []
    authorization = retrieval.get("authorization") or {}
    source_only = {
        "phase1_record_digest": consolidated.get("phase1_record_digest"),
        "final_digest": before,
        "phase2_status": (final.get("phase2") or {}).get("status"),
        "geography": {"locations": len(places), "attribution": geo.attribution(places)},
        "rule": "the source-only reading, kept beside the enrichment rather than replaced by it",
    }
    block = c7.empty_block(retrieval.get("status") or c7.UNAVAILABLE, authorization=authorization,
                           plan=plan_block, diagnostics=diagnostics,
                           reason=retrieval.get("reason") or "")
    block["requests"] = retrieval.get("requests") or []
    block["source_only"] = source_only
    if retrieval.get("status") not in (c7.RETRIEVED,):
        block["status"] = retrieval.get("status") or c7.UNAVAILABLE
        for row in block["requests"]:
            if row.get("status") not in (c7.RETRIEVED, c7.CACHED):
                block["unresolved"].append({"field": row.get("field"),
                                            "reason": row.get("reason") or "NOT_RETRIEVED",
                                            "source": "C7_RETRIEVAL"})
        block["provenance"] = _provenance(authorization, [])
        block["final_unchanged"] = c7.digest(final) == before
        return block

    findings, rejected, hypotheses, unresolved = [], [], [], []
    for request in block["requests"]:
        if request.get("status") not in (c7.RETRIEVED, c7.CACHED):
            unresolved.append({"field": request.get("field"),
                               "reason": request.get("reason") or "NOT_RETRIEVED",
                               "source": "C7_RETRIEVAL"})
            continue
        record = request.get("reference") or {}
        if not record.get("excerpt"):
            unresolved.append({"field": request.get("field"), "reason": "NO_EXCERPT",
                               "source": "C7_RETRIEVAL"})
            continue
        handler = HANDLERS.get(request.get("target"))
        if handler is None:
            rejected.append(c7.rejected(request.get("field"), "NO_HANDLER",
                                        "no enrichment handler exists for this target"))
            continue
        finding, refusal, hypothesis = handler(request)
        if finding is not None:
            problems = c7.reference_problems(finding.get("reference"))
            if problems:
                rejected.append(c7.rejected(finding["field"], "REFERENCE_INCOMPLETE",
                                            ", ".join(problems), reference=finding.get("reference")))
                continue
            findings.append(finding)
        if refusal is not None:
            rejected.append(refusal)
            unresolved.append({"field": refusal["field"], "reason": refusal["code"],
                               "source": "C7_ENRICHMENT"})
        if hypothesis is not None:
            hypotheses.append(hypothesis)

    conflicts = _conflicts(findings)
    if conflicts:
        withheld = {row["field"] for row in conflicts}
        findings = [row for row in findings if row["field"] not in withheld]
        for row in conflicts:
            unresolved.append({"field": row["field"], "reason": "REFERENCES_DISAGREE",
                               "source": "C7_ENRICHMENT"})

    block["findings"] = findings
    block["rejected"] = rejected
    block["hypotheses"] = hypotheses
    block["unresolved"] = unresolved
    block["conflicts"] = conflicts
    block["places"] = [row["place"] for row in findings if row.get("place")]
    block["provenance"] = _provenance(authorization, findings)
    if findings and unresolved:
        block["status"] = c7.PARTIAL
    elif findings:
        block["status"] = c7.ENRICHED
    elif conflicts:
        block["status"] = c7.CONFLICTING
    else:
        block["status"] = c7.UNAVAILABLE
    block["reason"] = (c7.summary(block) if block["status"] != c7.UNAVAILABLE
                       else "no authorized reference supported a finding")
    block["final_unchanged"] = c7.digest(final) == before
    diagnostics.append({"code": "C7_ENRICHMENT_%s" % block["status"],
                        "findings": len(findings), "rejected": len(rejected),
                        "conflicts": len(conflicts)})
    return block
