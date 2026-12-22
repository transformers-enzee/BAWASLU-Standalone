"""DANIA AI durable, owner-private saved chats and frozen recipient-scoped shares.

All access uses SmartRadar's authenticated User and current AccessGrant. The
Supabase public tables have RLS enabled and no Data API permissions; only the
backend database connection can access this application-owned content.

Saved chats are owner-private snapshots, not new factual evidence.
Approved document answers retain derived findings and citation metadata, not
raw source passages or file bytes. Exact version access is rechecked before
disclosure. Sharing remains public-research-only.
"""
import copy
import hashlib
import json
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models import User
from app.access import profile, has
from . import state

MAX_SAVED=40
MAX_MESSAGES=100
MAX_BYTES=1_800_000
MAX_RECIPIENTS=10
TITLE_LIMIT=160
EXPIRY_DAYS=(1,7,30)
UUID_RE=re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
TOKEN_RE=re.compile(r"^[a-zA-Z0-9_-]{35,120}$")


class DANIASavedChat(Base):
    __tablename__="dania_saved_chats"
    __table_args__=(UniqueConstraint("owner_user_id","conversation_id",
                      name="uq_dania_saved_owner_conversation"),)
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    owner_user_id:Mapped[int]=mapped_column(Integer,ForeignKey("users.id"),nullable=False,index=True)
    conversation_id:Mapped[str]=mapped_column(String(36),nullable=False)
    title:Mapped[str]=mapped_column(String(TITLE_LIMIT),nullable=False)
    turns_json:Mapped[str]=mapped_column(Text,nullable=False,default="[]")
    draft_revisions_json:Mapped[str]=mapped_column(Text,nullable=False,default="{}")
    scope_fingerprint:Mapped[str]=mapped_column(Text,nullable=False,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow,nullable=False)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow,nullable=False)


class DANIASharedSnapshot(Base):
    __tablename__="dania_shared_snapshots"
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    sender_user_id:Mapped[int]=mapped_column(Integer,ForeignKey("users.id"),nullable=False,index=True)
    conversation_id:Mapped[str]=mapped_column(String(36),nullable=False)
    token_digest:Mapped[str]=mapped_column(String(64),unique=True,nullable=False,index=True)
    scope:Mapped[str]=mapped_column(String(18),nullable=False)
    snapshot_json:Mapped[str]=mapped_column(Text,nullable=False)
    recipient_user_ids_json:Mapped[str]=mapped_column(Text,nullable=False)
    expires_at:Mapped[datetime]=mapped_column(DateTime,nullable=False)
    revoked_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow,nullable=False)


def _json(value):
    return json.dumps(value,ensure_ascii=False,separators=(",",":"),default=str)


def _bounded(value):
    data=_json(value)
    if len(data.encode("utf-8"))>MAX_BYTES:
        raise HTTPException(413,"Saved chat exceeds the storage limit; start a new chat.")
    return data


def _validated_id(value):
    if not isinstance(value,str) or not UUID_RE.fullmatch(value.lower()):
        raise HTTPException(422,"Invalid conversation ID")
    return value.lower()


def _title(value,fallback="Saved DANIA AI chat"):
    if not isinstance(value,str):
        raise HTTPException(422,"Invalid chat name")
    clean=re.sub(r"\s+"," ",value).strip()[:TITLE_LIMIT]
    return clean or fallback[:TITLE_LIMIT]


def _auto_title(turn):
    """Use the title already generated with the answer; never call paid AI again."""
    answer=turn.get("answer") or {}
    proposed=answer.get("title")
    if not isinstance(proposed,str) or len(proposed.strip())<6:
        proposed=turn.get("question") or "DANIA AI conversation"
    candidate=re.sub(r"\s+"," ",proposed).strip(" .-")
    if candidate.lower() in ("general research","research","dania ai assistant",
                              "response","answer","untitled"):
        candidate=str(turn.get("question") or "DANIA AI conversation")
    return _title(candidate[:96],"DANIA AI conversation")


def _owned(db,user,chat_id):
    row=db.query(DANIASavedChat).filter(
        DANIASavedChat.id==chat_id,DANIASavedChat.owner_user_id==user.id).first()
    if not row:raise HTTPException(404,"Saved chat not found")
    return row


