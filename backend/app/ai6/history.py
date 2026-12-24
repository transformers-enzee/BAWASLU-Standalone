"""Owner-private, durable AI-6 conversations; no AI-5 or DANIA table reuse.

AI-6 V1 stores only bounded public research results. Internal/attachment evidence
is intentionally unsupported until a separately reviewed permission adapter exists.
"""
import copy
import json
import re
import uuid
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.ai5.state import fingerprint, history_context

MAX_CHATS = 40
MAX_TURNS = 50
MAX_BYTES = 1_800_000
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


class AI6SavedChat(Base):
    __tablename__ = "ai6_saved_chats"
    __table_args__ = (UniqueConstraint("owner_user_id", "conversation_id",
                                        name="uq_ai6_saved_owner_conversation"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    conversation_id: Mapped[str] = mapped_column(String(36), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    turns_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    scope_fingerprint: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


def conversation_id(value):
    if not isinstance(value, str) or not UUID.fullmatch(value.lower()):
        raise HTTPException(422, "Invalid AI-6 conversation ID")
    return value.lower()


def _owned(db, user, chat_id):
    row = db.query(AI6SavedChat).filter(AI6SavedChat.id == chat_id,
                AI6SavedChat.owner_user_id == user.id).first()
    if row is None:
        raise HTTPException(404, "AI-6 conversation not found")
    return row


def _by_conversation(db, user, cid):
    return db.query(AI6SavedChat).filter(AI6SavedChat.owner_user_id == user.id,
                                         AI6SavedChat.conversation_id == cid).first()


def _turns(row, grant):
    if row.scope_fingerprint != fingerprint(grant):
        raise HTTPException(403, "Your access has changed. This AI-6 conversation cannot be reopened.")
    return json.loads(row.turns_json or "[]")


def _json(value):
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if len(raw.encode("utf-8")) > MAX_BYTES:
        raise HTTPException(413, "AI-6 conversation is too large; start a new chat")
    return raw


def _public_sources(rows):
    result = []
    for row in rows[:34]:
        if (isinstance(row, dict) and str(row.get("type", "")).startswith("PUBLIC_")
                and row.get("read_status") == "READ" and row.get("id")):
            # Preserve the full already-bounded primary legal comparison
            # excerpt for later follow-ups. Generic public sources retain the
            # existing 2,800-character history limit and the total chat still
            # obeys MAX_BYTES. No private content or assistant prose is saved
            # as evidence.
            law_excerpt_limit = (
                12000 if row.get("document_type") in (
                    "PDF_VERIFIED_SELECTED_ARTICLE_PAGES",
                    "PDF_VERIFIED_PLENARY_ARTICLE_PAGES",
                ) and row.get("basis") == "LIVE_PRIMARY_PDF_PROVISION_READ"
                and row.get("id") in (
                    "WEB-AI6-PERBAWASLU-7-2022-ARTICLES-15-17",
                    "WEB-AI6-PERBAWASLU-7-2022-ARTICLES-36-37-48-49",
                ) else 2800)
            result.append({
                k: (str(row[k])[:law_excerpt_limit]
                    if k == "excerpt" else row.get(k))
                for k in ("id", "type", "title", "url", "resolved_url",
                          "published_at", "consulted_at", "read_status",
                          "excerpt", "document_type", "basis", "section")
            })
    return result


def current_turns(db, user, grant, cid):
    row = _by_conversation(db, user, conversation_id(cid))
    return copy.deepcopy(_turns(row, grant)) if row else []


def context(turns):
    return history_context(turns, "WEB_ONLY", set())


def _item(row):
    return {"id": row.id, "conversation_id": row.conversation_id, "title": row.title,
            "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat()}


def _reply(turn, cid, saved_id=None):
    sources = [{k: v for k, v in source.items() if k != "excerpt"}
               for source in turn.get("sources", [])]
    return {"assistant": "AI-6", "conversation_id": cid, "turn_id": turn["turn_id"],
            "saved_chat_id": saved_id,
            "request_id": turn.get("request_id"), "mode": turn.get("mode"),
            "action_mode": turn.get("action_mode"), "source_mode": "WEB_ONLY",
            "answer": copy.deepcopy(turn.get("answer") or {}),
            "research_status": turn.get("research_status"),
            "synthesis_status": "SAVED_SNAPSHOT", "sources": sources,
            "save_status": "SAVED", "actions_executed": False}


def _view(row, grant):
    result = _item(row)
    turns = _turns(row, grant)
    result["messages"] = [message for t in turns for message in (
        {"role": "user", "text": t["question"]},
        {"role": "assistant", "data": _reply(t, row.conversation_id, row.id)})]
    result["message_count"] = len(result["messages"])
    return result


def list_saved(db, user, grant):
    rows = db.query(AI6SavedChat).filter(AI6SavedChat.owner_user_id == user.id).order_by(
        AI6SavedChat.updated_at.desc()).limit(MAX_CHATS).all()
    return {"saved_chats": [_item(row) for row in rows]}


def open_saved(db, user, grant, saved_id):
    return _view(_owned(db, user, saved_id), grant)


def rename_saved(db, user, grant, saved_id, title):
    row = _owned(db, user, saved_id)
    _turns(row, grant)
    if not isinstance(title, str) or not title.strip():
        raise HTTPException(422, "Chat title is required")
    row.title = re.sub(r"\s+", " ", title.strip())[:160]
    row.updated_at = datetime.utcnow()
    db.commit()
    return _item(row)


def delete_saved(db, user, grant, saved_id):
    row = _owned(db, user, saved_id)
    _turns(row, grant)
    db.delete(row)
    db.commit()
    return {"ok": True}


def append(db, user, grant, cid, turn):
    cid = conversation_id(cid)
    existing = _by_conversation(db, user, cid)
    sanitized = copy.deepcopy(turn)
    sanitized["sources"] = _public_sources(turn.get("sources") or [])
    if existing:
        prior = _turns(existing, grant)
        if any(t["request_id"] == sanitized["request_id"] for t in prior):
            return {"status": "SAVED", "saved_chat_id": existing.id, "created": False}
        if len(prior) >= MAX_TURNS:
            raise HTTPException(409, "AI-6 conversation reached 50 answers; start a new chat")
        existing.turns_json = _json([*prior, sanitized])
        existing.updated_at = datetime.utcnow()
        row = existing
    else:
        count = db.query(AI6SavedChat).filter(AI6SavedChat.owner_user_id == user.id).count()
        if count >= MAX_CHATS:
            raise HTTPException(409, "AI-6 saved-chat limit reached; delete an old chat")
        title = str((turn.get("answer") or {}).get("title") or turn.get("question") or "AI-6 chat")
        row = AI6SavedChat(id=str(uuid.uuid4()), owner_user_id=user.id,
                           conversation_id=cid, title=re.sub(r"\s+", " ", title).strip()[:160],
                           turns_json=_json([sanitized]), scope_fingerprint=fingerprint(grant))
        db.add(row)
    db.commit()
    return {"status": "SAVED", "saved_chat_id": row.id, "created": existing is None}
