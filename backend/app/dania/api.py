"""DANIA AI independent API: general research ⇄ BAWASLU action, source controls,
permission-scoped attachments, retained context and real authenticated exports.
"""
import io
import os
import re
import secrets
import logging
import time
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
from . import radar
from .radar import collect as saved_research, RADAR_REQUEST, MIXED_OPERATIONAL, PROFILE_REQUEST
from . import mixed_sources,sentiment,sentiment_public,sentiment_www,public_discourse,adaptive_www,recent_news,research_quality
from app.ai4.core import profile_context
from . import state,web,engine,claim_evidence,export,persistence,response_actions,charts,statistics,statistical_series,statistical_archive,bawaslu_series,bawaslu_violation_series,monthly_series,provincial_series,statistical_leads,public_chart_recovery,research_budget as budget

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

# A challenge or clarification of the previous answer should reuse the
# prior independently read PUBLIC passages when source permissions match.
PRIOR_ANSWER_FOLLOWUP=re.compile(
    r"\b(?:you (?:mentioned|said|listed|stated|explained|claimed)|"
    r"your (?:table|answer|response)|"
    r"(?:the|your) (?:previous|earlier|above) (?:answer|response|table)|"
    r"as you (?:said|mentioned)|"
    r"(?:anda|kamu) (?:tadi )?(?:menyebut|menjelaskan)|"
    r"(?:jawaban|tabel) (?:anda|sebelumnya))\b",re.I)
EXPLICIT_REVERIFY=re.compile(
    r"\b(?:verify|fact[- ]?check|recheck|cross[- ]?check|"
    r"find (?:new|more|additional) sources|search again|"
    r"periksa (?:lagi|sumber)|verifikasi ulang)\b",re.I)

def _reusable_prior_public_evidence(prior):
    return bool(prior and any(
        isinstance(row,dict)
        and str(row.get("type") or "").startswith("PUBLIC_")
        and row.get("read_status") in ("READ","SAVED_SNAPSHOT")
        and not row.get("duplicate_of")
        and str(row.get("excerpt") or row.get("sentiment_article_text") or "").strip()
        for row in prior.get("sources",[])))


def _prior_public_followup_turn(cfg,before,attached):
    """Recover the last cited Web-only answer even after an empty fallback.

    Look back only over recent turns in the same conversation. Either an
    explicit reference or a strong topic match may reuse public sources.
    Cross-conversation or cross-permission retrieval is never allowed.
    """
    q=cfg["question"]
    # An explicit "from these news" priority question is NOT new research,
    # even though the generic recency parser marks every "berita" as recent.
    if (research_quality.anchored_news_priority(q)
            and not research_quality.news_expansion_requested(q)
            and not EXPLICIT_REVERIFY.search(q)):
        return research_quality.restrict_prior_news(cfg,before,attached)
    if (cfg["source_mode"]!="WEB_ONLY" or attached
            or cfg.get("mode")!="GENERAL_RESEARCH"
            or cfg.get("recent")
            or NEW_EXTERNAL.search(q) or EXPLICIT_REVERIFY.search(q)
            or cfg.get("reference_turn_id") or web.foreign_jurisdiction(q)):
        return None
    anchored=research_quality.restrict_prior_news(cfg,before,attached)
    if anchored is not None:
        return anchored
    for turn in reversed(before[-4:]):
        if (turn.get("source_mode")=="WEB_ONLY"
                and not turn.get("used_saved")
                and not turn.get("used_attachment")
                and _reusable_prior_public_evidence(turn)
                and (PRIOR_ANSWER_FOLLOWUP.search(q)
                     or _same_public_topic(q,turn))):
            return turn
    return None


# Topic continuity is used ONLY to select an earlier public evidence snapshot,
# never to establish a factual claim from the preceding AI-written answer.
_FOLLOWUP_TOPIC_STOPWORDS={
    "about","after","against","again","also","among","answer","answers",
    "before","between","compare","comparison","different","does","each",
    "explain","following","from","give","have","into","involve","island",
    "more","main","many","previous","prior","question","questions","same",
    "should","since","sources","source","their","there","these","those",
    "this","that","them","they","what","when","where","which","while",
    "with","would","your","you","jenis","yang","dalam","untuk","dari",
    "pada","adalah","tersebut","atau","bagaimana","jelaskan","antara",
    "pemilu","pilkada","election","elections","violation","violations",
    "bawaslu","indonesia","indonesian","review","research",
}
_FOLLOWUP_TOKENS=re.compile(r"[a-zA-ZÀ-ÿ]{4,}")
_FOLLOWUP_YEAR=re.compile(r"\b(?:19|20)\d{2}\b")


def _followup_topic_words(value):
    return {
        word for word in _FOLLOWUP_TOKENS.findall(str(value or "").lower())
        if word not in _FOLLOWUP_TOPIC_STOPWORDS
    }


def _same_public_topic(question,turn):
    """Conservative lexical scope check; prior model prose is NOT evidence."""
    q=_followup_topic_words(question)
    if len(q)<3:
        return False
    prior_answer=(turn.get("answer") or {})
    earlier=(str(turn.get("question") or "")[:900]+" "+
             str(prior_answer.get("body") or "")[:4500]+" "+
             str(prior_answer.get("table") or "")[:1800])
    overlapping=q & _followup_topic_words(earlier)
    if len(overlapping)<3:
        return False
    # A new year-specific fact request needs year-specific source retrieval.
    asked_years=set(_FOLLOWUP_YEAR.findall(str(question)))
    if asked_years and not asked_years.issubset(
            set(_FOLLOWUP_YEAR.findall(earlier))):
        return False
    return True


