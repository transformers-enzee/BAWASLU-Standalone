"""Corrected ER/BR criterion proposals: jurisdiction first, then contextual sufficiency.

The first review engine matched a keyword and called it relevance. That produced three defects
this module exists to remove:

* an ordinary criminal allegation about political figures read as an electoral violation;
* any mention of voting or selection read as an electoral process under BAWASLU's mandate;
* a post that simply never used an electoral keyword read as ``UNDETERMINED``.

The corrected rule is a sufficiency test, not a keyword test. For every criterion the post must
carry both a **subject** (what the criterion is about) and a **relation** (a statement that
actually connects the post to it), inside one sentence, and for an electoral criterion that
sentence must also carry an electoral anchor. Then:

* ``YES`` - a subject and a relation are present in one anchored sentence;
* ``NO`` - the post's jurisdiction and subject are identified and the criterion is absent from it,
  including the case where the election named is outside BAWASLU's mandate;
* ``UNDETERMINED`` - the subject is mentioned but no relation resolves it, or the post does not
  say enough to identify its jurisdiction at all.

A sentence is anchored when it carries a jurisdiction anchor (``pemilu``, ``pilkada``, ``tps``,
``kpu``, …). Some relations are *inherently* electoral, though: "sengketa pencalonan",
"perselisihan hasil", "gubernur dipilih DPRD", "revisi undang-undang pemilu" are
electoral-governance statements with or without a second electoral token beside them, and demanding
that token left a candidacy dispute ``UNDETERMINED`` and a selection-mechanism discussion ``NO``.
Such a relation is therefore declared per rule in ``self_anchor``: a sentence that states one of
those patterns supplies its own context and needs no separate anchor. Only rules that list them are
affected, and the relation still has to be stated - the patterns are full phrases, never a bare
keyword, so a personal "sengketa" or a passing mention of "DPRD" stays a mention rather than
becoming support.

Jurisdiction comes from :mod:`electoral_jurisdiction_20261230`. A Pilkades post, a constitutional
succession, a general political discussion and a non-electoral criminal allegation are each named
as such, and an electoral criterion is ``NO`` for them with that reason recorded - not because a
keyword was missing. The institutional criteria stay independent of that gate: a post about
BAWASLU's own position on a village election is still institutional relevance, on its own
evidence, while the village election itself stays outside the institution's operational
jurisdiction.

Nothing here is a legal conclusion, nothing is ``HUMAN_CONFIRMED``, and every proposal is
``PROPOSED_AI_ASSISTED``.

``BAWASLU_V6_CRITERIA_PROPOSAL_20261230_3``.
"""
import re

from . import assessment_relevance_20261230 as overall
from . import electoral_jurisdiction_20261230 as jurisdiction

CRITERIA_VERSION = "BAWASLU_V6_CRITERIA_PROPOSAL_20261230_3"

YES, NO, UNDETERMINED = "YES", "NO", "UNDETERMINED"
STATES = (YES, NO, UNDETERMINED)

AUTHORED = "AUTHORED_PROPOSAL"
TEXT = "TEXT_EVIDENCE"
ABSENCE = "INSTITUTIONAL_ABSENCE"
OUT_OF_SCOPE = "JURISDICTION_OUT_OF_SCOPE"
OTHER_SUBJECT = "OTHER_SUBJECT"
SUBJECT_ONLY = "SUBJECT_WITHOUT_RELATION"
UNANCHORED = "RELATION_OUTSIDE_ELECTORAL_CONTEXT"
UNCLASSIFIED = "UNCLASSIFIED"

PROPOSED = "PROPOSED_AI_ASSISTED"

ER = tuple("ER%02d" % index for index in range(1, 7))
BR = tuple("BR%02d" % index for index in range(1, 7))

