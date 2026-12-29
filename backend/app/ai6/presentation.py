"""AI-6 answer presentation contract, isolated from shared AI-5 prompts.

Build a light, answer-specific structure without imposing a hard word count.
No independent evidence is created here and no model setting is changed.
"""
import re

from .quality import COMPARISON, compared_countries, is_legal_request
from .context import is_plenary_followup
from . import followup_quality

BRIEF = re.compile(
    r"\b(?:briefly|concise|in one sentence|short answer|in a nutshell|"
    r"secara singkat|ringkas saja|jawab singkat|secara ringkas|"
    r"jawapan ringkas|satu ayat)\b", re.I)
EXPLAIN_MORE = re.compile(
    r"\b(?:explain further|explain more|elaborate|expand on|"
    r"tell me more|jelaskan lebih lanjut|jelaskan lebih rinci|"
    r"terangkan lebih lanjut)\b", re.I)
PROCESS = re.compile(
    r"\b(?:detect|detection|prevent|prevention|handles?|handled|handling|"
    r"mendeteksi|deteksi|mencegah|pencegahan|menangani|penanganan|"
    r"proses|process|workflow|tindakan)\b", re.I)
DEPTH = re.compile(
    r"\b(?:detailed|in depth|in-depth|comprehensive|explain thoroughly|"
    r"secara mendalam|secara terperinci|lengkap|terperinci)\b", re.I)
ELECTION_CONTEXT = re.compile(r"\b(?:bawaslu|election|pemilu|pilkada|pelanggaran)\b", re.I)
CASE_INTAKE = re.compile(
    r"\b(?:alleged|suspected|complaint|reports?|findings?|case|cases|"
    r"laporan|temuan|dugaan|kasus|registrasi|registration)\b", re.I)
CASE_OUTCOME = re.compile(
    r"\b(?:decision|outcome|determination|follow[- ]?up|penanganan|"
    r"putusan|keputusan|tindak lanjut|sampai|hingga)\b", re.I)
CASE_HANDLING = re.compile(r"\b(?:handle|handles|handling|menangani|mengurus|memproses)\b", re.I)
CASE_QUESTION = re.compile(r"\b(?:how|bagaimana|gimana)\b", re.I)
EXAMPLE_HEADING = re.compile(
    r"(?im)^#{2,6}[ \t]+[^\n]*\b(?:practical example|hypothetical example|"
    r"contoh kasus|contoh penerapan|contoh|ilustrasi|illustration|"
    r"scenario|skenario)\b[^\n]*$")