def _by_conversation(db,user,conversation_id,lock=False):
    query=db.query(DANIASavedChat).filter(DANIASavedChat.owner_user_id==user.id,DANIASavedChat.conversation_id==conversation_id)
    return (query.populate_existing().with_for_update() if lock else query).first()


def _requires_private_scope(turn):
    return (bool(turn.get("private_knowledge")) or bool(turn.get("used_saved")) or
            str(turn.get("source_mode") or "")=="SMARTRADAR_ONLY" or
            any(str(x.get("type") or "").startswith(("SAVED_","ATTACHMENT_"))
                for x in turn.get("sources",[])))


def _authorize_document_turns(db,user,grant,turns):
    """Fail closed on exact-version withdrawal, expiry, or distribution revocation."""
    private=[t for t in turns if t.get("private_knowledge")]
    if not private:return
    if db is None or user is None:
        raise HTTPException(403,"Document history access is unavailable.")
    from .knowledge import api as knowledge_api, governance, orchestrator
    if not knowledge_api.knowledge_enabled() or not orchestrator.enabled():
        raise HTTPException(403,"Document history access is unavailable.")
    knowledge_api.ensure_schema(db)
    fresh=knowledge_api.grant(db,user)
    if state.fingerprint(fresh)!=state.fingerprint(grant):
        raise HTTPException(403,"Your access changed.")
    args=knowledge_api.params(user,fresh,db)
    ids=set()
    for turn in private:
        vid=(turn.get("private_context") or {}).get("version_id")
        if not isinstance(vid,str) or not UUID_RE.fullmatch(vid):
            raise HTTPException(403,"Document history access is unavailable.")
        ids.add(vid)
        for source in turn["private_knowledge"].get("sources",[]):
            if source.get("group")=="DOCUMENTS" and source.get("version_id")!=vid:
                raise HTTPException(403,"Document history access is unavailable.")
    for vid in ids:
        eligible=db.execute(text("SELECT 1"+knowledge_api.JOIN+" WHERE v.id=:vid AND "+
            governance.document_access(args)+" AND "+governance.current(args)),
            dict(args,vid=vid)).scalar()
        if not eligible:
            raise HTTPException(403,"This saved conversation contains a document you can no longer access.")


def _assert_current_scope(row,grant,db=None,user=None):
    stored=json.loads(row.turns_json or "[]")
    if any(t.get("conversation_id") and t["conversation_id"]!=row.conversation_id for t in stored):
        raise HTTPException(409,"Saved DANIA turn belongs to another conversation")
    if any(_requires_private_scope(t) for t in stored):
        if row.scope_fingerprint!=state.fingerprint(grant):
            raise HTTPException(403,"Your access changed. This saved chat contains restricted evidence; ask an administrator to review permissions.")
    _authorize_document_turns(db,user,grant,stored)
    return stored



def _durable_turn(source,conversation_id):
    """Persist answers/citations, not uploaded document text or file bytes."""
    if source.get("conversation_id") and source["conversation_id"]!=conversation_id:
        raise HTTPException(409,"DANIA turn belongs to another conversation")
    t=copy.deepcopy(source)
    t["conversation_id"]=conversation_id
    for src in t.get("sources",[]):
        if str(src.get("type") or "").startswith("ATTACHMENT_"):
            for field in ("excerpt","text","sections","file_bytes","content"):
                src.pop(field,None)
    t.pop("attachment_content",None)
    return t


def _public_result(turn):
    """Rebuild the chat UI from trusted saved server turns, not client claims."""
    if turn.get("private_knowledge"):
        return {"assistant":"DANIA AI","turn_id":turn["turn_id"],
                "conversation_id":turn.get("conversation_id",""),"mode":turn.get("mode","GENERAL_RESEARCH"),
                "action_mode":turn.get("action_mode","OPERATIONAL"),"source_mode":turn.get("source_mode","WEB_ONLY"),
                "private_knowledge":copy.deepcopy(turn["private_knowledge"]),"save_status":"SAVED",
                "actions_executed":False}
    sources=[{k:s.get(k) for k in (
        "id","type","title","url","resolved_url","read_status","basis",
        "published_at","updated_at","consulted_at","section","reason",
        "reliability","duplicate_of","search_dimensions","document_type")}
        for s in turn.get("sources",[]) if isinstance(s,dict)]
    trace=copy.deepcopy(turn.get("research_trace") or {})
    trace["sources"]=sources
    trace.setdefault("public_status","RESTORED_SAVED_SNAPSHOT")
    trace.setdefault("searched_at",turn.get("searched_at"))
    trace.setdefault("retention","SAVED_APPLICATION_STORAGE")
    return {"assistant":"DANIA AI","turn_id":turn["turn_id"],
            "conversation_id":turn.get("conversation_id",""),
            "mode":turn.get("mode","GENERAL_RESEARCH"),
            "action_mode":turn.get("action_mode","OPERATIONAL"),
            "source_mode":turn.get("source_mode","WEB_ONLY"),
            "answer":copy.deepcopy(turn.get("answer") or {}),
            "response_variants":copy.deepcopy(turn.get("response_variants") or {}),
            "research_trail":trace,
            "synthesis_status":"SAVED_SNAPSHOT",
            "actions_executed":False}


