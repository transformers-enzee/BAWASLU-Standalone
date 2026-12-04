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
REFERENCE=re.compile(r"(?<![\w.])[\w-][\w.-]*\.(?:pdf|docx|xlsx|csv)(?![\w])|\bKD-[\w-]+\b|\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b",re.I)
TITLE_INTENT=re.compile(r"\b(?:summari[sz]e|analyse|analyze|review|read|extract|compare|according to|based on|what does|in the document|from the document|ringkas(?:kan)?|rangkum|analisis|telaah|bandingkan|berdasarkan|menurut|dalam dokumen)\b",re.I)
EXPLICIT_LABEL=re.compile(r"\b(?:document (?:id|title|titled|named|number|reference)|file (?:named|titled)|reference number|(?:my|our) (?:uploaded|private|institutional) (?:file|document)s?|knowledge depository|id dokumen|judul dokumen|nomor (?:dokumen|referensi)|dokumen berjudul|berkas bernama)\b",re.I)
QUOTED_TITLE=re.compile(r'["“][^"”\n]{2,240}["”]')
COMPARE=re.compile(r"\b(?:compare|comparison|contrast|bandingkan|perbandingan|versus|vs)\b",re.I)
EXTERNAL=re.compile(r"\b(?:public|international|worldwide|external|internet|online|web|global|publik|internasional|dunia|eksternal)\b",re.I)

def matches(db,args,q,*,public_check=False):
    # Exact local metadata comparison only. No index or document content is
    # read here, and no other officer's titles or identifiers are queried.
    title_intent=public_check or bool(TITLE_INTENT.search(q) or EXPLICIT_LABEL.search(q) or QUOTED_TITLE.search(q))
    rows=db.execute(text("""SELECT d.id AS document_id,d.title,d.document_number,v.id AS version_id,v.filename,v.review_status,
        ("""+governance.current(args)+""") AS eligible
        FROM public.dania_knowledge_documents d JOIN public.dania_knowledge_versions v ON v.document_id=d.id
        WHERE """+governance.GEO+" AND "+governance.OWNER+"""
        AND (strpos(lower(:q),lower(v.filename))>0 OR
        strpos(lower(:q),lower(d.id))>0 OR strpos(lower(:q),lower(v.id))>0 OR
        (d.document_number<>'' AND strpos(lower(:q),lower(d.document_number))>0) OR
        (:title_intent AND d.title<>'' AND strpos(lower(:q),lower(d.title))>0))
        ORDER BY v.created_at DESC LIMIT 101"""),dict(args,q=q,today=governance.today(),title_intent=title_intent)).mappings().all()
    if len(rows)>100:raise HTTPException(422,"Too many matching document versions; specify the document ID.")
    candidates={}
    for row in rows:
        refs=[row["filename"],row["document_number"],row["document_id"],row["version_id"]]
        if title_intent:refs.append(row["title"])
        for ref in refs:
            if not ref:continue
            for m in re.finditer(r"(?<![\w.-])"+re.escape(ref)+r"(?![\w-]|\.[\w])",q,re.I):
                candidates.setdefault(m.span(),{})[row["version_id"]]=dict(row)
    # A title that is part of a longer filename or reference does not count
    # as a second document request.
    spans=[s for s in candidates if not any(x!=s and x[0]<=s[0] and x[1]>=s[1] for x in candidates)]
    groups=[list(candidates[s].values()) for s in spans]
    uncovered=any(not any(m.start()>=s and m.end()<=e for s,e in spans) for m in REFERENCE.finditer(q))
    # An explicitly quoted unknown title must not be silently ignored when
    # another requested document is accessible.
    if EXPLICIT_LABEL.search(q) or TITLE_INTENT.search(q):
        for m in QUOTED_TITLE.finditer(q):
            if not any(s>=m.start() and e<=m.end() for s,e in spans):uncovered=True
    return groups,uncovered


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
        "findings":[],"sources":[],"limitations":[message]})

