"""AI-5-inspired reasoning discipline for DANIA, without altering AI-5.

Read-only behavior parity: direct answer, evidence-supported reasoning,
contextual comparisons, practical implications, and depth appropriate to the
question. This is a DANIA-owned prompt/quality adapter, NOT an AI-5 import,
route, model upgrade or override of tool/data access.
"""
import re

_ANALYSIS=re.compile(
    r"\b(?:analy[sz]e|analysis|analisis|evaluate|evaluasi|assess|penilaian|"
    r"compare|comparison|perbandingan|bandingkan|versus|"
    r"advantages|disadvantages|dampak|impact|implikasi|"
    r"most frequently|recurring|tren(?:d)?|what changed|mengapa|why)\b",re.I)
_EXPLAIN=re.compile(
    r"\b(?:explain|jelaskan|uraikan|how|bagaimana|why|mengapa|"
    r"tugas|fungsi|wewenang|kewenangan|proses|procedure|prosedur|"
    r"peran|role|responsibilities|bagaimana cara)\b",re.I)
_COMPARISON=re.compile(
    r"\b(?:compar\w*|banding\w*|perbandingan|versus|vs\.?|"
    r"before and after|sebelum dan sesudah|antara .* dan )\b",re.I)
_SCENARIO=re.compile(
    r"\b(?:scenario|scenario-based|hypothetical|what if|"
    r"jika|apabila|bagaimana jika|case study|studi kasus|"
    r"misalnya|suppose)\b",re.I)
_STATISTICS=re.compile(
    r"\b(?:statistic\w*|statistik|percentage|persentase|"
    r"distribution|distribusi|chart|grafik|graph|bar chart|"
    r"line graph|pie chart|donut|jumlah .*tahun|"
    r"angka .*tahun|data bps|data kpu)\b",re.I)
_BULLET=re.compile(r"(?m)^\s*(?:[-*]\s+|\d+[.)]\s+)")
_CITATION=re.compile(r"\[\[([A-Z0-9:_-]{3,80})\]\]")
_WORD=re.compile(r"\b[\w'-]+\b",re.U)


def plan(cfg):
    q=str(cfg.get("question") or "")
    mode=str(cfg.get("mode") or "GENERAL_RESEARCH")
    level=("analysis" if _ANALYSIS.search(q) else
           "explanation" if _EXPLAIN.search(q) else "direct")
    comparison=bool(_COMPARISON.search(q))
    scenario=bool(_SCENARIO.search(q))
    numeric=bool(_STATISTICS.search(q) or cfg.get("chart_intent") or cfg.get("chart_first"))
    revision=bool(cfg.get("reference_turn_id") or cfg.get("answer_revision"))
    tasks=["Directly answer the CURRENT question in the user's language."]
    if level!="direct":
        tasks.extend(["Explain the main supported findings and their context.",
                      "Explain why the findings matter, with concrete examples when supported."])
    if comparison:tasks.append("Compare every requested subject using evidence for each, without forced numerical rankings.")
    if scenario:tasks.append("Apply supported criteria to the scenario, distinguishing facts from assumptions and next actions.")
    if revision:tasks.append("Use permitted earlier context to revise, not as an independent factual source.")
    if numeric:tasks.append("Preserve all verified numeric observations, comparability rules, and existing chart workflow.")
    if mode=="BAWASLU_ACTION":
        tasks.append("Respect the officer's jurisdiction, authorization, approval and escalation boundaries.")
    return {
        "depth":level,"comparison":comparison,"scenario":scenario,
        "numeric":numeric,"revision":revision,
        "response_mode":mode,"tasks":tasks,
    }


def prompt(cfg):
    """Add a small, explicit reasoning contract; never overwrite safeguards."""
    # This is an experimental DANIA-only, public WWW adapter. Never
    # modify the system prompt for AI-5, KD, SmartRadar or attached documents.
    if (not cfg.get("_dania_ai5_brain_active")
            or cfg.get("source_mode")!="WEB_ONLY"
            or cfg.get("mode")!="GENERAL_RESEARCH"):
        return ""
    p=plan(cfg)
    details=(" For explanatory or analytical questions, produce coherent, developed "
             "paragraphs containing evidence, interpretation and why each finding "
             "matters. Do not stop after listing sources or summarizing the first "
             "article. Compare evidence across distinct publications when available, "
             "including points of agreement, difference and remaining uncertainty. "
             "For quick factual questions, respond directly without padding. ")
    return ("\nDANIA reasoning discipline (adapted from the AI-5 answer approach; "
            "DANIA's source access and schema remain authoritative): "
            +" ".join(p["tasks"])+details+
            "Use source IDs only when supplied and eligible, with citations "
            "beside their supported claims. Do not invent or overstate source "
            "coverage, regulations, numbers, public sentiment or established "
            "violations. Avoid generic system-status or research-process "
            "boilerplate in the visible answer; if material evidence is missing, "
            "state the actual uncertainty concisely. Preserve separate retrieval "
            "modes, human authorization, document scope and chart validation.")


def depth_issues(raw,cfg,sources):
    """Detect objectively thin *normal* DANIA research replies for one retry.

    Never demand invented material, affect a specialized/statistical response,
    or turn missing source evidence into a compulsory word-count target.
    """
    if not cfg.get("_dania_ai5_brain_active") or not isinstance(raw,dict):
        return []
    if (cfg.get("mode")!="GENERAL_RESEARCH"
            or cfg.get("source_mode")!="WEB_ONLY"
            or cfg.get("chart_intent") or cfg.get("chart_first")):
        return []
    # An incomplete original coverage audit is a source-retrieval problem,
    # not a reason to force a longer answer or spend another model call.
    if any(isinstance(x,dict) and x.get("status") in ("MISSING","PARTIAL")
           for x in (cfg.get("research_coverage") or [])):
        return []
    if raw.get("draft") or raw.get("charts"):
        return []
    p=plan(cfg)
    if p["numeric"] or p["revision"] or p["depth"]=="direct":
        return []
    eligible={x.get("id") for x in sources if isinstance(x,dict) and
              x.get("read_status") in ("READ","SAVED_SNAPSHOT") and not x.get("duplicate_of")}
    eligible.discard(None)
    if not eligible:return []   # No externally verified material to elaborate.
    body=str(raw.get("body") or "")
    referenced=set(_CITATION.findall(body)) & eligible
    # If only one short source is available, don't force unsupported padding.
    if not referenced:return []
    word_count=len(_WORD.findall(body))
    target=115 if p["depth"]=="explanation" else 165
    if len(referenced)==1:target=min(target,90)
    if word_count>=target:return []
    return [
        "The substantive answer is disproportionately brief for its question "
        f"({word_count} words; supported depth target around {target}). "
        "Expand ONLY with directly relevant, eligible source-backed context, "
        "clear reasoning and implications. Retain every original caveat and "
        "citation; do not invent findings or merely repeat the same point."
    ]
