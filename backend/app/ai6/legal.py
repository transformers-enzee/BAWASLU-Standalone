"""AI6 official-source legal duties coverage and conservative answer recovery.

This module does not assert statutes from model memory. It uses only actually
READ official source passages; it never treats a discovered URL or title as
proof of a power. It intentionally does not modify AI5, DANIA, or shared WWW.
"""
import re
from urllib.parse import urlsplit

from app.ai5 import engine

RESPONSIBILITIES = re.compile(
    r"\b(?:responsibilit(?:y|ies)|duties|powers|obligations|mandate|"
    r"tugas|wewenang|kewajiban)\b", re.I)
BAWASLU = re.compile(r"\bbawaslu\b", re.I)
CUE = re.compile(
    r"\b(?:bawaslu\s+(?:bertugas|berwenang|berkewajiban)|"
    r"tugas,?\s+wewenang,?\s+(?:dan\s+)?kewajiban|"
    r"pasal\s*(?:93|94|95|96)|"
    r"pencegahan\s+dan\s+penindakan)\b", re.I)
FOCUS = re.compile(
    r"\b(?:bawaslu\s+(?:bertugas|berwenang|berkewajiban)|"
    r"pasal\s*(?:93|94|95|96)|"
    r"menyusun\s+standar|melakukan\s+pencegahan|"
    r"mengawasi\s+(?:persiapan|pelaksanaan|netralitas)|"
    r"menerima,?\s+memeriksa|memediasi|mengadjudikasi|"
    r"bersikap\s+adil)\b", re.I)


def is_duties_question(question):
    return bool(BAWASLU.search(question or "") and
                RESPONSIBILITIES.search(question or ""))


def _read_official(source):
    if not isinstance(source, dict) or source.get("read_status") != "READ":
        return False
    if source.get("type") != "PUBLIC_OFFICIAL" or not str(source.get("excerpt") or "").strip():
        return False
    try:
        url = urlsplit(str(source.get("resolved_url") or source.get("url") or ""))
        host = (url.hostname or "").lower()
        if url.scheme != "https":
            return False
        return (host == "bawaslu.go.id" or host.endswith(".bawaslu.go.id")
                or host == "peraturan.bpk.go.id")
    except ValueError:
        return False


def has_official_duties(sources):
    """Require meaningful duty content, not a page merely naming Pasal 93."""
    for source in sources:
        if not _read_official(source):
            continue
        content = " ".join(str(source.get("excerpt") or "").split())
        if CUE.search(content) and sum(
                bool(re.search(pattern, content, re.I))
                for pattern, _ in DUTIES) >= 2:
            return True
    return False


def _focused_excerpt(original, limit=3900):
    """Select only excerpts actually present in a READ page.

    Article headings and duty/authority/obligation passages may occur after
    the general introduction. The original page is not modified.
    """
    original = str(original or "")
    if len(original) <= limit:
        return original
    # Reserve coverage of duties, powers and obligations before adding
    # extra hits, so a long source does not hide late statutory sections.
    starts = [0]
    for needle in ("Bawaslu bertugas", "Bawaslu berwenang",
                   "Bawaslu berkewajiban", "Pasal 93", "Pasal 94",
                   "Pasal 95", "Pasal 96"):
        match = re.search(re.escape(needle), original, re.I)
        if match:
            pos = max(0, match.start() - 80)
            if all(abs(pos - prior) >= 260 for prior in starts):
                starts.append(pos)
    for match in list(FOCUS.finditer(original))[:28]:
        pos = max(0, match.start() - 80)
        if all(abs(pos - prior) >= 260 for prior in starts):
            starts.append(pos)
    result = []
    size = 0
    for pos in starts:
        piece = original[pos:pos + 590]
        addition = piece if not result else " […] " + piece
        if size + len(addition) > limit:
            continue
        result.append(addition)
        size += len(addition)
    return "".join(result)[:limit]


