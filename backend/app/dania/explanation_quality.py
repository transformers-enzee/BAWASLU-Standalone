"""Bounded answer-depth diagnostics for sourced DANIA General Research.

This helper changes neither the Build 199.9 reasoning prompt nor evidence
eligibility. The existing synthesis model receives its advisory diagnostics.
"""
import re

FACETS=(
 ("Process and decision points",r"\b(?:how|bagaimana|process|procedure|steps|workflow|proses|prosedur|penanganan|mekanisme)\b","actual stages prerequisites and decision points"),
 ("Roles and coordination",r"\b(?:roles?|responsibilit(?:y|ies)|duties|authority|coordination|peran|tugas|kewenangan|wewenang|koordinasi)\b","documented responsibilities and handoffs"),
 ("Reasons implications and limits",r"\b(?:why|mengapa|implications?|impact|effects?|risks?|limitations?|dampak|implikasi|batasan|risiko)\b","documented purpose implications and limits"),
)


def dimensions(question):
    q=str(question or "").strip()
    if len(q)<75 or not re.search(r"\b(?:explain|how|why|jelaskan|bagaimana|mengapa|analy[sz]e)\b",q,re.I):
        return []
    result=[(name,(q[:240]+" "+terms)[:470])
            for name,pattern,terms in FACETS if re.search(pattern,q,re.I)]
    return result if len(result)>=2 else []


def depth_issues(answer,cfg,sources):
    if (not isinstance(answer,dict) or cfg.get("mode")!="GENERAL_RESEARCH"
        or cfg.get("source_mode")!="WEB_ONLY" or cfg.get("recent")
        or answer.get("draft") or answer.get("charts")):
        return []
    q=str(cfg.get("question") or "")
    if re.search(r"\b(?:briefly|short answer|in one sentence|secara singkat)\b",q,re.I):
        return []
    aspects=dimensions(q)
    if not aspects and not re.search(
        r"\b(?:in.depth|comprehensive|detailed|terperinci|secara rinci|"
        r"differences?|comparison|compare|comparative|perbedaan|"
        r"perbandingan|bandingkan)\b",q,re.I):
        return []
    eligible=[s for s in sources if isinstance(s,dict) and s.get("id")
              and s.get("read_status")=="READ" and not s.get("duplicate_of")
              and s.get("type") in ("PUBLIC_OFFICIAL","PUBLIC_REPORT","ATTACHMENT_PDF","ATTACHMENT_DOCX")
              and len(str(s.get("excerpt") or ""))>=80]
    if len(eligible)<2:return []
    body=str(answer.get("body") or "")
    cited=set(re.findall(r"\[\[([A-Z0-9:_-]{3,80})\]\]",body))
    if not cited.intersection({s["id"] for s in eligible}):return []
    target=min(220,max(130,sum(min(1600,len(str(s.get("excerpt") or "")))
                               for s in eligible[:5])//16))
    if len(re.findall(r"\b[\w'-]+\b",body))>=target:return []
    parts=", ".join(name for name,_ in aspects) or "requested details"
    return ["Develop the answer using actual source evidence for: "+parts+
            ". Combine multiple relevant passages into a coherent explanation "
            "of processes responsibilities and implications. Keep referenced "
            "PDF material primary and public sources supporting. Cite factual "
            "claims accurately and distinguish documented facts from analysis "
            "and uncertainty. Do not invent outcomes or pad with source summaries."]


_SOURCE_HEADING=re.compile(
    r"(?im)^\s*(?:\#{1,4}\s*|\d+[.)]\s*)?"
    r"(?:\*\*)?(?:source|article|publication|report|"
    r"sumber|artikel|publikasi|laporan)\s*(?:no\.?\s*)?\d{1,2}\b")
_REASONING_BRIDGE=re.compile(
    r"\b(?:because|therefore|this means|as a result|in practice|"
    r"consequently|this matters|this distinction|in contrast|"
    r"oleh karena itu|karena|sebab|artinya|ini berarti|"
    r"dengan demikian|akibatnya|dalam praktik|sebaliknya|"
    r"kerana|justeru|oleh itu|kesannya)\b",re.I)


def narrative_issues(answer,cfg,sources):
    """Detect source-by-source digests that omit requested synthesis.

    This is an advisory revision signal only. Do not classify headings or
    lexical bridges as proof, nor reject a verified answer based on style.
    """
    if (not isinstance(answer,dict) or cfg.get("mode")!="GENERAL_RESEARCH"
            or cfg.get("source_mode")!="WEB_ONLY" or cfg.get("recent")
            or answer.get("draft") or answer.get("charts")):
        return []
    q=str(cfg.get("question") or "")
    if not (dimensions(q) or re.search(
            r"\b(?:explain|analy[sz]e|compare|jelaskan|analisis|"
            r"uraikan|perbandingan|bagaimana|mengapa)\b",q,re.I)):
        return []
    body=str(answer.get("body") or "")
    if len(_SOURCE_HEADING.findall(body))<2 or len(_REASONING_BRIDGE.findall(body))>=2:
        return []
    readable={s.get("id") for s in sources if isinstance(s,dict)
              and s.get("type") in ("PUBLIC_OFFICIAL","PUBLIC_REPORT")
              and s.get("read_status")=="READ" and not s.get("duplicate_of")}
    cited=set(re.findall(r"\[\[([A-Z0-9:_-]{3,80})\]\]",body))
    if len(cited & readable)<2:return []
    return [
        "The response groups material source-by-source without sufficiently "
        "explaining the relationships requested. Retain verified details but "
        "synthesize the documented process, responsible actors, reasons and "
        "implications across relevant readable sources. Distinguish which "
        "points are direct facts, supported analysis or unverified. Do not "
        "invent laws or outcomes, add unsupported citations or pad the answer."
    ]


def source_navigation(cfg,packet):
    """Map explicitly requested facets to independently readable source leads.

    The label is retrieval provenance, NOT claim-level verification.
    The strict citation reviewer remains authoritative for every assertion.
    """
    if (cfg.get("mode")!="GENERAL_RESEARCH" or
            cfg.get("source_mode")!="WEB_ONLY"):
        return []
    names=[name for name,_ in dimensions(cfg.get("question"))]
    if not names:return []
    rows=[r for r in packet if isinstance(r,dict) and r.get("eligible")
          and str(r.get("type") or "").startswith("PUBLIC_")
          and r.get("id") and str(r.get("excerpt") or "").strip()]
    mapped=[]
    for name in names:
        ids=[r["id"] for r in rows
             if name.casefold() in {
                 str(label).casefold() for label in r.get("search_dimensions") or []}]
        mapped.append({"requested_aspect":name,
                       "candidate_read_source_ids":ids[:5],
                       "meaning":"Research leads only; verify actual passage content"})
    return mapped
