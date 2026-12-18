"""Initial read-only executive briefing themes, grounded in eligible original text.

Phrase matches indicate subject matter only, not claims, current incidents,
public opinion, independent corroboration, or risk. No external calls.
"""
import re
from functools import lru_cache

OPERATIONS = {
    "voter_data": r"daftar pemilih|data pemilih|pemutakhiran data pemilih|voter registration|voter roll|\bdpt\b",
    "money_politics": r"politik uang|serangan fajar|money politics|vote buying",
    "official_neutrality": r"netralitas (?:asn|tni|polri|aparatur|kepala desa)|asn tidak netral|official neutrality|civil servant neutrality",
    "campaign_rules": r"jadwal kampanye|masa tenang|alat peraga kampanye|dana kampanye|campaign rules|campaign finance",
    "voting_counting": r"pemungutan suara|penghitungan suara|rekapitulasi suara|vote counting|vote tally|polling station",
    "election_information": r"informasi pemilu|informasi pemilihan|pendidikan pemilih|voter information|election information",
    "electoral_oversight": r"pengawasan pemilu|pengawasan pemilihan|pelanggaran pemilu|pelanggaran pemilihan|election oversight|electoral violation",
}
REPUTATION = {
    "complaint_access": r"cara melapor|prosedur pelaporan|mekanisme pelaporan|pengaduan masyarakat|complaint procedure|submit a complaint|complaint access",
    "complaint_followup": r"tindak lanjut laporan|status laporan|perkembangan laporan|penanganan laporan|complaint status|complaint follow.up",
    "public_information": r"akses informasi|keterbukaan informasi|permintaan informasi|public information|information access",
    "service_response": r"pelayanan publik|respons petugas|pelayanan bawaslu|public service|service responsiveness",
    "institutional_accountability": r"akuntabilitas bawaslu|transparansi bawaslu|kinerja bawaslu|independensi bawaslu|netralitas bawaslu|bawaslu accountability|bawaslu performance",
}
BASIS = {
    "MONEY_POLITICS":"money_politics",
    "ASN_NEUTRALITY_VIOLATION":"official_neutrality",
    "TNI_POLRI_NEUTRALITY_VIOLATION":"official_neutrality",
    "VILLAGE_OFFICIAL_NEUTRALITY_VIOLATION":"official_neutrality",
    "CAMPAIGN_FINANCING_VIOLATIONS":"campaign_rules",
    "CAMPAIGN_OUTSIDE_SCHEDULE":"campaign_rules",
    "QUIET_PERIOD_CAMPAIGNING":"campaign_rules",
    "PROHIBITED_CAMPAIGN_LOCATION":"campaign_rules",
    "CAMPAIGN_MATERIAL_VIOLATIONS":"campaign_rules",
    "VOTE_COUNTING_RESULT_MANIPULATION":"voting_counting",
    "VOTER_REGISTRATION_VOTING_IRREGULARITIES":"voter_data",
}
PATTERNS = {view: {k: re.compile(r"(?<!\w)(?:"+p+r")(?!\w)", re.I)
                   for k,p in patterns.items()}
            for view,patterns in (("operations",OPERATIONS),("reputation",REPUTATION))}

def _source_theme_matches(view, body):
    return tuple((key, match) for key, pattern in PATTERNS[view].items()
                 if (match := pattern.search(body)))


_cached_source_themes = lru_cache(maxsize=512)(_source_theme_matches)


def source_theme_matches(view, text):
    """Cache only exact, bounded source-phrase matches, never officer decisions."""
    body = str(text or "")[:50000]
    if len(body) <= 8192:
        return _cached_source_themes(view, body)
    return _source_theme_matches(view, body)


def empty_briefing():
    return {"method":"SOURCE_PHRASE_AND_OFFICER_BASIS_V1","matched_records":0,
            "unmatched_records":0,"no_text_records":0,"undated_records":0,"themes":{}}

def record_themes(view, text, record):
    body = str(text or "")[:50000]
    # An officer's effective potential-violation classification takes precedence
    # over text for the Operations focus. Unmapped bases are left explicit.
    if view == "operations" and record.get("reviewed") and record.get("violation_assessment") == "POTENTIAL_VIOLATION":
        return [BASIS[record["correction_basis"]]] if record.get("correction_basis") in BASIS else ["other_officer_basis"]
    return [key for key, _ in source_theme_matches(view,body)]

def add_briefing_record(briefing, view, text, record, case_key):
    themes = record_themes(view,text,record)
    briefing["matched_records" if themes else "unmatched_records"] += 1
    if not str(text or "").strip():
        briefing["no_text_records"] += 1
    if not record.get("date"):
        briefing["undated_records"] += 1
    for key in themes:
        row = briefing["themes"].setdefault(key,{"key":key,"records":0,"reviewed":0,"evidence_refs":[]})
        row["records"] += 1
        row["reviewed"] += int(bool(record.get("reviewed")))
        if len(row["evidence_refs"]) < 3:
            row["evidence_refs"].append(case_key)

def finish_briefing(briefing):
    return {**briefing,"themes":sorted(briefing["themes"].values(),
        key=lambda row:(-row["records"],row["key"]))}
