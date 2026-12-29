"""Deterministic ER/BR criterion proposals for the private V6 review surface.

The V6 calibration package authored only two of the twelve relevance criteria per post, so the
review page showed most slots as ``NOT_STATED``. That is not reviewable: a developer cannot
confirm or reject a criterion nobody proposed. This module proposes a state for **every**
criterion from the post's own words and the recorded pipeline reads - offline, with no provider
request and no invented evidence.

How a state is reached, in this order:

1. **An authored YES or NO** in the calibration package is kept as authored.
2. **YES from a quoted span.** The post contains a span the criterion's own registry definition
   covers, and that span travels with the proposal so the reviewer reads the same words the rule
   read. An authored ``UNDETERMINED`` does not hide a span the text actually supplies; the
   proposal says the authored slot was open and the text resolved it.
3. **YES from a recorded pipeline read.** When the deterministic assessment already proposed an
   R03 category from this post, its evidence span also supports the integrity criterion.
4. **NO only from a verified absence.** The institution criteria (BR01-BR06) are proposed ``NO``
   only when the post names no election body of any kind - supervisory or management - anywhere
   in its text. Every such NO carries that rule and a developer-judgment flag, because it is an
   inference from a complete read rather than a quoted span.
5. **UNDETERMINED for everything else.** A criterion the post does not discuss, in a post that
   does name an election body, stays explicitly unresolved with the evidence that would settle
   it. A missing cue is never treated as evidence that the subject is absent, and an electoral
   criterion is never proposed ``NO`` merely because this lexicon found no cue for it.

Nothing here sets ``HUMAN_CONFIRMED``, writes a reference, or touches the calibration package:
every proposal is ``PROPOSED_AI_ASSISTED`` review material.

``BAWASLU_V6_CRITERIA_PROPOSAL_20261229_1``.
"""
import re

CRITERIA_VERSION = "BAWASLU_V6_CRITERIA_PROPOSAL_20261229_1"

YES, NO, UNDETERMINED = "YES", "NO", "UNDETERMINED"
STATES = (YES, NO, UNDETERMINED)

AUTHORED = "AUTHORED_PROPOSAL"
TEXT = "DETERMINISTIC_TEXT_EVIDENCE"
PIPELINE = "PIPELINE_READ"
ABSENCE = "VERIFIED_ABSENCE"
UNRESOLVED = "UNRESOLVED"

PROPOSED = "PROPOSED_AI_ASSISTED"

