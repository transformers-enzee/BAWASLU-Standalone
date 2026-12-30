"""Reference-proposal rules for roles, geography, review recommendation and Phase 2.

Five attribution errors were visible in the first V6 package, and each one is a rule here rather
than a correction to a single record:

* **a victim or target is not a perpetrator** - an allegation cue makes a person the subject of
  the allegation, never the actor, unless the name precedes the cue in the same clause *and* a
  conduct word ties it to the act;
* **a beneficiary of a decision did not make it** - "to pass", "so that it succeeds", "benefiting"
  is recorded as ``BENEFICIARY_OF_DECISION``, and the decision-maker is left unnamed;
* **a witness is not a suspect** - "diperiksa sebagai saksi", "memberi keterangan" is
  ``WITNESS_IN_INVESTIGATION``, and it suppresses the allegation role rather than adding to it;
* **a historical office is not an incident location** - "Mantan Gubernur Jawa Barat" is the office
  the person held, ``HISTORICAL_OFFICE``; a bank or an organisation is ``INSTITUTION_NAME`` and
  never a jurisdiction; a place where an election happened is ``ELECTION_LOCATION`` and does not
  become the place of an unrelated investigation;
* **a place inside an institution's own name is not a location** - "Bawaslu Provinsi Jawa Timur",
  "KPU Kabupaten Bogor" and "Panwaslu Kota Malang" name an institution, so the administrative area
  inside that name is ``INSTITUTION_NAME`` with the institution's own name as its reason, never
  ``INCIDENT_LOCATION`` or ``ELECTION_LOCATION``; a place the post separately reports an act in
  keeps its geographic role;
* **an unregistered name stays unresolved** - the observed identity is preserved verbatim and the
  identity status is ``UNREGISTERED_UNRESOLVED``, so nothing is matched to the registry by
  resemblance.

The review recommendation and the Phase 2 plan are constrained the same way. HR03 is a *material
information gap inside an authorised review matter*, so an opinion post or a generic allegation
with no incident detail does not qualify. P203 needs an applicable scope authorisation, a
shortlisted R03 category, material unresolved evidence and a question that further information
could actually resolve.

Nothing here is a legal conclusion and nothing is ``HUMAN_CONFIRMED``.

``BAWASLU_V6_REFERENCE_RULES_20261230_1``.
"""
import re

RULES_VERSION = "BAWASLU_V6_REFERENCE_RULES_20261230_1"
PROPOSED = "PROPOSED_AI_ASSISTED"

# --- involvement -------------------------------------------------------------------------------
MENTIONED = "MENTIONED"
SUBJECT_OF_DISCUSSION = "SUBJECT_OF_DISCUSSION"
ACTIVITY_PARTICIPANT = "ACTIVITY_PARTICIPANT"
AFFECTED_INDIVIDUAL = "AFFECTED_INDIVIDUAL"
WITNESS_IN_INVESTIGATION = "WITNESS_IN_INVESTIGATION"
BENEFICIARY_OF_DECISION = "BENEFICIARY_OF_DECISION"
SUBJECT_OF_ALLEGATION = "SUBJECT_OF_ALLEGATION"
ALLEGED_ACTOR = "ALLEGED_ACTOR"

ROLE_ORDER = (ALLEGED_ACTOR, SUBJECT_OF_ALLEGATION, BENEFICIARY_OF_DECISION, AFFECTED_INDIVIDUAL,
              WITNESS_IN_INVESTIGATION, ACTIVITY_PARTICIPANT, SUBJECT_OF_DISCUSSION, MENTIONED)

ALLEGATION_CUES = (r"diduga", r"dituduh", r"dituding", r"menuduh", r"menuding", r"dugaan",
                   r"terduga", r"terlapor", r"tersangka")
CONDUCT_CUES = (r"membagi", r"membagikan", r"memberikan", r"menerima", r"melakukan", r"menjanjikan",
                r"mengarahkan", r"meminta", r"memaksa", r"mengancam", r"membayar", r"menyerahkan",
                r"menyusun", r"menyisipkan", r"memasukkan", r"mengubah")
