"""AI6-only complete QA04 evidence and coverage guard.

Only extract enacted articles from an independently fetched allowlisted official
Perbawaslu 7/2022 PDF. Never convert a search snippet or a citation ID alone
into proof; do not modify AI5, DANIA, or the QA04B two-plenary contract.
"""
import re

from . import law_sources, plenary_recovery
from .procedure import is_process_question

HANDLING_ID = "WEB-AI6-PERBAWASLU-7-2022-ARTICLES-26-30"
DISPOSITION_ID = "WEB-AI6-PERBAWASLU-7-2022-ARTICLES-43-47"
HANDLING_TYPE = "PDF_VERIFIED_REPORT_HANDLING_ARTICLES"
DISPOSITION_TYPE = "PDF_VERIFIED_REPORT_DISPOSITION_ARTICLES"
VALID_TYPES = {HANDLING_ID: HANDLING_TYPE, DISPOSITION_ID: DISPOSITION_TYPE}
_BASIS = "LIVE_PRIMARY_PDF_PROVISION_READ"
_REQUIRED = {
    HANDLING_ID: {
        26: (r"\b7\s*\(tujuh\)\s*Hari\b", r"\b14\s*\(empat\s+belas\)\s*Hari\b",
             r"diregistrasi"),
        27: (r"kajian", r"klarifikasi"),
        28: (r"Pelapor", r"Terlapor", r"tatap\s+muka|daring"),
        29: (r"undangan", r"klarifikasi"),
        30: (r"klarifikasi",),
    },
    DISPOSITION_ID: {
        43: (r"pemberkasan", r"Temuan\s+atau\s+Laporan"),
        44: (r"Kode\s+Etik", r"DKPP"),
        45: (r"Kode\s+Etik", r"sanksi"),
        46: (r"Administratif\s+Pemilu", r"KPU"),
        47: (r"Tindak\s+Pidana\s+Pemilu", r"Gakkumdu"),
    },
}
# Only source sections 26-30, 36-37, 43-49 from the actual text
# qualify; this is not an open-ended jurisdiction classifier.
def wants_full_report_process(question):
    q = str(question or "")
    return bool(
        is_process_question(q)
        and re.search(r"\blaporan\b", q, re.I)
        and re.search(r"\bpemilu\b", q, re.I)
        and re.search(r"\b(?:tahap|alur|proses|dari|hingga|sampai)\b", q, re.I)
        and re.search(r"tindak\s+lanjut|penanganan", q, re.I)
        and not re.search(r"\b(?:pilkada|pemilihan\s+kepala\s+daerah)\b", q, re.I)
    )


def _article_matches(pages, articles):
    matches = {
        n: re.search(r"(?im)^[ \t]*Pasal[ \t]+" + str(n) + r"[ \t]*$", pages)
        for n in articles
    }
    if any(v is None for v in matches.values()):
        return None
    ordered = list(articles)
    if any(matches[a].start() >= matches[b].start()
           for a, b in zip(ordered, ordered[1:])):
        return None
    return matches


def _extract_groups(identity, pages):
    identity = " ".join(str(identity or "").split())
    if not (
        re.search(r"NOMOR\s+7\s+TAHUN\s+2022", identity, re.I)
        and re.search(r"PENANGANAN\s+TEMUAN\s+DAN\s+LAPORAN\s+PELANGGARAN",
                      identity, re.I)
    ):
        return None
    pages = str(pages or "")
    results = {}
    for sid, articles in _REQUIRED.items():
        numbers = list(articles)
        closing = 31 if sid == HANDLING_ID else 48
        matches = _article_matches(pages, (*numbers, closing))
        if matches is None:
            return None
        excerpts = []
        for n, next_n in zip(numbers, (*numbers[1:], closing)):
            body = " ".join(pages[matches[n].end():matches[next_n].start()].split())
            if not (body and all(re.search(p, body, re.I)
                                 for p in articles[n])):
                return None
            excerpts.append("Pasal " + str(n) + "\n" + body)
        excerpt = "\n\n".join(excerpts)
        if len(excerpt) > 17500:
            return None
        results[sid] = excerpt
    return results


def _source(source_url, sid, title, excerpt):
    return {
        "id": sid,
        "url": source_url, "resolved_url": source_url,
        "title": title, "read_status": "READ", "type": "PUBLIC_OFFICIAL",
        "basis": _BASIS, "document_type": VALID_TYPES[sid],
        "excerpt": excerpt, "published_at": "", "updated_at": "",
        "section": "Verified enacted Perbawaslu 7/2022 provisions",
        "reason": "Article headings and enacted clauses independently extracted",
    }


