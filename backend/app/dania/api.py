"""DANIA AI independent API: general research ⇄ BAWASLU action, source controls,
permission-scoped attachments, retained context and real authenticated exports.
"""
import io
import os
import re
import secrets
import logging
from datetime import datetime,timezone
from fastapi import APIRouter,Depends,File,Form,UploadFile,HTTPException,Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.db import get_db
from app.auth import current_user
from app.access import profile,has
from app.models import User
from app.dania import attachments as parsers
from app.unified_ai.saved import collect as saved_research
from app.ai4.core import profile_context
from . import state,web,engine,export,persistence,response_actions

def dania_enabled():
    return os.getenv("BAWASLU_DANIA_ENABLED", "").strip().lower() in ("true", "1")


def require_dania_enabled():
    if not dania_enabled():
        raise HTTPException(404, "DANIA AI is disabled")


router=APIRouter(prefix="/api/dania-ai",tags=["DANIA AI general research"],
                 dependencies=[Depends(require_dania_enabled)])
LOG=logging.getLogger(__name__)

REWRITE=re.compile(
 r"^\s*(?:please\s+)?(?:shorten|rewrite|revise|reformat|rephrase|"
 r"edit|translate|turn (?:this|that|it|the above|the earlier|the latest)|"
 r"make (?:this|that|it) (?:a|an)|"
 r"summarize (?:this|that|it|the above)|summarise (?:this|that|it|the above)|"
 r"ringkas(?:lah|kan)?|persingkat|perbaiki|ubah(?:lah)?|"
 r"terjemahkan|jadikan|buat (?:ini|itu) menjadi|"
 r"export|convert to|put (?:this|it) into)\b",re.I)
APPLY=re.compile(r"^\s*(?:use (?:this|it|the findings) for bawaslu|"
                 r"how (?:does|can|would) (?:this|it) apply to (?:my|our) office|"
                 r"apply (?:this|it) to (?:my|our) office|"
                 r"bagaimana (?:hasil ini|ini|itu) (?:untuk|diterapkan)|"
                 r"terapkan (?:ini|hasil ini))\b",re.I)
ATTACHMENT_ONLY=re.compile(r"(?:the uploaded|attached (?:document|file)|this file|"
                            r"the PDF|this PDF|file terlampir|dokumen terlampir|berkas ini)",re.I)
NEW_EXTERNAL=re.compile(r"\b(latest|current|recent|verify online|search the web|"
                        r"check official|terbaru|terkini|cek online|"
                        r"cari di web|update|compare with news)\b",re.I)


class LinkInput(BaseModel):
    conversation_id:str
    url:str


def grant_for(db,user):
    p=profile(db,user)
    if not has(p,"view_intelligence"):
        raise HTTPException(403,"Active permission to view SmartRadar intelligence is required")
    return p


def needs_tools(cfg,prior,attached):
    q=cfg["question"]
    # Pure follow-up formatting or applying prior work NEVER starts a new
    # public search, including when source-mode permissions made the prior
    # answer unavailable. Disclose that missing context rather than searching.
    if REWRITE.search(q) or APPLY.search(q):
        return False
    if attached and ATTACHMENT_ONLY.search(q) and not NEW_EXTERNAL.search(q):
        return False
    return True


def display(row):
    return {key:row.get(key) for key in (
        "id","type","title","url","resolved_url","read_status","basis",
        "published_at","updated_at","consulted_at","section","reason",
        "reliability","duplicate_of","location_verified","within_period",
        "search_dimensions","document_type")}


def source_mode_filter(rows,mode,attached):
    return state.filter_evidence(rows,mode,{s["id"] for s in attached})




@router.get("/saved")
def saved_list(response:Response,user:User=Depends(current_user),db:Session=Depends(get_db)):
    response.headers['Cache-Control']='private, no-store'
    grant=grant_for(db,user)
    return persistence.list_saved(db,user,grant)


@router.post("/saved")
def saved_create(body:dict,response:Response,user:User=Depends(current_user),db:Session=Depends(get_db)):
    response.headers['Cache-Control']='private, no-store'
    grant=grant_for(db,user)
    return persistence.create_saved(db,user,grant,body.get("conversationId"),
        body.get("title") or "",body.get("draftRevisions") or {})




@router.post("/saved/{saved_id}/sync")
def saved_sync(saved_id:str,user:User=Depends(current_user),
               db:Session=Depends(get_db)):
    grant=grant_for(db,user)
    return persistence.sync_pending(db,user,grant,saved_id)


@router.get("/saved/{saved_id}")
def saved_open(saved_id:str,response:Response,user:User=Depends(current_user),
               db:Session=Depends(get_db)):
    response.headers['Cache-Control']='private, no-store'
    grant=grant_for(db,user)
    return persistence.open_saved(db,user,grant,saved_id)


@router.patch("/saved/{saved_id}")
def saved_rename(saved_id:str,body:dict,response:Response,user:User=Depends(current_user),
                 db:Session=Depends(get_db)):
    response.headers['Cache-Control']='private, no-store'
    grant=grant_for(db,user)
    return persistence.rename_saved(db,user,saved_id,body.get("title"),grant)


@router.patch("/saved/{saved_id}/draft")
def saved_draft(saved_id:str,body:dict,user:User=Depends(current_user),
                db:Session=Depends(get_db)):
    grant=grant_for(db,user)
    persistence._assert_current_scope(persistence._owned(db,user,saved_id),grant,db,user)
    return persistence.save_draft(db,user,saved_id,body.get("turnId"),
                                  body.get("editedDraft"))


