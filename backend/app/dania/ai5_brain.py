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
_DETAILED=re.compile(
    r"\b(?:in[- ]depth|comprehensive|thorough|detailed|full explanation|"
    r"long(?:er)? answer|explain in detail|jelaskan secara rinci|"
    r"uraikan secara lengkap|secara mendalam|terperinci|huraikan dengan lengkap)\b",re.I)
_SOURCE_REQUEST=re.compile(
    r"\b(?:citations?|sources?|references?|sumber|rujukan|referensi|kutipan)\b",re.I)

_CITATION=re.compile(r"\[\[([A-Z0-9:_-]{3,80})\]\]")
_WORD=re.compile(r"\b[\w'-]+\b",re.U)


def comprehensive(question):
    """Recognize explicit depth requests and multi-part research questions."""
    q=str(question or "").strip()
    if _DETAILED.search(q):
        return True
    if len(q)<110:
        return False
    parts=[p.strip() for p in re.split(r"[?;]+",q) if len(p.strip())>=28]
    return len(parts)>=2 and bool(_EXPLAIN.search(q) or _ANALYSIS.search(q))


def _read_public_sources(sources):
    return [row for row in sources if isinstance(row,dict)
            and row.get("type") in ("PUBLIC_OFFICIAL","PUBLIC_REPORT")
            and row.get("read_status")=="READ" and not row.get("duplicate_of")
            and isinstance(row.get("excerpt"),str) and len(row["excerpt"].strip())>=70
            and row.get("id")]


def plan(cfg):
    q=str(cfg.get("question") or "")
    mode=str(cfg.get("mode") or "GENERAL_RESEARCH")
    level=("analysis" if _ANALYSIS.search(q) else
           "explanation" if _EXPLAIN.search(q) else "direct")
    comparison=bool(_COMPARISON.search(q))
    scenario=bool(_SCENARIO.search(q))
    numeric=bool(_STATISTICS.search(q) or cfg.get("chart_intent") or cfg.get("chart_first"))
    revision=bool(cfg.get("reference_turn_id") or cfg.get("answer_revision"))
    detailed=comprehensive(q)
    tasks=["Directly answer the CURRENT question in the user's language."]
    if level!="direct":
        tasks.extend(["Explain the main supported findings and their context.",
                      "Explain why the findings matter, with concrete examples when supported."])
    if detailed:
        tasks.append(
            "The user asks a multi-part or in-depth question: answer every requested "
            "part in its own substantive thematic explanation, not a brief summary. "
            "Where rich readable evidence supports it, develop roughly 300–500 "
            "useful words covering what the findings say, how they operate, who "
            "has authority, why they matter and concrete, sourced implications; "
            "do not extend a thin source or invent examples to reach a length.")
    if comparison:tasks.append("Compare every requested subject using evidence for each, without forced numerical rankings.")
    if scenario:tasks.append("Apply supported criteria to the scenario, distinguishing facts from assumptions and next actions.")
    if revision:tasks.append("Use permitted earlier context to revise, not as an independent factual source.")
    if numeric:tasks.append("Preserve all verified numeric observations, comparability rules, and existing chart workflow.")
    if mode=="BAWASLU_ACTION":
        tasks.append("Respect the officer's jurisdiction, authorization, approval and escalation boundaries.")
    return {
        "depth":level,"comprehensive":detailed,"comparison":comparison,"scenario":scenario,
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
             "For multi-part questions, distinguish each requested legal or institutional "
             "function when supported, including actual authority, process and handoff "
             "conditions rather than treating all responsibilities as identical. "
             "For BAWASLU-related questions, prefer substantive original BAWASLU "
             "publications by default when they were independently read. Users "
             "must not need to request the official website or citations. Honor "
             "explicit requests for independent, foreign or other source types. "
             "Never pretend that an unread URL or search snippet is proof. "
             "When BAWASLU duties are the topic, distinguish tugas (duties), "
             "wewenang (powers) and kewajiban (obligations), supervision stages, "
             "complaint handling, disputes, and referrals only to the extent "
             "substantiated by readable original sources. Never invent procedures "
             "or assert that a cited 2017 law was never amended. "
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
    # Partial coverage never authorizes invented detail. It also must not
    # suppress elaboration on OTHER independently read and cited evidence.
    if raw.get("draft") or raw.get("charts"):
        return []
    p=plan(cfg)
    official=bool(cfg.get("_dania_bawaslu_web_required"))
    if p["numeric"] or p["revision"] or (
            p["depth"]=="direct" and not p["comprehensive"] and not official):
        return []
    read=_read_public_sources(sources)
    eligible={x["id"] for x in read}
    if not eligible:return []  # No verified public evidence to develop.
    body=str(raw.get("body") or "")
    referenced=set(_CITATION.findall(body)) & eligible
    if not referenced:
        return (["Use independently read relevant official BAWASLU WWW passages "
                 "to substantiate the answer. Cite the source after each "
                 "material explanation, even when the user did not ask for "
                 "citations. Do not invent links or use unread search snippets."]
                if official else
                ["Use eligible independently read WWW sources and cite each "
                 "material finding. Do not invent sources or treat search snippets "
                 "as evidence."] if p["comprehensive"] or _SOURCE_REQUEST.search(cfg.get("question",""))
                else [])
    word_count=len(_WORD.findall(body))
    target=115 if p["depth"]=="explanation" else 165
    if p["comprehensive"]:
        # Depth scales with actual independently read passage volume, not with
        # the number of possible search leads or the length of the question.
        excerpt_chars=sum(min(2600,len(x["excerpt"])) for x in read[:8])
        target=max(125,min(350,excerpt_chars//9))
        if len(read)==1:target=min(target,300)
    elif len(referenced)==1:
        target=min(target,90)
    if official:
        # BAWASLU questions must not pass as one uncited line or a list of
        # generic assertions. Scale the target to available actual evidence.
        excerpt_chars=sum(min(2500,len(x["excerpt"])) for x in read[:6])
        floor=160 if p["depth"]!="direct" else 85
        target=max(target,floor)
        target=min(target,max(100,min(320,excerpt_chars//12)))
        if len(read)==1:target=min(target,160)
    if word_count>=target:return []
    return [
        "The substantive answer is disproportionately brief for its question "
        f"({word_count} words; evidence-sensitive depth target around {target}). "
        "Expand ONLY with distinct relevant points grounded in actual readable "
        "public passages. Explain how each requested aspect works, who has "
        "authority where supported, why it matters, and relevant limitations; "
        "cite the supporting passage for each section. Do not repeat points, "
        "fabricate examples or legal rules, or hide an unverified requested part."
    ]