def read_extended_report_law():
    """Return all three later-law sources or nothing; use one guarded PDF fetch.

    Nothing is admitted if the PDF identity, handling, disposition, or plenary
    text is incomplete. No synthetic text is ever treated as a READ document.
    """
    for url in law_sources.PRIMARY_PDF_URLS:
        raw = law_sources._fetch_pdf_bytes(url)
        if raw is None:
            continue
        pages = law_sources._pdf_followup_page_text(raw)
        if not pages:
            continue
        groups = _extract_groups(*pages)
        later = law_sources._extract_verified_followup_articles(*pages)
        if groups is None or later is None:
            continue
        late = {
            "id": law_sources.FOLLOWUP_SOURCE_ID,
            "url": url, "resolved_url": url,
            "title": "Perbawaslu Nomor 7 Tahun 2022 — Pasal 36, 37, 48, 49",
            "read_status": "READ", "type": "PUBLIC_OFFICIAL",
            "basis": _BASIS,
            "document_type": "PDF_VERIFIED_PLENARY_ARTICLE_PAGES",
            "excerpt": later,
            "section": "Pasal 36-37, 48-49: pleno, klasifikasi, penghentian",
            "reason": "Actual primary law passages validated against article headings",
        }
        return [
            _source(url, HANDLING_ID,
                    "Perbawaslu 7/2022 Pasal 26–30: kajian dan klarifikasi",
                    groups[HANDLING_ID]),
            late,
            _source(url, DISPOSITION_ID,
                    "Perbawaslu 7/2022 Pasal 43–47: tindak lanjut menurut jenis",
                    groups[DISPOSITION_ID]),
        ]
    return []


def verified_full_sources(sources):
    """Require all four separate REAL primary article groups."""
    early = plenary_recovery.verified_early_source(sources)
    later = plenary_recovery.verified_later_source(sources)
    if not early or not later:
        return None
    selected = {early["id"]: early, later["id"]: later}
    for sid, typ in VALID_TYPES.items():
        matches = [
            s for s in sources if isinstance(s, dict)
            and s.get("id") == sid
            and s.get("type") == "PUBLIC_OFFICIAL"
            and s.get("read_status") == "READ"
            and s.get("basis") == _BASIS
            and s.get("document_type") == typ
            and (s.get("resolved_url") or s.get("url"))
               in law_sources.PRIMARY_PDF_URLS
        ]
        if len(matches) != 1:
            return None
        source = matches[0]
        passage = str(source.get("excerpt") or "")
        articles = _REQUIRED[sid]
        for n, next_n in zip(
                articles, (*list(articles)[1:],
                           31 if sid == HANDLING_ID else 48)):
            h = re.search(r"(?im)^Pasal\s+" + str(n) + r"\s*$", passage)
            stop = re.search(r"(?im)^Pasal\s+" + str(next_n) + r"\s*$",
                             passage)
            if h is None or (stop and stop.start() <= h.end()):
                return None
            part = passage[h.end():stop.start()] if stop else passage[h.end():]
            if not all(re.search(p, part, re.I) for p in articles[n]):
                return None
        selected[sid] = source
    return selected


def missing_coverage(answer, sources, question):
    """Stop accepting source-verified but incomplete QA04 output as complete."""
    if not wants_full_report_process(question) or not verified_full_sources(sources):
        return []
    text = str((answer or {}).get("body") or "")
    main = re.split(
        r"(?im)^#{1,6}\s+(?:contoh|ilustrasi|example|case study)\b",
        text, maxsplit=1)[0].lower()
    missing = []
    requirements = (
        ("handling_deadline", r"pasal\s*26|7\s*\(?tujuh\)?\s*hari"),
        ("additional_information", r"14\s*\(?empat\s+belas\)?\s*hari"),
        ("substantive_clarification", r"klarifikasi"),
        ("later_plenary", r"pasal\s*36|pleno.{0,80}kajian|kajian.{0,80}pleno"),
        ("ethical_route", r"kode\s+etik|dkpp"),
        ("administrative_route", r"administratif"),
        ("criminal_route", r"pidana|gakkumdu"),
        ("not_violation_outcome", r"bukan\s+pelanggaran|penghentian|dihentikan"),
        ("other_law_referral", r"peraturan\s+lain|instansi|lembaga\s+berwenang"),
    )
    for label, pattern in requirements:
        if re.search(pattern, main, re.I | re.S) is None:
            missing.append(label)
    for sid in (law_sources.SOURCE_ID, HANDLING_ID,
                law_sources.FOLLOWUP_SOURCE_ID, DISPOSITION_ID):
        if "[[" + sid + "]]" not in text:
            missing.append("missing_citation_" + sid)
    if re.search(r"\bTegal\b", text, re.I):
        # The reported Tegal record number includes /TM/ and is a Temuan
        # rather than a citizen's Laporan. Do not describe it as both.
        case = text[re.search(r"\bTegal\b", text, re.I).start():]
        if not re.search(r"\btemuan\b", case, re.I):
            missing.append("tegal_is_temuan_not_public_laporan")
    return missing


def case_entry_hint(sources):
    """A real official Tegal case with a /TM/ identifier is a Temuan."""
    for s in sources:
        if not isinstance(s, dict):
            continue
        excerpt = str(s.get("excerpt") or "")
        if (s.get("type") == "PUBLIC_OFFICIAL"
                and s.get("read_status") == "READ"
                and "tegalkab.bawaslu.go.id" in str(s.get("url") or "")
                and re.search(r"\bTegal\b", excerpt, re.I)
                and re.search(r"002/Reg/TM/PP/", excerpt, re.I)):
            return ("The verified Tegal example has registration /TM/ "
                    "(Temuan found by election supervisors), not a public "
                    "Laporan. Label the example Temuan explicitly and "
                    "do not generalize its outcome to all complaints.")
    return None