def _messages(turns,drafts):
    result=[]
    for t in turns:
        result.append({"role":"user","text":t.get("question","")})
        reply=_public_result(t)
        reply["conversation_id"]=t.get("conversation_id","")
        override=drafts.get(t.get("turn_id"))
        if isinstance(override,str) and (reply.get("answer") or {}).get("draft"):
            reply["answer"]["draft"]=override
        result.append({"role":"assistant","data":reply})
    return result


def _history_metadata(turns):
    types=set()
    names=set()
    for turn in turns:
        private=turn.get("private_knowledge")
        if private:
            cited={e.get("id") for f in private.get("findings",[])+private.get("presentation_findings",[]) for e in f.get("evidence",[])}
            for source in private.get("sources",[]):
                if source.get("group")=="DOCUMENTS":
                    name=source.get("filename") or ""
                    if name:names.add(name)
                    types.add("PDF" if name.lower().endswith(".pdf") else "DOC")
                elif source.get("group")=="WEB" and source.get("id") in cited:types.add("WWW")
        else:
            if turn.get("used_public") or any(str(s.get("type","")).startswith("PUBLIC_") for s in turn.get("sources",[])):
                types.add("WWW")
            if turn.get("used_saved") or turn.get("source_mode")=="SMARTRADAR_ONLY":types.add("SMART_RADAR")
            if turn.get("used_attachment"):types.add("ATTACHMENT")
            if turn.get("source_mode","WEB_ONLY")=="WEB_ONLY" and not turn.get("used_public"):
                types.add("GENERAL")
    return {"source_types":sorted(types),"document_names":sorted(names)}


def _view(row,include=False,grant=None,db=None,user=None):
    obj={"id":row.id,"conversation_id":row.conversation_id,
         "title":row.title,"created_at":row.created_at.isoformat(),
         "updated_at":row.updated_at.isoformat()}
    turns=json.loads(row.turns_json or "[]")
    if any(t.get("private_knowledge") for t in turns):
        try:turns=_assert_current_scope(row,grant,db,user)
        except HTTPException:
            if include:raise
            return dict(obj,title="Restricted conversation",source_types=[],document_names=[],access_blocked=True)
    obj.update(_history_metadata(turns))
    if include:
        turns=_assert_current_scope(row,grant,db,user)
        drafts=json.loads(row.draft_revisions_json or "{}")
        obj["messages"]=_messages([dict(t,conversation_id=row.conversation_id) for t in turns],drafts)
        obj["message_count"]=len(turns)*2
        obj["attachments_note"]=("Previously uploaded chat attachments are not retained. Reattach them before referencing or exporting attachment-backed answers."
            if any(t.get("used_attachment") for t in turns) else "")
    return obj


def list_saved(db,user,grant):
    rows=db.query(DANIASavedChat).filter(DANIASavedChat.owner_user_id==user.id).order_by(
        DANIASavedChat.updated_at.desc()).limit(MAX_SAVED).all()
    return {"saved_chats":[_view(r,grant=grant,db=db,user=user) for r in rows]}