def build_contract(question, history=(), dimensions=(), *,
                   selection_antecedent=False):
    """Return stable, JSON-serialisable answer-writing expectations.

    This is advisory guidance for synthesis, not an automatic completeness
    score or a guarantee that cited facts are true.
    """
    question = str(question or "")
    has_prior = bool(history)
    plenary_comparison = is_plenary_followup(question)
    decision_followup = bool(
        selection_antecedent and has_prior
        and followup_quality.decision_request(question))
    followup = has_prior and bool(
        EXPLAIN_MORE.search(question) or plenary_comparison
        or decision_followup)
    comparison = bool(COMPARISON.search(question))
    legal = is_legal_request(question)
    process = bool(PROCESS.search(question))
    # A complete case-lifecycle explanation is needed only when the user
    # asks about both intake/allegations and an outcome, not every AI or
    # social-media monitoring question.
    direct_case_question = bool(
        re.search(r"\bbawaslu\b", question, re.I)
        and CASE_QUESTION.search(question) and CASE_HANDLING.search(question))
    case_lifecycle = bool(
        process and ELECTION_CONTEXT.search(question)
        and CASE_INTAKE.search(question)
        and (CASE_OUTCOME.search(question) or direct_case_question))
    explicit_short = bool(BRIEF.search(question))
    countries = compared_countries(question)
    if decision_followup:
        kind = "selection_followup"
    elif comparison:
        kind = "comparative"
    elif legal:
        kind = "legal"
    elif process:
        kind = "operational_explanation"
    else:
        kind = "general_explanation"

    # Short prompts aren't necessarily short answers: complex multi-part
    # requests deserve explanatory detail even when the question is brief.
    if explicit_short:
        depth = "concise_but_complete"
    elif decision_followup:
        depth = "substantial_followup"
    elif comparison or legal or case_lifecycle or DEPTH.search(question) or (
            process and len(dimensions) > 1):
        depth = "substantial"
    elif followup:
        depth = "expanded_followup"
    else:
        depth = "balanced"

    instructions = [
        "Answer the latest question directly in the first substantive paragraph.",
        "Give enough context, mechanisms, evidence and implications to answer each "
        "requested part; never replace explanation with a list of source titles.",
        "Use meaningful headings only when they help navigation; avoid empty "
        "sections and stacked headings with no explanatory text.",
        "Do not repeat the same claim, number or caveat across the introduction, "
        "main sections and conclusion. Keep distinct facts and citations.",
        "Place each citation at the end of its supported sentence. Attribute "
        "allegations and distinguish documented facts from inference.",
        "Keep answer depth responsive to the question. Do NOT force a word "
        "limit or discard relevant verified explanations for brevity.",
    ]
    if kind == "selection_followup":
        instructions.extend([
            "This is a selection/ranking follow-up. Identify what the user "
            "means by 'which one' from the previous conversation before "
            "evaluating it. Give the answer up front: name a supported "
            "choice or precisely explain why no ranking is evidenced.",
            "Justify the decision against the relevant alternatives and "
            "the requested use case; distinguish factual descriptions "
            "of deployed tools from proposed future capabilities.",
            "Answer all explicitly asked strengths, weaknesses and "
            "practical application requirements with separate substantive "
            "explanation. Do not substitute platform statistics for a "
            "reasoned selection or end with generic human-review cautions.",
            "Cite verified READ sources for actual capabilities and "
            "observations. An earlier assistant answer is context only, "
            "never factual evidence. State missing evidence narrowly.",
        ])
    elif kind == "comparative":
        instructions.extend([
            "Compare the requested subjects on common criteria, identify "
            "meaningful differences, and discuss the implications instead of "
            "three unrelated country summaries.",
            "Address every specifically requested country with evidence where "
            "available, and state only genuine remaining source gaps.",
            "Use one compact table only when it improves a substantive "
            "comparison; do not repeat its full contents in prose.",
            "Provide practical recommendations if the user requests them.",
        ])
    elif kind == "legal":
        instructions.extend([
            "Organise statutory duties, powers and obligations distinctly; "
            "cite verified provisions, the relevant institution and jurisdiction.",
            "Explain what the legal duties mean operationally, rather than "
            "listing statute or source names without analysis.",
        ])
    elif kind == "operational_explanation":
        instructions.extend([
            "Organise around the actual requested stages or mechanisms and "
            "show who verifies evidence and who can take lawful action.",
            "Use a short concrete example only if it clarifies how a stage "
            "works; distinguish illustrative examples from real cases.",
        ])
    if plenary_comparison:
        instructions.extend([
            "The user asks for a side-by-side comparison of two distinct "
            "plenary decisions. Give BOTH stages substantive explanations: "
            "function, timing relative to registration/clarification, "
            "evidence examined and legally supported possible outcomes. "
            "A comparison table may follow but must not replace those details.",
            "When the READ primary law is supplied, cite Article 16(2) "
            "for the initial assessment plenary, Article 36(3) for "
            "the later kajian plenary, Article 37 for categories, and "
            "Articles 48(2) or 49(2) ONLY for their particular decisions. "
            "Do NOT claim Articles 48/49 govern every case type.",
            "Do not confuse the kajian awal deadline with a fixed deadline "
            "for the later plenary. Attribute any period ONLY when present "
            "in the cited READ source. Preserve prior context without "
            "treating an earlier assistant answer as legal evidence.",
        ])
    if case_lifecycle:
        instructions.extend([
            "When a verified READ primary passage covers Perbawaslu "
            "7/2022 Articles 15-17, present the initial plenary under "
            "Article 16 as a separate decision on kajian awal BEFORE "
            "registration under Article 17. A later plenary reviewing "
            "the examination's outcome is not a substitute for the "
            "initial plenary. Do not claim either legal step unless "
            "its cited source actually supports it.",
            "For a national Pemilu question requesting an example, prefer "
            "a relevant national Pemilu case supported by a READ official "
            "Bawaslu report. Use Pilkada cases only as clearly identified "
            "comparisons, and never apply their procedural deadlines "
            "or legal powers to Pemilu by analogy.",
            "For a general PEMILU report (not PILKADA), do not confuse the "
            "case narrative in agency news with the controlling statutory "
            "sequence. When the relevant READ primary text of Perbawaslu "
            "7/2022 supports it, explain filing, kajian awal under Pasal 15, "
            "initial plenary on kajian awal under Pasal 16, then registration "
            "under Pasal 17. Do NOT state registration comes before kajian "
            "awal as a general legal rule. Cite exact articles or deadlines "
            "only if actually present in eligible READ enacted legal text; "
            "otherwise disclose the remaining legal-source gap.",
            "For an election-violation case lifecycle, explain the sequence "
            "from the report or official finding through preliminary review, "
            "registration, evidence examination, classification, the competent "
            "decision or referral, and follow-up ONLY where supported by "
            "readable evidence. Distinguish early and final plenary decisions "
            "if supported; do not merge distinct legal procedures.",
            "Describe the purpose, responsible institution, evidence checks "
            "and possible outcome of each supported stage. Separate Bawaslu, "
            "Gakkumdu, DKPP, KPU and court authority when relevant, without "
            "implying that all routes use the same process.",
            "Include exact legal articles and working-day or calendar-day "
            "limits only when eligible READ primary legal text actually "
            "supports them; identify the election jurisdiction and avoid "
            "generalising Pemilu deadlines to Pilkada.",
            "Give one coherent, explicitly hypothetical example from report "
            "through possible disposition. Never invent investigative steps, "
            "criminal guilt or unsupported authority to fill source gaps. "
            "If some necessary stages lack evidence, label the outline "
            "partial rather than silently claiming complete coverage.",
        ])
    if followup:
        instructions.append(
            "Treat this as a continuation of the prior topic. Explain the "
            "new requested detail without restarting the entire background "
            "or treating earlier assistant prose as factual evidence.")
    if explicit_short:
        instructions.append(
            "Honor the request for a concise answer while including all "
            "material requested facts, caveats and relevant citations.")

    return {
        "version": "ai6_stage_c_v1",
        "kind": kind,
        "depth": depth,
        "is_followup": bool(followup),
        "selection_followup": bool(decision_followup),
        "followup_obligations": (
            followup_quality.requested_obligations(question)
            if decision_followup else []),
        "compared_countries": countries,
        "case_lifecycle": case_lifecycle,
        "instructions": instructions,
    }