# Cue patterns per criterion, drawn from that criterion's registry definition. A pattern is a
# lexical cue, never a judgement: a match proposes YES only because the matched span is shown to
# the reviewer beside it.
LEXICON = {
    "ER01": [r"pemilu", r"pilkada", r"pemilihan", r"pemungutan suara", r"pencoblosan",
             r"penghitungan suara", r"rekapitulasi", r"daftar pemilih", r"\bdpt\b", r"\bdps\b",
             r"surat suara", r"kotak suara", r"\btps\b", r"\bkpps\b", r"\bpps\b", r"\bppk\b",
             r"\bkpu\b", r"pendaftaran calon", r"pencalonan", r"verifikasi faktual",
             r"penetapan calon", r"pasangan calon", r"masa tenang", r"putaran kedua",
             r"ambang batas", r"\bcalon\b", r"\bkandidat\b", r"\belection\b", r"\belectoral\b",
             r"\bvoting\b", r"\bballot\b", r"polling station", r"\bvoter\b", r"\brecount\b",
             r"pilihan raya", r"pengundian", r"penyelenggaraan pemilu"],
    "ER02": [r"kampanye", r"berkampanye", r"rapat umum", r"konvoi", r"orasi", r"panggung",
             r"alat peraga kampanye", r"\bapk\b", r"baliho", r"spanduk", r"iklan kampanye",
             r"tim kampanye", r"relawan", r"blusukan", r"silaturahmi", r"deklarasi dukungan",
             r"kampanye hitam", r"\bcampaign\b", r"\brally\b", r"canvassing", r"\bkempen\b"],
    "ER03": [r"peraturan", r"\bpkpu\b", r"perbawaslu", r"uu pemilu", r"regulasi", r"aturan",
             r"sengketa", r"gugatan", r"bawaslu", r"\bdkpp\b", r"putusan", r"mahkamah konstitusi",
             r"\bmk\b", r"pengadilan", r"kode etik", r"etika penyelenggara", r"tata kelola",
             r"perundang-undangan", r"\bgovernance\b", r"\bregulation\b", r"\bruling\b",
             r"\bdispute\b", r"\btribunal\b"],
    "ER04": [r"pelanggaran", r"kecurangan", r"\bcurang\b", r"manipulasi", r"politik uang",
             r"uang politik", r"money politic", r"serangan fajar", r"netralitas", r"tidak netral",
             r"keberpihakan", r"intimidasi", r"penyalahgunaan", r"gratifikasi", r"\bsuap\b",
             r"\btekanan\b", r"ancaman", r"\bfitnah\b", r"\bhoaks\b", r"dugaan", r"\bviolation",
             r"\bfraud\b", r"malpractice", r"\bbribery\b", r"vote buying", r"\bintimidation\b",
             r"impartiality", r"irregularit", r"\btampering\b", r"integritas", r"pidana pemilu"],
    "ER05": [r"khawatir", r"kecemasan", r"\bresah\b", r"mengeluh", r"keluhan", r"menuntut",
             r"desakan", r"aspirasi", r"\bkritik", r"mengecam", r"menyayangkan", r"sorotan",
             r"\bprotes\b", r"kecewa", r"prihatin", r"mempertanyakan", r"transparansi",
             r"akuntabilitas", r"keterbukaan", r"aksesibilitas", r"keadilan",
             r"partisipasi masyarakat", r"\bconcern", r"\bworried\b", r"\bcomplaint",
             r"\btransparency\b", r"\baccountability\b", r"\bfairness\b", r"\bprotest\b",
             r"\bcriticism\b", r"public trust"],
    "ER06": [r"jadwal", r"hasil pemilu", r"hasil rekapitulasi", r"pengumuman", r"penetapan hasil",
             r"sosialisasi", r"edukasi pemilu", r"pendidikan pemilih", r"imbauan",
             r"informasi pemilu", r"siaran pers", r"\bschedule\b", r"\bannouncement\b",
             r"election results", r"voter education", r"\boutreach\b", r"\bawareness\b"],
    "BR01": [r"pengawasan", r"mengawasi", r"\bpengawas\b", r"pencegahan", r"\bmencegah\b",
             r"penanganan pelanggaran", r"menerima laporan", r"laporan masyarakat",
             r"investigasi", r"\bkajian\b", r"patroli", r"pengawasan partisipatif",
             r"\bsupervisi\b", r"\bsupervision\b", r"\bprevention\b", r"complaint handling",
             r"\binvestigation\b"],
    "BR02": [r"putusan", r"memutuskan", r"kebijakan", r"surat edaran", r"instruksi",
             r"pernyataan resmi", r"sikap resmi", r"rekomendasi", r"menetapkan", r"imbauan",
             r"siaran pers", r"\brilis\b", r"\bpolicy\b", r"\bdecision\b", r"official statement",
             r"\bdirective\b", r"\bcircular\b", r"\brecommendation\b"],
    "BR03": [r"kinerja", r"efektivitas", r"responsif", r"\blambat\b", r"cepat tanggap",
             r"evaluasi", r"kapasitas", r"dinilai", r"\bperformance\b", r"\beffectiveness\b",
             r"\bresponsiveness\b", r"ineffective", r"\bslow\b", r"\bcapacity\b",
             r"\bevaluation\b"],
    "BR04": [r"kepercayaan publik", r"kredibilitas", r"reputasi", r"\bcitra\b", r"dipercaya",
             r"apresiasi", r"pujian", r"\btrust\b", r"\bcredibility\b", r"\breputation\b",
             r"\bpraise\b"],
    "BR05": [r"komisioner", r"ketua bawaslu", r"anggota bawaslu", r"\bstaf\b", r"pegawai",
             r"\basn\b", r"pejabat", r"personel", r"commissioner", r"\bofficer\b", r"\bstaff\b"],
    "BR06": [r"sosialisasi", r"edukasi", r"penyuluhan", r"pelatihan", r"\bworkshop\b",
             r"kolaborasi", r"kerja sama", r"kemitraan", r"relawan demokrasi", r"komunitas",
             r"mahasiswa", r"masyarakat sipil", r"\beducation\b", r"\boutreach\b",
             r"\bcollaboration\b", r"\bpartnership\b", r"\btraining\b", r"\bvolunteer\b"],
}