# ``subject`` names what the criterion is about; ``relation`` states that the post actually
# connects to it. A YES needs both in one sentence that carries electoral context, which is either
# a jurisdiction anchor or - for a rule that declares them - one of the rule's ``self_anchor``
# relations, i.e. a statement that is electoral governance in its own words.
RULES = {
    "ER01": {
        "subject": [r"calon", r"kandidat", r"\btps\b", r"\bkpu\b", r"\bpkpu\b",
                    r"surat suara", r"\bdpt\b", r"tahapan", r"jadwal"],
        "relation": [r"(menetapkan|menyelenggarakan|melaksanakan|memproses|mengatur)\s+"
                     r"(tahapan|jadwal|pemungutan|pemilihan|pencalonan|rekapitulasi|verifikasi)",
                     r"proses\s+(pemilu|pemilihan|pencalonan|penyusunan|verifikasi)",
                     r"tahapan\s+(pemilu|pilkada|pemilihan)", r"pemungutan suara",
                     r"penghitungan suara", r"rekapitulasi", r"pendaftaran (calon|pemilih)",
                     r"verifikasi faktual", r"penetapan calon", r"daftar pemilih", r"pencoblosan"],
        "anchor": True},
    "ER02": {
        "subject": [r"kampanye", r"partai", r"relawan"],
        "relation": [r"(menggelar|melakukan|mengadakan|menghadiri)\s+"
                     r"(kampanye|rapat umum|konvoi|orasi|silaturahmi)",
                     r"\bkampanye\b", r"rapat umum", r"konvoi", r"orasi",
                     r"alat peraga kampanye", r"baliho|spanduk", r"tim kampanye",
                     r"deklarasi dukungan"],
        "anchor": True},
    # ER03 is "electoral rules, governance or disputes". A dispute about a candidacy or a result,
    # and a discussion of who selects the head of a region, are electoral governance in themselves,
    # so the phrases that state them are listed in ``self_anchor`` as well as in ``relation``: the
    # relation supplies the electoral context instead of waiting for a ``pemilu``/``pilkada`` token
    # in the same sentence. The phrases stay multi-word and specific - "sengketa warisan" or a bare
    # "DPRD" is a mention, not a relation.
    "ER03": {
        "subject": [r"peraturan", r"\bpkpu\b", r"aturan", r"regulasi", r"sengketa", r"putusan",
                    r"kode etik", r"\bdkpp\b", r"\bdprd\b", r"kepala daerah", r"undang-undang",
                    r"mekanisme pemilihan", r"sistem pemilihan"],
        "relation": [r"(peraturan|pkpu|perbawaslu|regulasi|aturan)\s+"
                     r"(nomor|tahun|yang mengatur|tentang|daerah)",
                     r"(mengatur|diatur dalam)\s+(pencalonan|pemilu|pemilihan|tahapan)",
                     r"penyusunan\s+(peraturan|pkpu|regulasi)", r"sengketa", r"perselisihan",
                     r"gugatan", r"putusan", r"kode etik", r"mahkamah konstitusi", r"\bdkpp\b",
                     # who selects the head of a region is an electoral-governance question
                     r"dipilih\s+(oleh\s+)?dprd\b",
                     r"dprd\s+(memilih|menentukan|menetapkan)\s+"
                     r"(kepala daerah|gubernur|bupati|walikota|wali kota|presiden)",
                     r"pemilihan kepala daerah\s+(oleh|melalui)\s+dprd\b",
                     r"(mekanisme|sistem)\s+(pemilihan|pemilu|pilkada)\b",
                     r"(revisi|perubahan|amandemen)\s+(undang-undang|\buu\b)\s+"
                     r"(pemilu|pilkada|pemilihan|kepala daerah)",
                     r"(usulan|wacana|dorongan)\s+(perubahan|merevisi|mengubah)\s+"
                     r"(mekanisme|sistem|undang-undang|\buu\b)",
                     # "Pilkada dilakukan melalui DPRD" names the selector itself, so the
                     # governance relation is stated even though the sentence is not phrased as
                     # "dipilih oleh DPRD".
                     r"(pilkada|pemilihan kepala daerah)[^.]{0,60}"
                     r"(dilakukan|dipilih|diselenggarakan)\s+(melalui|oleh)\s+dprd\b"],
        "self_anchor": [r"sengketa\s+(pencalonan|pemilu|pilkada|pemilihan|hasil|tahapan|proses)",
                        r"perselisihan\s+(hasil|pemilu|pilkada|pemilihan|sengketa)",
                        r"gugatan\s+(pencalonan|hasil|pemilu|pilkada|pemilihan)",
                        r"putusan\s+(sengketa|pencalonan|pemilu|pilkada|pemilihan)",
                        r"dipilih\s+(oleh\s+)?dprd\b",
                        r"dprd\s+(memilih|menentukan|menetapkan)\s+"
                        r"(kepala daerah|gubernur|bupati|walikota|wali kota|presiden)",
                        r"pemilihan kepala daerah\s+(oleh|melalui)\s+dprd\b",
                        r"(mekanisme|sistem)\s+pemilihan\s+(kepala daerah|gubernur|bupati|"
                        r"walikota|wali kota)",
                        r"(revisi|perubahan|amandemen)\s+(undang-undang|\buu\b)\s+"
                        r"(pemilu|pilkada|pemilihan|kepala daerah)",
                        r"(usulan|wacana|dorongan)\s+(perubahan|merevisi|mengubah)\s+"
                        r"(mekanisme|sistem)\s+(pemilihan|pemilu|pilkada)",
                        r"(pilkada|pemilihan kepala daerah)[^.]{0,60}"
                        r"(dilakukan|dipilih|diselenggarakan)\s+(melalui|oleh)\s+dprd\b"],
        # A post the jurisdiction classifier already places inside an electoral process gives
        # that context to a governance/dispute sentence of its own: a report of the court's
        # ruling, the ethics council or the electoral regulation belongs to the election even
        # when the sentence does not repeat "pemilu". These terms are specific to governance,
        # so a personal "sengketa warisan" is still only a mention.
        "post_context": [r"mahkamah konstitusi", r"\bmk\b", r"\bdkpp\b", r"gugatan",
                         r"putusan", r"perselisihan", r"peraturan", r"\bpkpu\b",
                         r"perbawaslu", r"undang-undang", r"\buu\b"],
        "anchor": True},
    "ER04": {
        "subject": [r"\bpemilu\b", r"\bpilkada\b", r"pemilihan", r"calon", r"penyelenggara",
                    r"\bkpu\b", r"bawaslu", r"\btps\b", r"suara"],
        "relation": [r"diduga|dituduh|dituding|dugaan|terduga", r"pelanggaran",
                     r"kecurangan|\bcurang\b", r"manipulasi", r"politik uang|uang politik",
                     r"money politic", r"serangan fajar", r"intimidasi|tekanan|ancaman",
                     r"tidak netral|keberpihakan|netralitas", r"pasal.{0,20}selundupan",
                     r"penyalahgunaan", r"\bsuap\b|gratifikasi"],
        "anchor": True},
    "ER05": {
        "subject": [r"warga", r"masyarakat", r"pemilih"],
        "relation": [r"khawatir|kekhawatiran|kecemasan|\bresah\b", r"mengeluh|keluhan",
                     r"menuntut|desakan", r"mengkritik|kritik|mengecam", r"mempertanyakan",
                     r"transparansi|keterbukaan|akuntabilitas", r"keadilan|aksesibilitas",
                     r"partisipasi masyarakat"],
        "anchor": True},
    "ER06": {
        "subject": [r"pemilih", r"\bkpu\b"],
        # "jadwal" is the election schedule itself: the bare substring also matched
        # "dijadwalkan" (a court hearing being scheduled), which is not electoral information.
        "relation": [r"\bjadwal\b", r"pengumuman", r"hasil (pemilu|rekapitulasi|pemilihan)",
                     r"penetapan hasil", r"sosialisasi", r"edukasi|pendidikan pemilih", r"imbauan"],
        "anchor": True},
    "BR01": {
        "subject": [r"bawaslu", r"panwaslu", r"pengawas pemilu", r"pengawasan"],
        "relation": [r"pengawasan|mengawasi", r"mengungkap|menemukan|temuan",
                     r"pencegahan|\bmencegah\b",
                     r"penanganan pelanggaran", r"menerima laporan|laporan masyarakat",
                     r"investigasi|\bkajian\b", r"pengawasan partisipatif", r"patroli"],
        "institution": True},
    "BR02": {
        "subject": [r"bawaslu", r"panwaslu", r"pengawas pemilu"],
        "relation": [r"putusan|memutuskan", r"kebijakan", r"surat edaran", r"rekomendasi",
                     r"pernyataan (resmi|sikap)|sikap resmi", r"menetapkan", r"imbauan",
                     r"siaran pers"],
        "institution": True},
    "BR03": {
        "subject": [r"bawaslu", r"panwaslu", r"pengawas pemilu"],
        "relation": [r"kinerja", r"efektivitas|efektif", r"responsif", r"\blambat\b",
                     r"dievaluasi|evaluasi", r"kapasitas"],
        "institution": True},
    "BR04": {
        "subject": [r"bawaslu", r"panwaslu", r"pengawas pemilu"],
        "relation": [r"kepercayaan publik|kredibilitas|reputasi|\bcitra\b",
                     r"dipercaya|tidak dipercaya", r"apresiasi|pujian", r"dikritik|kecaman"],
        "institution": True},
    "BR05": {
        "subject": [r"bawaslu", r"panwaslu", r"pengawas pemilu"],
        "relation": [r"komisioner|ketua bawaslu|anggota bawaslu",
                     r"pegawai|\bstaf\b|personel|\basn\b", r"kode etik|pelanggaran etik"],
        "institution": True},
    "BR06": {
        "subject": [r"bawaslu", r"panwaslu", r"pengawas pemilu"],
        "relation": [r"sosialisasi|edukasi|penyuluhan", r"pelatihan|\bworkshop\b",
                     r"kolaborasi|kerja sama|kemitraan", r"relawan demokrasi",
                     r"komunitas|mahasiswa|masyarakat sipil"],
        "institution": True},
}