@router.delete("/saved/{saved_id}")
def saved_delete(saved_id:str,user:User=Depends(current_user),
                 db:Session=Depends(get_db)):
    grant=grant_for(db,user)
    owned=persistence._owned(db,user,saved_id)
    cid=owned.conversation_id
    result=persistence.delete_saved(db,user,saved_id)
    try:state.remove_conversation(user,cid,grant)
    except HTTPException:pass
    return result


@router.post("/shared/preview")
def shared_preview(body:dict,user:User=Depends(current_user),
                   db:Session=Depends(get_db)):
    grant=grant_for(db,user)
    return persistence.share_preview(db,user,grant,body.get("conversationId"),
        body.get("scope"),body.get("turnId"),body.get("recipients"),
        body.get("includeResearchTrail",False))


@router.post("/shared")
def shared_create(body:dict,user:User=Depends(current_user),
                  db:Session=Depends(get_db)):
    grant=grant_for(db,user)
    return persistence.create_share(db,user,grant,body)


@router.get("/shared")
def shared_list(user:User=Depends(current_user),db:Session=Depends(get_db)):
    grant_for(db,user)
    return persistence.list_shares(db,user)


@router.get("/shared/view/{token}")
def shared_open(token:str,user:User=Depends(current_user),
                db:Session=Depends(get_db)):
    grant=grant_for(db,user)
    return persistence.open_share(db,user,grant,token)


@router.delete("/shared/{share_id}")
def shared_revoke(share_id:str,user:User=Depends(current_user),
                  db:Session=Depends(get_db)):
    grant_for(db,user)
    return persistence.revoke_share(db,user,share_id)


@router.post("/upload")
async def upload(conversation_id:str=Form(...),file:UploadFile=File(...),
                 user:User=Depends(current_user),db:Session=Depends(get_db)):
    grant=grant_for(db,user)
    raw=await file.read(parsers.MAX_BYTES+1)
    return {"attachment":state.add_file(user,conversation_id,grant,file.filename or "",raw),
            "retention":"IN_PROCESS_UP_TO_12_HOURS"}


@router.post("/link")
def link(body:LinkInput,user:User=Depends(current_user),db:Session=Depends(get_db)):
    grant=grant_for(db,user)
    return {"attachment":state.add_link(user,body.conversation_id,grant,body.url)}


@router.get("/attachments/{conversation_id}")
def attachments(conversation_id:str,user:User=Depends(current_user),
                db:Session=Depends(get_db)):
    grant=grant_for(db,user)
    return {"attachments":state.attachment_list(user,conversation_id,grant),
            "retention":"IN_PROCESS_UP_TO_12_HOURS"}


@router.delete("/attachments/{conversation_id}/{attachment_id}")
def remove_attachment(conversation_id:str,attachment_id:str,
                      user:User=Depends(current_user),db:Session=Depends(get_db)):
    grant=grant_for(db,user)
    return state.remove_file(user,conversation_id,grant,attachment_id)