def create_saved(db,user,grant,conversation_id,title,draft_revisions=None):
    cid=_validated_id(conversation_id)
    existing=_by_conversation(db,user,cid)
    if existing:
        # Backward-compatible retry for an interrupted first auto-save.
        # Never overwrite a user-renamed conversation or duplicate turns.
        sync_pending(db,user,grant,existing.id)
        db.refresh(existing)
        return _view(existing,True,grant,db,user)
    n=db.query(func.count(DANIASavedChat.id)).filter(
        DANIASavedChat.owner_user_id==user.id).scalar() or 0
    if n>=MAX_SAVED:raise HTTPException(409,"Saved-chat limit reached. Delete an old chat.")
    turns=[_durable_turn(t,cid) for t in state.history_turns(user,cid,grant)]
    _authorize_document_turns(db,user,grant,turns)
    if not turns:raise HTTPException(409,"Ask DANIA AI a question before saving a chat")
    revisions=_validate_drafts(turns,draft_revisions or {})
    row=DANIASavedChat(id=str(uuid.uuid4()),owner_user_id=user.id,
        conversation_id=cid,title=_title(title,str(turns[0].get("question") or "")[:TITLE_LIMIT]),
        turns_json=_bounded(turns),draft_revisions_json=_bounded(revisions),
        scope_fingerprint=state.fingerprint(grant))
    db.add(row);db.commit();db.refresh(row)
    return _view(row,True,grant,db,user)


def open_saved(db,user,grant,chat_id):
    row=_owned(db,user,chat_id)
    turns=_assert_current_scope(row,grant,db,user)
    # Reading a saved chat must not destroy an active, owner-scoped session:
    # restore() clears uploaded file evidence, making a PDF follow-up turn
    # unexpectedly fall into the fresh Web-only verification path.
    # Only keep the live session if it already contains every persisted turn.
    # Missing/expired sessions still restore the sanitized durable snapshot,
    # never the original uploaded bytes or extracted attachment passages.
    active_ids={t.get("turn_id") for t in state.history_turns(
        user,row.conversation_id,grant)}
    saved_ids={t.get("turn_id") for t in turns}
    if not saved_ids or not saved_ids.issubset(active_ids):
        state.restore(user,row.conversation_id,grant,turns[-state.MAX_TURNS:])
    return _view(row,True,grant,db,user)


def rename_saved(db,user,chat_id,title,grant=None):
    row=_owned(db,user,chat_id)
    if any(t.get("private_knowledge") for t in json.loads(row.turns_json or "[]")):
        _assert_current_scope(row,grant,db,user)
    row.title=_title(title);row.updated_at=datetime.utcnow()
    db.commit();return _view(row,grant=grant,db=db,user=user)


def delete_saved(db,user,chat_id):
    row=_owned(db,user,chat_id)
    # Deletion also revokes independent share copies for this conversation.
    db.query(DANIASharedSnapshot).filter(
       DANIASharedSnapshot.sender_user_id==user.id,
       DANIASharedSnapshot.conversation_id==row.conversation_id).update(
           {DANIASharedSnapshot.revoked_at:datetime.utcnow(),
            DANIASharedSnapshot.snapshot_json:"{}",
            DANIASharedSnapshot.recipient_user_ids_json:"[]"},
           synchronize_session=False)
    db.delete(row);db.commit()
    return {"ok":True,"shares_revoked":True}


def _validate_drafts(turns,payload):
    if not isinstance(payload,dict) or len(payload)>MAX_MESSAGES:
        raise HTTPException(422,"Invalid draft revisions")
    eligible={t["turn_id"] for t in turns if (t.get("answer") or {}).get("draft")}
    result={}
    for k,v in payload.items():
        if k not in eligible or not isinstance(v,str) or len(v)>16000:
            raise HTTPException(422,"Draft revision does not match an editable answer")
        result[k]=v
    return result


def save_draft(db,user,chat_id,turn_id,text):
    row=_owned(db,user,chat_id)
    turns=json.loads(row.turns_json or "[]")
    if turn_id not in {t.get("turn_id") for t in turns if (t.get("answer") or {}).get("draft")}:
        raise HTTPException(404,"Editable answer not found")
    if not isinstance(text,str) or len(text)>16000:
        raise HTTPException(422,"Draft must contain at most 16000 characters")
    data=json.loads(row.draft_revisions_json or "{}")
    data[turn_id]=text
    row.draft_revisions_json=_bounded(data);row.updated_at=datetime.utcnow()
    db.commit();return {"ok":True,"status":"Saved"}