def remove_adjacent_exact_duplicate_prose(answer):
    """Remove only identical immediately repeated long prose paragraphs.

    Never compress tables, headings, lists or code. Keep the original object
    and content unchanged if there is no exact adjacent duplication. This
    runs after citation sanitation and before source verification.
    """
    if not isinstance(answer, dict):
        return answer
    body = answer.get("body")
    if not isinstance(body, str) or "\n\n" not in body or "```" in body:
        return answer
    blocks = re.split(r"\n[ \t]*\n", body)
    kept = []
    dropped = False
    for block in blocks:
        stripped = block.strip()
        plain = (len(stripped) >= 140
                 and not re.match(r"^(?:[#>|*\-]|\d+[.)]\s)", stripped))
        if (plain and kept and stripped == kept[-1].strip()):
            dropped = True
            continue
        kept.append(block)
    if not dropped:
        return answer
    return {**answer, "body": "\n\n".join(kept)}


_ORDERED_ITEM = re.compile(r"^([ \t]{0,3})([0-9]{1,2})([.)])([ \t]+)(\S.*)$")
_NUMBERED_HEADING = re.compile(
    r"^([ \t]{0,3})(#{2,6})([ \t]+)([0-9]{1,2})([.)])([ \t]+)(\S.*)$")
_ANY_HEADING = re.compile(r"^[ \t]{0,3}(#{2,6})[ \t]+\S")


def _restore_numbered_heading_continuity(lines):
    """Repair surviving heading numbers, preserving their text and citations.

    Only renumber a group of two or more same-level numbered headings;
    reset groups at an unrelated heading of the same/higher rank.
    A deleted substantive stage is marked separately, not reconstructed.
    """
    fixed = list(lines)
    groups = []
    group = []
    depth = None

    def flush():
        if len(group) >= 2:
            for n, i in enumerate(group, 1):
                m = _NUMBERED_HEADING.fullmatch(lines[i])
                fixed[i] = (m.group(1) + m.group(2) + m.group(3)
                            + str(n) + m.group(5) + m.group(6) + m.group(7))
        group.clear()

    for i, line in enumerate(lines):
        numbered = _NUMBERED_HEADING.fullmatch(line)
        heading = _ANY_HEADING.match(line)
        if numbered:
            current = len(numbered.group(2))
            if depth is not None and current != depth:
                flush()
            depth = current
            group.append(i)
        elif heading:
            current = len(heading.group(1))
            if depth is not None and current <= depth:
                flush()
                depth = None
    flush()
    return fixed