def _recover_related_public_sources(cfg,before,attached,public):
    """Rescue a same-conversation follow-up after unsuccessful fresh research.

    The original live-search status is retained in the research trail.
    Reuse only independently read public passages from recent compatible turns.
    No public/private scope changes, no claim inference from chat history.
    """
    q=cfg.get("question","")
    if (cfg.get("source_mode")!="WEB_ONLY" or attached
            or cfg.get("reference_turn_id") or cfg.get("recent")
            or NEW_EXTERNAL.search(q) or EXPLICIT_REVERIFY.search(q)
            or not web.safe_for_public(q) or web.foreign_jurisdiction(q)
            or public.get("status") in (
                "NOT_SELECTED","PUBLIC_QUERY_BLOCKED","INVALID_PERIOD",
                "SEARCH_DISABLED")):
        return public
    if any(adaptive_www.readable(row) for row in public.get("sources",[])):
        return public
    for turn in reversed(before[-4:]):
        if (turn.get("source_mode")!="WEB_ONLY"
                or turn.get("used_saved") or turn.get("used_attachment")
                or not _reusable_prior_public_evidence(turn)
                or not _same_public_topic(q,turn)):
            continue
        prior=[row for row in turn.get("sources",[])
               if adaptive_www.readable(row)]
        if not prior:
            continue
        seen={row.get("id") for row in prior}
        unread=[row for row in public.get("sources",[])
                if isinstance(row,dict) and row.get("id") not in seen]
        return {
            **public,
            "status":"PRIOR_READ_SNAPSHOT",
            "sources":[*prior,*unread],
            "as_of":turn.get("searched_at"),
            "prior_evidence_reused":True,
            "fresh_research_status":public.get("status"),
            "attempts":[*(public.get("attempts") or []),
                {"phase":"conversation evidence continuity",
                 "status":"PREVIOUSLY_READ",
                 "discovered":len(prior)}],
        }
    return public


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
        # "Ringkas percakapan ... Social Listening" requests a new
        # monitoring scan, not a rewrite of an earlier answer. Explicit
        # reference-turn edits still reuse that answer's authorized snapshot.
        if cfg["source_mode"] != "WEB_ONLY" and not cfg.get("reference_turn_id") and (
                RADAR_REQUEST.search(q) or radar.assessment_overview_requested(q)
                or (cfg["source_mode"]=="WEB_SMARTRADAR" and MIXED_OPERATIONAL.search(q))
                or (prior is None and re.match(r"^\s*ringkas(?:lah|kan)?\b", q, re.I))):
            return True
        return False
    if attached and ATTACHMENT_ONLY.search(q) and not NEW_EXTERNAL.search(q):
        return False
    if (prior and prior.get("_dania_anchored_news")
            and cfg.get("source_mode")=="WEB_ONLY"
            and cfg.get("mode")=="GENERAL_RESEARCH"
            and not attached and not cfg.get("reference_turn_id")
            and not research_quality.news_expansion_requested(q)
            and not EXPLICIT_REVERIFY.search(q)):
        # An anchored follow-up is source-bounded even if the word "berita"
        # made cfg.recent=True. No discovery, no extra headlines.
        return False
    # For a challenge to DANIA's previous public answer, preserve its valid
    # source snapshot instead of starting a search that may lose all evidence.
    # Unread snippets, new claims, new-source requests and private records
    # must not be promoted to verified current facts.
    if (cfg["source_mode"]=="WEB_ONLY" and prior and not attached
            and cfg.get("mode")=="GENERAL_RESEARCH"
            and prior.get("source_mode")=="WEB_ONLY"
            and not prior.get("used_saved") and not prior.get("used_attachment")
            and not cfg.get("recent") and not web.foreign_jurisdiction(q)
            and not NEW_EXTERNAL.search(q) and not EXPLICIT_REVERIFY.search(q)
            and _reusable_prior_public_evidence(prior)
            and (PRIOR_ANSWER_FOLLOWUP.search(q)
                 or _same_public_topic(q,prior))
            # A duties-page summary does not verify detailed legal procedures.
            # Obtain primary legal texts before reusing this conversational snapshot.
            and (not research_quality.legal_primary_question(q)
                 or any(research_quality.primary_legal_source(s)
                        for s in prior.get("sources",[])))):
        return False
    return True


def display(row):
    return {key:row.get(key) for key in (
        "id","type","title","url","resolved_url","read_status","basis",
        "published_at","updated_at","consulted_at","section","reason",
        "reliability","duplicate_of","location_verified","within_period",
        "search_dimensions","document_type")}


def source_mode_filter(rows,mode,attached):
    filtered=state.filter_evidence(rows,mode,{s["id"] for s in attached})
    if mode=="WEB_SMARTRADAR" and any(str(r.get("type","")).startswith("SAVED_") for r in filtered):
        # Keep both groups within the existing model and saved-turn context
        # limits, including after a public completeness retry.
        from itertools import zip_longest
        radar=[r for r in filtered if str(r.get("type","")).startswith("SAVED_")]
        public=[r for r in filtered if not str(r.get("type","")).startswith("SAVED_")]
        return [r for pair in zip_longest(radar,public) for r in pair if r is not None]
    return filtered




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
    public_override=bool(WWW_ONLY_REQUEST.search(q))
    if public_override:
        if PDF_ONLY_REQUEST.search(q):raise HTTPException(422,"Choose either PDF-only or WWW-only research.")
        prior_private=state.private_context(user,body.get("conversationId"),grant)
        safe_query=explicit_public_override(q,prior_private)
        # The ordinary public path does not consume private turns. A fixed
        # topic replaces any private document reference before web research.
        if safe_query:cfg["question"]=q=safe_query
        cfg["source_mode"]="WEB_ONLY"
        if prior_private and cfg["reference_turn_id"]==prior_private["turn_id"]:cfg["reference_turn_id"]=None
        private=None
    else:
        private=maybe_answer(db,user,grant,cfg,body,skip_generic=bool(cfg["reference_turn_id"] or REWRITE.search(q) or APPLY.search(q) or ATTACHMENT_ONLY.search(q)))
    if private is not None:return private
    if knowledge_enabled() or RADAR_REQUEST.search(q):
        if (knowledge_orchestrator.INTERNAL_HINT.search(q) or RADAR_REQUEST.search(q)) and not knowledge_orchestrator.CONCEPTUAL.search(q) and cfg["source_mode"]=="WEB_ONLY" and not cfg["reference_turn_id"]:
            if sentiment.requested(q):
                # An explicitly internal request is not a public topic. Keep
                # the existing privacy gate, without implying Web-only
                # general sentiment needs SmartRadar authorization.
                raise HTTPException(422,"Web Only cannot retrieve explicitly requested internal monitoring records. Ask about publicly available discussions without private source references. No private operational query was sent to public research.")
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
    attached=state.attachments_for(user,conversation_id,grant)
    # Only unattached general research opts into the richer statistical intent.
    # KD has already returned above; attachment/reference rules stay unchanged.
    with statistics.general_intent(cfg["mode"]=="GENERAL_RESEARCH" and not attached):
        return _general_chat(body,user,db,grant,cfg,before,attached,edited_draft)

