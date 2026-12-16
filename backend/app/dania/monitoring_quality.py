"""Answer completeness checks for evidence-supported, per-item monitoring requests.

A completed review is not proof that the answer satisfied the user's question.
Use a structured model response, validate original-source provenance, and render
its substantive rows in the answer body before the API adds its coverage table.
"""
import re
from . import engine

_NUMBERS = {"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,
            "dua":2,"tiga":3,"empat":4,"lima":5,"enam":6,"tujuh":7,"delapan":8,"lapan":8,"sembilan":9,"sepuluh":10}
_COUNT = re.compile(r"\b(10|[2-9]|"+"|".join(_NUMBERS)+r")\s+(?:(?:key|main|top|major|primary|important|priority|prioritas|utama)\s+){0,3}(?:issues?|priorities|findings?|concerns?|risks?|recommendations?|isu|masalah|temuan|risiko|cadangan|rekomendasi)\b",re.I)
_WHY = re.compile(r"\b(?:why|explain|reason|importance|matters?|mengapa|kenapa|jelaskan|alasan|kepentingan)\b",re.I)
_EVIDENCE = re.compile(r"\b(?:evidence|citations?|sources?|supporting|bukti|sumber|rujukan)\b",re.I)


def item_count(question):
    q = str(question or "")
    match = _COUNT.search(q)
    if not match or not _WHY.search(q) or not _EVIDENCE.search(q):
        return 0
    value = match.group(1).lower()
    return int(value) if value.isdigit() else _NUMBERS[value]


def _validated_rows(raw, allowed):
    table = raw.get("table") if isinstance(raw,dict) else None
    if not isinstance(table,dict) or not isinstance(table.get("rows"),list):
        return [],["Return a structured item table."]
    good, issues, seen = [], [], set()
    for i,row in enumerate(table["rows"],1):
        if not isinstance(row,list) or len(row)!=4 or not all(isinstance(v,str) for v in row):
            issues.append("Item "+str(i)+" requires four text fields.")
            continue
        title,why,evidence,next_step = [v.strip() for v in row]
        normalized = re.sub(r"\W+"," ",title.casefold()).strip()
        cited = set(engine.SOURCE_TAG.findall(evidence))
        all_cited = set(engine.SOURCE_TAG.findall(" ".join(row)))
        if not normalized or normalized in seen:
            issues.append("Item "+str(i)+" has an empty or duplicate issue.")
            continue
        if len(why)<20 or len(engine.SOURCE_TAG.sub("",evidence).strip())<20 or len(next_step)<15:
            issues.append("Item "+str(i)+" lacks substantive rationale, evidence or verification steps.")
            continue
        if not cited or not all_cited.issubset(allowed):
            issues.append("Item "+str(i)+" needs supporting citations to reviewed original records, not a batch or invented ID.")
            continue
        seen.add(normalized)
        good.append((title,why,evidence,next_step))
    return good,issues


def _render(raw,rows,cfg):
    language=engine.general_response_language(cfg)
    labels={"English":("Why it matters","Supporting evidence","Further verification","Verification priorities, not established findings."),
            "Indonesian":("Mengapa penting","Bukti pendukung","Verifikasi lanjutan","Prioritas verifikasi, bukan temuan yang telah terbukti."),
            "Malay":("Mengapa penting","Bukti sokongan","Pengesahan lanjut","Keutamaan pengesahan, bukan dapatan yang telah terbukti.")}
    why,evidence,step,notice=labels.get(language,labels["English"])
    body=notice+"\n\n"+"\n\n".join(
        str(i)+". **"+title+"**\n\n**"+why+":** "+reason+"\n\n**"+evidence+":** "+proof+"\n\n**"+step+":** "+action
        for i,(title,reason,proof,action) in enumerate(rows,1))
    result=dict(raw or {})
    result["body"]=body
    result["table"]={"title":"","columns":[],"rows":[]}
    result["draft"]=""
    result["source_ids"]=list(dict.fromkeys(engine.SOURCE_TAG.findall(body)))
    return result


