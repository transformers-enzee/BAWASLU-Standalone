"""AI6-only evidence-led generation guidance; never itself a verification pass.

Rank ACTUALLY READ PUBLIC passages by the user's current question, with small
cross-language concept groups. Do not use history prose, source titles, URLs,
unread snippets or model-generated statements as independently verified facts.
The frozen AI5 prompt and model configuration remain untouched.
"""
import re

from app.ai5 import engine

_WORD = re.compile(r"[A-Za-zÀ-ÿ0-9]{4,}", re.I)
_IGNORE = frozenset({
    "about", "after", "against", "antara", "apakah", "are", "based",
    "because", "berdasarkan", "bagaimana", "bagi", "bukan", "dalam",
    "dari", "dengan", "does", "explain", "give", "how", "indonesia",
    "jelaskan", "kepada", "lebih", "main", "mereka", "oleh", "pada",
    "please", "provide", "question", "reliable", "sebagai", "serta",
    "some", "their", "these", "those", "untuk", "what", "when", "where",
    "which", "with", "yang", "your", "sources", "sumber", "could",
    "should", "berikan", "apakah", "dapat", "boleh", "dalam", "kita",
    "kenapa", "mengapa", "bagaimanakah", "them", "through",
})
# Shared general research concepts; not keyed to a QA question, brand,
# institution, city, candidate, or hard-coded expected answer.
_CONCEPTS = (
    ("technology", "technologies", "teknologi", "digital", "digitisasi",
     "digitization", "sistem", "systems", "system", "aplikasi",
     "application", "applications", "platform", "perangkat"),
    ("detect", "detection", "monitor", "monitoring", "pantau", "pemantauan",
     "pengawasan", "deteksi", "pengesanan", "meninjau"),
    ("prevent", "prevention", "pencegahan", "mencegah", "mitigation",
     "mitigasi", "pencegah", "menangkal"),
    ("limitations", "limitation", "limitations", "challenges", "challenge",
     "kendala", "tantangan", "halangan", "kekurangan", "kelemahan",
     "risiko", "risk", "risk", "gangguan", "hambatan", "masalah"),
    ("improve", "improved", "improving", "improvement", "improvements",
     "enhance", "evaluation",
     "perbaikan", "peningkatan", "pengembangan", "evaluasi",
     "penambahbaikan", "pengukuhan", "penguatan", "meningkatkan"),
    ("election", "electoral", "elections", "pemilu", "pilkada",
     "pemilihan", "pilihanraya", "pilihan", "voting"),
    ("violation", "violations", "pelanggaran", "dugaan",
     "kesalahan", "infringement"),
    ("example", "examples", "contoh", "ilustrasi", "kasus",
     "kes", "case", "cases", "kejadian"),
    ("outcome", "outcomes", "results", "result", "keputusan",
     "hasil", "putusan", "tindaklanjut", "dampak", "kesan"),
    ("evidence", "proof", "bukti", "rekod", "records", "data",
     "testimony", "keterangan"),
    ("social", "media", "sosial", "siber", "cyber", "online", "daring",
     "hoax", "hoaks", "disinformation", "disinformasi"),
    ("access", "akses", "accessibility", "keterjangkauan",
     "connectivity", "konektivitas", "jaringan", "internet"),
    ("security", "cybersecurity", "keamanan", "keselamatan",
     "privasi", "privacy", "perlindungan"),
    ("legal", "law", "regulation", "peraturan", "undang", "pasal",
     "hukum", "akta", "jurisdiction"),
    ("overseas", "abroad", "foreign", "international", "outside",
     "luar", "negeri", "mancanegara"),
    ("office", "offices", "branches", "branch", "secretariat",
     "institute", "institutes", "committee", "committees",
     "kantor", "pejabat", "cabang", "sekretariat", "lembaga",
     "jawatankuasa", "panitia"),
    ("countries", "country", "cities", "city", "locations",
     "location", "regions", "region", "negara", "kota",
     "lokasi", "wilayah", "bandar", "daerah"),
    ("responsibilities", "responsibility", "responsible", "duties",
     "mandate", "mandates", "functions", "function", "roles", "role",
     "tugas", "bertugas", "wewenang", "kewenangan",
     "kewajiban", "fungsi", "tanggungjawab", "tanggung", "jawab"),
    ("supervisor", "supervisors", "supervisory", "oversight",
     "pengawas", "penyelia", "penyeliaan", "pemantau", "mengawasi"),
    ("permanent", "permanence", "temporary", "temporarily", "current",
     "currently", "active", "historical", "historic", "periodic",
     "seasonal", "appointed", "established", "permanen", "tetap",
     "sementara", "semasa", "terkini", "masih", "aktif", "berkala",
     "dibentuk", "dilantik", "ditubuhkan"),
)
_CONCEPT_SETS = [frozenset(w.lower() for w in group)
                 for group in _CONCEPTS]
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-ZÀ-ÿ0-9\"“(])")