def _general_chat(body,user,db,grant,cfg,before,attached,edited_draft):
    conversation_id=body.get("conversationId")
    from .knowledge import orchestrator as knowledge_orchestrator
    attached_ids={s["id"] for s in attached}
    if ATTACHMENT_ONLY.search(cfg["question"]) and re.match(r"^\s*(?:please\s+)?(?:summari[sz]e|analyse|analyze|review|read|compare|extract|ringkas(?:kan|lah)?|analisis|bandingkan|telaah)\b",cfg["question"],re.I) and not any(s.get("type") in ("ATTACHMENT_PDF","ATTACHMENT_DOCX","ATTACHMENT_TXT") for s in attached):
        raise HTTPException(422,"Upload or reattach the requested document in this conversation before asking DANIA to analyse it.")
    last=state.latest_relevant(before,cfg["source_mode"],attached_ids)
    # An empty prior fallback must not hide an earlier verified answer in
    # the same conversation when the officer challenges that exact answer.
    source_turn=_prior_public_followup_turn(cfg,before,attached)
    anchored_request=(research_quality.anchored_news_priority(cfg["question"])
                      and not research_quality.news_expansion_requested(cfg["question"])
                      and not EXPLICIT_REVERIFY.search(cfg["question"]))
    if anchored_request and not (source_turn and source_turn.get("_dania_anchored_news")):
        raise HTTPException(409,
            "No previously cited news list is available in the immediately previous DANIA answer. "
            "Open that news conversation or request a new public-news search.")
    if source_turn is not None:last=source_turn
    cfg["_dania_anchored_news"]=bool(source_turn and source_turn.get("_dania_anchored_news"))
    if cfg["_dania_anchored_news"]:
        # The word 'berita' alone must not force a fresh search.
        cfg["recent"]=False
        cfg["_dania_prior_news_answer"]=str((source_turn.get("answer") or {}).get("body") or "")[:14000]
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
    use_tools=needs_tools(cfg,last,attached)
    key=os.getenv("OPENAI_API_KEY","").strip()
    model=(os.getenv("OPENAI_DANIA_MODEL") or os.getenv("OPENAI_AI5_MODEL") or os.getenv("OPENAI_MODEL") or "gpt-4.1-mini").strip()
    base=(os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").strip()
    public={"status":"NOT_SELECTED","sources":[],"as_of":None,"attempts":[]}
    saved=[];warnings=[]
    public_question=cfg["question"]
    recent_news_turn=recent_news.applies(cfg,attached,use_tools)
    if recent_news_turn:cfg["recent"]=True
    cfg["_dania_recent_news"]=recent_news_turn
    adaptive_turn=adaptive_www.applies(cfg,attached,use_tools) and not recent_news_turn
    adaptive_result=None
    if adaptive_turn:
        # Only fresh unattached WEB_ONLY General Research receives the
        # official-source quality gate. Explicit alternative-source requests
        # and comparisons retain their chosen research scope.
        # Use the same WWW-only scope as the actual public research. A
        # BAWASLU officer investigating overseas voting in another country
        # still needs BAWASLU primary evidence and citation verification.
        # Other modes retain the legacy shared-source policy.
        with adaptive_www.context():
            route=web.web_only_source_policy(cfg["question"])
            cfg["_dania_bawaslu_web_required"]=(
                route["kind"]!="DEFAULT_BAWASLU" and
                web.bawaslu_official_question(cfg["question"]))
        # Former answer-style requirements are no longer injected.
    mixed_mode=cfg["source_mode"]=="WEB_SMARTRADAR"
    sentiment_turn=(cfg["mode"]=="GENERAL_RESEARCH" and not attached and use_tools
                    and not cfg["reference_turn_id"] and (sentiment.requested(cfg["question"]) or cfg["source_mode"]=="WEB_ONLY" and sentiment_public.requested(cfg["question"]))
                    and (cfg["source_mode"]=="WEB_ONLY" or not web.foreign_jurisdiction(cfg["question"]))
                    # A multi-part SmartRadar request is NOT sentiment-only.
                    and (cfg["source_mode"]=="WEB_ONLY" or not sentiment.multifaceted_radar_request(cfg["question"])))
    sentiment_diagnostics={}
    sentiment_charts=[]
    if sentiment_turn:
        sentiment_deadline=time.monotonic()+budget.REQUEST_SECONDS
        sentiment_period,valid_period=sentiment.period(cfg["question"],cfg["today"])
        sentiment_diagnostics.update({"period":sentiment_period,"status":"RETRIEVAL_FAILED" if valid_period else "INVALID_PERIOD"})
        if cfg["source_mode"]!="SMARTRADAR_ONLY":
            # Check the original before deriving a public search topic;
            # the normal web safety guard must not be bypassed by rewriting.
            if cfg["source_mode"]=="WEB_ONLY" and not web.safe_for_public(cfg["question"]):
                public={"status":"PUBLIC_QUERY_BLOCKED","sources":[],"as_of":None,"attempts":[]}
            elif valid_period:
                public_question=sentiment_public.discovery_query(cfg["question"],sentiment_period,mixed_mode)
    if not sentiment_turn and mixed_mode and (RADAR_REQUEST.search(public_question) or MIXED_OPERATIONAL.search(public_question)) and not knowledge_orchestrator.CONCEPTUAL.search(public_question):
        # Public search should receive only a fixed general legal topic,
        # never private watchlist names, saved post text or internal IDs.
        from .radar import public_context_query
        public_question=public_context_query(public_question)
    discourse_turn=(not sentiment_turn and cfg["source_mode"]=="WEB_ONLY" and cfg["mode"]=="GENERAL_RESEARCH"
                    and not attached and use_tools and not cfg["reference_turn_id"] and public_discourse.requested(cfg["question"]))
    discourse_diagnostics={};discourse_charts=[];discourse_period=None;discourse_valid=False
    if discourse_turn:
        discourse_deadline=time.monotonic()+budget.REQUEST_SECONDS
        discourse_period,discourse_valid=public_discourse.requested_period(cfg["question"],cfg["today"])
        if not web.safe_for_public(cfg["question"]):
            public={"status":"PUBLIC_QUERY_BLOCKED","sources":[],"as_of":None,"attempts":[]}
        elif discourse_valid:
            public_question=public_discourse.discovery_query(cfg["question"],discourse_period)
    statistical_turn=(not sentiment_turn and not discourse_turn and cfg["source_mode"]=="WEB_ONLY" and cfg["mode"]=="GENERAL_RESEARCH" and use_tools and statistics.requested(public_question))
    chart_intent=(not sentiment_turn and not discourse_turn and cfg["mode"]=="GENERAL_RESEARCH" and not attached
                  and not charts.NO_CHART.search(cfg["question"])
                  and (statistics.requested(cfg["question"]) or charts.visual_requested(cfg["question"])))
    # Public chart metadata is usable in mixed mode as well, but the specialized
    # Web-only retrieval/replacement paths must never replace saved findings.
    chart_first=chart_intent and cfg["source_mode"]!="SMARTRADAR_ONLY"
    cfg["chart_first"]=chart_first
    cfg["chart_intent"]=chart_intent
    if statistical_turn:
        cfg["_statistical_deadline"]=time.monotonic()+budget.REQUEST_SECONDS
        if not attached and web.historical_statistics(public_question,cfg["today"]):
            cfg["recent"]=False
    if cfg["source_mode"]!="SMARTRADAR_ONLY":
        if use_tools:
            if recent_news_turn:
                try:
                    public=recent_news.research(public_question,key,model,base,cfg["today"])
                except Exception as exc:
                    LOG.warning("DANIA dated-news research unavailable: %s",type(exc).__name__)
                    start,end=recent_news.window(public_question,cfg["today"])
                    public={"status":"RECENT_SEARCH_UNAVAILABLE","sources":[],
                            "attempts":[],"as_of":None,
                            "freshness_window":{"from":start.isoformat(),"to":end.isoformat()}}
            elif sentiment_turn:
                if not valid_period:
                    public={"status":"INVALID_PERIOD","sources":[],"as_of":None,"attempts":[]}
                elif public["status"]!="PUBLIC_QUERY_BLOCKED":
                    try:
                        # Reuse WWW discovery, public URL restrictions and
                        # reader. Never send saved captures or private names.
                        with budget.limit(56 if not mixed_mode else 42):
                            if adaptive_turn:
                                with adaptive_www.context():
                                    public=sentiment_www.research(public_question,key,model,base,cfg["today"],cfg["recent"],period=sentiment_period)
                            else:public=sentiment_www.research(public_question,key,model,base,cfg["today"],cfg["recent"],period=sentiment_period)
                    except Exception as exc:
                        LOG.warning("DANIA public sentiment research unavailable: %s",type(exc).__name__)
                        public={"status":"RESEARCH_UNAVAILABLE","sources":[],"as_of":None,"attempts":[]}
            elif discourse_turn:
                if not discourse_valid:
                    public={"status":"INVALID_PERIOD","sources":[],"as_of":None,"attempts":[]}
                elif public["status"]!="PUBLIC_QUERY_BLOCKED":
                    try:
                        with budget.limit(49):
                            if adaptive_turn:
                                with adaptive_www.context():
                                    public=sentiment_www.research(public_question,key,model,base,cfg["today"],cfg["recent"],period=discourse_period,purpose="discourse")
                            else:public=sentiment_www.research(public_question,key,model,base,cfg["today"],cfg["recent"],period=discourse_period,purpose="discourse")
                    except Exception as exc:
                        LOG.warning("DANIA public discourse research unavailable: %s",type(exc).__name__)
                        public={"status":"RESEARCH_UNAVAILABLE","sources":[],"as_of":None,"attempts":[]}
            elif statistical_turn:
                try:
                    if adaptive_turn:
                        with adaptive_www.context():public=web.research(public_question,key,model,base,cfg["today"],cfg["recent"])
                    else:public=web.research(public_question,key,model,base,cfg["today"],cfg["recent"])
                except Exception as exc:
                    # Research failure does not crash the authorized chat; no
                    # fake evidence and no private source substitution.
                    LOG.warning("DANIA statistical research unavailable: %s",type(exc).__name__)
                    public={"status":"RESEARCH_UNAVAILABLE","sources":[],"as_of":None,"attempts":[]}
            elif mixed_mode:
                try:
                    # A slow public branch must not prevent the saved-data branch
                    # from running. Existing bounded research phases are reused.
                    with budget.limit(35):
                        public=web.research(public_question,key,model,base,cfg["today"],cfg["recent"])
                except Exception as exc:
                    LOG.warning("DANIA mixed WWW research unavailable: %s",type(exc).__name__)
                    public={"status":"RESEARCH_UNAVAILABLE","sources":[],"as_of":None,"attempts":[]}
            else:
                if adaptive_turn:
                    try:
                        with adaptive_www.context():public=web.research(public_question,key,model,base,cfg["today"],cfg["recent"])
                    except Exception as exc:
                        LOG.warning("DANIA adaptive general research unavailable: %s",type(exc).__name__)
                        public={"status":"RESEARCH_UNAVAILABLE","sources":[],"as_of":None,"attempts":[]}
                else:public=web.research(public_question,key,model,base,cfg["today"],cfg["recent"])
        elif last:
            kept=source_mode_filter(last.get("sources",[]),cfg["source_mode"],attached)
            prior_public=[r for r in kept if str(r.get("type","")).startswith("PUBLIC_")]
            public={"status":"PRIOR_READ_SNAPSHOT" if prior_public else "NOT_NEEDED",
                    "sources":prior_public,"as_of":last.get("searched_at"),
                    "attempts":[{"phase":"follow-up","status":"PREVIOUSLY_READ",
                                 "discovered":len(prior_public)}]}
        else:public["status"]="NOT_NEEDED"
    # A related follow-up should retain prior independently read evidence
    # when fresh WWW discovery/readability failed. Never merge saved records
    # or previous AI prose into the public evidence packet.
    if (use_tools and cfg["mode"]=="GENERAL_RESEARCH" and
            not sentiment_turn and not discourse_turn and not statistical_turn):
        public=_recover_related_public_sources(cfg,before,attached,public)
    # Public historical tables may fill missing periods, only after a real
    # web research attempt and within the original Web-only permission scope.
    if statistical_turn and not attached and key and not web.foreign_jurisdiction(public_question) and web.safe_for_public(public_question) and os.getenv("BAWASLU_ASSISTANT_WEB_SEARCH","true").lower() not in ("off","false","no","0"):
        public=statistical_archive.augment(public,public_question,cfg["today"])
        public=bawaslu_series.augment(public,public_question,cfg["today"])
        public=bawaslu_violation_series.augment(public,public_question,cfg["today"])
        public=provincial_series.augment(public,public_question,cfg["today"])
    if cfg["source_mode"]!="WEB_ONLY":
        if use_tools:
            if sentiment_turn:
                if valid_period:
                    try:
                        saved,warnings=saved_research(db,grant,cfg["question"],{
                            "smartRadar":True,"legalReferences":False,"mixed_mode":mixed_mode,
                            "sentiment_intent":True,"sentiment_diagnostics":sentiment_diagnostics,
                            "sentiment_credentials":(key,model,base)},sentiment_period)
                    except Exception as exc:
                        LOG.warning("DANIA sentiment retrieval unavailable: %s",type(exc).__name__)
                        sentiment_diagnostics["status"]="RETRIEVAL_FAILED"
                        saved=[];warnings=["Authorized sentiment retrieval did not complete."]
            elif mixed_mode:
                try:
                    saved,warnings=saved_research(db,grant,cfg["question"],{
                        "smartRadar":True,"legalReferences":False,"mixed_mode":True},None)
                except Exception as exc:
                    LOG.warning("DANIA mixed SmartRadar retrieval unavailable: %s",type(exc).__name__)
                    saved=[];warnings=["Authorized SmartRadar retrieval was unavailable."]
            else:
                saved,warnings=saved_research(db,grant,cfg["question"],{
                    "smartRadar":True,"legalReferences":False,
                    "assessment_intent":radar.assessment_overview_requested(cfg["question"])},None)
        elif last:
            saved=[s for s in source_mode_filter(last.get("sources",[]),
                    cfg["source_mode"],attached) if str(s.get("type","")).startswith("SAVED_")]
    radar_warnings=list(warnings) if mixed_mode else []
    # Operational telemetry only: never include user questions, source URLs,
    # snippets, API credentials or document contents in production logs.
    if use_tools and public.get("status") not in (
            "NOT_SELECTED","READ_SOURCES_AVAILABLE","PRIOR_READ_SNAPSHOT","NOT_NEEDED"):
        stages=[str(a.get("status") or "unknown")[:45] for a in
                (public.get("attempts") or []) if isinstance(a,dict)]
        pages=public.get("sources") or []
        read=sum(p.get("read_status")=="READ" for p in pages if isinstance(p,dict))
        snippets=sum(p.get("read_status")=="SNIPPET_ONLY" for p in pages if isinstance(p,dict))
        reasons=sorted({str(p.get("reason") or "")[:80] for p in pages
                        if isinstance(p,dict) and p.get("read_status")!="READ"})[:4]
        LOG.warning("DANIA WWW evidence pipeline status=%s discovery_statuses=%s readable=%s snippet_only=%s total_pages=%s read_failures=%s",
                    str(public.get("status"))[:60],",".join(stages[:8]),
                    read,snippets,len(pages),"; ".join(reasons))
    if not sentiment_turn and not discourse_turn and public["status"] not in ("NOT_SELECTED","READ_SOURCES_AVAILABLE",
                               "PRIOR_READ_SNAPSHOT","NOT_NEEDED"):
        warnings.append("Public search unavailable or insufficient ("+public["status"]+
                        "); no internal records were substituted for a Web-only request.")
    if public.get("statistical_archive_used"):
        warnings.append("Previously inspected official historical publications fill missing live statistical observations; live research was attempted.")
    elif public["status"]=="PRIOR_READ_SNAPSHOT":
        if public.get("prior_evidence_reused"):
            warnings.append("Fresh public research did not return readable sources; this follow-up uses previously read public passages, not newly verified evidence.")
        else:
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
    packet=engine.model_trace(cfg,combined)
    cfg["comparative_evidence_summaries"]=[
        {"title":p.get("title",""),"date":p.get("publication_date",""),
         "dimensions":p.get("search_dimensions",[]),
         "excerpt":p.get("excerpt_preview","")[:520]}
        for p in packet.get("passages",[])[:14]]

    # For "from these" queries, older turns may contain unrelated news with
    # equally plausible terms. Only the immediately preceding list is in scope.
    history=state.history_context([source_turn] if cfg.get("_dania_anchored_news")
                                  else before,cfg["source_mode"],attached_ids)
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
    verified_population=None
    if statistical_turn and not attached:
        verified_population=statistical_series.population(combined,cfg["question"],cfg["today"],engine.general_response_language(cfg))
    verified_dpt=None
    if statistical_turn and not attached and statistical_archive.eligible_question(cfg["question"])=="dpt":
        candidate_dpt=charts.recover_national_dpt(combined,cfg["question"],engine.general_response_language(cfg))
        if candidate_dpt and sum(bool(r[2]) for r in candidate_dpt["table"]["rows"])>=2:
            verified_dpt=candidate_dpt
    verified_bawaslu=bawaslu_series.recover(combined,cfg["question"],engine.general_response_language(cfg)) if statistical_turn and not attached and not web.foreign_jurisdiction(public_question) else None
    monthly_scope=statistical_leads.monthly_request(cfg["question"]) if statistical_turn and not attached and not web.foreign_jurisdiction(public_question) else None
    verified_violations=((monthly_series.recover(combined,cfg["question"],engine.general_response_language(cfg)) if monthly_scope else provincial_series.recover(combined,cfg["question"],engine.general_response_language(cfg)) or bawaslu_violation_series.recover(combined,cfg["question"],engine.general_response_language(cfg)))
                         if statistical_turn and key and not attached and not web.foreign_jurisdiction(public_question) else None)
    verified_series=bool(sentiment_turn or discourse_turn or verified_population or verified_dpt or verified_bawaslu or verified_violations)
    if sentiment_turn:
        language=engine.general_response_language(cfg)
        credentials=(key,model,base)
        if cfg["source_mode"]=="SMARTRADAR_ONLY":
            generated,sentiment_charts,status=sentiment.answer(combined,sentiment_diagnostics,language)
        else:
            # Public counts come exclusively from dated, read, attribution-
            # checked public excerpts. Preserve separate denominators so the
            # same post covered in both sources is never double-counted.
            # For mixed mode, topical validation uses the original local
            # question (not sent to WWW) but extraction sees only a generic
            # safe public topic. Generic legal hints must not count as posts.
            public_metrics=sentiment_public.collect(combined[:40],sentiment_period,
                cfg["question"],credentials,cfg["today"],public["status"],public_question if mixed_mode else None) if valid_period else {"status":"INVALID_PERIOD","period":sentiment_period}
            public_metrics["discovery_attempts"]=[{"phase":a.get("phase"),"status":a.get("status"),"discovered":a.get("discovered",0)} for a in public.get("attempts",[])[:12]]
            sentiment_diagnostics["public"]=public_metrics
            public_answer,public_charts,public_status=sentiment_public.answer(public_metrics,language,mixed=mixed_mode,findings_first=adaptive_turn)
            if not mixed_mode:
                # Alternate news-coverage distribution is explicitly separate
                # from conversation sentiment. Never use it to satisfy an
                # exclusive posts/comments-only request or mix denominators.
                if valid_period and not public_charts and not re.search(r"\b(?:only (?:social media|posts?|comments?|conversations?)|(?:posts?|comments?|conversations?|social media) only|hanya (?:komentar|unggahan|percakapan|media sosial))\b",cfg["question"],re.I):
                    try:
                        with budget.limit(max(0,min(14,sentiment_deadline-time.monotonic()-4))):
                            coverage=sentiment_public.coverage_sample(combined[:40],sentiment_period,cfg["question"],credentials,cfg["today"])
                    except Exception as exc:
                        LOG.warning("DANIA public news coverage classification unavailable: %s",type(exc).__name__);coverage=None
                    if coverage:
                        coverage_body,coverage_chart=sentiment_public.coverage_answer(coverage,language)
                        if adaptive_turn and not public_metrics.get("matched") and not public_metrics.get("published_statistics"):
                            public_answer["body"]=coverage_body
                        else:public_answer["body"]+="\n\n"+coverage_body
                        public_answer["source_ids"]=list(dict.fromkeys(public_answer.get("source_ids",[])+coverage["source_ids"]))
                        public_charts=[coverage_chart]
                        public_metrics["news_coverage_sample"]=coverage
                generated,sentiment_charts,status=public_answer,public_charts,public_status
            else:
                context=sentiment.public_context(combined[:40],credentials,language) if saved and not public_charts else []
                generated,sentiment_charts,status=sentiment.answer(combined,sentiment_diagnostics,language,not bool(public_charts),context)
                if sentiment_charts:
                    sentiment_charts[0]["title"]={"English":"SmartRadar sentiment distribution","Indonesian":"Distribusi sentimen SmartRadar","Malay":"Taburan sentimen SmartRadar"}[language]
                # The user can see both source outcomes, even when one has
                # no usable records. Neither is a substitute for the other.
                generated["body"]=(public_answer["body"]+"\n\n"+generated["body"]) if public_charts and not sentiment_charts else (generated["body"]+"\n\n"+public_answer["body"])
                if sentiment_charts and public_charts:
                    generated["body"]+="\n\n"+{"English":"The two distributions use separate samples and are not added together, because public statements may overlap with SmartRadar captures and the coverage differs.","Indonesian":"Kedua distribusi menggunakan sampel terpisah dan tidak dijumlahkan karena pernyataan publik dapat tumpang tindih dengan tangkapan SmartRadar dan cakupannya berbeda.","Malay":"Kedua-dua taburan menggunakan sampel berasingan dan tidak dijumlahkan kerana kenyataan awam mungkin bertindih dengan tangkapan SmartRadar dan liputannya berbeza."}[language]
                generated["source_ids"]=list(dict.fromkeys(generated.get("source_ids",[])+public_answer.get("source_ids",[])))
                sentiment_charts.extend(public_charts)
                status="COMPLETE" if status==public_status=="COMPLETE" else "PARTIAL"
    elif discourse_turn:
        language=engine.general_response_language(cfg)
        # Bounded model classification; arithmetic and provenance are deterministic.
        try:
            with budget.limit(max(0,min(34,discourse_deadline-time.monotonic()-3))):
                discourse_diagnostics=public_discourse.collect(combined[:40],discourse_period if discourse_valid else None,cfg["question"],language,(key,model,base),cfg["today"],public["status"])
        except Exception as exc:
            LOG.warning("DANIA public discourse processing unavailable: %s",type(exc).__name__)
            discourse_diagnostics={"status":"CLASSIFIER_UNAVAILABLE","period":discourse_period,"groups":{},"requested_groups":[],"retrieval_status":public["status"],"readable_pages":sum(r.get("read_status")=="READ" for r in combined)}
        generated,discourse_charts,status=public_discourse.answer(discourse_diagnostics,language,cfg["question"])
    elif verified_population:
        generated,status=verified_population[0],"COMPLETE" if not verified_population[2] else "PARTIAL"
    elif verified_bawaslu:
        generated,status=verified_bawaslu[0],"COMPLETE" if len(verified_bawaslu[1]["points"])==7 and re.search(r"\b(?:prevention|pencegahan)\b",cfg["question"],re.I) else "PARTIAL"
    elif verified_violations:
        generated,status=verified_violations[0],"PARTIAL" if verified_violations[1].get("missing_periods") or verified_violations[1].get("partial_coverage") else "COMPLETE"
    elif verified_dpt:
        generated,status=verified_dpt,"COMPLETE" if all(r[2] for r in verified_dpt["table"]["rows"]) else "PARTIAL"
    elif recent_news_turn and not public.get("read_count"):
        generated,status=recent_news.fallback(public,engine.general_response_language(cfg)),"PARTIAL"
    elif use_tools and cfg["source_mode"]=="SMARTRADAR_ONLY" and not saved:
        # Do not invent an operational monitoring answer without saved records.
        generated,status=engine.no_radar_evidence(cfg),"PARTIAL"
    else:
        # General synthesis now runs without the former AI-5 reasoning adapter.
        generated,status=budget.model_call(cfg,engine.generate,(cfg,history,combined,public["status"],
                                         profile_context(grant),key,model,base),(None,"MODEL_TIMEOUT"))
    answer_audit={"status":"NOT_RUN","items":[],"missing_requests":[]}
    # An independent completeness pass prevents the synthesis model from silently
    # abandoning individual parts of a broad user question.
    multi_part=len(cfg.get("research_dimensions") or [])>1 or bool(web.BROAD.search(cfg["question"]))
    if not verified_series and use_tools and key and multi_part and status=="COMPLETE" and (not statistical_turn or budget.request_remaining(cfg)>24):
        cfg["answer_audit_sources"]=[s for s in engine.model_sources(cfg,combined) if s["eligible"]]
        answer_audit=engine.review_scope(cfg,generated,key,model,base)
        missing_evidence=answer_audit.get("missing_requests") or []
        buried_findings=engine.main_answer_evidence_gaps(generated)
        unused_observations=engine.undiscussed_comparative_observations(
            cfg,generated,combined)
        missing=list(dict.fromkeys(
            missing_evidence+buried_findings+unused_observations))
        if missing and (not statistical_turn or budget.request_remaining(cfg)>22):
            # If the model already received the evidence but relegated useful
            # figures to caveats, rewrite first: no redundant paid search.
            if cfg["source_mode"]=="WEB_ONLY" and missing_evidence and not statistical_turn:
                known={str(s.get("url") or "").split("#")[0] for s in combined}
                # Worldwide scope is authorized for this Web Only turn.
                # Do not change the shared KD/other-mode scope contract.
                with adaptive_www.context():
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
            revised,revision_status=budget.model_call(cfg,engine.generate,(cfg,history,combined,
                                   public["status"],profile_context(grant),
                                   key,model,base),(None,"MODEL_TIMEOUT"))
            if revision_status=="COMPLETE":
                generated=revised
                cfg["answer_audit_sources"]=[s for s in engine.model_sources(cfg,combined) if s["eligible"]]
                if not statistical_turn or budget.request_remaining(cfg)>12:answer_audit=engine.review_scope(cfg,generated,key,model,base)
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
    incomplete=[r["name"] for r in cfg["research_coverage"]
                if r.get("status")!="COVERED"]
    if incomplete:
        warnings.append("Research coverage remains incomplete: "+", ".join(incomplete[:6]))
    before_quality=generated
    if verified_series:
        # Sentiment, public discourse and verified statistics are complete,
        # evidence-validated outputs. Do not pass them through a second
        # generative synthesis call: doing so changes the authorized source
        # contract, breaks cited metrics and can delay chart delivery.
        # AI-5 owns normal synthesis; specialist measures stay deterministic.
        pass
    elif cfg["mode"]=="GENERAL_RESEARCH":
        generated,status,quality_issues=engine.ensure_general_answer_quality(generated,status,cfg,history,combined,public["status"],profile_context(grant),key,model,base)
        if quality_issues:
            warnings.append("Final answer quality recovery retained a supported partial answer.")
    else:
        generated=engine.repair_answer_language(generated,cfg,key,model,base)
    # Completeness must describe the final version, not a pre-translation draft.
    if generated!=before_quality and use_tools and key and multi_part and status=="COMPLETE" and (not statistical_turn or budget.request_remaining(cfg)>12):
        cfg["answer_audit_sources"]=[s for s in engine.model_sources(cfg,combined) if s["eligible"]]
        answer_audit=engine.review_scope(cfg,generated,key,model,base)
    mixed_fallback=False
    if mixed_mode and use_tools and not sentiment_turn:
        # Audit the evidence that actually reached synthesis, not source IDs
        # declared by the model or unread search results.
        delivered=set(engine.model_trace(cfg,combined)["source_ids"])
        mixed_evidence=[s for s in combined if s["id"] in delivered][:40]
        absent=mixed_sources.missing(generated,mixed_evidence)
        if absent and key and budget.request_remaining(cfg)>12 and (isinstance(generated,dict) or status=="MODEL_INCOMPLETE"):
            repair=dict(cfg,answer_quality_requirements=[
                "Rewrite one coherent answer using BOTH independently read public sources and relevant authorized SmartRadar records when available. Include concrete saved monitoring findings or scoped aggregate counts in the main answer with their actual saved source citations, and official public findings/context with their actual WWW citations. Connect them without claiming the web confirms individual saved allegations. Do not cite source IDs merely in a list."
            ],answer_revision={"omitted_available_source_groups":absent,
                "previous_draft_to_rewrite_in_full_not_cite_as_evidence":engine._answer_text(generated)[:9000]})
            revised,revision_status=budget.model_call(repair,engine.generate,
                (repair,history,combined,public["status"],profile_context(grant),key,model,base),(None,"MODEL_TIMEOUT"))
            if revision_status=="COMPLETE" and isinstance(revised,dict) and not mixed_sources.missing(revised,mixed_evidence) and not engine.general_quality_issues(revised,cfg):
                generated,status=revised,revision_status
                absent=[]
        if "monitoring" in absent:
            note,sid=mixed_sources.supported_monitoring_note(mixed_evidence,engine.general_response_language(cfg))
            if note:
                if not isinstance(generated,dict):generated={"title":"","body":"","draft":"","table":{},"source_ids":[]}
                generated["body"]=(generated.get("body") or "").strip()+("\n\n" if generated.get("body") else "")+note
                generated["source_ids"]=list(dict.fromkeys([sid,*(generated.get("source_ids") or [])]))[:18]
                mixed_fallback=True
                status="PARTIAL"
        for kind in mixed_sources.missing(generated,mixed_evidence):
            warnings.append("Available "+kind+" evidence was not reliably integrated in the generated answer.")
            if status=="COMPLETE":status="PARTIAL"
        if mixed_fallback:warnings.append("A verified saved-record summary was retained after incomplete AI synthesis.")
    grounded_fallback=verified_series
    if statistical_turn and not isinstance(generated,dict):
        generated=charts.recover_national_dpt(combined,cfg["question"],engine.general_response_language(cfg))
        if generated:
            grounded_fallback=True
            status="PARTIAL"
            warnings.append("AI synthesis was unavailable; only independently matched official national-register figures are presented.")
    answer=engine.sanitize(generated,combined,cfg,"NOT_SELECTED" if sentiment_turn or discourse_turn else public["status"])
    if recent_news_turn:
        answer,status=recent_news.finalize(answer,public,cfg,status)
    if statistical_turn and not attached and not any(charts.eligible(row) for row in combined):
        diagnostic=web.statistical_shortfall(public,engine.general_response_language(cfg))
        if diagnostic:
            answer["body"]=diagnostic
            answer["table"]={"title":"","columns":[],"rows":[]}
            answer["source_ids"]=[]
            answer["follow_up_suggestions"]=[]
    mixed_status=None
    if mixed_mode:
        mixed_status=mixed_sources.status(answer,combined[:40],saved,radar_warnings,attempted=use_tools)
        language=engine.general_response_language(cfg)
        if mixed_fallback:mixed_status["status"]="PARTIAL_FALLBACK"
        if not sentiment_turn and use_tools and not mixed_status["monitoring_available"] and not (PROFILE_REQUEST.search(cfg["question"]) and saved):
            # A profile or formal reference is not a captured monitoring post.
            answer["body"] += "\n\n" + engine.no_radar_evidence(cfg)["body"]
            if status=="COMPLETE" and (RADAR_REQUEST.search(cfg["question"]) or MIXED_OPERATIONAL.search(cfg["question"])):status="PARTIAL"
        if use_tools and not sentiment_turn:
            for kind in mixed_sources.missing(answer,combined[:40]):
                answer["body"]+="\n\n"+mixed_sources.gap_note(kind,language)
            if not mixed_status["public_available"] and mixed_status["monitoring_available"]:
                answer["body"]+="\n\n"+mixed_sources.gap_note("no_public",language)
                if status=="COMPLETE":status="PARTIAL"
    if answer_audit.get("status")=="GAPS_FOUND":
        gaps=answer_audit.get("missing_requests") or []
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
        if not verified_series and not mixed_fallback and not (mixed_mode and status=="PARTIAL"):
            warnings.append("DANIA AI answer generation is unavailable ("+status+
                            "); no fabricated source-based reply was substituted.")
    # Optional presentation metadata only; no retrieval, model call or new facts.
    # Build from the FINAL answer and the same permission-filtered source set
    # that will be persisted and delivered. A chart error cannot lose the answer.
    if not sentiment_turn and not discourse_turn and (status=="COMPLETE" or grounded_fallback or ((statistical_turn or chart_intent or (cfg["mode"]=="GENERAL_RESEARCH" and not attached and statistics.evidence_comparison(cfg["question"]))) and status=="PARTIAL")) and not answer.get("draft") and not (RADAR_REQUEST.search(cfg["question"]) and cfg["source_mode"] in ("WEB_SMARTRADAR","SMARTRADAR_ONLY") and not saved):
        visual=[]
        candidate=generated.get("charts") if isinstance(generated,dict) else []
        language=engine.general_response_language(cfg)
        try:
            if cfg["source_mode"]=="SMARTRADAR_ONLY":candidate=[]
            visual=(statistical_series.chart_for_answer(answer,verified_population,cfg["question"],language) if verified_population
                    else charts.build(answer,combined[:40],cfg["question"],language,candidate))
            if verified_bawaslu and not charts.NO_CHART.search(cfg["question"]):visual=[verified_bawaslu[1]]
            if verified_violations and not charts.NO_CHART.search(cfg["question"]):visual=[verified_violations[1]]
            if not visual and statistical_turn and not verified_population and not verified_bawaslu and not verified_violations and not attached and not statistical_series._COMPLEX.search(cfg["question"]) and not charts.NO_CHART.search(cfg["question"]):
                recovery=charts.recover_national_dpt(combined,cfg["question"],language)
                if recovery:
                    recovered=engine.sanitize(recovery,combined,cfg,public["status"])
                    visual=charts.build(recovered,combined[:40],cfg["question"],language)
                    if visual:
                        answer["table"]=recovered["table"]
                        answer["body"]=recovered["body"]
                        answer["source_ids"]=recovered["source_ids"]
        except Exception as exc:
            LOG.info("DANIA original chart rejected: %s",type(exc).__name__)
        # Independent public fallback: a rejected or malformed optional model
        # proposal cannot suppress a valid alternative. Use the SAME retained
        # source catalog that the browser and saved turn will display.
        # Recovery may also be warranted by a genuinely analytical question
        # whose answer contains a numeric table/proposal, even without a
        # recognized statistical keyword. The same source-native validators
        # still require exact cited observations. Never recover from saved
        # records through a public validator or combine incompatible datasets.
        evidence_driven=(cfg["mode"]=="GENERAL_RESEARCH" and not attached
                         and statistics.evidence_comparison(cfg["question"])
                         and bool((answer.get("table") or {}).get("rows") or candidate))
        if (chart_first or evidence_driven) and cfg["source_mode"]!="SMARTRADAR_ONLY" and not monthly_scope and not verified_bawaslu and not verified_population and not verified_violations:
            try:
                public_rows=[r for r in combined[:40] if str(r.get("type","")).startswith("PUBLIC_")]
                if mixed_mode:
                    # Keep authorized saved aggregate visuals and public
                    # visuals distinct. Never trade one source group for the other.
                    saved_visual=[c for c in visual if c.get("monitoring")]
                    public_visual=[c for c in visual if not c.get("monitoring")]
                    if not public_visual:
                        public_visual=public_chart_recovery.preferred_classification(answer,public_rows,cfg["question"],language)
                        if not public_visual:
                            public_visual=public_chart_recovery.recover(answer,public_rows,cfg["question"],language,candidate,evidence_driven=evidence_driven)
                        if not public_visual:
                            public_visual=charts.official_column_chart(answer,public_rows,cfg["question"],language)
                    visual=([saved_visual[0],public_visual[0]] if saved_visual and public_visual else (saved_visual+public_visual)[:2])
                else:
                    # Preserve the proven Web-only precedence for conflicting
                    # official classifications and explicit chart type requests.
                    preferred=public_chart_recovery.preferred_classification(answer,public_rows,cfg["question"],language)
                    if preferred:visual=preferred
                    elif not visual:
                        visual=public_chart_recovery.recover(answer,public_rows,cfg["question"],language,candidate,evidence_driven=evidence_driven)
                        if not visual:visual=charts.official_column_chart(answer,public_rows,cfg["question"],language)
                    elif charts.distribution_requested(cfg["question"]) and not any(c["type"]=="doughnut" for c in visual):
                        distribution=public_chart_recovery.recover(answer,public_rows,cfg["question"],language,candidate,evidence_driven=evidence_driven)
                        if distribution and distribution[0]["type"]=="doughnut":visual=distribution
                    elif charts.LINE_REQUEST.search(cfg["question"]) and not any(c["type"]=="line" for c in visual):
                        timeline=public_chart_recovery.recover(answer,public_rows,cfg["question"],language,candidate,evidence_driven=evidence_driven)
                        if timeline and timeline[0]["type"]=="line":visual=timeline
            except Exception as exc:
                LOG.info("DANIA public chart recovery rejected: %s",type(exc).__name__)
        try:
            if monthly_scope and not verified_violations:visual=[]  # Never substitute annual or unrelated observations for monthly totals.
            if cfg["mode"]=="GENERAL_RESEARCH" and not attached:visual=charts.prefer_type(visual,cfg["question"])
            if visual:
                charts.explain_annual(answer,visual,language)
                answer["charts"]=visual
        except Exception as exc:
            LOG.info("DANIA chart presentation rejected: %s",type(exc).__name__)
    # Presentation only for general answers with a validated chart, including
    # preexisting SmartRadar charts. No changes to SmartRadar retrieval or scope.
    chart_presentation=chart_intent or (cfg["mode"]=="GENERAL_RESEARCH" and not attached and bool(answer.get("charts")) and not charts.NO_CHART.search(cfg["question"]))
    if chart_presentation and not answer.get("draft"):
        if answer.get("charts"):
            answer["visual_primary"]=True
        # Keep raw numeric rows internally for verification and exports; do
        # not render a duplicate table in the main chart-oriented answer.
        if (answer.get("charts") or charts.visual_requested(cfg["question"])) and not charts.table_requested(cfg["question"]):
            answer["hide_statistical_table"]=True
        if chart_intent and charts.visual_requested(cfg["question"]) and not answer.get("charts"):
            chart_note={"English":"No comparable chart dataset could be independently verified from the cited evidence; no unverified figures were plotted.",
                        "Indonesian":"Data yang sebanding untuk grafik belum dapat diverifikasi dari sumber yang dikutip; angka yang tidak terverifikasi tidak ditampilkan.",
                        "Malay":"Data setanding untuk carta belum dapat disahkan daripada sumber yang dipetik; angka yang tidak disahkan tidak dipaparkan."}.get(engine.general_response_language(cfg))
            if chart_note and chart_note not in answer["open_questions"]:answer["open_questions"].append(chart_note)
    if sentiment_turn and sentiment_charts and not charts.NO_CHART.search(cfg["question"]):
        answer["charts"]=sentiment_charts
        answer["visual_primary"]=False
        answer["hide_statistical_table"]=True
    if discourse_turn and discourse_charts and not charts.NO_CHART.search(cfg["question"]):
        answer["charts"]=discourse_charts
        answer["visual_primary"]=False
        answer["hide_statistical_table"]=not charts.table_requested(cfg["question"])
    if statistical_turn or any(s.get("basis")==statistical_archive.BASIS for s in combined):
        statistical_archive.note(answer,combined,engine.general_response_language(cfg))
    if adaptive_turn:
        special="sentiment" if sentiment_turn else "discourse" if discourse_turn else None
        metrics=sentiment_diagnostics.get("public",{}) if sentiment_turn else discourse_diagnostics if discourse_turn else None
        period=sentiment_period if sentiment_turn else discourse_period if discourse_turn else None
        # Reserve the last seconds for response/persistence, rather than a
        # second lengthy synthesis. Source diagnostics remain in the trace.
        remaining=sentiment_deadline-time.monotonic() if sentiment_turn else discourse_deadline-time.monotonic() if discourse_turn else budget.request_remaining(cfg,18 if cfg.get("_dania_bawaslu_web_required") else 14)
        try:
            with budget.limit(max(0,min(14 if cfg.get("_dania_bawaslu_web_required") else 9,remaining-3))):
                answer,status,adaptive_result=adaptive_www.finalize(answer,cfg,public,combined,status,(key,model,base),special=special,metrics=metrics,period=period,raw=generated)
                if adaptive_result:
                    # Fallback text also passes the ordinary evidence-link
                    # sanitizer; it cannot introduce an unchecked URL/citation.
                    sanitized=engine.sanitize(answer,combined,cfg,"NOT_SELECTED")
                    answer.update(sanitized)
                    answer["follow_up_suggestions"]=[]
        except Exception as exc:LOG.warning("DANIA adaptive presentation unavailable: %s",type(exc).__name__)
    official_answer_gate=None
    if cfg.get("_dania_bawaslu_web_required"):
        answer,status,official_answer_gate=adaptive_www.official_answer_gate(
            answer,cfg,combined,status)
        LOG.info("DANIA official WWW answer gate result=%s readable=%s cited=%s words=%s",
                 official_answer_gate["result"],
                 official_answer_gate["readable_sources"],
                 official_answer_gate["cited_readable_sources"],
                 official_answer_gate["answer_words"])
        if official_answer_gate["result"]!="PASSED":
            warnings.append("BAWASLU WWW final answer quality gate: "+
                            official_answer_gate["result"])
    # Fresh public General Research has a separate claim-to-source gate.
    # The auditor reads only the already eligible public pages in this turn.
    # Knowledge Depository, attached PDFs, SmartRadar and other modes never
    # enter this branch. A valid citation ID alone is NOT evidence support.
    claim_source_audit=None
    if (adaptive_turn and not sentiment_turn and not discourse_turn and
            cfg["mode"]=="GENERAL_RESEARCH" and
            cfg["source_mode"]=="WEB_ONLY" and use_tools
            and public.get("source_reader_verified") is True
            and not (statistical_turn or verified_series or grounded_fallback)):
        # Deterministically sourced statistical series already pass the
        # established numeric/denominator/chart validators. The generative
        # claim reviewer must not discard those verified outputs or any
        # synthetic older API fixtures that never executed a public reader.
        answer,status,claim_source_audit=claim_evidence.audit(
            answer,cfg,combined,status,(key,model,base))
        if claim_source_audit["result"]!="PASSED":
            warnings.append("Public claim-to-source review: "+
                            claim_source_audit["result"])
    if research_quality.redundant_structured_table(answer,cfg):
        # Identical Markdown table: show it once, retain structured export.
        answer["hide_statistical_table"]=True
    elif research_quality.narrative_repeats_table(answer,cfg):
        # Detailed prose covers the table's subjects. Collapse the second
        # visual representation rather than discard its extra detail/citations.
        answer["collapse_redundant_table"]=True
    turn_id=secrets.token_hex(16)
    record={"turn_id":turn_id,"question":cfg["question"],"mode":cfg["mode"],
            "action_mode":cfg["action_mode"],"source_mode":cfg["source_mode"],
            "answer":answer,"sources":combined[:40],"used_saved":bool(saved),
            "used_public":bool(public.get("sources")),
            "used_attachment":bool(attached),
            "searched_at":public.get("as_of"),
            "research_trace":{"attempts":public.get("attempts",[])[:32],
                **({"recent_news":{"status":public.get("status"),
                     "window":public.get("freshness_window"),
                     "verified_dated_sources":public.get("read_count",0)}}
                   if recent_news_turn else {}),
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
                **({"claim_source_audit":claim_source_audit} if claim_source_audit else {}),
                **({"official_answer_gate":official_answer_gate} if official_answer_gate else {}),**({"adaptive_www":{"retrieval":public.get("adaptive_recovery"),"presentation":adaptive_result}} if adaptive_turn else {}),**({"sentiment":sentiment_diagnostics} if sentiment_turn else {}),**({"public_discourse":discourse_diagnostics} if discourse_turn else {}),**({"mixed_sources":mixed_status} if mixed_status is not None else {})},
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
    trail={"sources":[display(s) for s in combined[:40]],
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
           **({"claim_source_audit":claim_source_audit} if claim_source_audit else {}),
           **({"official_answer_gate":official_answer_gate} if official_answer_gate else {}),
           "model_source_ids":evidence_trace["source_ids"],
           "cited_source_ids":sorted(set(engine.SOURCE_TAG.findall(
               "\n".join([answer.get("body",""),answer.get("draft",""),
               str(answer.get("table",{})),
               " ".join(answer.get("open_questions") or [])])))),
           "read_public_count":sum(x.get("read_status")=="READ" and
                         str(x.get("type","")).startswith("PUBLIC_") for x in combined),
           "saved_count":sum(str(x.get("type","")).startswith("SAVED_") for x in combined),
           "attachment_count":sum(str(x.get("type","")).startswith("ATTACHMENT_") for x in combined),
           "warnings":warnings,"retention":"IN_PROCESS_UP_TO_12_HOURS",**({"adaptive_www":{"retrieval":public.get("adaptive_recovery"),"presentation":adaptive_result}} if adaptive_turn else {}),**({"sentiment":sentiment_diagnostics} if sentiment_turn else {}),**({"public_discourse":discourse_diagnostics} if discourse_turn else {}),**({"mixed_sources":mixed_status} if mixed_status is not None else {})}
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
