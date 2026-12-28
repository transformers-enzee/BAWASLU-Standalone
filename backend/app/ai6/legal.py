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
# The existence of BAWASLU in a question does not mean its central duties
# are the subject. "What are THEIR responsibilities?" may refer instead to
# overseas offices, staff, contractors, committees, or another body.
# Recognize the institution as the GRAMMATICAL DUTY SUBJECT, rather than
# matching two unrelated words anywhere in a complex question.
DIRECT_DUTIES_SUBJECT = re.compile(
    r"\bbawaslu(?:['’]s)?\s+(?:(?:main|primary|general|legal|official)\s+){0,2}"
    r"(?:responsibilit(?:y|ies)|duties|powers|obligations|mandate)\b"
    r"|"
    r"\b(?:responsibilit(?:y|ies)|duties|powers|obligations|mandate)"
    r"\s+(?:of|for)\s+(?:the\s+)?bawaslu\b"
    r"(?=\s*(?:$|[?.!,;:]|under\b|in\b|for\b|when\b|with\b|"
    r"regarding\b|according\b|related\b|during\b))"
    r"|"
    r"\b(?:responsibilit(?:y|ies)|duties|powers|obligations)"
    r"\s+(?:does|do|has|have)\s+bawaslu\b"
    r"|"
    r"\b(?:tugas|wewenang|kewajiban)"
    r"(?:\s+(?:dan|serta)\s+(?:tugas|wewenang|kewajiban))*"
    r"\s+(?:utama\s+)?(?:dari\s+)?bawaslu\b"
    r"|"
    r"\bbawaslu\s+(?:memiliki|mempunyai|menjalankan|melaksanakan)"
    r"\s+(?:tugas|wewenang|kewajiban)\b",
    re.I,
)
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
    """Only central Bawaslu duty requests, not a related body's duties.

    A scoped or compound question that merely mentions Bawaslu must retain
    its actual subject, locations and user-requested distinctions.
    """
    question = str(question or "")
    return bool(BAWASLU.search(question)
                and RESPONSIBILITIES.search(question)
                and DIRECT_DUTIES_SUBJECT.search(question))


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


# Editorial expansion is intentionally separate from legally asserted duties.
# Each entry is emitted only when the READ official passage matched its DUTIES
# signal. Explanatory "can/could" statements are guidance, not a statement
# that Bawaslu has implemented a particular method or adjudicated a case.
DUTY_EXPLANATIONS = {
    "Set standards for election supervision across supervisory levels.": (
        "Supervision and prevention",
        "A shared standard helps supervisors at different levels assess "
        "similar situations with consistent methods and records. The "
        "responsibility concerns how oversight is organised; by itself "
        "it does not prove that any particular reported incident violated a rule."),
    "Monitor election preparation and the stages of election administration.": (
        "Supervision and prevention",
        "Election oversight extends beyond voting day. To evaluate a "
        "specific report, an officer should first identify the election "
        "stage and the conduct under review, then compare it with the "
        "requirements applicable to that stage."),
    "Prevent and address alleged election violations.": (
        "Supervision and prevention",
        "Prevention and responding to allegations are different functions. "
        "An early warning may prompt education, monitoring or further "
        "checks, whereas a suspected violation requires scrutiny of "
        "evidence and the relevant legal elements before an official conclusion."),
    "Receive or examine reports and allegations of election violations.": (
        "Reports, disputes and referrals",
        "Reports provide leads for supervisory examination, not automatic "
        "findings of wrongdoing. A useful assessment separates what was "
        "alleged from the supporting facts, the people involved and any "
        "determination made by an authorised body."),
    "Handle election-process disputes through mediation or adjudication.": (
        "Reports, disputes and referrals",
        "Election-process disputes require a suitable dispute-resolution "
        "route under the rules that apply to the case. Mediation and "
        "adjudication should not be conflated with a criminal conviction "
        "or treated as the answer to every election-related complaint."),
    "Monitor neutrality requirements involving relevant public institutions.": (
        "Supervision and prevention",
        "A neutrality concern must be assessed in its institutional and "
        "electoral context. The existence of political discussion alone "
        "cannot establish that a person or institution breached a "
        "neutrality obligation."),
    "Supervise and address prohibited vote-buying or money-politics activity.": (
        "Reports, disputes and referrals",
        "Potential inducements need evidence about the conduct and its "
        "election-related purpose. A flagged transaction or public "
        "allegation is only a lead for review, not a completed finding."),
    "Refer suspected ethics violations or election crimes to the competent bodies.": (
        "Reports, disputes and referrals",
        "Different alleged breaches can require different competent "
        "institutions. A referral transfers information for the appropriate "
        "process; it should not be described as Bawaslu deciding every "
        "criminal or ethics case itself."),
    "Perform supervisory duties fairly and meet reporting obligations.": (
        "Institutional accountability",
        "Fair treatment and clear supervisory records matter alongside "
        "case detection. Recording what evidence was considered, what "
        "decision followed and its rationale can make later review more "
        "transparent and consistent."),
}