INSTITUTION = [re.compile(pattern, re.IGNORECASE)
               for pattern in (r"bawaslu", r"panwaslu", r"\bpanwas\b", r"pengawas pemilu",
                               r"badan pengawas pemilu", r"lembaga pengawas")]

SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
SPAN_LIMIT = 260

_COMPILED = {code: {"subject": [re.compile(p, re.IGNORECASE) for p in rule.get("subject", [])],
                    "relation": [re.compile(p, re.IGNORECASE) for p in rule["relation"]],
                    "self_anchor": [re.compile(p, re.IGNORECASE)
                                    for p in rule.get("self_anchor", [])],
                    "post_context": [re.compile(p, re.IGNORECASE)
                                     for p in rule.get("post_context", [])]}
             for code, rule in RULES.items()}


def sentences(text):
    return [part.strip() for part in SENTENCE_SPLIT.split(text or "") if part.strip()]


def _span(sentence, pattern):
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


def institution_present(text):
    return any(pattern.search(text or "") for pattern in INSTITUTION)


def _anchored(sentence):
    return any(pattern.search(sentence) for pattern in jurisdiction.ANCHOR)


def _contextual(sentence, code, jur=None):
    """Whether the sentence places a relation inside an electoral context.

    The general case is a jurisdiction anchor. A rule that declares ``self_anchor`` relations is
    satisfied by one of them on its own, because the relation is an electoral-governance statement
    by its own words (see :data:`RULES`). A rule that declares ``post_context`` terms is also
    satisfied by one of those when the post's own jurisdiction is inside the electoral mandate:
    a post about a Pemilu dispute does not have to repeat "pemilu" in the sentence that reports
    the court's ruling, and the jurisdiction classifier has already established the context for
    the whole post.
    """
    if _anchored(sentence):
        return True
    if any(pattern.search(sentence) for pattern in _COMPILED[code]["self_anchor"]):
        return True
    if jur and jur.get("in_bawaslu_scope") and RULES[code].get("post_context"):
        return any(pattern.search(sentence) for pattern in _COMPILED[code]["post_context"])
    return False


