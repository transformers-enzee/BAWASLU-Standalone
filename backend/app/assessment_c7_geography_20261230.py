"""C7 geographic intelligence: venue-first roles and R02-canonical administrative names.

The C6 audit found three defects in the geography read, and this module is the correction:

* a proceeding held at a place was recorded as ``INCIDENT_LOCATION``, because ``sidang`` sits in
  the incident-verb list. A venue is where a hearing happened, not where the alleged conduct
  happened, so :func:`classify` asks the venue question first;
* the province attribution accepted any ``INCIDENT_LOCATION``, so a court venue's city could become
  the electoral attribution. :func:`attribution` accepts only a place the post itself puts an
  incident or an election at;
* province values were whatever the rule matched (``"Jakarta"``), not registry names. Every value
  here comes from the R02 inventory, so a province is ``"DKI Jakarta"`` and a regency is
  ``"Kota Administrasi Jakarta Pusat"`` - or nothing at all when R02 cannot choose.

Ambiguity is preserved, never resolved by preference: ``Bogor`` stays unresolved because R02 cannot
tell Kabupaten Bogor from Kota Bogor.

``C7_GEOGRAPHY_20261230_1``.
"""
import re

from . import assessment_c6_contract_20261230 as contract
from . import assessment_c7_contract_20261230 as c7
from . import geography_resolution_20261225 as r02

VERSION = "C7_GEOGRAPHY_20261230_1"

HEARING_VENUE = "HEARING_VENUE"
INCIDENT_LOCATION = "INCIDENT_LOCATION"
ELECTION_LOCATION = "ELECTION_LOCATION"
ACTIVITY_LOCATION = "ACTIVITY_LOCATION"
INSTITUTION_NAME = "INSTITUTION_NAME"
PUBLISHER_LOCATION = "PUBLISHER_LOCATION"
HISTORICAL_OFFICE = "HISTORICAL_OFFICE"
MENTION_ONLY = "MENTION_ONLY"

# A proceeding. These words say a hearing or a decision happened, never that conduct did.
PROCEEDING_MARKERS = (r"\bsidang\b", r"\bpersidangan\b", r"\bdisidangkan\b", r"\bmendengarkan\b",
                      r"\bputusan\b", r"\bperkara\b", r"\bgugatan\b", r"\bpermohonan\b",
                      r"\bmenyidangkan\b", r"\bhearing\b")

# A place built for a proceeding, or a room inside one.
VENUE_CUES = (r"\bruang sidang\b", r"\bruang\b", r"\bgedung\b", r"\bpengadilan\b",
              r"\bmahkamah\b", r"\baula\b", r"\bbalai\b", r"\bkantor\b", r"\bsekretariat\b")

# A place is only named where a locative puts it. Without this, "Mahkamah Konstitusi" alone reads
# as a venue because the institution's name contains a court word.
LOCATIVE_CUES = (r"\bdi\s+", r"\bdi dalam\b", r"\bbertempat di\b", r"\bberlangsung di\b",
                 r"\bdigelar di\b", r"\bdiadakan di\b")

# The institution's own seat. It is never evidence about where one event happened.
HEADQUARTERS_CUES = (r"\bkantor pusat\b", r"\bberkedudukan di\b", r"\bberalamat di\b",
                     r"\bsekretariat jenderal\b", r"\bmarkas besar\b", r"\bgedung pusat\b")

ELECTION_MARKERS = (r"\bpilkada\b", r"\bpemilu\b", r"\bpemilihan\b", r"\bpencontengan\b",
                    r"\bpencoblosan\b", r"\bkontestasi\b", r"\bpenghitungan suara\b")

INCIDENT_MARKERS = (r"\bdugaan\b", r"\bdiduga\b", r"\bkericuhan\b", r"\bpelanggaran\b",
                    r"\bpenyidikan\b", r"\bdiperiksa\b", r"\blaporan\b", r"\bmenemukan\b",
                    r"\bpencurian\b", r"\bintimidasi\b")

PUBLISHER_CUES = (r"\bbawaslu\.go\.id\b", r"\bfollow akun\b", r"\bbaca selengkapnya\b",
                  r"\bhumas\b", r"\bkunjungi\b")

# Roles that may become the electoral attribution, and the ones that may never.
ATTRIBUTABLE_ROLES = (INCIDENT_LOCATION, ELECTION_LOCATION)
NON_ATTRIBUTABLE_ROLES = (HEARING_VENUE, ACTIVITY_LOCATION, INSTITUTION_NAME, PUBLISHER_LOCATION,
                          "PUBLISHER", HISTORICAL_OFFICE, MENTION_ONLY,
                          "INSTITUTIONAL_JURISDICTION", "AFFECTED_LOCATION")


def _has(text, patterns):
    return any(re.search(pattern, text or "", re.IGNORECASE) for pattern in patterns)


def venue_shaped(text):
    """True when one sentence holds a proceeding, a place built for one, and a locative."""
    return (_has(text, PROCEEDING_MARKERS) and _has(text, VENUE_CUES)
            and _has(text, LOCATIVE_CUES))


def headquarters_shaped(text):
    """True when the sentence is about where an institution sits, not where an event happened."""
    return _has(text, HEADQUARTERS_CUES)