ILLUSTRATIONS = {
    "Supervision and prevention": (
        "**Illustrative example (not a reported case):** If an online "
        "campaign message raises concern, supervisors could identify "
        "the relevant election stage and check its context before "
        "considering a warning or formal review. The example does "
        "not itself establish an election violation."),
    "Reports, disputes and referrals": (
        "**Illustrative example (not a reported case):** If citizens "
        "report a suspected inducement or irregular campaign activity, "
        "the initial report should be separated from any later "
        "verified finding, and the applicable handling route should "
        "be determined by the authorised institution."),
    "Institutional accountability": (
        "**Illustrative example (not a reported case):** A review "
        "record could state when a report arrived, what evidence was "
        "available and why the case was referred or closed."),
}

DUTY_GROUP_ORDER = (
    "Supervision and prevention",
    "Reports, disputes and referrals",
    "Institutional accountability",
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
    evidence = []
    ids = []
    for pattern, statement in DUTIES:
        for source in candidates:
            if re.search(pattern, re.sub(r"\s+", " ",
                                        str(source.get("excerpt") or "")), re.I):
                sid = source["id"]
                evidence.append((statement, sid))
                if sid not in ids:
                    ids.append(sid)
                break
    if len(evidence) < 2:
        return None
    if language in ("Indonesian", "Malay"):
        # Use the existing language-safe fallback rather than emitting an
        # untranslated English legal overview.
        return None

    intro = (
        "Bawaslu's role is broader than observing voting day. Based on "
        "**official Bawaslu passages that this research actually read**, "
        "the responsibilities below concern supervision, preventing and "
        "examining alleged violations, dispute-related procedures and "
        "accountable institutional conduct. Each responsibility is "
        "separately cited. The explanatory groups are for readability; "
        "they do not replace the statute's formal distinction between "
        "duties, legal powers and obligations."
    )
    parts = [intro]
    for group in DUTY_GROUP_ORDER:
        items = [(statement, sid) for statement, sid in evidence
                 if DUTY_EXPLANATIONS[statement][0] == group]
        if not items:
            continue
        parts.append("### " + group)
        for statement, sid in items:
            explanation = DUTY_EXPLANATIONS[statement][1]
            parts.append(
                "**" + statement + "** " + explanation + " [[" + sid + "]]"
            )
        parts.append(ILLUSTRATIONS[group])
    parts.append(
        "**What this means in practice:** The cited material describes "
        "different responsibilities, but a public report, an internal "
        "alert and a legally established violation are not interchangeable. "
        "Supervisors should distinguish proposed preventive measures "
        "from actions authorised for the particular case."
    )
    parts.append(
        "**Legal-scope note:** This explanation is limited to the "
        "readable official source passages, not an independently "
        "verified consolidation of Indonesian election legislation. "
        "It does not establish that every provision is unchanged after "
        "amendments. Exact legal articles, changes and procedures "
        "require checking the applicable enacted texts before formal "
        "reliance."
    )
    return {
        "title": "Bawaslu's election oversight responsibilities — explained from official sources",
        "body": "\n\n".join(parts),
        "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [],
        "source_ids": ids,
        "human_review_required": True,
        "actions_executed": False,
    }