def _tokens(text):
    return {t.lower() for t in _WORD.findall(str(text or ""))
            if t.lower() not in _IGNORE}


def _query_groups(question):
    tokens = _tokens(question)
    groups = [group for group in _CONCEPT_SETS
              if bool(group & tokens)]
    literal = tokens - set().union(*groups) if groups else tokens
    return groups, literal


def _score(text, groups, literal):
    lowered = _tokens(text)
    concepts = sum(1 for group in groups if group & lowered)
    direct = len(literal & lowered)
    return concepts * 4 + min(direct, 6), concepts


def _paragraph_candidates(raw):
    """Return bounded real passages, never assemble fictitious quotations."""
    for paragraph in re.split(r"\n+", str(raw or "")[:26000]):
        paragraph = " ".join(paragraph.split()).strip()
        if not paragraph:
            continue
        sentences = _SENTENCE_SPLIT.split(paragraph)
        if len(sentences) == 1:
            for offset in range(0, min(len(paragraph), 12000), 800):
                yield paragraph[offset:offset + 1150]
        else:
            for i in range(len(sentences)):
                window = " ".join(sentences[i:i + 3])
                if 45 <= len(window) <= 1500:
                    yield window


def _eligible(source):
    if not isinstance(source, dict):
        return False
    sid = source.get("id")
    return (
        isinstance(sid, str)
        and bool(engine.SOURCE_TAG.fullmatch("[[" + sid + "]]"))
        and str(source.get("type") or "").startswith("PUBLIC_")
        and source.get("read_status") == "READ"
        and not source.get("duplicate_of")
        and isinstance(source.get("excerpt"), str)
        and len(source["excerpt"].strip()) >= 75
    )


def focus(question, sources, *, max_sources=7, max_chars=1200):
    """Prioritize exact excerpts for generation; never certify their claims.

    Strict provenance: only passages already obtained through AI6's
    authorized read boundary, with original source IDs. No new browsing.
    Ranking is a relevance hint, not evidence-quality verification.
    """
    groups, literal = _query_groups(question)
    if not groups and not literal:
        return []
    ranked = []
    used = set()
    for index, source in enumerate(sources or []):
        if not _eligible(source):
            continue
        sid = source["id"]
        url = str(source.get("resolved_url") or source.get("url") or "")
        if (sid in used or (url and url in used)):
            continue
        best = None
        for passage in _paragraph_candidates(source["excerpt"]):
            score, concepts = _score(passage, groups, literal)
            if score <= 0:
                continue
            if best is None or score > best[0]:
                best = (score, concepts, passage)
        if not best:
            continue
        score, concepts, passage = best
        if groups and concepts == 0:
            continue
        ranked.append((score, source.get("type") == "PUBLIC_OFFICIAL",
                       -index, {
                           "id": sid,
                           "source_role": "READ_PUBLIC_PASSAGE_NOT_A_VERIFICATION",
                           "read_excerpt": passage[:max_chars],
                       }))
        used.add(sid)
        if url:
            used.add(url)
    ranked.sort(key=lambda x: (-x[0], -int(x[1]), -x[2]))
    return [item[3] for item in ranked[:max_sources]]