def maybe_answer(db,user,grant,cfg,body,skip_generic=False):
    q=cfg["question"]
    explicit=bool(REFERENCE.search(q) or EXPLICIT_LABEL.search(q))
    # A request for an unspecified private library is not authorization to
    # retrieve its contents. Ask for a reference without enumerating files.
    generic=not skip_generic and bool(governance.is_library_overview(q))
    if not api.knowledge_enabled():
        if EXPLICIT_LABEL.search(q) or generic:raise HTTPException(503,"Knowledge Depository is disabled; no private reference was sent to public search.")
        return None
    try:api.ensure_schema(db)
    except HTTPException:
        if explicit or generic or TITLE_INTENT.search(q) and QUOTED_TITLE.search(q):raise
        return None
    args=api.params(user,grant,db)
    groups,unknown=matches(db,args,q)
    if not (explicit or groups or generic or unknown):return None
    if not groups:
        if explicit or unknown:
            return unavailable(cfg,body,"The requested document is unavailable or not authorized for AI retrieval. No document content was accessed and no worldwide search was performed.")
        return unavailable(cfg,body,"Specify an exact filename, document title, document ID or reference number. No documents were retrieved.")
    if not orchestrator.enabled():raise HTTPException(503,"Institutional research is disabled; no public search was performed.")
    rows=list({row["version_id"]:row for group in groups for row in group}.values())
    eligible=[row for row in rows if row["eligible"]]
    ids=list(dict.fromkeys(row["version_id"] for row in eligible))
    # Each literal reference must resolve to exactly one document family and
    # one eligible version. Reject ambiguous titles, inaccessible references
    # and explicitly selected pending/superseded versions.
    allowed=bool(ids) and len(ids)<=5 and not unknown and all(
        len({row["document_id"] for row in group})==1 and
        len({row["version_id"] for row in group if row["eligible"]})==1
        for group in groups)
    for row in rows:
        governance.audit(db,row["document_id"],row["version_id"],user.id,
            "AI_RETRIEVAL_ATTEMPT" if allowed and row["eligible"] else "AI_RETRIEVAL_DENIED")
    if rows:db.commit()
    if not allowed:
        # Reveal pending state only for an unambiguous, owner-scoped match.
        if not unknown and len(groups)==1 and len(rows)==1 and rows[0]["review_status"]=="PENDING_REVIEW":
            return unavailable(cfg,body,"Your document is pending approval and is not yet approved for AI retrieval. No document content was accessed and no worldwide search was performed.")
        LOG.info("DANIA private reference unavailable for account %s",user.id)
        return unavailable(cfg,body,"The requested document is unavailable, ambiguous or not authorized for AI retrieval. No document content was accessed and no worldwide search was performed.")
    wants_web=bool(EXTERNAL.search(q) and COMPARE.search(q)) or bool(orchestrator.PUBLIC_HINT.search(q) and re.search(r"\b(?:combine|cross.check|verify|compare|contrast|gabungkan|bandingkan|verifikasi|check|and|dan|with|dengan)\b",q,re.I))
    pub=body.get("publicQuery")
    confirmed=body.get("publicQueryConfirmed") is True
    use_web=bool(wants_web and pub and confirmed and cfg["source_mode"]!="SMARTRADAR_ONLY")
    if use_web:
        if not isinstance(pub,str) or not 1<=len(pub.strip())<=1000:
            raise HTTPException(422,"Enter a separate public research topic.")
        pub=pub.strip()
        public_matches,public_unknown=matches(db,args,pub,public_check=True)
        if public_matches or public_unknown or REFERENCE.search(pub) or not safe_for_public(pub) or orchestrator.PRIVATE_HINT.search(pub) or orchestrator.DOC_HINT.search(pub) or orchestrator.INTERNAL_HINT.search(pub) or pub.casefold()==q.casefold():
            raise HTTPException(422,"The public search topic must not contain private document references or internal information.")
    if wants_web and cfg["source_mode"]!="SMARTRADAR_ONLY" and not use_web:
        raise HTTPException(409,{"code":"DANIA_PUBLIC_QUERY_REQUIRED","message":"Confirm a separate public-only topic before comparing your private document with worldwide sources."})
    if wants_web and cfg["source_mode"]=="SMARTRADAR_ONLY":
        raise HTTPException(422,"Select a web-enabled source mode for the requested worldwide comparison. No research was performed.")
    result=orchestrator.answer(db,user,grant,{"question":q,"source_mode":"WEB_DOCUMENTS" if use_web else "DOCUMENTS_ONLY",
        "version_ids":ids,"public_query":pub if use_web else "","public_query_confirmed":use_web,
        "explicit_document_request":True},args,api.ensure_schema)
    for row in eligible:governance.audit(db,row["document_id"],row["version_id"],user.id,"AI_RETRIEVAL_COMPLETED",result["status"])
    db.commit()
    return response(cfg,body,result)
