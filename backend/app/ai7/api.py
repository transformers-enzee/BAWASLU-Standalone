"""AI-7 authenticated API. One active generation per user and chat per worker."""

import asyncio
import json
import logging
import os
import time
from uuid import UUID, uuid4
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    UploadFile,
    Query,
    Response,
)
from fastapi.routing import APIRoute
from fastapi.responses import JSONResponse
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import delete, update
from sqlalchemy.exc import SQLAlchemyError
from app.ai4.core import profile_context
from app.auth import current_user
from app.db import get_db
from app.unified_ai.contract import LEADERS
from . import engine, storage as store, reader, exports, contract
from .storage import Entry

log = logging.getLogger(__name__)
active = {}
pending = {}


def auth(user=Depends(current_user), db=Depends(get_db)):
    return db, user, store.check(db, user)


def ready(ctx=Depends(auth)):
    store.schema(ctx[0])
    return ctx


def no_cache(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


class TimedRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()
        if not self.path.endswith("/chat"):
            return handler

        async def run(request):
            started = time.monotonic()
            request.state.started = started
            deadline = min(
                75.0, max(1.0, float(os.getenv("AI7_DEADLINE_SECONDS", "75")))
            )
            try:
                async with asyncio.timeout(deadline) as limit:
                    request.state.timer = limit
                    return await handler(request)
            except TimeoutError:
                lang = getattr(request.state, "language", "English")
                return JSONResponse(
                    {
                        "detail": contract.message(
                            lang, "Time limit reached.", "Waktu habis.", "Masa tamat."
                        )
                    },
                    status_code=504,
                    headers={"Cache-Control": "no-store"},
                )

        return run


router = APIRouter(
    prefix="/api/ai-7",
    tags=["AI-7"],
    dependencies=[Depends(no_cache)],
    route_class=TimedRoute,
)


@router.get("/readiness")
def readiness(ctx=Depends(auth)):
    from app.dania.knowledge import api as knowledge, orchestrator

    db, user, g = ctx
    store.schema(db)
    return dict(
        configured=bool(os.getenv("OPENAI_API_KEY", "").strip()),
        management=g["role"] in LEADERS,
        documents=knowledge.knowledge_enabled() and orchestrator.processing_allowed(),
        radar=os.getenv("AI7_RADAR_PROCESSING_ALLOWED", "").lower() in ("true", "1"),
    )


def current(db, user, g, t):
    db.expire_all()
    new = store.check(db, user)
    if store.scope(new) != store.scope(g):
        raise HTTPException(403, "Access changed")
    store.schema(db)
    return store.validate(db, user, new, t)


def purge():
    now = time.monotonic()
    for key, (end, *_) in list(pending.items()):
        if end < now:
            pending.pop(key, None)


def persist(db, uid, g, t):
    try:
        return dict(turn=store.save(db, uid, g, t), saved=True)
    except (SQLAlchemyError, OverflowError) as exc:
        db.rollback()
        return dict(
            turn=t,
            saved=False,
            reason="full" if isinstance(exc, OverflowError) else "unavailable",
        )


def remember(key, scope, result):
    if not result["saved"]:
        purge()
        if len(pending) >= 100:
            pending.pop(next(iter(pending)))
        pending[key] = (time.monotonic() + 900, scope, result["turn"])
    else:
        pending.pop(key, None)


@router.get("/progress/{cid}")
async def progress(cid: UUID, ctx=Depends(auth)):
    return {"stage": active.get((ctx[1].id, str(cid)), "idle")}


@router.post("/chat")
async def chat(body: contract.Request, request: Request, ctx=Depends(auth)):
    db, user, g = ctx
    uid = user.id
    started = request.state.started
    request.state.language = body.output or contract.language(body.question)
    key = uid, str(body.chat_id)
    token = (*key, str(body.id))
    if key in active:
        raise HTTPException(409, "A reply is already in progress")
    if body.mode == "management" and g["role"] not in LEADERS:
        raise HTTPException(403, "Management access required")
    purge()
    active[key] = "preparing"
    task = None
    diagnostics = {}
    try:
        if token in pending:
            _, scope, t = pending[token]
            if (
                scope != store.scope(g)
                or t.get("request_fingerprint") != body.fingerprint()
            ):
                raise HTTPException(409, "Retry the original turn")
            await run_in_threadpool(current, db, user, g, t)
            return dict(turn=t, saved=False)
        prior, history, private, files = await run_in_threadpool(
            store.prepare, db, user, g, body
        )
        if prior:
            return dict(turn=prior, saved=True)
        cap = engine.budget(body, engine.intent(body, history))
        timer = request.state.timer
        timer.reschedule(
            min(
                timer.when(),
                asyncio.get_running_loop().time() + cap - (time.monotonic() - started),
            )
        )
        await run_in_threadpool(db.rollback)

        def stage(value):
            active[key] = value

        task = asyncio.create_task(
            engine.run(
                body, history, private, profile_context(g), started, stage, diagnostics
            )
        )
        while not task.done():
            if await request.is_disconnected():
                raise HTTPException(499, "Cancelled")
            await asyncio.wait([task], timeout=0.2)
        turn = await task
        turn["request_fingerprint"] = body.fingerprint()
        turn["attachments"] = files
        if not turn.get("sources"):
            turn["attachments"] = []
        await run_in_threadpool(current, db, user, g, turn)
        trace = turn["trace"]
        trace.update(
            id=turn["id"],
            language=turn["language"],
            source=turn["source"],
            coverage=turn["coverage"],
            verification=turn["verification"],
            elapsed_ms=round((time.monotonic() - started) * 1000),
        )
        result = await run_in_threadpool(persist, db, uid, g, turn)
        remember(token, store.scope(g), result)
        log.info(
            "AI7 %s",
            json.dumps(
                dict(
                    trace,
                    saved=result["saved"],
                    total_ms=round((time.monotonic() - started) * 1000),
                )
            ),
        )
        return result
    except (engine.ProviderError, TimeoutError) as err:
        lang = body.output or contract.language(body.question)
        reason = "timeout" if isinstance(err, TimeoutError) else str(err)
        trace = diagnostics.get("trace", {})
        summary = {
            k: trace[k]
            for k in (
                "task",
                "version",
                "context_turns",
                "model",
                "answer_model",
                "calls",
                "rejections",
                "supplied",
                "discovered",
                "reviews",
                "timings",
            )
            if k in trace
        }
        log.warning(
            "AI7 request=%s failure=%s elapsed_ms=%d diagnostics=%s",
            body.id,
            reason,
            1000 * (time.monotonic() - started),
            json.dumps(summary),
        )
        detail = engine.fail(lang)
        if reason == "REVIEW_INCOMPLETE":
            detail = contract.message(
                lang,
                "The answer failed validation. Please retry or narrow the question.",
                "Jawaban gagal divalidasi. Coba lagi atau persempit pertanyaan.",
                "Jawapan gagal disahkan. Cuba lagi atau kecilkan skop soalan.",
            )
        elif reason.startswith("PROVIDER_") or reason == "INCOMPLETE":
            detail = contract.message(
                lang,
                "The model could not finish the request. Please retry.",
                "Model gagal menyelesaikan permintaan. Coba lagi.",
                "Model gagal melengkapkan permintaan. Cuba lagi.",
            )
        elif reason == "DISCOVERY_FAILED":
            detail = contract.message(
                lang,
                "Web search failed. Please retry.",
                "Pencarian web gagal. Coba lagi.",
                "Carian web gagal. Cuba lagi.",
            )
        elif reason == "NO_CREDENTIALS":
            detail = contract.message(
                lang,
                "Model is not configured.",
                "Model belum dikonfigurasi.",
                "Model belum dikonfigurasi.",
            )
        if reason == "timeout":
            detail = contract.message(
                lang,
                "Time limit reached. Try a narrower question.",
                "Waktu habis. Coba pertanyaan yang lebih spesifik.",
                "Masa tamat. Cuba soalan yang lebih khusus.",
            )
        raise HTTPException(
            504 if reason == "timeout" else 503, f"{detail} (ID {body.id.hex[:8]})"
        ) from None
    finally:
        if task and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        active.pop(key, None)


@router.post("/history/{cid}/{tid}/retry")
async def retry(cid: UUID, tid: UUID, ctx=Depends(ready)):
    purge()
    db, user, g = ctx
    uid = user.id
    key = uid, str(cid), str(tid)
    if key not in pending:
        row = store.entry(db, uid, g, cid, tid)
        if not row:
            raise HTTPException(410, "Save retry expired. Copy the displayed answer.")
        return dict(saved=True, turn=store.validate(db, user, g, json.loads(row.data)))
    _, scope, t = pending[key]
    if scope != store.scope(g):
        raise HTTPException(403, "Access changed")
    await run_in_threadpool(current, db, user, g, t)
    result = await run_in_threadpool(persist, db, uid, g, t)
    remember(key, scope, result)
    return result


@router.get("/history")
def history(offset: int = Query(0, ge=0), ctx=Depends(ready)):
    db, user, g = ctx
    return store.listing(db, user.id, g, offset)


def summaries(entries):
    return [
        dict(
            id=x.id, title=x.title, truncated=json.loads(x.data).get("truncated", False)
        )
        for x in entries
    ]


@router.get("/history/{cid}")
def reopen(cid: UUID, offset: int = Query(0, ge=0), ctx=Depends(ready)):
    db, user, g = ctx
    turns = []
    for row in store.rows(db, user.id, g, cid, "turn", 10, offset):
        try:
            turns.append(store.validate(db, user, g, json.loads(row.data)))
        except HTTPException as e:
            if e.status_code not in (403, 404, 503):
                raise
            turns.append(dict(id=row.id, unavailable=True))
    files = summaries(store.rows(db, user.id, g, cid, "file"))
    if not offset and not turns and not files:
        raise HTTPException(404, "Chat unavailable")
    return dict(turns=turns[::-1], files=files)


class Rename(BaseModel):
    title: str = Field(min_length=1, max_length=140)


@router.patch("/history/{cid}")
def rename(cid: UUID, body: Rename, ctx=Depends(ready)):
    db, user, g = ctx
    if not body.title.strip():
        raise HTTPException(422, "Title required")
    result = db.execute(
        update(Entry)
        .where(*store.owned(user.id, g, cid, "turn"))
        .values(title=body.title.strip())
    )
    if not result.rowcount:
        raise HTTPException(404, "Chat unavailable")
    db.commit()
    return dict(ok=True)


@router.delete("/history/{cid}")
async def remove(cid: UUID, ctx=Depends(ready)):
    db, user, g = ctx
    uid = user.id
    if (uid, str(cid)) in active:
        raise HTTPException(409, "Cancel the active reply first")
    db.execute(delete(Entry).where(*store.owned(uid, g, cid)))
    db.commit()
    for key in list(pending):
        if key[:2] == (uid, str(cid)):
            pending.pop(key, None)
    return dict(ok=True)


def attach(ctx, cid, obj):
    db, user, g = ctx
    if len(store.rows(db, user.id, g, cid, "file")) >= 5:
        raise HTTPException(409, "Maximum of five attachments")
    aid = uuid4()
    store.add(
        db,
        user.id,
        g,
        cid,
        aid,
        "file",
        obj["title"],
        dict(obj, group="attachment", attachment_id=str(aid)),
    )
    return dict(id=aid, title=obj["title"], truncated=obj.get("truncated", False))


@router.post("/files/{cid}")
async def upload(cid: UUID, file: UploadFile, ctx=Depends(ready)):
    name = (file.filename or "file").split("/")[-1][:160]
    try:
        name, sections, short = await reader.parse(name, await file.read(5242881))
    except (ValueError, TimeoutError, OSError):
        raise HTTPException(
            422, "Use readable PDF, DOCX or TXT up to 5 MB. Scans require OCR."
        ) from None
    text = "\n".join(r["section"] + " • " + r["text"] for r in sections)
    return await run_in_threadpool(
        attach,
        ctx,
        cid,
        dict(title=name, locator="Selected sections", truncated=short, excerpt=text),
    )


class Link(BaseModel):
    url: str = Field(max_length=1800)
    source: str


@router.post("/links/{cid}")
async def link(cid: UUID, body: Link, ctx=Depends(ready)):
    if body.source not in ("web", "mixed"):
        raise HTTPException(403, "Link reading requires web access")
    try:
        page = await reader.read(body.url, attachment=True)
    except Exception:
        raise HTTPException(422, "Unable to read public HTTPS link") from None
    return await run_in_threadpool(attach, ctx, cid, page)


@router.delete("/files/{cid}/{aid}")
def unlink(cid: UUID, aid: UUID, ctx=Depends(ready)):
    db, user, g = ctx
    db.execute(
        delete(Entry).where(*store.owned(user.id, g, cid, "file"), Entry.id == str(aid))
    )
    db.commit()
    return dict(ok=True)


@router.get("/history/{cid}/{tid}/access")
def access(cid: UUID, tid: UUID, ctx=Depends(ready)):
    db, user, g = ctx
    row = store.entry(db, user.id, g, cid, tid)
    if not row:
        raise HTTPException(404, "Answer unavailable")
    store.validate(db, user, g, json.loads(row.data))
    return {"ok": True}


@router.get("/history/{cid}/{tid}/export/{kind}")
def export(cid: UUID, tid: UUID, kind: str, trail: bool = False, ctx=Depends(ready)):
    if kind not in exports.TYPES:
        raise HTTPException(404, "Unknown format")
    db, user, g = ctx
    row = store.entry(db, user.id, g, cid, tid)
    if not row:
        raise HTTPException(404, "Answer unavailable")
    t = store.validate(db, user, g, json.loads(row.data))
    data = exports.create(t, kind, trail)
    current(db, user, g, t)
    return Response(
        data,
        media_type=exports.TYPES[kind],
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'attachment; filename="AI-7-{tid}.{kind}"',
        },
    )