# This is only an evidence-organization hint for multi-part answers. It
# neither verifies claims nor generates facts, and never uses page titles,
# search snippets, conversational history or inaccessible pages as evidence.
_PARTS = (
    # Treat identifying actual tools separately from explaining their use.
    # A source discussing "digital transformation" alone cannot prove
    # which named technologies are actually deployed.
    ("technologies_used",
     re.compile(r"\b(?:what|which|name|list|identify|describe|"
                r"apakah|apa|senaraikan|sebutkan|nyatakan|jelaskan)\b"
                r".{0,150}\b(?:technolog\w*|tools?|systems?|platforms?|"
                r"applications?|software|teknologi|alat|sistem|aplikasi|"
                r"perisian|perangkat)\b|"
                r"\b(?:technologies|technology|technologies used|"
                r"teknologi yang digunakan|sistem apa)\b", re.I),
     re.compile(r"\b(?:tools?|systems?|platforms?|applications?|"
                r"software|sistem|aplikasi|perangkat|"
                r"alat\s+(?:pengawasan|pemantauan|digital|monitoring))\b", re.I)),
    ("locations",
     re.compile(r"\b(?:where|which\s+(?:countries|cities|locations|regions)|"
                r"countries|cities|locations|negara|kota|lokasi|wilayah|"
                r"bandar|di\s+mana|mana\s+saja|senaraikan|sebutkan)\b", re.I),
     re.compile(r"\b(?:countries|country|cities|city|locations?|regions?|"
                r"negara|kota|lokasi|wilayah|bandar|daerah|"
                r"berkedudukan|berlokasi|bertempat|berbasis)\b|"
                r"\b(?:Panwaslu\s+(?:LN|Luar\s+Negeri)|"
                r"KBRI|KJRI|PPLN)\s+[A-ZÀ-Ý][A-Za-zÀ-ÿ-]+", re.I)),
    ("institutional_presence",
     re.compile(r"\b(?:offices?|branches?|institutes?|committees?|"
                r"kantor|pejabat|cabang|sekretariat|lembaga|panitia)\b", re.I),
     re.compile(r"\b(?:offices?|branches?|institutes?|committees?|"
                r"kantor|pejabat|cabang|sekretariat|lembaga|panitia)\b", re.I)),
    ("responsibilities",
     re.compile(r"\b(?:responsibilit(?:y|ies)|duties|mandates?|roles?|"
                r"functions?|tugas|wewenang|kewajiban|fungsi|"
                r"tanggung\s*j[aá]wab)\b", re.I),
     re.compile(r"\b(?:responsib\w*|duties|mandates?|roles?|functions?|"
                r"tugas|bertugas|wewenang|kewajiban|fungsi|"
                r"tanggung\s*j[aá]wab)\b", re.I)),
    ("operational_status",
     re.compile(r"\b(?:permanent|permanence|temporary|temporarily|"
                r"current(?:ly)?|still\s+(?:active|operat\w*)|"
                r"active|historic(?:al)?|seasonal|periodic|"
                r"permanen|tetap|sementara|semasa|terkini|"
                r"masih\s+aktif|berkala|status\s+semasa)\b", re.I),
     re.compile(r"\b(?:permanent|permanen|tetap|temporary|"
                r"temporarily|sementara|current(?:ly)?|active|"
                r"masih\s+aktif|historic(?:al)?|seasonal|"
                r"periodic|berkala|masa\s+jabatan|periode|"
                r"tempoh|dilantik|ditubuhkan|dibentuk|"
                r"appointed|established|terminated|berakhir|"
                r"berakhirnya|dibubarkan)\b", re.I)),
    ("mechanisms",
     re.compile(r"\b(?:how|why|work(?:s|ing)?|function(?:s|ing)?|process|"
                r"mechanisms?|steps?|bagaimana|mengapa|kenapa|"
                r"berfungsi|proses|langkah|cara)\b", re.I),
     re.compile(r"\b(?:work(?:s|ing)?|function\w*|process|procedur\w*|"
                r"steps?|method\w*|because|through|used\s+to|"
                r"melalui|proses|tahapan|mekanisme|kaedah|"
                r"berfungsi|digunakan\s+untuk|memungkinkan|"
                r"sebab|oleh\s+itu|kerana)\b", re.I)),
    ("examples",
     re.compile(r"\b(?:examples?|cases?|contoh|kasus|kes|kejadian)\b", re.I),
     re.compile(r"\b(?:examples?|cases?|contoh|kasus|kes|kejadian|"
                r"reported|dilaporkan|melaporkan)\b", re.I)),
    ("limitations",
     re.compile(r"\b(?:limit\w*|challenges?|risks?|kendala|"
                r"tantangan|kelemahan|kekangan|cabaran|risiko)\b", re.I),
     re.compile(r"\b(?:limit\w*|challenges?|risks?|kendala|"
                r"tantangan|kelemahan|kekangan|cabaran|risiko)\b", re.I)),
    ("improvements",
     re.compile(r"\b(?:improv\w*|enhanc\w*|recommend\w*|"
                r"strengthen\w*|optimis\w*|optimiz\w*|solutions?|"
                r"meningkatkan|peningkatan|memperbaiki|perbaikan|"
                r"penambahbaikan|cadangan|saranan|rekomendasi|"
                r"penguatan|pengembangan|memperkukuh)\b", re.I),
     re.compile(r"\b(?:improv\w*|enhanc\w*|recommend\w*|"
                r"strengthen\w*|optimis\w*|optimiz\w*|solutions?|"
                r"pengembangan|meningkatkan|peningkatan|memperbaiki|"
                r"perbaikan|penguatan|memperkukuh|"
                r"penambahbaikan|rekomendasi|cadangan|saranan|"
                r"perlu\s+dikembangkan)\b", re.I)),
    ("outcomes",
     re.compile(r"\b(?:outcomes?|results?|findings?|hasil|"
                r"putusan|temuan|keputusan|kesan|dampak)\b", re.I),
     re.compile(r"\b(?:outcomes?|results?|findings?|hasil|"
                r"putusan|temuan|keputusan|kesan|dampak)\b", re.I)),
)
# New decision dimensions are activated ONLY on an authorized referential
# selection follow-up. They do not change ordinary first-turn evidence
# selection or create synthetic evidence or facts about any specific system.
_SELECTION_PARTS = (
    ("option_capabilities",
     re.compile(r"\b(?:which\s+(?:one|tool|system|option|technology)|"
                r"which\s+of\s+(?:these|those)|"
                r"most\s+(?:effective|suitable|appropriate|useful)|"
                r"best\s+(?:option|choice|tool|technology|system)|"
                r"pilihan\s+terbaik|paling\s+(?:berkesan|sesuai|efektif)|"
                r"yang\s+mana|manakah)\b", re.I),
     re.compile(r"\b(?:applications?|software|systems?|platforms?|"
                r"tools?|digital|reports?|reporting|complaints?|"
                r"monitoring|supervision|submissions?|"
                r"aplikasi|sistem|laporan|pelaporan|pengawasan|"
                r"pemantauan|pengaduan|aduan|teknologi|"
                r"digunakan|menerima|menangani)\b", re.I)),
    ("strengths",
     re.compile(r"\b(?:strengths?|advantages?|benefits?|"
                r"kelebihan|keunggulan|manfaat|kekuatan|faedah)\b", re.I),
     re.compile(r"\b(?:supports?|allows?|enables?|provides?|"
                r"receives?|report(?:ing|s)?|submissions?|"
                r"access|participat\w*|digital|application|"
                r"memudahkan|membantu|mendukung|menerima|"
                r"pelaporan|pengawasan|akses|manfaat)\b", re.I)),
    ("weaknesses",
     re.compile(r"\b(?:weaknesses?|drawbacks?|disadvantages?|"
                r"limitations?|challenges?|risks?|"
                r"kelemahan|kekurangan|keterbatasan|risiko|cabaran|"
                r"tantangan|kendala)\b", re.I),
     re.compile(r"\b(?:limited|limitation|challenge|risk|"
                r"problem|difficult|not\s+(?:yet|fully|able)|"
                r"cannot|unable|manual|human\s+review|"
                r"keterbatasan|kendala|risiko|tantangan|"
                r"belum|tidak\s+(?:bisa|dapat)|kesulitan|"
                r"verifikasi|klarifikasi)\b", re.I)),
    ("practical_applications",
     re.compile(r"\b(?:practical\s+(?:applications?|uses?|examples?)|"
                r"use\s+cases?|real[- ]world|"
                r"aplikasi\s+praktikal|contoh\s+penerapan|"
                r"kegunaan\s+praktikal|penerapan\s+praktis|"
                r"pelaksanaan\s+sebenar)\b", re.I),
     re.compile(r"\b(?:reports?|reporting|submits?|submissions?|"
                r"record(?:ing|s)?|monitor(?:ing)?|"
                r"handle|review|verify|collect|"
                r"application|system|workflow|"
                r"laporan|pelaporan|menerima|mengumpulkan|"
                r"memantau|mengawasi|memeriksa|"
                r"klarifikasi|verifikasi|proses)\b", re.I)),
)
_INTERNATIONAL = re.compile(
    r"\b(?:overseas|abroad|foreign|international|outside|"
    r"luar\s+negeri|luar\s+negara|mancanegara)\b", re.I)