def synthesize(cfg,history,sources,scope,key,model,base,reviewed_ids):
    """At most three synthesis attempts, with audit against the same reviewed notes.
    No rerun of retrieval or review batches and no public search.
    """
    count=item_count(cfg.get("question"))
    if not count:
        return None
    allowed=set(reviewed_ids)
    prompt=dict(cfg)
    prompt["answer_quality_requirements"]=list(cfg.get("answer_quality_requirements") or [])+[
        "Provide exactly "+str(count)+" distinct requested issues/items, each with a substantive explanation of why it matters, a specific evidence description with exact original saved post citation tags, and a concrete human verification step.",
        "Use the answer table for these substantive items, with exactly four columns: Issue, Why it matters, Supporting evidence, Further verification. One item per row. Write all four fields in the user's language. Keep the table substantive; the application renders it in the main answer.",
        "For each evidence field include at least one exact original post ID from the reviewed batch notes using [[SOURCE-ID]]. Batch IDs and scope summaries alone are not evidence. Do not cite IDs absent from reviewed notes.",
        "Frame allegations as allegations, not findings. Do not infer coordinated activity, intent, personal authorship or a legal violation from repeated claims alone. Suggest neutral verification against original records; do not recommend action against individuals based on unverified claims.",
        "Do not put numerical processing coverage in the issue table; the application supplies those figures."]
    audit_cfg={**prompt,"answer_audit_sources":[r for r in engine.model_sources(prompt,sources) if r["eligible"]]}
    best=None
    best_rows=[]
    best_audit={"status":"GAPS_FOUND","items":[],"missing_requests":[]}
    last_status="MONITORING_SYNTHESIS_ERROR"
    attempts=0
    for attempt in range(3):
        attempts+=1
        try:
            raw,status=engine.generate(prompt,history,sources,"NOT_SELECTED",scope,key,model,base)
        except Exception:
            raw,status=None,"MONITORING_SYNTHESIS_ERROR"
        last_status=status
        if not isinstance(raw,dict) or status!="COMPLETE":
            if status in {"MODEL_NOT_CONFIGURED","MODEL_HTTP_400","MODEL_HTTP_401","MODEL_HTTP_403","MODEL_HTTP_404"}:
                break
            continue
        rows,gaps=_validated_rows(raw,allowed)
        if len(rows)!=count:
            gaps.append("Provide exactly "+str(count)+" distinct complete evidence-supported items; currently "+str(len(rows))+" validated.")
        rendered=_render(raw,rows[:count],cfg) if rows else raw
        audit={"status":"GAPS_FOUND","items":[],"missing_requests":gaps}
        if not gaps:
            # The same model is used in a separate audit call; this checks answer
            # completeness and evidence consistency, not independent fact truth.
            try:
                audit=engine.review_scope(audit_cfg,rendered,key,model,base)
            except Exception:
                audit={"status":"UNAVAILABLE","items":[],"missing_requests":[]}
            if audit.get("status")=="COVERED" and audit.get("items") and all(x.get("status")=="ANSWERED" for x in audit["items"]) and not audit.get("missing_requests"):
                return rendered,"COMPLETE",{**audit,"structural_items":count,"expected_items":count,"synthesis_attempts":attempts}
            gaps=list(audit.get("missing_requests") or []) or ["The independent answer completeness check was unavailable or did not confirm every obligation."]
        if best is None or len(rows)>=len(best_rows):
            best,best_rows,best_audit=rendered,rows,audit
        prompt["answer_revision"]={"unanswered_parts_to_address_or_explicitly_disclose":gaps,
                                    "previous_draft_to_rewrite_in_full_not_cite_as_evidence":engine._answer_text(rendered)[:12000]}
    if not best_rows:
        # A list of unsupported issue names is not an evidence-backed answer.
        # Keep the coverage trail, but do not substitute unvalidated claims.
        language=engine.general_response_language(cfg)
        message={"English":"The reviewed records are available, but I could not validate the requested issue-by-issue explanations and original supporting evidence. Please retry the synthesis.",
                 "Indonesian":"Catatan yang ditinjau tersedia, tetapi penjelasan tiap isu dan bukti asli yang diminta belum dapat divalidasi. Coba lagi.",
                 "Malay":"Rekod yang disemak tersedia, tetapi penjelasan setiap isu dan bukti asal yang diminta belum dapat disahkan. Cuba lagi."}
        best={"title":"SmartRadar","body":message.get(language,message["English"]),"draft":"","table":{"title":"","columns":[],"rows":[]},"open_questions":[],"source_ids":[],"follow_up_suggestions":[]}
    # Never convert an unverified/incomplete answer into a full pass.
    missing=list(best_audit.get("missing_requests") or [])
    if not missing:
        missing=["The requested per-item explanations and supporting evidence could not all be validated."]
    audit={**best_audit,"status":"GAPS_FOUND","missing_requests":missing,"structural_items":min(count,len(best_rows)),
           "expected_items":count,"synthesis_attempts":attempts}
    return best,("COMPLETE" if isinstance(best,dict) else last_status),audit