def _numbered_headings(body):
    return [row for row in str(body or "").splitlines()
            if _NUMBERED_HEADING.fullmatch(row)]


def _mark_partial_sections(original, current, language):
    """Don't turn a source-deleted legal stage into a purported full sequence."""
    before = len(_numbered_headings(original))
    after = len(_numbered_headings(current))
    if before <= after or after == 0:
        return current
    notes = {
        "Indonesian": (
            "**Batasan tahapan:** Satu atau lebih bagian alur dihapus karena "
            "bukti sumbernya tidak memadai. Bagian yang tersisa bukan "
            "urutan hukum yang lengkap; periksa peraturan primer untuk "
            "menentukan tahap yang belum terverifikasi."
        ),
        "Malay": (
            "**Had peringkat:** Satu atau lebih peringkat digugurkan kerana "
            "bukti sumber tidak mencukupi. Bahagian selebihnya bukan "
            "prosedur undang-undang yang lengkap."
        ),
        "English": (
            "**Process limitation:** One or more stages were removed "
            "because supporting evidence was insufficient. The surviving "
            "sections do not establish a complete legal sequence."
        ),
    }
    note = notes.get(language, notes["English"])
    lines = current.splitlines()
    first = next((i for i, row in enumerate(lines)
                  if _NUMBERED_HEADING.fullmatch(row)), None)
    for i, row in enumerate(lines):
        m = _NUMBERED_HEADING.fullmatch(row)
        if m:
            # Unnumber partial sections instead of calling a surviving
            # 'Registration' section Step 1 after missing intake/review.
            lines[i] = m.group(1) + m.group(2) + m.group(3) + m.group(7)
    if first is not None:
        lines[first:first] = ["", note, ""]
    return "\n".join(lines)


def _restore_numbered_list_continuity(lines):
    """Reindex surviving Markdown list items, never restoring deleted facts.

    Called only on a post-audit answer with removed claims. Keep continuous
    list groups together across blank lines; stop at any non-list content.
    Do not touch headings, article references or fenced code.
    """
    repaired = list(lines)
    index = 0
    while index < len(lines):
        if not _ORDERED_ITEM.fullmatch(lines[index]):
            index += 1
            continue
        indexes = []
        cursor = index
        while cursor < len(lines):
            if not lines[cursor].strip():
                cursor += 1
                continue
            if not _ORDERED_ITEM.fullmatch(lines[cursor]):
                break
            indexes.append(cursor)
            cursor += 1
        if len(indexes) >= 2:
            numbers = [int(_ORDERED_ITEM.fullmatch(lines[i]).group(2))
                       for i in indexes]
            if numbers != list(range(1, len(indexes) + 1)):
                for number, pos in enumerate(indexes, 1):
                    found = _ORDERED_ITEM.fullmatch(lines[pos])
                    repaired[pos] = (
                        found.group(1) + str(number) + found.group(3)
                        + found.group(4) + found.group(5))
        index = max(cursor, index + 1)
    return repaired


def _repair_markdown_sections(body):
    """Close deletion gaps and remove orphan headings without adding facts."""
    if not isinstance(body, str) or not body.strip():
        return ""
    if chr(96) * 3 in body or "~~~" in body:
        return body.strip()
    normalized = body.replace("\r\n", "\n")
    normalized = re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", normalized)
    rows = normalized.split("\n")
    headings = re.compile(r"^[ \t]{0,3}#{2,6}[ \t]+\S")
    kept = []
    for index, row in enumerate(rows):
        if headings.match(row):
            following = rows[index + 1:]
            next_heading = next((i for i, item in enumerate(following)
                                 if headings.match(item)), len(following))
            if not any(item.strip() for item in following[:next_heading]):
                continue
        kept.append(row.rstrip())
    cleaned = "\n".join(_restore_numbered_heading_continuity(
        _restore_numbered_list_continuity(kept))).strip()
    return re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", cleaned)


def _example_step_count(body):
    """Count only numbered items inside an explicitly labelled example.

    A procedural source-audit may remove a whole step. Do not infer that
    reindexing the surviving items restores the original case chronology.
    """
    if not isinstance(body, str):
        return 0
    match = EXAMPLE_HEADING.search(body)
    if not match:
        return 0
    lines = body[match.end():].splitlines()
    count = 0
    for line in lines:
        if re.match(r"^[ \t]{0,3}#{2,6}[ \t]+\S", line):
            break
        if _ORDERED_ITEM.fullmatch(line):
            count += 1
    return count