def evidence(text, code, jur=None):
    """The spans that support, undercut or merely mention one criterion.

    ``relations`` are sentences that carry the criterion's relation inside the context the rule
    requires; ``unanchored`` carry the relation without that context, which is genuine
    uncertainty rather than support; ``subjects`` only name the criterion's subject, which is a
    mention and not a relation.
    """
    rules = _COMPILED[code]
    anchored_required = bool(RULES[code].get("anchor"))
    relations, subjects, unanchored = [], [], []
    for sentence in sentences(text):
        anchored = _contextual(sentence, code, jur)
        relation = next((pattern for pattern in rules["relation"] if pattern.search(sentence)), None)
        subject = next((pattern for pattern in rules["subject"] if pattern.search(sentence)), None)
        if relation and (anchored or not anchored_required):
            relations.append(_span(sentence, relation))
        elif relation:
            unanchored.append(_span(sentence, relation))
        elif subject:
            subjects.append(_span(sentence, subject))
        if len(relations) >= 2:
            break
    return {"relations": relations, "unanchored": unanchored, "subjects": subjects}


def _result(code, state, basis, justification, evidence_spans=None, confidence="MEDIUM",
            settling=None, developer_judgment=False, corroboration=None):
    return {
        "code": code, "state": state, "basis": basis, "status": PROPOSED,
        "justification": justification,
        "evidence": list(evidence_spans or []),
        "confidence": confidence,
        "settling_evidence": settling,
        "requires_developer_judgment": bool(developer_judgment),
        "corroboration": list(corroboration or []),
        "unresolved": state == UNDETERMINED,
    }


