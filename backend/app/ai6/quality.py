"""AI-6 bounded coverage checks for specifically requested public research.

A source counts only after it has been independently READ. These lightweight
checks prompt additional research; they never declare legal or factual accuracy.
"""
import re
from urllib.parse import urlsplit

COUNTRY_TERMS = {
    "Indonesia": (r"\bindonesia\b", r"\bindonesian\b", r"\bbawaslu\b", r"\bkpu\b"),
    "Malaysia": (r"\bmalaysia\b", r"\bmalaysian\b", r"\bmcmc\b", r"\bsuruhanjaya pilihan raya\b"),
    "Hong Kong": (r"\bhong[\s-]?kong\b", r"\b香港\b", r"\bicac\b", r"\belectoral affairs commission\b"),
    "Singapore": (r"\bsingapore\b", r"\bsingaporean\b"),
    "Saudi Arabia": (r"\bsaudi arabia\b", r"\bsaudi\b"),
    "Japan": (r"\bjapan\b", r"\bjapanese\b"),
    "Australia": (r"\baustralia\b", r"\baustralian\b"),
    "United Kingdom": (r"\bunited kingdom\b", r"\bbritain\b", r"\buk\b"),
    "United States": (r"\bunited states\b", r"\bu\.s\.a?\.\b", r"\busa\b"),
}
COMPARISON = re.compile(
    r"\b(?:compar\w*|versus|vs\.?|differences?|between|across|"
    r"perbandingan|bandingkan|dibandingkan|perbedaan)\b", re.I)
LEGAL = re.compile(
    r"\b(?:laws?|legal|legislation|statut\w*|regulations?|articles?|"
    r"amendments?|court ruling|legal basis|responsibilit\w*|powers?|"
    r"authority|authorities|undang[\s-]undang|peraturan|pasal|putusan|"
    r"wewenang|kewajiban|tugas|dasar\s+hukum|landasan\s+hukum|"
    r"ketentuan\s+hukum|perundangan|akta|bidang kuasa)\b", re.I)
LEGAL_TEXT = re.compile(
    r"\b(?:law no\.?|act \d|article \d|regulation no\.?|"
    r"undang[\s-]undang|pasal\s*\d+[a-z]?|peraturan|akta\s+\w|"
    r"ordinance|putusan)\b", re.I)
# A law title or generic mention of "peraturan" is not the enacted
# provision itself. Article-level claims need actual readable provisions.
LAW_SECTION_TEXT = re.compile(
    r"\b(?:pasal|article|section)\s*(?:\d+[a-z]?|[ivxlcdm]+)\b|§\s*\d+", re.I)
# Narrow allowlist of primary government publication or legislative hosts.
PRIMARY_HOST = re.compile(
    r"(?:^|\.)(?:peraturan\.bpk\.go\.id|jdih\.bawaslu\.go\.id|"
    r"mkri\.id|jdih\.kpu\.go\.id|gov\.my|gov\.hk|legco\.gov\.hk|"
    r"legislation\.gov\.uk|gov\.uk|congress\.gov|govinfo\.gov|"
    r"ecfr\.gov|eur-lex\.europa\.eu)$", re.I)
PRIMARY_PATH = re.compile(r"/(?:jdih|peraturan|undang-undang|legal|legislation|law|statute|ordinance)/", re.I)



# Do not launch a general statutory-duties rescue for a question that only
# uses "responsibilities" to ask about the operations of a different body.
# Exact legal provisions remain an independently requested evidence type.
EXPLICIT_LEGAL_REFERENCE = re.compile(
    r"\b(?:laws?|legal|legislation|statut\w*|regulations?|articles?|"
    r"amendments?|court rulings?|legal basis|undang[\s-]undang|"
    r"peraturan|pasal|putusan|dasar\s+hukum|landasan\s+hukum|"
    r"ketentuan\s+hukum|perundangan|akta|bidang kuasa)\b", re.I,
)
# Geography/inventory requirements apply to any subject, not only Bawaslu:
# locations cannot be answered by a general institution profile.
GEOGRAPHIC_INVENTORY_ASK = re.compile(
    r"\b(?:which|what|where|list|identify|name|sebutkan|senaraikan|"
    r"di\s+mana|mana\s+saja)\b.{0,140}"
    r"\b(?:countries|cities|locations|branches|offices|regions|"
    r"negara|kota|lokasi|kantor|pejabat|cabang|wilayah)\b",
    re.I,
)

def eligible(source):
    return (isinstance(source, dict)
            and str(source.get("type", "")).startswith("PUBLIC_")
            and source.get("read_status") == "READ"
            and isinstance(source.get("excerpt"), str)
            and bool(source["excerpt"].strip()))


