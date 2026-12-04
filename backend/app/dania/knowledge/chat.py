"""Owner-scoped, explicitly referenced Knowledge Depository questions in normal DANIA chat.
Private results intentionally remain outside ordinary saved/shared chat context.
"""
import re
import secrets
import logging
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import text
from . import api, governance, orchestrator
from app.unified_ai.contract import safe_for_public

LOG=logging.getLogger(__name__)
REFERENCE=re.compile(r"(?<![\w.])[\w-][\w.-]*\.(?:pdf|docx|xlsx|csv)(?![\w])|\bKD-[\w-]+\b",re.I)
COMPARE=re.compile(r"\b(?:compare|comparison|contrast|bandingkan|perbandingan|versus|vs)\b",re.I)
EXTERNAL=re.compile(r"\b(?:public|international|worldwide|external|internet|online|web|global|publik|internasional|dunia|eksternal)\b",re.I)

def matches(db,args,q):
    # The database only returns metadata belonging to this account. Never
    # enumerate another owner's references, including for a denied request.
    rows=db.execute(text("""SELECT d.id AS document_id,d.document_number,v.id AS version_id,v.filename,
        ("""+governance.CURRENT+""") AS eligible
        FROM public.dania_knowledge_documents d JOIN public.dania_knowledge_versions v ON v.document_id=d.id
        WHERE """+governance.GEO+" AND "+governance.OWNER+"""
        AND (strpos(lower(:q),lower(v.filename))>0 OR
        (d.document_number<>'' AND strpos(lower(:q),lower(d.document_number))>0))
        ORDER BY v.created_at DESC LIMIT 101"""),dict(args,q=q,today=governance.today())).mappings().all()
    if len(rows)>100:raise HTTPException(422,"Too many matching document versions; specify a more precise filename.")
    found=[];spans=[]
    for row in rows:
        matched=False
        for ref in (row["filename"],row["document_number"]):
            if not ref:continue
            for m in re.finditer(r"(?<![\w.-])"+re.escape(ref)+r"(?![\w.-])",q,re.I):
                spans.append(m.span());matched=True
        if matched:found.append(dict(row))
    uncovered=any(not any(m.start()>=s and m.end()<=e for s,e in spans) for m in REFERENCE.finditer(q))
    return found,uncovered

def response(cfg,body,result):
    return JSONResponse(jsonable_encoder({
        "assistant":"DANIA AI","conversation_id":body.get("conversationId"),
        "turn_id":secrets.token_hex(16),"mode":cfg["mode"],"action_mode":cfg["action_mode"],
        "source_mode":cfg["source_mode"],"private_knowledge":result,
        "save_status":"PRIVATE_SESSION_ONLY","actions_executed":False,
    }),headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})

def unavailable(cfg,body,message):
    return response(cfg,body,{"status":"NO_EVIDENCE","selected_sources":["DOCUMENTS"],
        "source_status":{"DOCUMENTS":"NO_ELIGIBLE_PASSAGES","WEB":"NOT_SELECTED","INTERNAL":"NOT_SELECTED"},
        "findings":[],"sources":[],"limitations":[message],"public_fallback_available":cfg["source_mode"]!="SMARTRADAR_ONLY"})

