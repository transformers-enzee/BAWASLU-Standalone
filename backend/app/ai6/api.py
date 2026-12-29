"""AI6 public research pilot API. Requires Technical Lead route registration.

Disabled by default. This is an evaluation route, not the final assistant.
"""
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError
from app.auth import current_user
from app.db import get_db
from app.access import profile, has
from app.models import User
from app.ai6 import orchestrator, pilot

router = APIRouter(prefix="/api/ai-6", tags=["AI6 public pilot"])


def require_pilot(db, user):
    if os.getenv("BAWASLU_AI6_PUBLIC_PILOT", "").lower() not in ("true", "1"):
        raise HTTPException(404, "AI6 public pilot is disabled")
    grant = profile(db, user)
    if not has(grant, "view_intelligence"):
        raise HTTPException(403, "Active intelligence access required")


@router.get("/pilot")
def available(user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_pilot(db, user)
    return {"assistant": "AI-6", "mode": "PUBLIC_PILOT",
            "prompts": pilot.list_prompts(), "free_text": False,
            "history": False, "knowledge": False, "internal": False}


@router.post("/pilot/chat")
def chat(body: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_pilot(db, user)
    try:
        question = pilot.select_prompt(body)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return orchestrator.respond(
        question, as_of=datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat(),
        key=os.getenv("OPENAI_API_KEY", "").strip(),
        model=(os.getenv("OPENAI_AI6_MODEL") or os.getenv("OPENAI_AI5_MODEL")
               or os.getenv("OPENAI_MODEL") or "gpt-4.1-mini").strip(),
        base=(os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").strip(),
        public_clearance="PUBLIC")


# Complete AI-6 hybrid backend is separate from the legacy public pilot.
# Disabled until a tested frontend and database security review are approved.
from . import chat as hybrid_chat, history as hybrid_history
from . import performance as ai6_performance


def ai6_enabled():
    return os.getenv("BAWASLU_AI6_ENABLED", "").strip().lower() in ("true", "1")


def require_ai6(db, user):
    if not ai6_enabled():
        raise HTTPException(404, "AI-6 is not enabled")
    grant = profile(db, user)
    if not has(grant, "view_intelligence"):
        raise HTTPException(403, "Active intelligence access required")
    # Do not create tables during a request. Refuse to enable chat on an
    # unprovisioned database, or without PostgreSQL row-level security.
    try:
        bind = db.get_bind()
        schema = "public" if bind.dialect.name == "postgresql" else None
        if not inspect(bind).has_table("ai6_saved_chats", schema=schema):
            raise HTTPException(503, "AI-6 conversation database is not provisioned")
        if bind.dialect.name == "postgresql":
            enabled = db.execute(text(
                "SELECT c.relrowsecurity FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relname = 'ai6_saved_chats'"
            )).scalar()
            if enabled is not True:
                raise HTTPException(503, "AI-6 conversation database requires RLS")
    except SQLAlchemyError:
        raise HTTPException(503, "AI-6 conversation database cannot be verified")
    return grant


@router.post("/chat")
def hybrid_chat_turn(body: dict, user: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    grant = require_ai6(db, user)
    with ai6_performance.turn_budget():
        return hybrid_chat.run(body, db, user, grant)


@router.get("/saved")
def hybrid_saved_chats(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return hybrid_history.list_saved(db, user, require_ai6(db, user))


@router.get("/saved/{saved_id}")
def hybrid_saved_open(saved_id: str, user: User = Depends(current_user),
                      db: Session = Depends(get_db)):
    return hybrid_history.open_saved(db, user, require_ai6(db, user), saved_id)


@router.patch("/saved/{saved_id}")
def hybrid_saved_rename(saved_id: str, body: dict, user: User = Depends(current_user),
                        db: Session = Depends(get_db)):
    return hybrid_history.rename_saved(db, user, require_ai6(db, user),
                                       saved_id, body.get("title"))


@router.delete("/saved/{saved_id}")
def hybrid_saved_delete(saved_id: str, user: User = Depends(current_user),
                        db: Session = Depends(get_db)):
    return hybrid_history.delete_saved(db, user, require_ai6(db, user), saved_id)


@router.get("/readiness")
def hybrid_readiness(user: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    """Authenticated, read-only showcase preflight. Never expose secrets."""
    require_ai6(db, user)
    ready = bool(os.getenv("OPENAI_API_KEY", "").strip())
    return {"assistant": "AI-6", "status": "READY" if ready else "MODEL_NOT_CONFIGURED",
            "model_configured": ready, "persistence": "READY",
            "research_scope": "PUBLIC_WEB_ONLY", "internal_sources": False,
            "actions_executed": False}
