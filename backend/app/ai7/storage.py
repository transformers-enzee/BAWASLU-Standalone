"""Private append-only turn storage, independent of application startup DDL."""

import json
import os
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import Integer, String, Text, select, text, func, inspect
from sqlalchemy.orm import DeclarativeBase, mapped_column
from app.access import profile, has
from app.unified_ai.saved import collect
from .reader import select as passage
from .engine import intent


class Base(DeclarativeBase):
    pass


class Entry(Base):
    __tablename__ = "ai7_entries"
    owner = mapped_column(Integer, primary_key=True)
    chat = mapped_column(String(36), primary_key=True)
    id = mapped_column(String(36), primary_key=True)
    scope = mapped_column(Text, nullable=False)
    kind = mapped_column(String(12), nullable=False)
    title = mapped_column(String(160), nullable=False)
    created = mapped_column(String(40), nullable=False)
    data = mapped_column(Text, nullable=False)


def enabled():
    return os.getenv("BAWASLU_AI7_ENABLED", "").lower() in ("true", "1")


def check(db, user):
    if not enabled():
        raise HTTPException(404, "AI-7 disabled")
    grant = profile(db, user)
    if not has(grant, "view_intelligence"):
        raise HTTPException(403, "Active intelligence access required")
    return grant


def schema(db):
    if db.get_bind().dialect.name == "postgresql":
        ok = db.scalar(
            text("""SELECT c.relrowsecurity AND NOT EXISTS
   (SELECT 1 FROM information_schema.table_privileges WHERE table_schema='public'
    AND table_name='ai7_entries' AND grantee IN ('anon','authenticated','PUBLIC'))
   FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE n.nspname='public' AND c.relname='ai7_entries'""")
        )
    else:
        ok = inspect(db.get_bind()).has_table(Entry.__tablename__)
    if not ok:
        raise HTTPException(503, "AI-7 private schema is not ready")


def scope(grant):
    return json.dumps(
        [
            grant.get(k)
            for k in (
                "role",
                "province_code",
                "regency_city_code",
                "geographic_scope",
                "province",
                "regency_city",
                "permissions",
            )
        ],
        sort_keys=True,
    )


def owned(uid, g, cid=None, kind=None):
    clauses = [Entry.owner == uid, Entry.scope == scope(g)]
    if cid is not None:
        clauses.append(Entry.chat == str(cid))
    if kind:
        clauses.append(Entry.kind == kind)
    return clauses


def rows(db, uid, g, cid, kind, limit=8, offset=0):
    query = (
        select(Entry)
        .where(*owned(uid, g, cid, kind))
        .order_by(Entry.created.desc(), Entry.id.desc())
    )
    return db.scalars(query.limit(limit).offset(offset)).all()


def entry(db, uid, g, cid, item, kind="turn"):
    return db.scalar(
        select(Entry).where(*owned(uid, g, cid, kind), Entry.id == str(item))
    )


def add(db, uid, g, cid, item, kind, title, data):
    db.add(
        Entry(
            owner=uid,
            scope=scope(g),
            chat=str(cid),
            id=str(item),
            kind=kind,
            title=title[:150],
            created=datetime.now(timezone.utc).isoformat(),
            data=json.dumps(data, ensure_ascii=False, allow_nan=False),
        )
    )
    db.commit()


def documents(db, user, g, versions, q="", verify=False):
    if not versions:
        return []
    from app.dania.knowledge import api, governance, orchestrator

    if not api.knowledge_enabled() or not orchestrator.processing_allowed():
        raise HTTPException(403, "Knowledge processing is unavailable")
    api.ensure_schema(db)
    args = api.params(user, g, db)
    docs = governance.retrieve(
        db, args, q, versions, False, limit=10, verify_only=verify
    )
    result = []
    for row in docs:
        s = orchestrator.doc_source(row)
        result.append(
            dict(
                group="documents",
                title=s["title"],
                locator=s["locator"],
                excerpt=s["excerpt"],
                version=str(s["version_id"]),
                published_at=s["date"],
            )
        )
    return result


def radar(db, g, q):
    if os.getenv("AI7_RADAR_PROCESSING_ALLOWED", "").lower() not in ("true", "1"):
        raise HTTPException(403, "SmartRadar processing is disabled")
    records, _ = collect(db, g, q, {"smartRadar": True, "legalReferences": True})
    return [
        dict(
            group="radar",
            record=r["id"],
            title=r["title"],
            excerpt=r["excerpt"],
            published_at=r["published_at"],
            locator=r["id"],
        )
        for r in records
        if not r.get("duplicate_of")
    ][:8]