# Any election body, supervisory or management. A post that names none of these cannot be about
# the institution at all, which is the only basis on which an institutional criterion is a NO.
INSTITUTION = [r"bawaslu", r"panwaslu", r"\bpanwas\b", r"pengawas pemilu",
               r"lembaga pengawas", r"badan pengawas pemilu", r"penyelenggara pemilu",
               r"\bpenyelenggara\b", r"\bkpu\b", r"\bkpud\b", r"komisi pemilihan",
               r"panitia pemilihan", r"election supervisory", r"supervisory body",
               r"election commission"]

# Strong electoral anchors, used only to tell the reviewer whether the post carries any at all.
DOMAIN = [r"pemilu", r"pilkada", r"pemilihan umum", r"pemilihan kepala daerah", r"\belection",
          r"\belectoral\b", r"pilihan raya", r"pemungutan suara", r"surat suara", r"\btps\b",
          r"\bkpu\b", r"bawaslu", r"kandidat", r"\bcalon\b", r"pasangan calon"]

INSTITUTION_CRITERIA = ("BR01", "BR02", "BR03", "BR04", "BR05", "BR06")
ELECTORAL_CRITERIA = ("ER01", "ER02", "ER03", "ER04", "ER05", "ER06")

_COMPILED = {code: [re.compile(pattern, re.IGNORECASE) for pattern in patterns]
             for code, patterns in LEXICON.items()}
_INSTITUTION = [re.compile(pattern, re.IGNORECASE) for pattern in INSTITUTION]
_DOMAIN = [re.compile(pattern, re.IGNORECASE) for pattern in DOMAIN]

SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
SPAN_LIMIT = 260


def sentences(text):
    return [part.strip() for part in SENTENCE_SPLIT.split(text or "") if part.strip()]


def _span(sentence, pattern):
    """The sentence carrying the cue, trimmed around the match so the excerpt stays readable."""
    match = pattern.search(sentence)
    if not match:
        return sentence[:SPAN_LIMIT]
    start = max(0, match.start() - 90)
    end = min(len(sentence), match.end() + 150)
    excerpt = sentence[start:end].strip()
    if start > 0:
        excerpt = "…" + excerpt
    if end < len(sentence):
        excerpt = excerpt + "…"
    return excerpt


def matched_spans(text, patterns, limit=2):
    """Verbatim spans a criterion's cues cover, in text order, at most ``limit`` of them."""
    found, seen = [], set()
    for sentence in sentences(text):
        for pattern in patterns:
            if pattern.search(sentence):
                excerpt = _span(sentence, pattern)
                if excerpt not in seen:
                    seen.add(excerpt)
                    found.append(excerpt)
                break
        if len(found) >= limit:
            break
    return found


def _count(text, patterns):
    return sum(1 for pattern in patterns if pattern.search(text or ""))


def institution_present(text):
    return _count(text, _INSTITUTION) > 0


def domain_present(text):
    return _count(text, _DOMAIN) > 0


def _result(code, state, basis, justification, evidence=None, confidence="MEDIUM",
            settling=None, developer_judgment=False, corroboration=None):
    return {
        "code": code, "state": state, "basis": basis, "status": PROPOSED,
        "justification": justification,
        "evidence": list(evidence or []),
        "confidence": confidence,
        "settling_evidence": settling,
        "requires_developer_judgment": bool(developer_judgment),
        "corroboration": list(corroboration or []),
        "unresolved": state == UNDETERMINED,
    }


def r03_evidence(case):
    """Evidence spans the deterministic assessment recorded for its R03 proposals."""
    block = (case.get("proposed_reference") or {}).get("r03_categories") or {}
    rows = (block.get("proposed") or {}).get("proposed") or []
    return [row["evidence"].strip() for row in rows
            if isinstance(row.get("evidence"), str) and row["evidence"].strip()]