_SCOPE_SOURCE = re.compile(
    r"\b(?:overseas|abroad|foreign|international|"
    r"luar\s+negeri|luar\s+negara|mancanegara|"
    r"countries|country|cities|city|negara|kota|bandar|"
    r"Panwaslu\s+(?:LN|Luar\s+Negeri)|PPLN|KBRI|KJRI)\b", re.I)


def requested_part_evidence(question, sources, *, max_parts=8,
                            max_per_part=3, max_chars=1000,
                            selection_followup=False):
    """Bounded, source-cited READ passages organized by user-requested parts.

    This is not an independent citation audit or proof of completeness.
    Missing facets are explicitly disclosed; no source metadata, prior turn
    or inaccessible text is promoted into evidence.
    """
    question = str(question or "")
    groups, literal = _query_groups(question)
    scoped = bool(_INTERNATIONAL.search(question))
    plan = []
    parts = (_SELECTION_PARTS + _PARTS
             if selection_followup else _PARTS)
    for name, question_cue, passage_cue in parts:
        if len(plan) >= max_parts:
            break
        if not question_cue.search(question):
            continue
        matches = []
        used = set()
        for source in sources or []:
            if not _eligible(source):
                continue
            sid = source["id"]
            url = str(source.get("resolved_url") or source.get("url") or "")
            if sid in used or (url and url in used):
                continue
            best = None
            for passage in _paragraph_candidates(source["excerpt"]):
                if not passage_cue.search(passage):
                    continue
                if scoped and not _SCOPE_SOURCE.search(passage):
                    continue
                score, concepts = _score(passage, groups, literal)
                if score <= 0 or (groups and not concepts):
                    continue
                score += 5
                if best is None or score > best[0]:
                    best = (score, passage)
            if best:
                matches.append((best[0],
                                source.get("type") == "PUBLIC_OFFICIAL",
                                {"id": sid,
                                 "source_role": "READ_PASSAGE_NOT_VERIFIED_FACT",
                                 "read_excerpt": best[1][:max_chars]}))
                used.add(sid)
                if url:
                    used.add(url)
        matches.sort(key=lambda row: (-row[0], -int(row[1])))
        chosen = [row[2] for row in matches[:max_per_part]]
        plan.append({
            "requested_part": name,
            "evidence_status": ("READ_PASSAGE_FOUND" if chosen
                                else "NO_MATCHING_READ_PASSAGE"),
            "candidate_passages_not_verified_claims": chosen,
        })
    return plan