def compared_countries(question):
    """Explicitly named comparison only; does not infer nationality from context."""
    if not COMPARISON.search(question or ""):
        return []
    found = []
    for country, patterns in COUNTRY_TERMS.items():
        # Only literal country names in the QUESTION; do not infer from
        # institutional abbreviations that might be mentioned as examples.
        check = patterns[0]
        if re.search(check, question, re.I):
            found.append(country)
    return found if len(found) >= 2 else []


def country_coverage(question, sources):
    countries = compared_countries(question)
    covered = []
    missing = []
    for country in countries:
        patterns = COUNTRY_TERMS[country]
        if any(eligible(s) and any(re.search(p, (
                str(s.get("title") or "") + " " + str(s.get("excerpt") or "")), re.I)
                for p in patterns) for s in sources):
            covered.append(country)
        else:
            missing.append(country)
    return {"requested": countries, "read_evidence": covered,
            "missing_read_evidence": missing}


def is_legal_request(question):
    return bool(LEGAL.search(question or ""))


def primary_legal_evidence(sources):
    for source in sources:
        if not eligible(source):
            continue
        try:
            host = (urlsplit(source.get("resolved_url") or source.get("url") or "")
                    .hostname or "").lower()
            path = (urlsplit(source.get("resolved_url") or source.get("url") or "")
                    .path or "")
        except ValueError:
            continue
        title = str(source.get("title") or "")
        excerpt = str(source.get("excerpt") or "")
        if (PRIMARY_HOST.search(host)
                or (host.endswith(".go.id") and PRIMARY_PATH.search(path))):
            # Require an actual readable provision in the page excerpt.
            # A metadata page entitled "Law No. 7/2017" is NOT a
            # verified source for an individual article.
            if LEGAL_TEXT.search(title + " " + excerpt) and LAW_SECTION_TEXT.search(excerpt):
                return True
    return False


def gaps_to_research(question, sources):
    """Return limited public retrieval targets, not statements of legal truth."""
    missing = country_coverage(question, sources)["missing_read_evidence"]
    gaps = []
    for country in missing[:3]:
        if country == "Hong Kong":
            terms = ("Hong Kong Electoral Affairs Commission ICAC official "
                     "election social media advertisement ordinance guidance")
        elif country == "Malaysia":
            terms = ("Malaysia SPR MCMC official election social media "
                     "campaign law regulatory guidance")
        elif country == "Indonesia":
            terms = ("Indonesia Bawaslu KPU official election social media "
                     "monitoring regulations")
        else:
            terms = country + " official election oversight social media monitoring regulation"
        gaps.append(terms)
    from .legal import is_duties_question
    statute_or_central_duties = (
        bool(EXPLICIT_LEGAL_REFERENCE.search(question or ""))
        or is_duties_question(question))
    if statute_or_central_duties and not primary_legal_evidence(sources):
        from .procedure import is_process_question
        if (is_process_question(question)
                and re.search(r"\bpemilu\b", question, re.I)
                and not re.search(r"\bpilkada\b|\bpemilihan\s+kepala\s+daerah\b",
                                  question, re.I)):
            # Legal *procedure* requires the controlling regulation, not
            # generic Bawaslu duties or a press-release simulation.
            gaps.append("Perbawaslu Nomor 7 Tahun 2022 Pasal 15 kajian awal "
                        "Pasal 16 rapat pleno hasil kajian awal "
                        "Pasal 17 registrasi teks peraturan resmi JDIH Bawaslu BPK")
        elif is_duties_question(question):
            gaps.append("Official Indonesian election law UU 7 2017 amended UU 7 2023 "
                        "Bawaslu duties powers obligations Articles 93 94 95 96 JDIH BPK")
        else:
            # Preserve the actual legal subject instead of substituting
            # unrelated generic Bawaslu duties for a scoped institution.
            gaps.append("Official primary legal text and exact provisions "
                        "relevant to: " + str(question or "")[:230])
    # A general duties question also needs readable authoritative descriptions.
    # A law's metadata page does not satisfy this separate requirement.
    if is_duties_question(question):
        from .legal import has_official_duties
        if not has_official_duties(sources):
            gaps.append("Bawaslu official Tugas Wewenang dan Kewajiban "
                        "pengawasan pelanggaran sengketa pemilu "
                        "site:bawaslu.go.id/id/profil/tugas-wewenang-dan-kewajiban")
    if GEOGRAPHIC_INVENTORY_ASK.search(question or ""):
        # One bounded additional evidence-search target. This does not
        # treat an office title or unsupported location as an actual fact.
        gaps.append("Official dated source listing the exact named geographic "
                    "locations, jurisdictions or operating offices relevant "
                    "to this request: " + str(question or "")[:210])
    return gaps[:4]
