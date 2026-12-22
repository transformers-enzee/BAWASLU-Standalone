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