def enrich_model_packet(cfg, sources, packet):
    """Send stronger exact public evidence to AI6 on Bawaslu duties questions."""
    if not is_duties_question(cfg.get("question")):
        return packet
    by_id = {s.get("id"): s for s in sources if _read_official(s)}
    enhanced = []
    for row in packet:
        src = by_id.get(row.get("id"))
        if src is not None and row.get("eligible"):
            enhanced.append({
                **row,
                "excerpt": _focused_excerpt(src.get("excerpt")),
                "source_role": "read_official_duties_or_statute_not_automatically_current",
            })
        else:
            enhanced.append(row)
    return enhanced


# Each phrase has a stable English explanation; never emit a claim unless a
# concrete, readable official source directly contains the requisite signal.
DUTIES = (
    (r"menyusun\s+standar.{0,100}pengawasan",
     "Set standards for election supervision across supervisory levels."),
    (r"mengawasi\s+(?:persiapan|pelaksanaan\s+tahapan|tahapan)",
     "Monitor election preparation and the stages of election administration."),
    (r"pencegahan\s+dan\s+penindakan.{0,80}pelanggaran|"
     r"melakukan\s+pencegahan\s+dan\s+penindakan",
     "Prevent and address alleged election violations."),
    (r"menerima.{0,90}(?:laporan|dugaan\s+pelanggaran)|"
     r"mengkaji\s+dugaan\s+pelanggaran",
     "Receive or examine reports and allegations of election violations."),
    (r"memediasi|mengadjudikasi|mediasi\s+antar",
     "Handle election-process disputes through mediation or adjudication."),
    (r"mengawasi\s+netralitas|netralitas\s+aparatur\s+sipil",
     "Monitor neutrality requirements involving relevant public institutions."),
    (r"mencegah.{0,70}politik\s+uang|"
     r"memutus\s+pelanggaran\s+politik\s+uang",
     "Supervise and address prohibited vote-buying or money-politics activity."),
    (r"kode\s+etik.{0,110}dkpp|"
     r"tindak\s+pidana\s+pemilu.{0,90}gakkumdu",
     "Refer suspected ethics violations or election crimes to the competent bodies."),
    (r"bersikap\s+adil|"
     r"melaporkan\s+hasil\s+pengawasan|"
     r"menyampaikan\s+laporan\s+hasil\s+pengawasan",
     "Perform supervisory duties fairly and meet reporting obligations."),
)


def read_source_outline(question, sources, language):
    """Return a useful source-bound duties overview when LLM drafts fail.

    Not a declaration of the law's currently consolidated wording: amendment
    verification still requires readable enacted text. Preserve precise IDs.
    """
    if not is_duties_question(question):
        return None
    candidates = []
    for row in sources:
        if not _read_official(row):
            continue
        sid = str(row.get("id") or "")
        content = str(row.get("excerpt") or "")
        title = str(row.get("title") or "")
        if (not engine.SOURCE_TAG.fullmatch("[[" + sid + "]]")
                or not BAWASLU.search(title + " " + content)
                or not CUE.search(content)):
            continue
        candidates.append(row)
    if not candidates:
        return None
    statements = []
    ids = []
    for pattern, statement in DUTIES:
        for source in candidates:
            if re.search(pattern, re.sub(r"\s+", " ",
                                        str(source.get("excerpt") or "")), re.I):
                sid = source["id"]
                statements.append(f"- {statement} [[{sid}]]")
                if sid not in ids:
                    ids.append(sid)
                break
    if len(statements) < 2:
        return None
    if language == "Indonesian":
        # No incomplete machine translation of a legal summary: give source
        # words only on English-speaking tests; otherwise use safe fallback.
        return None
    if language == "Malay":
        return None
    intro = (
        "Based on the **official Bawaslu materials actually retrieved**, "
        "its documented election-supervision responsibilities include:"
    )
    caution = (
        "**Legal-scope note:** This is an overview grounded in the readable "
        "official passages, not an independent confirmation that every "
        "provision remains unchanged after subsequent amendments. "
        "Exact article numbers or changes should be checked against the "
        "applicable enacted legal text before formal reliance."
    )
    return {
        "title": "Bawaslu's responsibilities under Indonesian election law — source-based overview",
        "body": intro + "\n\n" + "\n".join(statements) + "\n\n" + caution,
        "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [],
        "source_ids": ids,
        "human_review_required": True,
        "actions_executed": False,
    }