AFFECTED_CUES = (r"korban", r"terdampak", r"dirugikan", r"menderita", r"terseret",
                 r"kehilangan hak", r"tidak bisa memilih")
WITNESS_CUES = (r"sebagai saksi", r"diperiksa sebagai saksi", r"dipanggil sebagai saksi",
                r"memberi(kan)? keterangan", r"dimintai keterangan", r"saksi dalam perkara",
                r"menjadi saksi")
BENEFICIARY_CUES = (r"untuk meloloskan", r"agar lolos", r"menguntungkan", r"penerima manfaat",
                    r"yang diuntungkan", r"demi (kepentingan|meloloskan)", r"guna meloloskan")
CRITICISM_CUES = (r"dikritik", r"dikecam", r"disorot", r"dipersoalkan", r"dipertanyakan")
DISCUSSION_CUES = (r"membahas", r"membicarakan", r"menanggapi", r"merespons", r"menyoroti",
                   r"terkait", r"soal", r"mengenai")
SUSPECT_CUES = (r"tersangka", r"terdakwa", r"terlapor")

SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")

# --- geography ---------------------------------------------------------------------------------
ELECTION_LOCATION = "ELECTION_LOCATION"
HISTORICAL_OFFICE = "HISTORICAL_OFFICE"
INSTITUTION_NAME = "INSTITUTION_NAME"
INCIDENT_LOCATION = "INCIDENT_LOCATION"
PUBLISHER_LOCATION = "PUBLISHER_LOCATION"
MENTION_ONLY = "MENTION_ONLY"

GEOGRAPHY_ROLES = (INCIDENT_LOCATION, ELECTION_LOCATION, HISTORICAL_OFFICE, PUBLISHER_LOCATION,
                   INSTITUTION_NAME, MENTION_ONLY)

INSTITUTIONS = (r"\bbank\s+[A-Za-z]+", r"\bpartai\s+[A-Za-z]+", r"\bkpk\b", r"\bkpu\b", r"\bkpud\b", r"\bbawaslu\b", r"panwaslu",
                r"\bdkpp\b", r"\bmpr\b", r"\bdpr\b", r"\bdprd\b", r"\bmk\b", r"mahkamah konstitusi",
                r"\bpdi\s?p\b", r"\bpolri\b", r"\bkepolisian\b",
                r"\bkejaksaan\b", r"\bkementerian\b", r"\bpemkab\b", r"\bpemkot\b", r"\bhumas")
# An institution's own name can carry an administrative area: "Bawaslu Provinsi Jawa Timur". The
# head is the institution word that must stand immediately before the qualifier and the place, so
# a place named after an ordinary verb ("diperiksa di Jawa Barat") is untouched.
INSTITUTION_HEADS = (r"badan\s+pengawas\s+pemilu", r"bawaslu", r"panwaslu", r"\bpanwas\b",
                     r"\bkpu\b", r"\bkpud\b", r"\bpkpu\b", r"\bmahkamah\b", r"\bpengadilan\b",
                     r"\bkejaksaan\b", r"\bpolda\b", r"\bpolres\b", r"\bpolsek\b", r"\bkpk\b",
                     r"\bdprd\b", r"\bdpr\b", r"\bmpr\b", r"\bkementerian\b", r"\bpemkab\b",
                     r"\bpemkot\b", r"\bpemerintah\b", r"\bbadan\b", r"\blembaga\b",
                     r"\bpanitia\b")
ADMINISTRATIVE_QUALIFIERS = (r"provinsi", r"kabupaten", r"kota", r"kab\.", r"prov\.",
                             r"daerah", r"negeri", r"tinggi")
HISTORICAL_MARKERS = (r"mantan", r"eks\b", r"pernah menjabat", r"yang pernah")
OFFICE_TITLES = (r"gubernur", r"bupati", r"walikota", r"wali kota", r"presiden", r"wakil presiden",
                 r"menteri", r"anggota dpr", r"anggota dprd", r"ketua partai")
