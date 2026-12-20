"""Authenticated showcase feedback: one narrowly scoped demo write."""
import csv
import hashlib
import io
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from .auth import current_user
from .db import get_db
from .demo_feedback import require_admin
from .live_demo import valid_demo_token
from .models import StagingDemoFeedback, User

router = APIRouter(tags=["Staging demo feedback"])
PAGES = frozenset({
    "/demo/feedback",
    "/demo/smart-radar", "/demo/monitoring", "/demo/workspace-status/electoral",
    "/demo/workspace-status/bawaslu", "/demo/workspace-status/candidate",
    "/demo/social-listening", "/demo/watchlist", "/demo/inbox", "/demo/smartr-ai",
})


class FeedbackInput(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    page_path: str = Field(max_length=255)


@router.post("/api/demo/feedback", status_code=201)
def submit(body: FeedbackInput, authorization: str | None = Header(default=None),
           db: Session = Depends(get_db)):
    # Independently verify the credential even if the request bypasses middleware.
    if not authorization or not authorization.startswith("Bearer ") or not valid_demo_token(authorization[7:]):
        raise HTTPException(401, "A valid demo session is required")
    message = body.message.strip()
    if not message or body.page_path not in PAGES:
        raise HTTPException(422, "Enter feedback from a valid demo page")
    now = datetime.utcnow()
    token_hash = hashlib.sha256(authorization[7:].encode()).hexdigest()
    recent = db.query(StagingDemoFeedback).filter(StagingDemoFeedback.created_at >= now - timedelta(minutes=10))
    if recent.filter(StagingDemoFeedback.session_hash == token_hash).count() >= 5 or recent.count() >= 120:
        raise HTTPException(429, "Too many submissions. Please try again later.")
    duplicate = recent.filter(StagingDemoFeedback.session_hash == token_hash,
                              StagingDemoFeedback.message == message,
                              StagingDemoFeedback.page_path == body.page_path).first()
    if duplicate:
        raise HTTPException(409, "Feedback already received")
    db.add(StagingDemoFeedback(message=message, page_path=body.page_path, session_hash=token_hash, created_at=now))
    db.commit()
    return {"ok": True}


def filtered(db, page, status, date_from, date_to):
    q = db.query(StagingDemoFeedback)
    if page:
        if page not in PAGES:
            raise HTTPException(422, "Invalid page")
        q = q.filter(StagingDemoFeedback.page_path == page)
    if status == "unread":
        q = q.filter(StagingDemoFeedback.reviewed_at.is_(None))
    elif status == "reviewed":
        q = q.filter(StagingDemoFeedback.reviewed_at.is_not(None))
    elif status != "all":
        raise HTTPException(422, "Invalid review status")
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "Invalid date range")
    # Jakarta calendar dates, stored as naive UTC, consistent with the workspace.
    if date_from:
        q = q.filter(StagingDemoFeedback.created_at >= datetime.combine(date_from, datetime.min.time()) - timedelta(hours=7))
    if date_to:
        q = q.filter(StagingDemoFeedback.created_at < datetime.combine(date_to, datetime.min.time()) + timedelta(hours=17))
    return q


def serialize(r):
    return {"id": r.id, "message": r.message, "page_path": r.page_path,
            "created_at": r.created_at.isoformat() + "Z",
            "reviewed_at": r.reviewed_at.isoformat() + "Z" if r.reviewed_at else None}


@router.get("/api/admin/demo-feedback")
def list_feedback(page: str = "", status: str = "all", date_from: date | None = None,
                  date_to: date | None = None, offset: int = Query(0, ge=0),
                  limit: int = Query(50, ge=1, le=100), db: Session = Depends(get_db),
                  user: User = Depends(current_user)):
    require_admin(db, user)
    q = filtered(db, page, status, date_from, date_to)
    total = db.query(func.count(StagingDemoFeedback.id)).scalar() or 0
    reviewed = db.query(func.count(StagingDemoFeedback.id)).filter(StagingDemoFeedback.reviewed_at.is_not(None)).scalar() or 0
    rows = q.order_by(StagingDemoFeedback.created_at.desc(), StagingDemoFeedback.id.desc()).offset(offset).limit(limit).all()
    return {"total": total, "reviewed": reviewed, "unread": total-reviewed,
            "filtered_total": q.count(), "rows": [serialize(r) for r in rows]}


@router.post("/api/admin/demo-feedback/{feedback_id}/review")
def mark_reviewed(feedback_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_admin(db, user)
    row = db.get(StagingDemoFeedback, feedback_id)
    if row is None:
        raise HTTPException(404, "Feedback not found")
    if not row.reviewed_at:
        row.reviewed_at = datetime.utcnow()
        db.commit()
    return serialize(row)


def csv_safe(value):
    # Prevent spreadsheet formula execution while preserving text.
    value = str(value or "")
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")) else value


@router.get("/api/admin/demo-feedback/export.csv")
def export(page: str = "", status: str = "all", date_from: date | None = None,
           date_to: date | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_admin(db, user)
    q = filtered(db, page, status, date_from, date_to)
    # Materialize bounded batches inside request lifetime; response contains feedback only.
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Page", "Feedback", "Submitted (UTC)", "Reviewed (UTC)"])
    for row in q.order_by(StagingDemoFeedback.created_at.desc(), StagingDemoFeedback.id.desc()).yield_per(200):
        r = serialize(row)
        writer.writerow([r["id"], r["page_path"], csv_safe(r["message"]), r["created_at"], r["reviewed_at"] or ""])
    return StreamingResponse(iter(["\ufeff" + output.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="demo-feedback.csv"', "Cache-Control": "no-store"})