def _mark_partial_example(original_body, repaired_body, language):
    """Disclose removed example steps; never add any procedural facts."""
    before = _example_step_count(original_body)
    after = _example_step_count(repaired_body)
    if not (before > after > 0):
        return repaired_body
    messages = {
        "English": (
            "**Illustration limitation:** One or more example steps were "
            "removed because their supporting evidence could not be "
            "verified. The surviving steps illustrate only the supported "
            "parts of this hypothetical process."
        ),
        "Indonesian": (
            "**Batasan ilustrasi:** Satu atau lebih langkah contoh dihapus "
            "karena bukti pendukungnya tidak dapat diverifikasi. Langkah "
            "yang tersisa hanya menggambarkan bagian proses hipotetis "
            "yang didukung sumber."
        ),
        "Malay": (
            "**Had ilustrasi:** Satu atau lebih langkah contoh dikeluarkan "
            "kerana bukti sokongannya tidak dapat disahkan. Langkah yang "
            "tinggal hanya menggambarkan bahagian proses andaian "
            "yang disokong sumber."
        ),
    }
    notice = messages.get(language, messages["English"])
    return EXAMPLE_HEADING.sub(
        lambda m: m.group(0) + "\n\n" + notice, repaired_body, count=1)


def repair_after_evidence_removal(answer, *, original=None, language="English"):
    """Non-generative post-verification repair; preserve source-safety gates.

    If unsupported numbered steps were removed from a hypothetical example,
    warn readers locally rather than letting renumbering imply completeness.
    """
    if not isinstance(answer, dict):
        return None
    result = {**answer}
    result["body"] = _repair_markdown_sections(answer.get("body", ""))
    if not result["body"]:
        return None
    if isinstance(original, dict):
        result["body"] = _mark_partial_sections(
            original.get("body", ""), result["body"], language)
        result["body"] = _mark_partial_example(
            original.get("body", ""), result["body"], language)
    if isinstance(answer.get("draft"), str):
        result["draft"] = _repair_markdown_sections(answer["draft"])
    return result



def plenary_comparison_missing_parts(answer):
    """Editorial QA04B gate, NOT a claim-to-source verification substitute.

    Use only when READ primary article groups 15-17 and 36-49 are already
    eligible. A model can correctly cite one paragraph and still omit a
    requested plenary. Require both citation groups and distinguish the
    early (pre-registration) from later (post-registration) stage, without
    forcing an invented statutory deadline for the later plenary.
    """
    from app.ai5 import engine
    from .law_sources import SOURCE_ID, FOLLOWUP_SOURCE_ID

    body = str((answer or {}).get("body") or "")
    refs = set(engine.SOURCE_TAG.findall(body))
    # A section heading such as "pleno setelah pemeriksaan" does not
    # explain the requested timing. Require the substantive body to do so.
    substantive = "\n".join(
        line for line in body.splitlines()
        if not re.match(r"^[ \t]*#{1,6}[ \t]+", line))
    folded = " ".join(substantive.lower().split())
    missing = []
    if SOURCE_ID not in refs:
        missing.append("cited_early_plenary")
    if FOLLOWUP_SOURCE_ID not in refs:
        missing.append("cited_later_plenary")
    if not re.search(r"\bkajian\s+awal\b", folded):
        missing.append("early_stage_function")
    if not re.search(
            r"\b(?:pemeriksaan|klarifikasi|kajian\s+dugaan\s+pelanggaran)\b",
            folded):
        missing.append("later_stage_function")
    if not re.search(
            r"(?:sebelum\s+(?:proses\s+)?(?:pencatatan\s+)?registrasi|"
            r"registrasi\s+(?:baru|setelah)\s+(?:dapat\s+)?"
            r"(?:dilakukan|dilaksanakan|pascakajian|kajian\s+awal)|"
            r"(?:kajian\s+awal|pleno\s+awal).{0,100}"
            r"(?:sebelum|pra[- ]?registrasi))",
            folded):
        missing.append("early_relative_timing")
    if not re.search(
            r"(?:setelah|sesudah|pasca[- ]?)\s+"
            r"(?:proses\s+)?(?:laporan\s+)?"
            r"(?:diregistrasi|registrasi|pemeriksaan|klarifikasi)|"
            r"(?:pemeriksaan|klarifikasi).{0,100}"
            r"(?:kemudian|selanjutnya|pleno\s+hasil\s+kajian)",
            folded):
        missing.append("later_relative_timing")
    if not re.search(r"\b(?:hasil|kesimpulan|klasifikasi|kategori)\b",
                     folded):
        missing.append("plenary_outcomes")
    return missing