INCIDENT_VERBS = (r"diperiksa", r"penyidikan", r"disidik", r"sidang", r"perkara", r"kasus",
                  r"penggeledahan", r"ditahan", r"menyidik")
PUBLISHER_CUES = (r"bawaslu\.go\.id", r"follow akun", r"sumber", r"baca selengkapnya",
                  r"penasaran", r"kunjungi", r"\bhumas\b")

PROVINCES = ("Aceh", "Sumatera Utara", "Sumatera Barat", "Riau", "Kepulauan Riau", "Jambi",
             "Bengkulu", "Sumatera Selatan", "Kepulauan Bangka Belitung", "Lampung", "Banten",
             "DKI Jakarta", "Jakarta", "Jawa Barat", "Jawa Tengah", "DI Yogyakarta", "Yogyakarta",
             "Jawa Timur", "Bali", "Nusa Tenggara Barat", "Nusa Tenggara Timur",
             "Kalimantan Barat", "Kalimantan Tengah", "Kalimantan Selatan", "Kalimantan Timur",
             "Kalimantan Utara", "Sulawesi Utara", "Sulawesi Tengah", "Sulawesi Selatan",
             "Sulawesi Tenggara", "Gorontalo", "Sulawesi Barat", "Maluku", "Maluku Utara",
             "Papua", "Papua Barat", "Papua Selatan", "Papua Tengah", "Papua Pegunungan",
             "Papua Barat Daya")

# --- review recommendation ----------------------------------------------------------------------
HR01 = "HR01_DATA_INTEGRITY_OR_PROVENANCE"
HR02 = "HR02_POTENTIAL_VIOLATION_REVIEW"
HR03 = "HR03_CRITICAL_INCOMPLETE_INFORMATION"
NONE = "NONE"

AUTHORIZED_MATTER = "AUTHORIZED_REVIEW_MATTER"

SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


def sentences(text):
    return [part.strip() for part in SENTENCE.split(text or "") if part.strip()]


def _has(text, cues):
    for cue in cues:
        match = re.search(cue, text or "", re.IGNORECASE)
        if match:
            return match.group(0)
    return None


def clause_with(sentence, mention):
    """The clause that carries the mention: a comma/semicolon/colon break is the boundary."""
    for clause in re.split(r"[,;:()]", sentence or ""):
        if mention and re.search(re.escape(mention), clause, re.IGNORECASE):
            return clause.strip()
    return ""


def _clause_without_name(clause, mention):
    return re.sub(re.escape(mention or ""), " ", clause or "", flags=re.IGNORECASE)