@router.delete("/conversation/{conversation_id}")
def clear(conversation_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    grant=grant_for(db,user)
    return state.remove_conversation(user,conversation_id,grant)


@router.post("/chat")
def chat(body:dict,user:User=Depends(current_user),db:Session=Depends(get_db)):
    grant=grant_for(db,user)
    cfg=engine.validate(body,grant)
    # Institutional questions entered in the normal chat must not accidentally
    # become public queries or persist private content in general chat history.
    from .knowledge.api import knowledge_enabled
    from .knowledge import orchestrator as knowledge_orchestrator
    q=cfg["question"]
    from .knowledge.chat import maybe_answer,WWW_ONLY_REQUEST,PDF_ONLY_REQUEST,explicit_public_override
    from .research_policy import default_monitoring,source_weights,legal_topic
    pdf_only=bool(PDF_ONLY_REQUEST.search(q))
    public_override=bool(WWW_ONLY_REQUEST.search(q)) or body.get("explicitWebOnly") is True
    if public_override:
        if PDF_ONLY_REQUEST.search(q):raise HTTPException(422,"Choose either PDF-only or WWW-only research.")
        prior_private=state.private_context(user,body.get("conversationId"),grant)
        safe_query=explicit_public_override(q if WWW_ONLY_REQUEST.search(q) else q+" WWW only",prior_private)
        # The ordinary public path does not consume private turns. A fixed
        # topic replaces any private document reference before web research.
        if safe_query:cfg["question"]=q=safe_query
        cfg["source_mode"]="WEB_ONLY"
        cfg["source_weights"]=source_weights(explicit="WWW_ONLY")
        if prior_private and cfg["reference_turn_id"]==prior_private["turn_id"]:cfg["reference_turn_id"]=None
        private=None
    else:
        private=maybe_answer(db,user,grant,cfg,body,skip_generic=bool(cfg["reference_turn_id"] or REWRITE.search(q) or APPLY.search(q) or ATTACHMENT_ONLY.search(q)))
    if private is not None:return private
    if cfg.get("default_research") and not public_override:
        if default_monitoring(q):cfg["source_mode"]="WEB_SMARTRADAR"
        cfg["source_weights"]=source_weights(monitoring=cfg["source_mode"]=="WEB_SMARTRADAR")
    if knowledge_enabled():
        if knowledge_orchestrator.INTERNAL_HINT.search(q) and not knowledge_orchestrator.CONCEPTUAL.search(q) and cfg["source_mode"]=="WEB_ONLY" and not cfg["reference_turn_id"]:
            raise HTTPException(422,"Select Web + SmartRadar or SmartRadar only for authorized operational intelligence. No private operational query was sent to public research.")
    cfg["evidence_intent"]=web.evidence_intent(cfg["question"])
    conversation_id=body.get("conversationId")
    edited_draft=body.get("editedDraft") or ""
    if not isinstance(edited_draft,str) or len(edited_draft)>16000:
        raise HTTPException(422,"Edited draft must be at most 16000 characters")
    if edited_draft and not cfg["reference_turn_id"]:
        raise HTTPException(422,"Edited draft requires a referenced DANIA AI turn")
    state.conversation(user,conversation_id,grant,True)
    state.clear_private_active(user,conversation_id,grant)
    before=state.turns(user,conversation_id,grant)
    if cfg.get("default_research") and not public_override and cfg.get("reference_turn_id"):
        target=next((t for t in before if t.get("turn_id")==cfg["reference_turn_id"]),None)
        if target and target.get("used_saved"):
            cfg["source_mode"]="WEB_SMARTRADAR"
            cfg["source_weights"]=source_weights(monitoring=True)
    attached=[] if public_override else state.attachments_for(user,conversation_id,grant)
    if pdf_only:
        attached=[s for s in attached if s.get("type")=="ATTACHMENT_PDF"]
        if not attached:
            raise HTTPException(422,"Select an authorised Knowledge Depository PDF or upload a PDF for PDF-only research. No public search was performed.")
        cfg["source_mode"]="WEB_ONLY"
        cfg["source_weights"]=source_weights(explicit="PDF_ONLY")
        before=[]
        cfg["reference_turn_id"]=None
    attached_ids={s["id"] for s in attached}
    if ATTACHMENT_ONLY.search(cfg["question"]) and re.match(r"^\s*(?:please\s+)?(?:summari[sz]e|analyse|analyze|review|read|compare|extract|ringkas(?:kan|lah)?|analisis|bandingkan|telaah)\b",cfg["question"],re.I) and not any(s.get("type") in ("ATTACHMENT_PDF","ATTACHMENT_DOCX","ATTACHMENT_TXT") for s in attached):
        raise HTTPException(422,"Upload or reattach the requested document in this conversation before asking DANIA to analyse it.")
    last=state.latest_relevant(before,cfg["source_mode"],attached_ids)
    if cfg["reference_turn_id"]:
        selected=next((t for t in before if t["turn_id"]==cfg["reference_turn_id"]),None)
        if not selected:raise HTTPException(404,"Referenced DANIA AI turn not found")
        if cfg["source_mode"]=="WEB_ONLY" and selected.get("used_saved"):
            raise HTTPException(409,"The referenced turn used saved SmartRadar data. Select a mode that permits it.")
        if cfg["source_mode"]=="SMARTRADAR_ONLY" and selected.get("used_public"):
            raise HTTPException(409,"That turn used live public research. Select a mode permitting public sources.")
        if any(str(src.get("type","")).startswith("ATTACHMENT_") and
               src["id"] not in attached_ids for src in selected.get("sources",[])):
            raise HTTPException(409,"The referenced turn used a removed attachment. Create a new answer first.")
        last=selected
    use_tools=not pdf_only and needs_tools(cfg,last,attached)
    key=os.getenv("OPENAI_API_KEY","").strip()
    model=(os.getenv("OPENAI_DANIA_MODEL") or os.getenv("OPENAI_AI5_MODEL") or os.getenv("OPENAI_MODEL") or "gpt-4.1-mini").strip()
    base=(os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").strip()
    public={"status":"NOT_SELECTED","sources":[],"as_of":None,"attempts":[]}
    saved=[];warnings=[]
    # Retrieve authorized monitoring data locally first; never turn stored
    # evidence, registry names, or internal project labels into public queries.
    monitoring_handled=False
    if cfg["source_mode"]!="WEB_ONLY" and use_tools:
        from .monitoring import collect as monitoring_research
        saved,warnings,monitoring_handled=monitoring_research(
            db,grant,cfg["question"],today=cfg["today"],
            prior_question=str(last.get("question","")) if last else "",
            force=cfg["source_mode"]=="SMARTRADAR_ONLY",
            batch_mixed=cfg["source_mode"]=="WEB_SMARTRADAR")
    monitoring_public_boundary=monitoring_handled or bool(last and last.get("used_saved") and cfg["source_mode"]=="WEB_SMARTRADAR")
    if cfg["source_mode"]!="SMARTRADAR_ONLY":
        if use_tools:
            if monitoring_public_boundary:
                # A safe, independent public context query must not contain
                # any internal record content, names, or question fragments.
                public=web.research("Official Indonesian electoral oversight procedures and public evidence verification guidance",key,model,base,cfg["today"],cfg["recent"])
                warnings.append("Public research uses general official oversight context; internal monitoring terms and evidence were not sent to the web.")
            else:
                public=web.research(cfg["question"],key,model,base,cfg["today"],cfg["recent"])
        elif last:
            kept=source_mode_filter(last.get("sources",[]),cfg["source_mode"],attached)
            prior_public=[r for r in kept if str(r.get("type","")).startswith("PUBLIC_")]
            public={"status":"PRIOR_READ_SNAPSHOT" if prior_public else "NOT_NEEDED",
                    "sources":prior_public,"as_of":last.get("searched_at"),
                    "attempts":[{"phase":"follow-up","status":"PREVIOUSLY_READ",
                                 "discovered":len(prior_public)}]}
        else:public["status"]="NOT_NEEDED"
    if cfg["source_mode"]!="WEB_ONLY":
        if use_tools:
            if not monitoring_handled:
                saved,warnings=saved_research(db,grant,cfg["question"],{
                    "smartRadar":True,"legalReferences":True},None)
        elif last:
            saved=[s for s in source_mode_filter(last.get("sources",[]),
                    cfg["source_mode"],attached) if str(s.get("type","")).startswith("SAVED_")]
    if public["status"] not in ("NOT_SELECTED","READ_SOURCES_AVAILABLE",
                               "PRIOR_READ_SNAPSHOT","NOT_NEEDED"):
        warnings.append("Public search unavailable or insufficient ("+public["status"]+
                        "); no internal records were substituted for a Web-only request.")
    if public["status"]=="PRIOR_READ_SNAPSHOT":
        warnings.append("This revision uses earlier read public pages; no new search was run.")
    if not use_tools and not last and before:
        warnings.append("Earlier material is unavailable under this source setting. "
                        "Switch back to a permitted source mode or provide a redacted excerpt.")
    if not use_tools and last:
        # Preserve manually provided file/link content (active only), and
        # sources from the referenced result rather than creating new links.
        relevant=source_mode_filter(last.get("sources",[]),cfg["source_mode"],attached)
        base_sources=relevant+[s for s in attached if s["id"] not in
                               {x["id"] for x in relevant}]
    else:
        base_sources=[*public["sources"],*saved,*attached]
    combined=source_mode_filter(base_sources,cfg["source_mode"],attached)
    cfg["research_dimensions"]=public.get("dimensions",[])
    cfg["research_coverage"]=public.get("coverage",[])
    cfg["comparative_coverage"]=public.get("comparative_coverage")
    smart_review=cfg["source_mode"] in ("SMARTRADAR_ONLY","WEB_SMARTRADAR") and use_tools and monitoring_handled
    if smart_review:
        from .monitoring import exhaustive_request
        coverage_scopes=[{"source_id":r["id"],"title":r["title"],**r["monitoring_coverage"],
                          **({"sentiment":r["sentiment_summary"]} if "sentiment_summary" in r else {})}
                         for r in combined if isinstance(r.get("monitoring_coverage"),dict)]
        supplied=[r for r in engine.model_sources(cfg,combined) if r["eligible"] and r["type"]=="SAVED_SOCIAL"]
        cfg["monitoring_coverage"]={"scopes":coverage_scopes,"exhaustive_requested":exhaustive_request(cfg["question"]),
            "matching":sum(r["total"] for r in coverage_scopes),
            "retrieved":sum(r.get("type")=="SAVED_SOCIAL" for r in combined),"supplied_directly":len(supplied),
            "counting_note":"Source groups across modules and relations may overlap; this is not a unique post count."}
    packet=engine.model_trace(cfg,combined)
    cfg["comparative_evidence_summaries"]=[
        {"title":p.get("title",""),"date":p.get("publication_date",""),
         "dimensions":p.get("search_dimensions",[]),
         "excerpt":p.get("excerpt_preview","")[:520]}
        for p in packet.get("passages",[])[:14]]

    history=state.history_context(before,cfg["source_mode"],attached_ids)
    if cfg["reference_turn_id"] and last and last not in before[-7:]:
        history.append({"question":last["question"],
                        "answer":str(last["answer"].get("body") or "")[:3500],
                        "draft":str(last["answer"].get("draft") or "")[:2200],
                        "open_questions":(last["answer"].get("open_questions") or [])[:4],
                        "comparison":(last["answer"].get("table") or {}).get("rows",[])[:6],
                        "source_ids":[x["id"] for x in combined][:16],
                        "mode":last.get("mode")})
    if edited_draft:
        history.append({"question":"User-edited previous draft, not a new factual source",
                        "draft":edited_draft,
                        "source_ids":[x["id"] for x in combined][:16],
                        "mode":last.get("mode") if last else "GENERAL_RESEARCH"})
    # Fresh monitoring retrieval already resolves genuine follow-ups against
    # the previous question. Do not give the synthesis unrelated historical
    # answers or evidence from another project/profile as a second input.
    if smart_review and not edited_draft:
        history=[]
    # Exact project inventory is a scoped database read, not a model inference.
    # Keep this deterministic path exclusive to SmartRadar only.
    inventory=None
    if cfg["source_mode"]=="SMARTRADAR_ONLY" and use_tools and monitoring_handled:
        from .monitoring import inventory_answer
        inventory=inventory_answer(cfg["question"],combined,engine.general_response_language(cfg))
    batched=None
    batch_sources=[]
    if inventory is not None:
        generated,status=inventory,"COMPLETE"
    else:
        if smart_review and (cfg["monitoring_coverage"]["exhaustive_requested"] or cfg["source_mode"]=="WEB_SMARTRADAR"):
            from .monitoring_analysis import analyze
            batched=analyze(cfg,history,combined,profile_context(grant),key,model,base)
        if batched is not None:
            generated,status,batch_sources,batch_meta=batched
            cfg["monitoring_coverage"].pop("supplied_directly",None)
            cfg["monitoring_coverage"].update(batch_meta)
            cfg["monitoring_coverage"]["reviewed"]=len(batch_meta["reviewed_ids"])
            if batch_meta["failures"]:
                warnings.append("Some SmartRadar review batches failed or omitted records; full review is incomplete.")
            combined=combined+[r for r in batch_sources if r["id"] not in {x["id"] for x in combined}]
        else:
            generated,status=engine.generate(cfg,history,combined,public["status"],
                                             profile_context(grant),key,model,base)
    answer_audit={"status":"NOT_RUN","items":[],"missing_requests":[]}
    if batched is not None and batch_meta.get("answer_quality"):
        answer_audit=batch_meta["answer_quality"]
    # An independent completeness pass prevents the synthesis model from silently
    # abandoning individual parts of a broad user question.
    multi_part=len(cfg.get("research_dimensions") or [])>1 or bool(web.BROAD.search(cfg["question"])) or legal_topic(cfg["question"])
    if inventory is None and batched is None and use_tools and key and multi_part and status=="COMPLETE":
        cfg["answer_audit_sources"]=[s for s in engine.model_sources(cfg,combined) if s["eligible"]]
        answer_audit=engine.review_scope(cfg,generated,key,model,base)
        missing_evidence=answer_audit.get("missing_requests") or []
        buried_findings=engine.main_answer_evidence_gaps(generated)
        unused_observations=engine.undiscussed_comparative_observations(
            cfg,generated,combined)
        missing=list(dict.fromkeys(
            missing_evidence+buried_findings+unused_observations))
        if missing:
            # If the model already received the evidence but relegated useful
            # figures to caveats, rewrite first: no redundant paid search.
            if cfg["source_mode"]!="SMARTRADAR_ONLY" and missing_evidence and not monitoring_public_boundary:
                known={str(s.get("url") or "").split("#")[0] for s in combined}
                rescue=web.fill_answer_gaps(cfg["question"],missing_evidence,key,model,base,
                                            cfg["today"],known)
                public["attempts"].extend(rescue.get("attempts",[]))
                fresh=rescue.get("sources") or []
                public["sources"].extend(fresh)
                selected={str(r.get("url") or "").split("#")[0]:r for r in fresh}
                for attempt in rescue.get("attempts",[]):
                    for lead in attempt.get("leads",[]):
                        page=selected.get(str(lead.get("url") or "").split("#")[0])
                        lead["selected"]=bool(page)
                        lead["read_status"]=page.get("read_status","UNKNOWN") if page else "NOT_READ"
                        lead["reason"]=(page.get("reason","") if page else
                            "Not opened: duplicate or bounded page selection")
                # Newly discovered evidence must reach the revised answer model
                # before older, less relevant pages exhaust its 34-source budget.
                combined=source_mode_filter([*fresh,*combined],cfg["source_mode"],attached)
                if fresh and cfg.get("research_dimensions"):
                    cfg["research_coverage"]=web.evaluate_coverage(
                        cfg["research_dimensions"],public["sources"],key,model,base)
                    public["coverage"]=cfg["research_coverage"]
                    criterion=web.qualitative_comparison_requirement(
                        cfg["question"],cfg.get("evidence_intent"))
                    if criterion:
                        cfg["comparative_coverage"]=web.evaluate_coverage(
                            [criterion],public["sources"],key,model,base)[0]
                        public["comparative_coverage"]=cfg["comparative_coverage"]
                    packet=engine.model_trace(cfg,combined)
                    cfg["comparative_evidence_summaries"]=[
                        {"title":p.get("title",""),"date":p.get("publication_date",""),
                         "dimensions":p.get("search_dimensions",[]),
                         "excerpt":p.get("excerpt_preview","")[:520]}
                        for p in packet.get("passages",[])[:14]]
            cfg["answer_revision"]={
                "unanswered_parts_to_address_or_explicitly_disclose":missing,
                "previous_draft_to_rewrite_in_full_not_cite_as_evidence":
                    engine._answer_text(generated)[:9000]}
            revised,revision_status=engine.generate(cfg,history,combined,
                                   public["status"],profile_context(grant),
                                   key,model,base)
            if revision_status=="COMPLETE":
                generated=revised
                cfg["answer_audit_sources"]=[s for s in engine.model_sources(cfg,combined) if s["eligible"]]
                answer_audit=engine.review_scope(cfg,generated,key,model,base)
                buried=(engine.main_answer_evidence_gaps(generated)+
                        engine.undiscussed_comparative_observations(
                            cfg,generated,combined))
                if buried:
                    answer_audit["status"]="GAPS_FOUND"
                    answer_audit["missing_requests"]=list(dict.fromkeys(
                        (answer_audit.get("missing_requests") or [])+buried))
            else:
                warnings.append("Completeness revision unavailable ("+
                                revision_status+"); retaining first answer.")
    evidence_trace=engine.model_trace(cfg,combined)
    if batched is not None:
        synthesis_cfg={**cfg,"monitoring_batch_synthesis":True}
        evidence_trace=engine.model_trace(synthesis_cfg,batch_sources)
        evidence_trace["source_ids"]=list(dict.fromkeys(batch_meta["reviewed_ids"]+evidence_trace["source_ids"]))
        evidence_trace["excluded_source_ids"]=[r["id"] for r in combined if r["id"] not in evidence_trace["source_ids"]]
    incomplete=[r["name"] for r in cfg["research_coverage"]
                if r.get("status")!="COVERED"]
    if incomplete:
        warnings.append("Research coverage remains incomplete: "+", ".join(incomplete[:6]))
    before_quality=generated
    if inventory is not None or batched is not None:
        pass  # Preserve exact or batch-grounded output; no rewrite with a truncated packet.
    elif cfg["mode"]=="GENERAL_RESEARCH":
        generated,status,quality_issues=engine.ensure_general_answer_quality(generated,status,cfg,history,combined,public["status"],profile_context(grant),key,model,base)
        if quality_issues:
            warnings.append("Final answer quality recovery retained a supported partial answer.")
    else:
        generated=engine.repair_answer_language(generated,cfg,key,model,base)
    # Completeness must describe the final version, not a pre-translation draft.
    if inventory is None and batched is None and generated!=before_quality and use_tools and key and multi_part and status=="COMPLETE":
        cfg["answer_audit_sources"]=[s for s in engine.model_sources(cfg,combined) if s["eligible"]]
        answer_audit=engine.review_scope(cfg,generated,key,model,base)
    if batched is not None:
        # Unreviewed originals must not become eligible merely because they were retrieved.
        allowed_review=set(batch_meta["reviewed_ids"])
        combined=[{**r,"read_status":"NOT_REVIEWED"} if r.get("type")=="SAVED_SOCIAL" and r["id"] not in allowed_review else r for r in combined]
    answer=engine.sanitize(generated,combined,cfg,public["status"])
    if smart_review and inventory is None and cfg["monitoring_coverage"]["scopes"]:
        cov=cfg["monitoring_coverage"]
        n= cov.get("reviewed",cov.get("supplied_directly",0) if status=="COMPLETE" else 0)
        # A direct packet is delivery, not independent verification of per-item review.
        if batched is not None:
            coverage_label="Reviewed in completed batches"
        else:
            coverage_label="Supplied to answer model"
        language=engine.general_response_language(cfg)
        labels={"English":("Evidence coverage",coverage_label,"matching source records/groups","retrieved","Full coverage is not established; narrow the scope or retry."),
                "Indonesian":("Cakupan bukti","Ditinjau dalam kelompok selesai" if batched is not None else "Diberikan kepada model","catatan/kelompok sumber yang cocok","diambil","Cakupan penuh belum terverifikasi; persempit cakupan atau coba lagi."),
                "Malay":("Liputan bukti","Disemak dalam kelompok selesai" if batched is not None else "Diberikan kepada model","rekod/kumpulan sumber sepadan","diperoleh","Liputan penuh belum disahkan; kecilkan skop atau cuba lagi.")}
        head,review_label,matching_label,retrieved_label,partial=labels.get(language,labels["English"])
        cov["delivered_or_reviewed"]=n
        delivered_ids=set(batch_meta["reviewed_ids"] if batched is not None else evidence_trace["source_ids"] if status=="COMPLETE" else [])
        for section in cov["scopes"]:
            matching_rows=[r for r in combined if r.get("type")=="SAVED_SOCIAL" and r.get("monitoring_scope_id")==section["source_id"]]
            section["retrieved_for_answer"]=len(matching_rows)
            section["delivered_or_reviewed"]=sum(r["id"] in delivered_ids for r in matching_rows)
        note=f"{head}: {cov['matching']} {matching_label}; {cov['retrieved']} {retrieved_label}; {review_label}: {n}."
        if n<cov["matching"] or status!="COMPLETE" or any("limited to" in w or "unavailable" in w or "could not be retrieved" in w for w in warnings):
            note+=" "+partial
        if batched is not None:
            batch_labels={"English":("Completed batches","Failed batches"),"Indonesian":("Kelompok selesai","Kelompok gagal"),"Malay":("Kelompok selesai","Kelompok gagal")}
            completed_label,failed_label=batch_labels.get(language,batch_labels["English"])
            note+=f" {completed_label}: {batch_meta['successful_batches']}; {failed_label}: {len(batch_meta['failures'])}."
            recovered_label,retry_label={"English":("Recovered batches","Additional review calls"),"Indonesian":("Kelompok dipulihkan","Panggilan tinjauan tambahan"),"Malay":("Kelompok dipulihkan","Panggilan semakan tambahan")}.get(language,("Recovered batches","Additional review calls"))
            if batch_meta["retry_calls"]:
                note+=f" {recovered_label}: {batch_meta['recovered_batches']}; {retry_label}: {batch_meta['retry_calls']}."
        if len(cov["scopes"])>1:
            # Deterministic coverage for every scope, even if synthesis omitted a project.
            note+="\n\n"+"\n".join("- "+section["title"]+": "+str(section["total"])+" "+matching_label+"; "+str(section["retrieved_for_answer"])+" "+retrieved_label+"; "+review_label+": "+str(section["delivered_or_reviewed"])+". [["+section["source_id"]+"]]" for section in cov["scopes"])
        if cfg["source_mode"]=="SMARTRADAR_ONLY" and batched is not None and (len(cov["scopes"])>1 or cov["retrieved"]>30):
            # The model can write qualitative findings, but the application is
            # the only authority for numeric review coverage tables.
            title,cols={"English":("Verified monitoring coverage",["Dataset","Matching","Retrieved","Reviewed","Not reviewed"]),
                        "Indonesian":("Cakupan pemantauan terverifikasi",["Dataset","Cocok","Diambil","Ditinjau","Belum ditinjau"]),
                        "Malay":("Liputan pemantauan disahkan",["Set data","Sepadan","Diperoleh","Disemak","Belum disemak"])}.get(language,("Verified monitoring coverage",["Dataset","Matching","Retrieved","Reviewed","Not reviewed"]))
            answer["table"]={"title":title,"columns":cols,"rows":[
                [section["title"],str(section["total"]),str(section["retrieved_for_answer"]),str(section["delivered_or_reviewed"]),str(max(0,section["total"]-section["delivered_or_reviewed"]))]
                for section in cov["scopes"]]}
        if cfg["source_mode"]=="SMARTRADAR_ONLY":answer["body"]=(answer.get("body") or "")+"\n\n"+note
    if answer_audit.get("status")=="GAPS_FOUND":
        gaps=answer_audit.get("missing_requests") or []
        if batched is not None and batch_meta.get("answer_quality"):
            language=engine.general_response_language(cfg)
            notice={"English":"Answer completeness remains unverified: not all requested explanations and evidence could be validated.","Indonesian":"Kelengkapan jawaban belum terverifikasi: tidak semua penjelasan dan bukti yang diminta dapat divalidasi.","Malay":"Kelengkapan jawapan belum disahkan: tidak semua penjelasan dan bukti yang diminta dapat disahkan."}
            answer["body"]=(answer.get("body") or "")+"\n\n"+notice.get(language,notice["English"])
        warnings.append("Some requested answer sections remain incomplete: "+
                        "; ".join(gaps[:5]))
        language=engine.general_response_language(cfg)
        prefix={"English":"Unresolved request: ","Indonesian":"Bagian yang belum terjawab: ","Malay":"Bahagian yang belum terjawab: "}[language]
        for part in gaps[:4]:
            if engine.general_wrong_language(part,language):continue
            note=prefix+part
            if note not in answer["open_questions"]:
                answer["open_questions"].append(note)
    if status!="COMPLETE":
        answer["follow_up_suggestions"]=[]
        warnings.append("DANIA AI answer generation is unavailable ("+status+
                        "); no fabricated source-based reply was substituted.")
    # Keep full citation metadata for the entire review; avoid persisting hundreds
    # of unnecessary raw excerpts in the owner-private saved chat.
    stored_sources=combined[:40]
    if smart_review:
        cited=set(answer.get("source_ids") or [])|set(engine.SOURCE_TAG.findall(str(answer)))
        stored_sources=[r if i<40 or r["id"] in cited or r.get("type")!="SAVED_SOCIAL" else
                        {**r,"excerpt":"","read_status":"REFERENCE_ONLY"}
                        for i,r in enumerate(combined)]
    turn_id=secrets.token_hex(16)
    record={"turn_id":turn_id,"question":cfg["question"],"mode":cfg["mode"],
            "action_mode":cfg["action_mode"],"source_mode":cfg["source_mode"],
            "answer":answer,"sources":stored_sources,"used_saved":bool(saved),
            "used_public":bool(public.get("sources")),
            "used_attachment":bool(attached),
            "searched_at":public.get("as_of"),
            "research_trace":{"attempts":public.get("attempts",[])[:32],
                "dimensions":cfg.get("research_dimensions",[])[:8],
                "coverage":cfg.get("research_coverage",[])[:8],
                "comparative_coverage":cfg.get("comparative_coverage"),
                "evidence_intent":cfg.get("evidence_intent"),
                "budget":public.get("budget",{}),
                "model_source_ids":evidence_trace["source_ids"],
                "cited_source_ids":sorted(set(engine.SOURCE_TAG.findall(
                    "\n".join([answer.get("body",""),answer.get("draft",""),
                    str(answer.get("table",{})),
                    " ".join(answer.get("open_questions") or [])])))),
                "model_passages":evidence_trace["passages"],
                "excluded_source_ids":evidence_trace["excluded_source_ids"],
                "answer_audit":answer_audit,
                "monitoring_coverage":cfg.get("monitoring_coverage")},
            "created_at":datetime.now(timezone.utc).isoformat()}
    state.add_turn(user,conversation_id,grant,record)
    if isinstance(db,Session):
        try:
            saving=persistence.auto_append(db,user,grant,conversation_id,record)
        except Exception:
            db.rollback()
            LOG.exception("DANIA_SAVED_CHAT_AUTO_APPEND_FAILED")
            saving={"status":"COULD_NOT_SAVE",
                    "reason":"Could not save this answer. Retry or copy it before closing."}
    else:
        # Compatibility with offline DANIA AI research fixtures that supply a
        # non-database placeholder; production requests always use Session.
        saving={"status":"NOT_SAVED"}
    trail={"sources":[display(s) for s in (combined if smart_review else combined[:40])],
           "monitoring_coverage":cfg.get("monitoring_coverage"),
           "public_status":public["status"],"searched_at":public.get("as_of"),
           "attempts":public.get("attempts",[]),
           "requested_dimensions":cfg.get("research_dimensions",[]),
           "coverage":cfg.get("research_coverage",[]),
           "comparative_coverage":cfg.get("comparative_coverage"),
           "evidence_intent":cfg.get("evidence_intent"),
           "budget":public.get("budget",{}),
           "model_passages":evidence_trace["passages"],
           "excluded_source_ids":evidence_trace["excluded_source_ids"],
           "answer_audit":answer_audit,
           "model_source_ids":evidence_trace["source_ids"],
           "cited_source_ids":sorted(set(engine.SOURCE_TAG.findall(
               "\n".join([answer.get("body",""),answer.get("draft",""),
               str(answer.get("table",{})),
               " ".join(answer.get("open_questions") or [])])))),
           "read_public_count":sum(x.get("read_status")=="READ" and
                         str(x.get("type","")).startswith("PUBLIC_") for x in combined),
           "saved_count":sum(str(x.get("type","")).startswith("SAVED_") for x in combined),
           "attachment_count":sum(str(x.get("type","")).startswith("ATTACHMENT_") for x in combined),
           "warnings":warnings,"retention":"IN_PROCESS_UP_TO_12_HOURS"}
    return {"assistant":"DANIA AI","turn_id":turn_id,"conversation_id":conversation_id,
            "mode":cfg["mode"],"action_mode":cfg["action_mode"],
            "source_mode":cfg["source_mode"],"answer":answer,
            "research_trail":trail,"synthesis_status":status,
            "save_status":saving["status"],
            "save_error":saving.get("reason"),
            "saved_chat_id":saving.get("saved_chat_id"),
            "actions_executed":False}


@router.post("/export/{file_type}")
def download(file_type:str,body:dict,user:User=Depends(current_user),
             db:Session=Depends(get_db)):
    grant=grant_for(db,user)
    if file_type not in export.MIME:raise HTTPException(422,"Use pdf, docx or xlsx")
    conversation_id=body.get("conversationId")
    row=state.get_turn(user,conversation_id,grant,body.get("turnId"))
    mode=body.get("sourceMode")
    if mode!=row["source_mode"]:
        raise HTTPException(409,"For this export, reselect the source mode used to generate this answer.")
    current_ids={a["id"] for a in state.attachments_for(user,conversation_id,grant)}
    removed=[s["id"] for s in row["sources"]
             if str(s.get("type","")).startswith("ATTACHMENT_")
             and s["id"] not in current_ids]
    if removed:
        raise HTTPException(409,"An attachment was removed. Generate an updated answer before exporting.")
    edited=body.get("editedText") or ""
    try:
        include_trail=body.get("includeResearchTrail",False)
        if type(include_trail) is not bool:
            raise ValueError("includeResearchTrail must be a boolean")
        if include_trail and file_type=="pdf":
            payload,mime,filename=export.create(
                row,file_type,edited,include_research_trail=True)
        else:
            # Preserve the stable, three-argument export contract for
            # existing clients and failure-handling regression fixtures.
            payload,mime,filename=export.create(row,file_type,edited)
    except (ValueError,TypeError) as ex:
        raise HTTPException(422,str(ex)[:120]) from ex
    except Exception:
        LOG.exception("DANIA_EXPORT_FAILED type=%s",file_type)
        raise HTTPException(503,"Export unavailable; your conversation remains saved. Retry without losing your work.")
    return StreamingResponse(io.BytesIO(payload),media_type=mime,
             headers={"Content-Disposition":'attachment; filename="'+filename+'"',
                      "Cache-Control":"private, no-store",
                      "X-Content-Type-Options":"nosniff"})


@router.post("/saved/{chat_id}/response-action")
def response_action(chat_id:str,body:dict,user:User=Depends(current_user),db:Session=Depends(get_db)):
    grant=grant_for(db,user)
    row=persistence._owned(db,user,chat_id)
    cid=row.conversation_id
    if body.get("conversationId")!=cid:raise HTTPException(409,"Conversation identity mismatch")
    action,language,variant_key=response_actions.selection(body)
    turn_id=body.get("turnId")
    turn=next((t for t in persistence._assert_current_scope(row,grant,db,user) if t.get("turn_id")==turn_id),None)
    if turn is None or turn.get("private_knowledge"):raise HTTPException(404,"DANIA response not found")
    if body.get("sourceMode")!=turn.get("source_mode"):
        raise HTTPException(409,"Select the original response source mode")
    # Reopening a saved private answer does not re-authorize its expired context.
    if persistence._requires_private_scope(turn):
        active=state.get_turn(user,cid,grant,turn_id)
        current_ids={s["id"] for s in state.attachments_for(user,cid,grant)}
        if active.get("restored_from_saved") or any(str(s.get("type","")).startswith("ATTACHMENT_") and s["id"] not in current_ids for s in turn.get("sources",[])):
            raise HTTPException(409,"Private evidence is no longer active. Reattach or retrieve evidence and generate a fresh answer first.")
    variants=turn.get("response_variants") or {}
    if variant_key in variants:return {"conversation_id":cid,"turn_id":turn_id,"variant":variants[variant_key]}
    if len(variants)>=10:raise HTTPException(409,"This response already has ten saved versions")
    key=os.getenv("OPENAI_API_KEY","").strip()
    model=(os.getenv("OPENAI_DANIA_MODEL") or os.getenv("OPENAI_AI5_MODEL") or os.getenv("OPENAI_MODEL") or "gpt-4.1-mini").strip()
    base=(os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").strip()
    variant=response_actions.generate(turn,action,language,key,model,base)
    # Check current access again before writing, with a fresh database read.
    db.expire_all()
    current=grant_for(db,user)
    if state.fingerprint(current)!=state.fingerprint(grant):raise HTTPException(403,"Your access changed during the response action")
    variant=persistence.store_response_variant(db,user,current,cid,turn_id,variant)
    return {"conversation_id":cid,"turn_id":turn_id,"variant":variant}
