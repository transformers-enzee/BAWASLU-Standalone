"""AI6 public research pilot API. Requires Technical Lead route registration.

Disabled by default. This is an evaluation route, not the final assistant.
"""
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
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