def involvement(text, mention):
    """Every role the post's own words support for one named person, with its clause."""
    roles, seen = [], set()

    def add(role, quote, basis):
        key = (role, quote)
        if key in seen:
            return
        seen.add(key)
        roles.append({"role": role, "quote": quote, "basis": basis,
                      "derived_by": RULES_VERSION})

    if not mention or not re.search(re.escape(mention), text or "", re.IGNORECASE):
        return {"mention": mention, "roles": [], "primary": None,
                "note": "the name does not appear in the post"}

    for sentence in sentences(text):
        clause = clause_with(sentence, mention)
        if not clause:
            continue
        if not roles:
            add(MENTIONED, sentence.strip(), "the name appears in the post")
        rest = _clause_without_name(clause, mention)
        witness = _has(rest, WITNESS_CUES)
        suspect = _has(rest, SUSPECT_CUES)
        allegation = _has(rest, ALLEGATION_CUES)
        beneficiary = _has(rest, BENEFICIARY_CUES)
        affected = _has(rest, AFFECTED_CUES)
        criticism = _has(rest, CRITICISM_CUES)
        discussion = _has(rest, DISCUSSION_CUES)

        if witness and not suspect:
            add(WITNESS_IN_INVESTIGATION, clause, "witness cue %r shares the clause" % witness)
        elif allegation and not beneficiary:
            at = clause.lower().find(mention.lower())
            cue_at = clause.lower().find(allegation.lower())
            tied = bool(_has(rest, CONDUCT_CUES))
            if tied and 0 <= at < cue_at:
                add(ALLEGED_ACTOR, clause,
                    "the name precedes allegation cue %r and a conduct word shares the clause"
                    % allegation)
            else:
                add(SUBJECT_OF_ALLEGATION, clause,
                    "allegation cue %r shares the clause but the name is not its actor"
                    % allegation)
        if beneficiary:
            add(BENEFICIARY_OF_DECISION, clause,
                "beneficiary cue %r shares the clause; benefiting is not deciding" % beneficiary)
        if affected:
            add(AFFECTED_INDIVIDUAL, clause, "affected cue %r shares the clause" % affected)
        if criticism:
            add(SUBJECT_OF_CRITICISM_SAFE, clause, "criticism cue %r shares the clause" % criticism)
        if discussion and not allegation and not witness:
            add(SUBJECT_OF_DISCUSSION, clause, "discussion cue %r shares the clause" % discussion)

    order = {role: index for index, role in enumerate(ROLE_ORDER)}
    roles.sort(key=lambda item: (order.get(item["role"], len(order)), item["quote"]))
    primary = roles[0]["role"] if roles else None
    note = None
    if any(item["role"] == WITNESS_IN_INVESTIGATION for item in roles):
        note = ("named as a witness in a reported investigation; the post does not make this "
                "person a suspect")
    elif any(item["role"] == BENEFICIARY_OF_DECISION for item in roles):
        note = ("named as the beneficiary of a decision; the post does not say this person made it")
    elif any(item["role"] == AFFECTED_INDIVIDUAL for item in roles):
        note = "named as affected by the conduct, not as the person who did it"
    return {"mention": mention, "roles": roles, "primary": primary, "note": note,
            "derived_by": RULES_VERSION}


SUBJECT_OF_CRITICISM_SAFE = "SUBJECT_OF_CRITICISM"
ROLE_ORDER = ROLE_ORDER + (SUBJECT_OF_CRITICISM_SAFE,)


def identity(mention, registry_rows):
    """Match a mention to the registry, or leave it unresolved while keeping what was observed."""
    low = (mention or "").lower()
    matches = []
    for row in registry_rows or []:
        names = [row.get("name") or ""] + [a for a in row.get("aliases") or [] if a]
        if any(name and name.lower() == low for name in names):
            matches.append(row)
    if len(matches) == 1:
        return {"identity_status": "MATCHED", "candidate_id": matches[0]["id"],
                "canonical_name": matches[0]["name"], "observed_identity": mention,
                "method": "REGISTRY_EXACT_NAME_OR_ALIAS", "r01_status": "RESOLVED"}
    if len(matches) > 1:
        return {"identity_status": "AMBIGUOUS", "candidate_id": None,
                "possible_candidate_ids": [row["id"] for row in matches],
                "observed_identity": mention, "method": "REGISTRY_MULTIPLE_MATCH",
                "r01_status": "UNRESOLVED"}
    return {"identity_status": "UNREGISTERED_UNRESOLVED", "candidate_id": None,
            "canonical_name": None, "observed_identity": mention,
            "method": "NO_REGISTRY_MATCH", "r01_status": "UNRESOLVED",
            "note": ("the observed name is preserved verbatim; it is not matched to any registry "
                     "identity by resemblance")}


def geography(text, registry_rows=None):
    """Every place the post names, with the role its own clause supports."""
    found = []
    low = text or ""
    for name in sorted(PROVINCES, key=len, reverse=True):
        for sentence in sentences(low):
            if not re.search(r"\b" + re.escape(name) + r"\b", sentence, re.IGNORECASE):
                continue
            clause = clause_with(sentence, name)
            role, reason = _geography_role(clause, name, sentence)
            found.append({"mention": name, "role": role, "reason": reason,
                          "quote": sentence.strip()[:260], "derived_by": RULES_VERSION})
            break
    for sentence in sentences(low):
        for pattern in INSTITUTIONS:
            match = re.search(pattern, sentence, re.IGNORECASE)
            if not match:
                continue
            name = match.group(0)
            if any(item["mention"].lower() == name.lower() for item in found):
                continue
            found.append({"mention": name, "role": INSTITUTION_NAME,
                          "reason": "an institution or organisation, never a geographic "
                                    "jurisdiction",
                          "quote": sentence.strip()[:260], "derived_by": RULES_VERSION})
    return found