def derive(code, text, registry_criteria, jur, authored_value=None, authored_note=None,
           authored_excerpt=None):
    """One criterion's state, with the jurisdiction and the evidence that decided it."""
    label = (registry_criteria.get(code) or {}).get("label", code)
    rule = RULES[code]
    found = evidence(text, code, jur)
    relations, unanchored, subjects = found["relations"], found["unanchored"], found["subjects"]

    if authored_value in (YES, NO):
        spans = [authored_excerpt] if authored_excerpt else relations
        return _result(code, authored_value, AUTHORED,
                       authored_note or "a reviewer-facing proposal states %s here" % authored_value,
                       evidence_spans=spans, confidence="AUTHORED")

    if rule.get("institution"):
        if not institution_present(text):
            return _result(
                code, NO, ABSENCE,
                "the post names no election-supervisory body, so an institutional criterion "
                "cannot apply to it",
                confidence="MEDIUM", developer_judgment=True)
        if relations:
            return _result(code, YES, TEXT,
                           "the post connects %s to the institution in one sentence" % label.lower(),
                           evidence_spans=relations,
                           confidence="HIGH" if len(relations) > 1 else "MEDIUM")
        if unanchored:
            return _result(
                code, UNDETERMINED, UNANCHORED,
                "the post carries a statement near %s but not in a form that resolves the "
                "institutional relation" % label.lower(),
                evidence_spans=unanchored,
                settling="a statement about %s by or about the institution would settle it"
                         % label.lower(), developer_judgment=True)
        return _result(
            code, NO, OTHER_SUBJECT,
            "the post names the institution but discusses another institutional aspect, not %s"
            % label.lower(), confidence="MEDIUM", developer_judgment=True)

    # Electoral criteria: jurisdiction decides whether the criterion can apply at all.
    if jur["in_bawaslu_scope"] is False:
        return _result(
            code, NO, OUT_OF_SCOPE,
            "the post's subject is %s, which is outside the electoral mandate this criterion "
            "belongs to: %s" % (jur["primary"].replace("_", " ").lower(), jur["note"]),
            evidence_spans=jur.get("evidence") or [],
            confidence="MEDIUM", developer_judgment=True)

    if relations:
        return _result(code, YES, TEXT,
                       "the post states %s inside an electoral sentence" % label.lower(),
                       evidence_spans=relations,
                       confidence="HIGH" if len(relations) > 1 else "MEDIUM")

    if unanchored:
        return _result(
            code, UNDETERMINED, UNANCHORED,
            "the post carries wording that could relate to %s, but not inside a sentence about an "
            "election, so the relation is unresolved" % label.lower(),
            evidence_spans=unanchored,
            settling="a sentence that places this statement inside the election would settle it",
            developer_judgment=True)

    if jur["primary"] == jurisdiction.UNKNOWN and not subjects:
        return _result(
            code, UNDETERMINED, UNCLASSIFIED,
            "the post does not say enough to identify its jurisdiction, so %s cannot be decided"
            % label.lower(),
            settling="a statement identifying the election and its relation to %s would settle it"
                     % label.lower(), developer_judgment=True)

    return _result(
        code, NO, OTHER_SUBJECT,
        "the post is about %s and carries no statement about %s"
        % (jur["primary"].replace("_", " ").lower(), label.lower()),
        evidence_spans=(jur.get("evidence") or []) + subjects[:1],
        confidence="MEDIUM", developer_judgment=True)