def derive(code, case, registry_criteria, authored_value=None, authored_note=None,
           authored_excerpt=None):
    """Propose one criterion's state from an authored value, the post text, or a recorded read."""
    text = case.get("text") or ""
    label = (registry_criteria.get(code) or {}).get("label", code)
    authored_open = authored_value == UNDETERMINED
    corroboration = ["the authored proposal left this criterion open (UNDETERMINED)"] \
        if authored_open else []

    if authored_value in (YES, NO):
        evidence = [authored_excerpt] if authored_excerpt else []
        authored_corroboration = []
        if authored_value == YES and not evidence:
            spans = matched_spans(text, _COMPILED[code])
            if spans:
                evidence = spans
                authored_corroboration.append(
                    "the post carries this span beside the authored proposal")
        return _result(code, authored_value, AUTHORED,
                       authored_note or "the authored proposal states %s for this criterion"
                       % authored_value,
                       evidence=evidence, confidence="AUTHORED",
                       corroboration=authored_corroboration)

    spans = matched_spans(text, _COMPILED[code])

    if code in INSTITUTION_CRITERIA and not institution_present(text):
        return _result(
            code, NO, ABSENCE,
            "the post names no election body of any kind (no supervisory or management body), "
            "so an institutional criterion cannot apply to it",
            confidence="MEDIUM", developer_judgment=True)

    if spans:
        return _result(
            code, YES, TEXT,
            "the post states %s: a span matching this criterion's definition appears in the text"
            % label.lower(),
            evidence=spans, confidence="HIGH" if len(spans) > 1 else "MEDIUM",
            corroboration=corroboration)

    if code == "ER04":
        recorded = r03_evidence(case)
        if recorded:
            return _result(
                code, YES, PIPELINE,
                "the recorded deterministic assessment already proposed an R03 category from "
                "this post, and its evidence span supports the integrity criterion",
                evidence=recorded[:2], confidence="MEDIUM",
                corroboration=corroboration + ["recorded R03 proposal"])

    context = []
    if not domain_present(text):
        context.append("the post carries no electoral-domain anchor at all")
    if code in INSTITUTION_CRITERIA:
        context.append("an election body is named, but no span covers this institutional aspect")
    tail = ("; " + "; ".join(context)) if context else ""
    settling = "a source statement about %s would settle this criterion" % label.lower()

    if authored_open:
        return _result(
            code, UNDETERMINED, AUTHORED,
            "the authored proposal left this criterion open and the post text supplies no span "
            "that resolves it" + tail,
            settling=settling, developer_judgment=True)

    return _result(
        code, UNDETERMINED, UNRESOLVED,
        "no span in the post resolves %s; the subject is not verifiably absent, so this stays "
        "open rather than being proposed NO" % label.lower() + tail,
        settling=settling, developer_judgment=True)


def derive_all(case, registry_criteria, authored=None):
    """All twelve criteria for one case, in registry order, each with its basis and evidence."""
    authored = authored or {}
    proposals = {}
    for code in registry_criteria:
        block = authored.get(code) or {}
        if isinstance(block, str):
            block = {"state": block}
        evidence = block.get("evidence") or []
        proposals[code] = derive(
            code, case, registry_criteria, authored_value=block.get("state"),
            authored_note=block.get("note"),
            authored_excerpt=evidence[0] if evidence else None)
    return proposals


def counts(proposals):
    """Supported (YES/NO) versus explicitly unresolved (UNDETERMINED) proposal counts."""
    items = list(proposals.values())
    states = [item["state"] for item in items]
    return {"total": len(states),
            "supported": sum(1 for state in states if state in (YES, NO)),
            "affirmative": states.count(YES), "yes": states.count(YES),
            "verified_absence": states.count(NO), "no": states.count(NO),
            "undetermined": states.count(UNDETERMINED),
            "from_authored_proposal": sum(1 for item in items if item["basis"] == AUTHORED),
            "from_text_evidence": sum(1 for item in items if item["basis"] == TEXT),
            "from_pipeline_read": sum(1 for item in items if item["basis"] == PIPELINE),
            "from_verified_absence": sum(1 for item in items if item["basis"] == ABSENCE),
            "from_unresolved": sum(1 for item in items if item["basis"] == UNRESOLVED),
            "unresolved": sum(1 for item in items if item["unresolved"])}


__all__ = ["CRITERIA_VERSION", "STATES", "YES", "NO", "UNDETERMINED", "AUTHORED", "TEXT",
           "PIPELINE", "ABSENCE", "UNRESOLVED", "PROPOSED", "LEXICON", "INSTITUTION",
           "DOMAIN", "INSTITUTION_CRITERIA", "ELECTORAL_CRITERIA", "sentences", "matched_spans",
           "institution_present", "domain_present", "r03_evidence", "derive", "derive_all",
           "counts"]