def auto_append(db,user,grant,conversation_id,turn):
    """Persist every completed DANIA AI answer automatically, including the first.

    The conversation identifier is owner-scoped; shares remain opt-in. This is
    a normal database write and does not invoke any additional AI model.
    """
    cid=_validated_id(conversation_id)
    row=_by_conversation(db,user,cid,lock=True)
    record=_durable_turn(turn,cid)
    _authorize_document_turns(db,user,grant,[record])
    if row is None:
        count=db.query(func.count(DANIASavedChat.id)).filter(
            DANIASavedChat.owner_user_id==user.id).scalar() or 0
        if count>=MAX_SAVED:
            return {"status":"COULD_NOT_SAVE",
                    "reason":"You have 40 saved chats. Delete an older chat and retry saving."}
        row=DANIASavedChat(id=str(uuid.uuid4()),owner_user_id=user.id,
            conversation_id=cid,title=_auto_title(record),
            turns_json=_bounded([record]),draft_revisions_json="{}",
            scope_fingerprint=state.fingerprint(grant))
        db.add(row)
        db.commit()
        return {"status":"SAVED","saved_chat_id":row.id,
                "created":True,"title":row.title}

    prior=_assert_current_scope(row,grant,db,user)
    if _requires_private_scope(record) and not any(_requires_private_scope(t) for t in prior):
        row.scope_fingerprint=state.fingerprint(grant)
    # A retry or network replay must not create a duplicate turn.
    if any(t.get("turn_id")==record.get("turn_id") for t in prior):
        return {"status":"SAVED","saved_chat_id":row.id,
                "created":False,"title":row.title}
    if len(prior)>=MAX_MESSAGES//2:
        return {"status":"COULD_NOT_SAVE",
                "reason":"Saved conversation reached 50 answers. Start a new chat."}
    prior.append(record)
    row.turns_json=_bounded(prior)
    row.updated_at=datetime.utcnow()
    db.commit()
    return {"status":"SAVED","saved_chat_id":row.id,
            "created":False,"title":row.title}



def sync_pending(db,user,grant,chat_id):
    """Explicit recovery when automatic persistence reported Couldn't save."""
    row=_owned(db,user,chat_id)
    row=_by_conversation(db,user,row.conversation_id,lock=True)
    prior=_assert_current_scope(row,grant,db,user)
    seen={t.get("turn_id") for t in prior}
    pending=state.history_turns(user,row.conversation_id,grant)
    _authorize_document_turns(db,user,grant,pending)
    if any(_requires_private_scope(t) for t in pending) and not any(_requires_private_scope(t) for t in prior):
        row.scope_fingerprint=state.fingerprint(grant)
    for t in pending:
        if t.get("turn_id") not in seen:
            prior.append(_durable_turn(t,row.conversation_id))
            seen.add(t.get("turn_id"))
    if len(prior)>MAX_MESSAGES//2:
        raise HTTPException(409,"Saved chat is at the 50-answer limit")
    row.turns_json=_bounded(prior)
    row.updated_at=datetime.utcnow()
    db.commit()
    return {"status":"SAVED","saved_chat_id":row.id,"answer_count":len(prior)}

def _turns_for_share(db,user,grant,conversation_id):
    row=_by_conversation(db,user,conversation_id)
    if row:
        turns=copy.deepcopy(_assert_current_scope(row,grant,db,user))
        edits=json.loads(row.draft_revisions_json or "{}")
        for t in turns:
            if t.get("turn_id") in edits and (t.get("answer") or {}).get("draft"):
                t["answer"]["draft"]=edits[t["turn_id"]]
        return turns
    return state.history_turns(user,conversation_id,grant)


def _shareable(turn):
    if turn.get("private_knowledge"):
        return False,"Knowledge Depository answers cannot be shared"
    if turn.get("source_mode")!="WEB_ONLY" or turn.get("used_saved") or turn.get("used_attachment"):
        return False,"Answer uses a non-public source mode or saved SmartRadar evidence"
    sources=turn.get("sources",[])
    if any(not str(s.get("type") or "").startswith("PUBLIC_") for s in sources):
        return False,"Answer contains uploaded or restricted sources"
    # No added content/attachment excerpts in public-only shared messages.
    return True,""