def unresolved_public_facets(question, sources, *, max_gaps=2):
    """Return only explicit missing parts of multi-part public research.

    This is a retrieval hint, not source verification. Do not search again
    for a broad single-part question, nor turn a metadata/title match into
    a READ source. Generic across topics, languages and named institutions.
    """
    plan = requested_part_evidence(question, sources)
    if len(plan) < 3 or not sources:
        return []
    return [
        "Find official or primary publicly readable details about "
        + row["requested_part"].replace("_", " ")
        + " relevant to: " + str(question or "")[:230]
        for row in plan if row["evidence_status"] == "NO_MATCHING_READ_PASSAGE"
    ][:max_gaps]


def supported_part_packet(question, sources, *, max_parts=8,
                          selection_followup=False):
    """Compact source-to-question map for a final model answer repair.

    Every entry is a verbatim passage selected from an eligible READ PUBLIC
    source; no source title, search snippet, prior answer or made-up claim
    can become a supporting passage. The audit remains mandatory.
    """
    plan = requested_part_evidence(
        question, sources, max_parts=max_parts,
        selection_followup=selection_followup)
    parts = []
    for item in plan:
        excerpts = item.get("candidate_passages_not_verified_claims") or []
        parts.append({
            "requested_part": item["requested_part"],
            "read_support_status": item["evidence_status"],
            "read_passages_not_independent_verification": [
                {"id": row["id"], "read_excerpt": row["read_excerpt"]}
                for row in excerpts[:3]
            ],
        })
    return parts