def classify(mention, sentence):
    """The role a place holds in one sentence. The venue question is asked first, always.

    Order matters more than any single pattern: if ``sidang`` were allowed to reach the incident
    branch, a court venue would be recorded as the place of the alleged conduct - the defect this
    module exists to prevent.
    """
    if headquarters_shaped(sentence):
        return INSTITUTION_NAME, ("the sentence is about where an institution sits, not where an "
                                  "event happened")
    if venue_shaped(sentence):
        return HEARING_VENUE, ("a hearing or proceeding was held at this place, so it is a venue "
                               "and never the place of the alleged conduct")
    if _has(sentence, ELECTION_MARKERS):
        return ELECTION_LOCATION, "the place where an election was held or contested"
    if _has(sentence, INCIDENT_MARKERS):
        return INCIDENT_LOCATION, "the place the post puts the reported incident at"
    if _has(sentence, PUBLISHER_CUES):
        return PUBLISHER_LOCATION, "a publisher or account reference, not a place of conduct"
    return MENTION_ONLY, "named without a role this rule can support"


def canonical(mention, quote, province_hint=""):
    """The R02 administrative reading of one place, with ambiguity kept as ambiguity."""
    try:
        resolved = r02.resolve_place(mention or "", quote or "", province_hint=province_hint or "")
    except (ValueError, KeyError, TypeError):
        resolved = {}
    province = str(resolved.get("province_name_id") or "")
    regency = str(resolved.get("regency_city") or "")
    ambiguity = resolved.get("ambiguity")
    return {
        "mention": mention,
        "resolved_mention": str(resolved.get("resolved_mention") or ""),
        "canonical_mention": regency or province,
        "province": province or None,
        "province_code": str(resolved.get("province_code") or "") or None,
        "regency_city": regency or None,
        "regency_city_code": str(resolved.get("regency_city_code") or "") or None,
        "basis": resolved.get("basis") or c7.UNRESOLVED,
        "ambiguity": ambiguity,
        "resolved": bool(province) and not ambiguity,
        "registry": "R02",
    }


def attribution(places):
    """The electoral attribution of the post, from attributable places only.

    A venue, an activity location, an institution name or a mention can never carry it. When R02
    cannot choose, the answer is ``None`` with the reason, never a preference.
    """
    rows = [row for row in places or [] if isinstance(row, dict)]
    named = [row for row in rows if str(row.get("role") or "").upper() in ATTRIBUTABLE_ROLES]
    if not named:
        return {"province": None, "province_code": None, "regency_city": None,
                "regency_city_code": None, "attribution": "UNRESOLVED_MULTIPLE_OR_ABSENT",
                "reason": "no place in the record is where an incident or an election happened"}
    if len(named) > 1:
        return {"province": None, "province_code": None, "regency_city": None,
                "regency_city_code": None, "attribution": "UNRESOLVED_MULTIPLE_OR_ABSENT",
                "reason": "more than one place carries the incident, so no single attribution"}
    canon = canonical(named[0].get("mention"), named[0].get("quote") or "")
    if not canon["resolved"]:
        return {"province": None, "province_code": None, "regency_city": None,
                "regency_city_code": None, "attribution": "UNRESOLVED_MULTIPLE_OR_ABSENT",
                "reason": "the R02 inventory cannot attribute this place",
                "ambiguity": canon["ambiguity"]}
    return {"province": canon["province"], "province_code": canon["province_code"],
            "regency_city": canon["regency_city"],
            "regency_city_code": canon["regency_city_code"],
            "attribution": "EXPLICIT_ROLE",
            "reason": "the post puts the reported incident at this place"}


def place_in_clause(clause, role, *, province_hint=""):
    """The most specific R02 place one clause names, a regency before its province.

    A venue sentence often names the room first and the administrative area second ("Ruang Sidang
    Pleno, Jakarta Pusat"), so the whole sentence resolved as one string returns the province and
    loses the city. Reading each segment separately keeps the specific one.
    """
    best = None
    for segment in re.split(r"[,.;]", clause or ""):
        text = segment.strip()
        if len(text) < 3:
            continue
        reading = canonical(text, text, province_hint=province_hint)
        if reading["regency_city"]:
            return place(reading["resolved_mention"], clause, role,
                         province_hint=province_hint), reading
        if reading["province"] and best is None:
            best = reading
    if best is not None:
        return place(best["resolved_mention"], clause, role, province_hint=province_hint), best
    return None, canonical("", clause, province_hint=province_hint)


def place(mention, excerpt, role, *, province_hint=""):
    """An enriched place: its role, its R02 reading, and whether the reading is complete."""
    canon = canonical(mention, excerpt, province_hint=province_hint)
    return {
        "mention": mention,
        "role": role,
        "canonical_mention": canon["canonical_mention"],
        "province": canon["province"],
        "province_code": canon["province_code"],
        "regency_city": canon["regency_city"],
        "regency_city_code": canon["regency_city_code"],
        "registry": "R02",
        "basis": c7.EXTERNALLY_VERIFIED,
        "administrative_status": ("RESOLVED" if canon["resolved"] else c7.UNRESOLVED),
        "ambiguity": canon["ambiguity"],
        "note": ("the place is read from the external reference, never from the post"
                 if canon["resolved"] else
                 "R02 cannot attribute this place unambiguously, so no province is asserted"),
    }