def _eligible_recipients(db,owner,emails):
    if not isinstance(emails,list) or not 1<=len(emails)<=MAX_RECIPIENTS:
        raise HTTPException(422,"Choose 1–10 colleagues")
    addresses=[]
    for value in emails:
        if not isinstance(value,str):raise HTTPException(422,"Invalid recipient email")
        addr=value.strip().lower()
        if not re.fullmatch(r"[^@\s]{1,100}@[^@\s]{1,140}",addr):
            raise HTTPException(422,"Invalid recipient email")
        if addr not in addresses:addresses.append(addr)
    rows=db.query(User).filter(func.lower(User.email).in_(addresses)).all()
    known={r.email.lower():r for r in rows}
    blocked=[];ids=[]
    for email in addresses:
        person=known.get(email)
        if not person or person.id==owner.id:
            blocked.append(email+" — colleague unavailable")
            continue
        grant=profile(db,person)
        if not has(grant,"view_intelligence"):
            blocked.append(email+" — no current SmartRadar intelligence access")
        else:ids.append(person.id)
    return ids,blocked,addresses


def _public_snapshot(turn,include_trail):
    allowed=[{k:s.get(k) for k in (
        "id","type","title","url","resolved_url","read_status","basis",
        "published_at","updated_at","reason","section","search_dimensions")}
        for s in turn.get("sources",[])
        if str(s.get("type") or "").startswith("PUBLIC_")]
    result={"turn_id":turn.get("turn_id"),"question":str(turn.get("question") or "")[:3200],
            "answer":copy.deepcopy(turn.get("answer") or {}),
            "mode":turn.get("mode"),"source_mode":"WEB_ONLY",
            "sources":allowed,"created_at":turn.get("created_at")}
    if include_trail:
        trace=copy.deepcopy(turn.get("research_trace") or {})
        trace.pop("model_passages",None)  # raw scraped passages not shareable by default
        trace["sources"]=allowed
        result["research_trail"]=trace
    return result


def share_preview(db,user,grant,conversation_id,scope,turn_id,emails,include_trail):
    cid=_validated_id(conversation_id)
    if scope not in ("ANSWER","CONVERSATION"):
        raise HTTPException(422,"Invalid share selection")
    if type(include_trail) is not bool:
        raise HTTPException(422,"Research Trail option must be true or false")
    turns=_turns_for_share(db,user,grant,cid)
    if not turns:raise HTTPException(404,"Conversation unavailable")
    if scope=="ANSWER":
        turns=[t for t in turns if t.get("turn_id")==turn_id]
        if not turns:raise HTTPException(404,"Answer unavailable")
    ids,blocked,addresses=_eligible_recipients(db,user,emails)
    selected=[];reasons=[]
    for t in turns:
        ok,reason=_shareable(t)
        if not ok:
            reasons.append({"turn_id":t.get("turn_id"),"question":t.get("question"),
                            "reason":reason})
        else:selected.append(_public_snapshot(t,include_trail))
    frozen={"title":"DANIA AI shared answer" if scope=="ANSWER" else "DANIA AI shared conversation",
            "scope":scope,"answers":selected,"include_research_trail":include_trail}
    digest=hashlib.sha256(_json({"preview":frozen,
              "recipients":addresses}).encode()).hexdigest()
    return {"can_share":bool(ids) and not blocked and not reasons and bool(selected),
            "blocked_recipients":blocked,"blocked_content":reasons,
            "recipients":addresses,"selected_count":len(selected),
            "preview":frozen,"preview_digest":digest}


def create_share(db,user,grant,body):
    scope=body.get("scope")
    preview=share_preview(db,user,grant,body.get("conversationId"),scope,
        body.get("turnId"),body.get("recipients"),body.get("includeResearchTrail",False))
    if not preview["can_share"]:
        raise HTTPException(409,{"message":"Selection cannot be shared. Narrow to public-only answers or change recipients.",
                                "blocked_content":preview["blocked_content"],
                                "blocked_recipients":preview["blocked_recipients"]})
    if body.get("previewDigest")!=preview["preview_digest"]:
        raise HTTPException(409,"Share preview is outdated. Preview again before publishing.")
    days=body.get("expiryDays",7)
    if type(days) is not int or days not in EXPIRY_DAYS:
        raise HTTPException(422,"Choose a 1-, 7- or 30-day expiry")
    cid=_validated_id(body.get("conversationId"))
    ids,_,addresses=_eligible_recipients(db,user,body.get("recipients"))
    token=str(uuid.uuid4())
    row=DANIASharedSnapshot(id=token,sender_user_id=user.id,
        conversation_id=cid,scope=scope,
        token_digest=hashlib.sha256(token.encode()).hexdigest(),
        snapshot_json=_bounded(preview["preview"]),
        recipient_user_ids_json=_json(ids),
        expires_at=datetime.utcnow()+timedelta(days=days))
    db.add(row);db.commit()
    return {"id":row.id,"token":token,"expires_at":row.expires_at.isoformat()+"Z",
            "scope":scope,"recipients":addresses}


