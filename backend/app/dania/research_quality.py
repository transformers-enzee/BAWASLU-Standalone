"""Task-specific research and presentation guidance for DANIA.

This module neither asserts legal facts nor changes the imported AI-5 engine.
All claims are still constrained by separately read evidence.
"""
import re
from urllib.parse import urlsplit

_ELECTION=re.compile(r"\b(?:bawaslu|pemilu|pilkada|indonesian election|election.organiz)\b",re.I)
_LEGAL=re.compile(r"\b(?:laws?|legal|legislation|regulations?|statutes?|procedures?|procedural|jurisdiction|authority|authorities|investigation|referrals?|sanctions?|gakkumdu|dkpp|administrative election violations?|election crimes?|money politics|undang.undang|peraturan|perbawaslu|pasal|kewenangan|wewenang|tata cara|penanganan pelanggaran|sanksi|putusan|politik uang|pidana pemilu|kode etik|penyelesaian sengketa)\b",re.I)
_EMPIRICAL=re.compile(r"\b(?:statistics?|trends?|how many|counts?|number of cases|percentages?|latest news|recent news|berita terbaru|jumlah kasus|statistik|persentase|berapa banyak)\b",re.I)
_PRIORITY=re.compile(r"\b(?:prioriti[sz](?:e|ed|ing|ation|ations)|priorities|priority|prioritas|prioritaskan|diprioritaskan|paling mendesak|paling penting)\b",re.I)
_OFFICER=re.compile(r"\b(?:bawaslu|officers?|pengawas|petugas|berita|news|monitor(?:ing)?|pemantauan|diawasi|diamati|dipantau|tindak lanjut)\b",re.I)
_LEGAL_TEXT=re.compile(r"\b(?:pasal|ayat|bab|ketentuan|menetapkan|mengatur|undang.undang|peraturan|regulation|article|law|decree|putusan)\b",re.I)


def legal_primary_question(question):
    q=str(question or "")
    return bool(_ELECTION.search(q) and _LEGAL.search(q) and not _EMPIRICAL.search(q))


def legal_queries(question):
    """Search candidates, not citations. The existing HTTPS reader verifies them."""
    q=str(question or "").strip()[:175]
    rows=[
        ("Bawaslu primary procedural regulations",
         (q+" site:jdih.bawaslu.go.id peraturan Bawaslu tata cara penanganan pelanggaran administrasi kewenangan")[:480]),
        ("Indonesia primary election legislation",
         (q+" site:peraturan.bpk.go.id undang-undang pemilu ketentuan perubahan berlaku")[:480])]
    if re.search(r"\b(?:dkpp|ethic(?:s|al)?|etik|kode etik)\b",q,re.I):
        rows.append(("organizer ethics regulations",
                     (q+" DKPP peraturan kode etik tata beracara putusan site:dkpp.go.id")[:480]))
    elif re.search(r"\b(?:gakkumdu|pidana|criminal|prosecut|investigat)\b",q,re.I):
        rows.append(("election criminal procedure",
                     (q+" Gakkumdu peraturan bersama Bawaslu kepolisian kejaksaan penanganan tindak pidana")[:480]))
    return rows


def primary_legal_source(row):
    """Read substantive official JDIH text; does not certify current legal force."""
    if (not isinstance(row,dict) or row.get("read_status")!="READ"
            or row.get("duplicate_of") or row.get("type")!="PUBLIC_OFFICIAL"):
        return False
    host=(urlsplit(str(row.get("resolved_url") or row.get("url") or "")).hostname or "").lower()
    official_archive=(host in {"jdih.bawaslu.go.id","jdih.kpu.go.id",
                               "jdih.dkpp.go.id","jdih.setneg.go.id",
                               "peraturan.bpk.go.id"}
                      or host.startswith("jdih.") and host.endswith(".go.id"))
    excerpt=str(row.get("excerpt") or "")
    return bool(official_archive and len(excerpt)>=180 and _LEGAL_TEXT.search(excerpt))


def priority_question(question):
    q=str(question or "")
    return bool(_PRIORITY.search(q) and _OFFICER.search(q))


def presentation_guidance(cfg):
    if cfg.get("mode")!="GENERAL_RESEARCH":return ""
    return (
        "\nPreserve full analytical intelligence and evidence density while "
        "avoiding duplicated presentation. Answer directly, then retain all "
        "distinct reasons, sourced examples, material nuances, uncertainty, "
        "and operational implications requested. Use tables when comparing "
        "multiple dimensions materially helps; use prose to INTERPRET the "
        "table, not repeat its rows. Omit a table when it merely duplicates "
        "the explanation. Never impose a fixed word count, truncate complex "
        "answers, drop citations, remove exceptions or simplify away material "
        "analysis. State a shared source limitation concisely rather than "
        "repeating it after every paragraph."
    )


def legal_guidance(cfg,sources):
    if (cfg.get("mode")!="GENERAL_RESEARCH" or cfg.get("source_mode")!="WEB_ONLY"
            or not legal_primary_question(cfg.get("question",""))):
        return ""
    n=sum(primary_legal_source(s) for s in sources)
    return (
        "\nThis asks about Indonesian election law or procedures. Distinguish "
        "an institutional summary of Bawaslu functions from an actual statute, "
        "Perbawaslu, DKPP rule or Gakkumdu procedure. Use independently read "
        "primary legal text to verify an exact article, competent institution, "
        "filing deadline, legal procedure, amendment and current applicability. "
        "Never invent a provision number, deadline, penalty, effective date, "
        "or outcome. A duties page alone cannot establish detailed legal rules. "
        "If primary documents are missing, answer what the available evidence "
        "supports and identify the specific legal details that remain unverified. "
        f"Substantive legal archive pages currently read: {n}; "
        "being published in an archive alone does not prove a provision is in force."
    )


def priority_guidance(cfg):
    if cfg.get("mode")!="GENERAL_RESEARCH" or not priority_question(cfg.get("question","")):
        return ""
    return (
        "\nFor monitoring priorities, make the comparative judgment explicit "
        "using: (1) urgency/time sensitivity; (2) potential operational impact "
        "if the issue is substantiated; (3) relevance to the officer's actual "
        "jurisdiction and duties; (4) evidence confidence. For each proposed "
        "priority, give a cited source, a concise reason for its relative "
        "placement, and a non-conclusive monitoring check. Distinguish allegation, "
        "finding, final decision, training exercise and legislative proposal. "
        "A reform proposal is strategic, not an existing legal authority. "
        "Do not fabricate numerical risk scores, automatically adjudicate "
        "or profile citizens; leave legal judgments to authorized human review. "
        "If the officer's location/level is unknown, label the ranking provisional."
    )