def _window(sentence, mention, before=45, after=65):
    """The words that actually belong to this mention, not the whole sentence around it."""
    match = re.search(re.escape(mention), sentence or "", re.IGNORECASE)
    if not match:
        return sentence or ""
    return (sentence or "")[max(0, match.start() - before):match.end() + after]


def institution_named_place(sentence, place):
    """The institution name a sentence builds around this place, or ``None``.

    "Bawaslu Provinsi Jawa Timur" is one institution's name: the head stands immediately before the
    administrative qualifier and the place, so the area is part of the identifier rather than a
    place where anything happened.
    """
    pattern = (r"\b(?:%s)\s+(?:(?:%s)\.?\s+)?%s\b"
               % ("|".join(INSTITUTION_HEADS), "|".join(ADMINISTRATIVE_QUALIFIERS),
                  re.escape(place)))
    match = re.search(pattern, sentence or "", re.IGNORECASE)
    return match.group(0) if match else None


def _geography_role(clause, name, sentence):
    window = _window(sentence, name)
    preceding = _window(sentence, name, before=30, after=5)
    institution = institution_named_place(sentence, name)
    if institution:
        return INSTITUTION_NAME, ("%r is the institution's own name, so the place inside it names "
                                  "the institution and is never a geographic jurisdiction"
                                  % institution)
    if _has(preceding, HISTORICAL_MARKERS) and _has(preceding, OFFICE_TITLES):
        return HISTORICAL_OFFICE, "the office the person held, not the place of a reported act"
    if _has(window, ELECTION_MARKERS):
        return ELECTION_LOCATION, "the place where an election was held or contested"
    if _has(window, INCIDENT_VERBS):
        return INCIDENT_LOCATION, "the place named where the investigation is reported"
    if _has(window, PUBLISHER_CUES):
        return PUBLISHER_LOCATION, "a publisher or account reference, not a place of conduct"
    return MENTION_ONLY, "named without a role this rule can support"


ELECTION_MARKERS = (r"pilkada", r"pemilu", r"pemilihan", r"kekalahannya", r"kemenangannya",
                    r"kontestasi", r"pencalonan")


def provincial_attribution(places):
    """One province and one regency at most, and only when a place actually supports them."""
    provinces = [item for item in places if item["role"] != INSTITUTION_NAME]
    named = [item for item in provinces if item["role"] in (INCIDENT_LOCATION, ELECTION_LOCATION)]
    chosen = named[0] if len(named) == 1 else None
    return {"province": chosen["mention"] if chosen else None,
            "regency_city": None,
            "attribution": ("EXPLICIT_ROLE" if chosen else
                            "UNRESOLVED_MULTIPLE_OR_ABSENT"),
            "note": ("no place is asserted where the post does not support one" if not chosen
                     else "the place is named in the clause that gives it a role")}


# --- review recommendation and Phase 2 ----------------------------------------------------------

def review_recommendation(*, screening_status, categories, claim_nature, unknowns,
                          data_integrity_conflict=False):
    """HR01-HR03, each on its own condition. HR03 needs a gap inside an authorised matter."""
    reasons, note = [], None
    if data_integrity_conflict:
        return {"recommendation": HR01, "reasons": ["HR01"], "automatic_referral": False,
                "note": "the record carries an internal conflict", "material_gap": False,
                "derived_by": RULES_VERSION}
    authorized = screening_status == "POSSIBLE" or bool(categories)
    material = _material_gap(unknowns, claim_nature)
    if authorized:
        reasons.append(AUTHORIZED_MATTER)
        if material["is_material"]:
            reasons.append(HR03)
            note = ("an authorised review matter is missing %s, which blocks the assessment"
                    % ", ".join(material["missing"]))
            return {"recommendation": HR03, "reasons": reasons, "automatic_referral": False,
                    "note": note, "material_gap": True,
                    "missing": material["missing"], "derived_by": RULES_VERSION}
        reasons.append(HR02)
        return {"recommendation": HR02, "reasons": reasons, "automatic_referral": False,
                "note": "a shortlisted category exists and the evidence for it is recorded",
                "material_gap": False, "derived_by": RULES_VERSION}
    return {"recommendation": NONE, "reasons": reasons or [], "automatic_referral": False,
            "note": ("no authorised review matter: an opinion post or an uncharacterised "
                     "allegation is not a material gap in a review"),
            "material_gap": False, "derived_by": RULES_VERSION}