def open_share(db,user,grant,token):
    if not isinstance(token,str) or not TOKEN_RE.fullmatch(token):
        raise HTTPException(404,"Shared copy unavailable")
    digest=hashlib.sha256(token.encode()).hexdigest()
    row=db.query(DANIASharedSnapshot).filter(
        DANIASharedSnapshot.token_digest==digest).first()
    if not row or row.revoked_at is not None:
        raise HTTPException(404,"Shared copy unavailable or expired")
    if row.expires_at<=datetime.utcnow():
        row.snapshot_json="{}"
        row.recipient_user_ids_json="[]"
        db.commit()
        raise HTTPException(404,"Shared copy unavailable or expired")
    ids=json.loads(row.recipient_user_ids_json or "[]")
    if (user.id not in ids and user.id!=row.sender_user_id) or not has(grant,"view_intelligence"):
        raise HTTPException(403,"You are not authorised to open this shared copy")
    data=json.loads(row.snapshot_json)
    if any(any(not str(s.get("type","")).startswith("PUBLIC_")
               for s in t.get("sources",[])) for t in data.get("answers",[])):
        raise HTTPException(403,"Shared copy contains unavailable sources")
    return {"id":row.id,"expires_at":row.expires_at.isoformat()+"Z",
            "sender":"SmartRadar colleague","snapshot":data,"read_only":True}


def list_shares(db,user):
    # Expiry destroys shared content, leaving only link metadata for audit.
    db.query(DANIASharedSnapshot).filter(
        DANIASharedSnapshot.sender_user_id==user.id,
        DANIASharedSnapshot.expires_at<=datetime.utcnow(),
        DANIASharedSnapshot.snapshot_json!="{}").update(
        {DANIASharedSnapshot.snapshot_json:"{}",
         DANIASharedSnapshot.recipient_user_ids_json:"[]"},
        synchronize_session=False)
    db.commit()
    rows=db.query(DANIASharedSnapshot).filter(
        DANIASharedSnapshot.sender_user_id==user.id).order_by(
        DANIASharedSnapshot.created_at.desc()).limit(80).all()
    return {"shares":[{"id":r.id,"scope":r.scope,
              "conversation_id":r.conversation_id,"token":r.id,
              "created_at":r.created_at.isoformat()+"Z",
              "expires_at":r.expires_at.isoformat()+"Z",
              "revoked":bool(r.revoked_at),
              "expired":r.expires_at<=datetime.utcnow()}
              for r in rows]}


def revoke_share(db,user,share_id):
    row=db.query(DANIASharedSnapshot).filter(
        DANIASharedSnapshot.id==share_id,
        DANIASharedSnapshot.sender_user_id==user.id).first()
    if not row:raise HTTPException(404,"Share unavailable")
    row.revoked_at=datetime.utcnow()
    row.snapshot_json="{}"
    row.recipient_user_ids_json="[]"
    db.commit()
    return {"ok":True,"status":"REVOKED"}


def store_response_variant(db,user,grant,cid,turn_id,variant):
    row=_by_conversation(db,user,cid,lock=True)
    if row is None:raise HTTPException(404,"Saved DANIA chat unavailable")
    turns=_assert_current_scope(row,grant,db,user)
    turn=next((x for x in turns if x.get("turn_id")==turn_id),None)
    if turn is None:raise HTTPException(404,"DANIA response unavailable")
    variants=turn.setdefault("response_variants",{})
    if variant["key"] in variants:return variants[variant["key"]]
    if len(variants)>=10:raise HTTPException(409,"This response already has ten saved versions")
    variants[variant["key"]]=variant
    row.turns_json=_bounded(turns)
    row.updated_at=datetime.utcnow()
    db.commit()
    return variant