def validate(db, user, g, t):
    documents(db, user, g, t["versions"], verify=True)
    for aid in t.get("attachments", []):
        if not entry(db, user.id, g, t["chat_id"], aid, "file"):
            raise HTTPException(403, "Source has been removed")
    snapshots = [s for s in t["sources"] if s["group"] == "radar"]
    if snapshots:
        current = radar(db, g, " ".join(s["record"] for s in snapshots))
        authorized = {(r["record"], r["excerpt"]) for r in current}
        if any((s["record"], s["excerpt"]) not in authorized for s in snapshots):
            raise HTTPException(403, "Saved evidence is no longer available")
    return t


def prepare(db, user, g, req):
    uid = user.id
    cid = req.chat_id
    schema(db)
    if req.mode == "management" and g["role"] not in (
        "National Administrator",
        "National Leadership",
        "Provincial Administrator",
    ):
        raise HTTPException(403, "Management access required")
    old = entry(db, uid, g, cid, req.id)
    if old:
        data = json.loads(old.data)
        if (
            data["question"] != req.question
            or data["source"] != req.source
            or data["mode"] != req.mode
            or data["versions"] != list(map(str, req.versions))
        ):
            raise HTTPException(409, "Request ID already used")
        return validate(db, user, g, data), [], [], []
    versions = list(map(str, req.versions))
    files = rows(db, uid, g, cid, "file")
    attachments = [f.id for f in files]
    history = []
    if req.reference:
        ref = entry(db, uid, g, cid, req.reference)
        candidates = [ref] if ref else []
    else:
        candidates = rows(db, uid, g, cid, "turn", 3)
    for row in candidates:
        t = json.loads(row.data)
        if (
            t["source"] != req.source
            or t["versions"] != versions
            or not set(t.get("attachments", [])).issubset(attachments)
        ):
            break
        history.insert(0, validate(db, user, g, t))
    if req.reference and not history:
        raise HTTPException(
            409, "Select an available answer under its original source settings"
        )
    private = []
    if (
        intent(req, history) == "follow"
        and history
        and set(attachments) - set(history[-1].get("attachments", []))
    ):
        history = []
    if intent(req, history) == "research" or (
        (files or versions) and intent(req, history) == "direct" and not history
    ):
        private = documents(db, user, g, versions, req.question)
        if versions and not private:
            raise HTTPException(422, "No eligible document passages")
        if req.source in ("radar", "mixed"):
            private.extend(radar(db, g, req.question))
        if not versions:
            for f in files:
                obj = json.loads(f.data)
                obj["truncated"] = bool(
                    obj.get("truncated") or len(obj["excerpt"]) > 3800
                )
                obj["excerpt"] = passage(obj["excerpt"], req.question)
                private.append(obj)
    return None, history, private, attachments if not versions else []


def save(db, uid, g, t):
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SET LOCAL lock_timeout='750ms'"))
        db.execute(text("SELECT pg_advisory_xact_lock(7,:uid)"), dict(uid=uid))
    cid = t["chat_id"]
    previous = entry(db, uid, g, cid, t["id"])
    if previous:
        return json.loads(previous.data)
    exists = db.scalar(select(Entry.title).where(*owned(uid, g, cid, "turn")).limit(1))
    if (
        not exists
        and db.scalar(
            select(func.count(func.distinct(Entry.chat))).where(
                *owned(uid, g, None, "turn")
            )
        )
        >= 100
    ):
        raise OverflowError("History full")
    title = exists or (
        t["title"]
        if t["source"] == "web" and not t["attachments"]
        else "Private research"
    )
    add(db, uid, g, cid, t["id"], "turn", title, t)
    return t


def listing(db, uid, g, offset):
    newest = func.max(Entry.created)
    q = (
        select(Entry.chat, Entry.title, newest)
        .where(*owned(uid, g, None, "turn"))
        .group_by(Entry.chat, Entry.title)
        .order_by(newest.desc())
        .limit(25)
        .offset(offset)
    )
    return [dict(chat_id=k, title=v, updated=d) for k, v, d in db.execute(q)]