def maybe_answer(db,user,grant,cfg,body,skip_generic=False):
    q=cfg["question"]
    explicit=bool(REFERENCE.search(q))
    generic=not skip_generic and bool(orchestrator.DOC_HINT.search(q) or governance.is_library_overview(q))
    if not api.knowledge_enabled():
        if explicit:raise HTTPException(503,"Knowledge Depository is disabled; no private reference was sent to public search.")
        return None
    # Ordinary DANIA fixtures and environments can use the pre-existing public
    # chat without knowledge migrations. Never bypass a failed explicit lookup.
    try:api.ensure_schema(db)
    except HTTPException:
        if explicit or generic:raise
        return None
    args=api.params(user,grant)
    rows,unknown=matches(db,args,q)
    if not (explicit or rows or generic):return None
    if not orchestrator.enabled():raise HTTPException(503,"Institutional research is disabled; no public search was performed.")
    if not rows and not explicit:
        return unavailable(cfg,body,"Mention the exact filename or document reference from your own Knowledge Depository.")
    eligible=[row for row in rows if row["eligible"]]
    # Ambiguous names across document families and unavailable references fail
    # closed rather than retrieving unrelated passages.
    families={row["document_id"] for row in rows}
    eligible_families={row["document_id"] for row in eligible}
    ids=list(dict.fromkeys(row["version_id"] for row in eligible))
    ambiguous=False
    for i,row in enumerate(eligible):
        for other in eligible[i+1:]:
            if row["document_id"]!=other["document_id"] and (row["filename"].casefold()==other["filename"].casefold() or
                (row["document_number"] and row["document_number"].casefold()==other["document_number"].casefold())):
                ambiguous=True
    allowed=bool(ids) and len(ids)<=5 and not unknown and not ambiguous and families==eligible_families
    for row in rows:
        governance.audit(db,row["document_id"],row["version_id"],user.id,
            "AI_RETRIEVAL_ATTEMPT" if allowed and row["eligible"] else "AI_RETRIEVAL_DENIED")
    if rows:db.commit()
    if not allowed:LOG.info("DANIA private reference unavailable for account %s",user.id)
    wants_web=bool(EXTERNAL.search(q) and COMPARE.search(q)) or bool(orchestrator.PUBLIC_HINT.search(q))
    pub=body.get("publicQuery")
    confirmed=body.get("publicQueryConfirmed") is True
    use_web=bool(pub and confirmed and cfg["source_mode"]!="SMARTRADAR_ONLY")
    if use_web:
        if not isinstance(pub,str) or not 1<=len(pub.strip())<=1000:
            raise HTTPException(422,"Enter a separate public research topic.")
        pub=pub.strip()
        public_matches,public_unknown=matches(db,args,pub)
        if public_matches or public_unknown or REFERENCE.search(pub) or not safe_for_public(pub) or orchestrator.PRIVATE_HINT.search(pub) or orchestrator.DOC_HINT.search(pub) or orchestrator.INTERNAL_HINT.search(pub) or pub.casefold()==q.casefold():
            raise HTTPException(422,"The public search topic must not contain private document references or internal information.")
    if allowed and wants_web and cfg["source_mode"]!="SMARTRADAR_ONLY" and not use_web:
        raise HTTPException(409,{"code":"DANIA_PUBLIC_QUERY_REQUIRED","message":"Confirm a separate public-only topic before comparing your private document with worldwide sources."})
    if not allowed and not use_web:
        return unavailable(cfg,body,"The referenced document is unavailable for AI retrieval. No document content was accessed. If your question can be answered independently, provide a public-only research topic.")
    if allowed:
        result=orchestrator.answer(db,user,grant,{"question":q,"source_mode":"WEB_DOCUMENTS" if use_web else "DOCUMENTS_ONLY",
            "version_ids":ids,"public_query":pub if use_web else "","public_query_confirmed":use_web},args,api.ensure_schema)
        for row in eligible:governance.audit(db,row["document_id"],row["version_id"],user.id,"AI_RETRIEVAL_COMPLETED",result["status"])
        db.commit()
    else:
        # The original private question and inaccessible reference do not leave
        # this path. Only the independently confirmed public topic is researched.
        result=orchestrator.answer(db,user,grant,{"question":pub,"source_mode":"WEB_ONLY"},args,api.ensure_schema)
        result["limitations"].insert(0,"Independent worldwide research only; the requested private document was unavailable and was not used.")
        result["source_status"]["DOCUMENTS"]="NO_ELIGIBLE_PASSAGES"
    if allowed and wants_web and cfg["source_mode"]=="SMARTRADAR_ONLY":
        result["limitations"].append("SmartRadar only excludes worldwide research. Select a web-enabled source mode for comparison.")
    return response(cfg,body,result)