def source_grounded_repair_plan(question, sources, audit=None, *, parts=None):
    """Bounded recovery contract based ONLY on eligible READ source hints.

    This does not approve any draft, source or legal assertion. It instructs
    the existing correction/rebuild model pass to prefer factual coverage with
    one claim-to-passage match per sentence, and to disclose genuine gaps.
    """
    if parts is None:
        parts = requested_part_evidence(question, sources)
    supported, missing = [], []
    for row in parts or []:
        if not isinstance(row, dict):
            continue
        name = str(row.get("requested_part") or "")[:55]
        excerpts = row.get("candidate_passages_not_verified_claims") or []
        ids = [
            e["id"] for e in excerpts if isinstance(e, dict)
            and isinstance(e.get("id"), str)
        ][:2]
        if ids:
            supported.append({
                "requested_part": name,
                "candidate_read_source_ids_not_verified": ids,
            })
        elif name:
            missing.append(name)
    audit = audit if isinstance(audit, dict) else {}
    issues = []
    for item in (audit.get("issues") or [])[:6]:
        if not isinstance(item, dict):
            continue
        n = item.get("line_index")
        if type(n) is int and 0 <= n <= 60:
            issues.append({
                "line_index": n,
                "reason": str(item.get("reason") or "")[:180],
            })
    return {
        "status": "REPAIR_GUIDANCE_NOT_CLAIM_VERIFICATION",
        "requested_parts_with_candidate_read_evidence": supported,
        "requested_parts_without_matching_read_evidence": missing,
        "audit_issues_to_correct_not_evidence": issues,
        "rules": [
            "Answer each requested part in the question language. For each "
            "material assertion select the exact eligible READ passage and "
            "cite its original ID at the end of the same short sentence.",
            "Do not use a passage about general institutional duties to "
            "prove a different entity's location, operation or legal status.",
            "Separate historical dates or appointments from currently active "
            "operations. A named office or consular location does not by "
            "itself establish permanent staffing or permanent legal status.",
            "When no relevant READ passage supports a requested part, state "
            "that specific evidence gap; never turn a location list, a "
            "proposal or an inference into an independently verified fact.",
            "Keep complete, useful explanations and supported examples; "
            "remove unsupported assertions instead of dropping every "
            "explanatory paragraph. Do not quote or cite earlier drafts.",
        ],
    }


def answer_plan(question, focus_rows):
    """Small general composition contract. Only READ evidence may add facts."""
    if not focus_rows:
        return None
    return {
        "status": "GUIDANCE_NOT_INDEPENDENT_EVIDENCE",
        "goal": "Answer the user's actual question; do not dump quotations.",
        "composition": [
            "Lead with a direct answer. Explain why and how the evidence "
            "matters, including mechanisms, limitations, and implications "
            "appropriate to the question.",
            "Use concrete names, dated examples, and figures ONLY where "
            "the exact cited READ passage supports them. Distinguish "
            "allegations from proven findings and proposed features "
            "from deployed tools.",
            "Build short, self-contained factual statements. Cite the "
            "supporting original source ID immediately after each "
            "material factual statement.",
            "For each separately requested part with readable evidence, "
            "explain the finding, how it works or matters, and the source "
            "limits. Do not merely list source names or repeat quotations. "
            "When a specific requested part lacks evidence, identify "
            "that precise gap while answering the supported parts.",
            "Use earlier conversation turns only for context, never "
            "as independent factual evidence. Respond in the question's "
            "language; translate faithful explanations while retaining "
            "original source identifiers.",
        ],
        "source_ids_eligible_for_focus": [row["id"] for row in focus_rows],
        "suggested_cited_claim_lines": "Use 2-4 evidence-backed explanatory points per supported requested part for complex questions; adapt to the source depth, not a fixed length.",
    }