def derive_all(case, registry_criteria, authored=None):
    """All twelve criteria, in registry order, plus the jurisdiction they were read under."""
    text = case.get("text") or ""
    jur = jurisdiction.classify(text)
    authored = authored or {}
    proposals = {}
    for code in registry_criteria:
        block = authored.get(code) or {}
        if isinstance(block, str):
            block = {"state": block}
        spans = block.get("evidence") or []
        proposals[code] = derive(code, text, registry_criteria, jur,
                                 authored_value=block.get("state"),
                                 authored_note=block.get("note"),
                                 authored_excerpt=spans[0] if spans else None)
    return proposals, jur


def counts(proposals):
    items = list(proposals.values())
    states = [item["state"] for item in items]
    return {"total": len(states),
            "supported": sum(1 for state in states if state in (YES, NO)),
            "affirmative": states.count(YES), "yes": states.count(YES),
            "negative": states.count(NO), "no": states.count(NO),
            "verified_absence": sum(1 for item in items if item["basis"] == ABSENCE),
            "undetermined": states.count(UNDETERMINED),
            "from_authored_proposal": sum(1 for item in items if item["basis"] == AUTHORED),
            "from_text_evidence": sum(1 for item in items if item["basis"] == TEXT),
            "from_out_of_scope": sum(1 for item in items if item["basis"] == OUT_OF_SCOPE),
            "from_other_subject": sum(1 for item in items if item["basis"] == OTHER_SUBJECT),
            "from_subject_only": sum(1 for item in items if item["basis"] == SUBJECT_ONLY),
            "from_unanchored": sum(1 for item in items if item["basis"] == UNANCHORED),
            "from_unclassified": sum(1 for item in items if item["basis"] == UNCLASSIFIED),
            "unresolved": sum(1 for item in items if item["unresolved"])}


def overall_relevance(proposals):
    """The overall outcome, derived from the twelve states by the shared rule."""
    return overall.derive({code: proposal["state"] for code, proposal in proposals.items()})


__all__ = ["CRITERIA_VERSION", "YES", "NO", "UNDETERMINED", "STATES", "AUTHORED", "TEXT",
           "ABSENCE", "OUT_OF_SCOPE", "OTHER_SUBJECT", "SUBJECT_ONLY", "UNANCHORED",
           "UNCLASSIFIED", "PROPOSED",
           "ER", "BR", "RULES", "INSTITUTION", "sentences", "institution_present", "evidence",
           "derive", "derive_all", "counts", "overall_relevance"]