GAP_FIELDS = ("act", "actor", "location")


def _material_gap(unknowns, claim_nature):
    """A gap is material only for an asserted allegation that cannot be assessed without it."""
    text = " ".join(unknowns or []).lower()
    missing = [field for field in GAP_FIELDS if field in text]
    asserts = claim_nature in ("ALLEGATION", "REPORTED_ALLEGATION", "REPORTED_FINDING")
    resolvable = bool(unknowns)
    return {"is_material": bool(asserts and missing and resolvable), "missing": missing,
            "resolvable_by_further_information": resolvable}


def phase2(*, screening_status, categories, unknowns, scope_authorized=False,
           registry_status="DRAFT_NOT_APPROVED"):
    """P201-P204, planned only: no call is made and nothing is executed."""
    shortlisted = bool(categories)
    material = [item for item in unknowns or [] if item]
    plan = {"P201": "SKIPPED", "P202": "SKIPPED", "P203": "SKIPPED", "P204": "SKIPPED",
            "execution_allowed": False, "provider_call_made": False,
            "derived_by": RULES_VERSION}
    if not shortlisted:
        plan["reason"] = ("no R03 category is shortlisted, so no targeted registry review is "
                          "justified")
        return plan
    if registry_status != "DRAFT_NOT_APPROVED":
        plan["reason"] = "the R03 registry is not in the draft state this plan was written for"
        return plan
    if not scope_authorized:
        plan["P203"] = "BLOCKED_NO_SCOPE_AUTHORIZATION"
        plan["requires"] = "BAWASLU_AIA_PHASE2_DETAILED_VIOLATION_SCOPE_APPROVAL"
        plan["reason"] = ("a category is shortlisted, but no Phase 2 scope authorisation is "
                          "established, so nothing is planned for execution")
        return plan
    if not material:
        plan["reason"] = "no material unresolved evidence remains for a targeted review"
        return plan
    plan["P203"] = "PLANNED_NOT_EXECUTED"
    plan["P204"] = "PLANNED_NOT_EXECUTED"
    plan["reason"] = ("an authorised scope, a shortlisted category and material unresolved "
                      "evidence allow a targeted registry review; it is planned, not executed")
    return plan


__all__ = ["RULES_VERSION", "PROPOSED", "MENTIONED", "SUBJECT_OF_DISCUSSION",
           "ACTIVITY_PARTICIPANT", "AFFECTED_INDIVIDUAL", "WITNESS_IN_INVESTIGATION",
           "BENEFICIARY_OF_DECISION", "SUBJECT_OF_ALLEGATION", "ALLEGED_ACTOR",
           "SUBJECT_OF_CRITICISM_SAFE", "ROLE_ORDER", "ELECTION_LOCATION", "HISTORICAL_OFFICE",
           "INSTITUTION_NAME", "INCIDENT_LOCATION", "PUBLISHER_LOCATION", "MENTION_ONLY",
           "GEOGRAPHY_ROLES", "INSTITUTION_HEADS", "ADMINISTRATIVE_QUALIFIERS", "HR01", "HR02",
           "HR03", "NONE", "AUTHORIZED_MATTER", "sentences", "clause_with",
           "institution_named_place", "involvement", "identity", "geography",
           "provincial_attribution", "review_recommendation", "phase2"]
