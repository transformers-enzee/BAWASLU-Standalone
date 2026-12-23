"""AI-6 answer presentation contract, isolated from shared AI-5 prompts.

Build a light, answer-specific structure without imposing a hard word count.
No independent evidence is created here and no model setting is changed.
"""
import re

from .quality import COMPARISON, compared_countries, is_legal_request

BRIEF = re.compile(
    r"\b(?:briefly|concise|in one sentence|short answer|in a nutshell|"
    r"secara singkat|ringkas saja|jawab singkat|secara ringkas|"
    r"jawapan ringkas|satu ayat)\b", re.I)
EXPLAIN_MORE = re.compile(
    r"\b(?:explain further|explain more|elaborate|expand on|"
    r"tell me more|jelaskan lebih lanjut|jelaskan lebih rinci|"
    r"terangkan lebih lanjut)\b", re.I)
PROCESS = re.compile(
    r"\b(?:detect|detection|prevent|prevention|handle|handling|"
    r"mendeteksi|deteksi|mencegah|pencegahan|menangani|penanganan|"
    r"proses|process|workflow|tindakan)\b", re.I)
DEPTH = re.compile(
    r"\b(?:detailed|in depth|in-depth|comprehensive|explain thoroughly|"
    r"secara mendalam|secara terperinci|lengkap|terperinci)\b", re.I)


def build_contract(question, history=(), dimensions=()):
    """Return stable, JSON-serialisable answer-writing expectations.

    This is advisory guidance for synthesis, not an automatic completeness
    score or a guarantee that cited facts are true.
    """
    question = str(question or "")
    has_prior = bool(history)
    followup = has_prior and bool(EXPLAIN_MORE.search(question))
    comparison = bool(COMPARISON.search(question))
    legal = is_legal_request(question)
    process = bool(PROCESS.search(question))
    explicit_short = bool(BRIEF.search(question))
    countries = compared_countries(question)
    if comparison:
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
    elif comparison or legal or DEPTH.search(question) or (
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
    if kind == "comparative":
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
        "compared_countries": countries,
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
    cleaned = "\n".join(kept).strip()
    return re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", cleaned)


def repair_after_evidence_removal(answer):
    """Non-generative post-verification layout repair for AI6 answers."""
    if not isinstance(answer, dict):
        return None
    result = {**answer}
    result["body"] = _repair_markdown_sections(answer.get("body", ""))
    if not result["body"]:
        return None
    if isinstance(answer.get("draft"), str):
        result["draft"] = _repair_markdown_sections(answer["draft"])
    return result