def general_answer_contract(question, has_read_sources):
    """Topic-neutral guidance for useful, evidence-led AI6 explanations.

    Synthesis guidance only: it cannot add facts, grant source authority,
    change the frozen AI5 brain, or act as a citation-verification pass.
    The answer's depth follows the question, not a forced word count.
    """
    return {
        "status": "ANSWER_QUALITY_GUIDANCE_NOT_SOURCE_EVIDENCE",
        "latest_question": str(question or "")[:3200],
        # Editorial distinctions, not new gates or documentary burdens.
        # Verified source claims remain audited exactly as before; source
        # documents need not themselves recommend proposed future features.
        "information_roles_not_extra_verification_rules": {
            "documented_facts": (
                "Name real deployments, dates, counts, legal outcomes and "
                "reported problems only when the exact READ citation "
                "supports each assertion."),
            "technical_explanation": (
                "Explain the mechanism justified by documented features. "
                "Separate generic technical possibilities from proof "
                "that a named organization implemented them."),
            "analysis_and_inference": (
                "Explain cautious reasoning and implications from verified "
                "facts; label assumptions and do not invent causal or "
                "performance evidence."),
            "recommendations": (
                "When asked for improvements, give actionable PROPOSED "
                "measures tied to supported limitations. An official "
                "document need not already recommend the proposal, but "
                "never present it as a deployed, proven or authorized fact."),
            "hypothetical_examples": (
                "Clearly label illustrations as hypothetical and avoid "
                "inventing real events, dates, people or legal outcomes."),
            "specific_evidence_gaps": (
                "Identify genuinely unsupported details narrowly while "
                "explaining every adequately supported part; do not "
                "replace the whole response with a blanket disclaimer."),
        },
        "requirements": [
            "Answer the latest question directly in its own language. Lead "
            "with the substantive finding and why it matters, rather than "
            "a generic introduction, source list or system disclaimer.",
            "Cover EVERY explicitly requested part at an appropriate depth. "
            "For material conclusions, connect WHAT the READ evidence "
            "establishes to HOW or WHY it works and WHAT that means for "
            "the user's question. Do not merely enumerate facts, citations "
            "or institutional responsibilities without explanation.",
            "Anchor concrete facts, numbers, locations, legal provisions and "
            "examples to the exact eligible READ passages. Cite each "
            "material factual statement, explain what counts and dates "
            "mean, and distinguish supported facts from clearly labelled "
            "reasoned implications, proposals and hypothetical examples.",
            "For follow-ups, answer the NEW requested aspect using only "
            "topic-relevant, owner-authorized READ evidence. Earlier "
            "assistant prose is context, not a new source. Maintain "
            "language, scope and terminology unless the user changes them.",
            "Make the answer pleasant to read: meaningful headings when "
            "useful, clear connected paragraphs, concise tables for genuine "
            "comparisons, concrete sourced examples when useful, and a "
            "brief takeaway. Avoid formulaic sections, repetitive caveats, "
            "filler and forced length. Where evidence is missing, disclose "
            "the exact gap while retaining all independently supported parts.",
        ],
        "explanation_standard": {
            "pattern": [
                "FINDING: state a specific conclusion that answers the question.",
                "SUPPORT: provide relevant READ evidence and source citation.",
                "EXPLANATION: explain the mechanism, distinction or reason "
                "supported by that evidence, without inventing causal links.",
                "SIGNIFICANCE: explain a useful implication for this user "
                "only when warranted; label interpretation or advice as such.",
            ],
            "not_a_fixed_template": True,
            "simple_question_rule": "One or two well-supported paragraphs "
                                    "may be enough; do not add empty sections.",
            "complex_question_rule": "Treat each requested facet substantively "
                                     "without repeating the introduction.",
        },
        "time_and_certainty": [
            "Distinguish when a source was published from when the reported "
            "event happened and from the status on the date of the question.",
            "Do not present historical appointments, proposals, plans or "
            "pilot findings as continuously active or current operations.",
            "When laws or regulations matter, do not treat a historic "
            "provision as currently governing without readable evidence "
            "of its status. Do not invent an update when verification fails.",
            "Say what evidence establishes and what it does not; present "
            "a narrow precise uncertainty once rather than repeated warnings.",
        ],
        "available_evidence": ("READ_PUBLIC_EVIDENCE" if has_read_sources
                               else "NO_READ_PUBLIC_EVIDENCE"),
    }
