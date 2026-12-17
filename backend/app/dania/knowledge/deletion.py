"""Owner-scoped DANIA document family deletion and durable storage cleanup."""
import json
import logging
import uuid

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session
from . import governance, storage

LOG = logging.getLogger(__name__)
TABLE = "public.dania_knowledge_deletion_events"


def ready(db):
    return bool(db.execute(text("SELECT to_regclass(:name) IS NOT NULL"), {"name": TABLE}).scalar())


def require_ready(db):
    if not ready(db):
        raise HTTPException(503, "Document deletion migration not installed")


def exists(db, name):
    return bool(db.execute(text("SELECT to_regclass(:name) IS NOT NULL"), {"name": "public." + name}).scalar())


def manageable_sql():
    # Reading/approval/distribution privileges do not imply destructive access.
    return governance.GEO + """ AND d.uploaded_by=:uid
       AND EXISTS (SELECT 1 FROM public.dania_knowledge_versions v WHERE v.document_id=d.id)
       AND NOT EXISTS (SELECT 1 FROM public.dania_knowledge_versions v
                       WHERE v.document_id=d.id AND v.uploaded_by IS DISTINCT FROM :uid)"""


def manageable(db, args):
    require_ready(db)
    return [dict(r) for r in db.execute(text(
        "SELECT d.id,d.title FROM public.dania_knowledge_documents d WHERE "
        + manageable_sql() + " ORDER BY d.title,d.id"), args).mappings()]


def valid_ids(body):
    ids = body.get("document_ids") if isinstance(body, dict) else None
    if not isinstance(body,dict) or body.get("confirm") is not True or not isinstance(ids, list) or not 1 <= len(ids) <= 10000:
        raise HTTPException(422, "Confirm selection of 1–10000 document IDs")
    try:
        ids = [str(uuid.UUID(value)) for value in ids]
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(422, "Invalid document ID") from None
    return sorted(set(ids))


def delete(db, args, body):
    require_ready(db)
    ids = valid_ids(body)
    rows = db.execute(text("SELECT d.id FROM public.dania_knowledge_documents d WHERE d.id=ANY(CAST(:ids AS varchar[])) AND "
        + manageable_sql() + " ORDER BY d.id FOR UPDATE OF d"), dict(args, ids=ids)).scalars().all()
    if set(rows) != set(ids):
        raise HTTPException(403, "One or more selected documents are not authorised for deletion. No documents were deleted.")
    has_assignments = exists(db, "dania_knowledge_assignments")
    optional = [name for name in ("dania_knowledge_intake", "dania_knowledge_screening") if exists(db, name)]
    for did in ids:
        versions = db.execute(text("SELECT id,uploaded_by,storage_path FROM public.dania_knowledge_versions WHERE document_id=:did ORDER BY id FOR UPDATE"), {"did": did}).mappings().all()
        if not versions or any(v["uploaded_by"] != args["uid"] for v in versions):
            raise HTTPException(403, "Document ownership changed; no documents were deleted")
        vids = [v["id"] for v in versions]
        paths = [v["storage_path"] for v in versions if v["storage_path"]]
        if any(not storage.PATH.fullmatch(p) or not p.startswith("versions/"+did+"/") for p in paths):
            raise HTTPException(409, "Document contains an invalid original-file reference")
        bind = {"did": did, "vids": vids, "uid": args["uid"], "paths": json.dumps(paths), "versions": json.dumps(vids)}
        assignment_archive = ("(SELECT COALESCE(jsonb_agg(to_jsonb(a)),'[]'::jsonb) FROM public.dania_knowledge_assignments a WHERE a.version_id=ANY(CAST(:vids AS varchar[])))"
                              if has_assignments else "'[]'::jsonb")
        db.execute(text("INSERT INTO "+TABLE+""" (document_id,actor_user_id,version_ids,prior_audit,prior_assignments,pending_storage_paths,storage_cleaned_at)
            SELECT CAST(:did AS varchar(36)),CAST(:uid AS integer),CAST(:versions AS jsonb),
              (SELECT COALESCE(jsonb_agg(to_jsonb(a)),'[]'::jsonb) FROM public.dania_knowledge_audit_events a WHERE a.document_id=CAST(:did AS varchar(36))),
              """+assignment_archive+""",CAST(:paths AS jsonb),
              CASE WHEN CAST(:paths AS jsonb)='[]'::jsonb THEN now() ELSE NULL END"""), bind)
        if has_assignments:
            db.execute(text("DELETE FROM public.dania_knowledge_assignments WHERE version_id=ANY(CAST(:vids AS varchar[]))"), bind)
        for name in optional:
            db.execute(text("DELETE FROM public."+name+" WHERE version_id=ANY(CAST(:vids AS varchar[]))"), bind)
        db.execute(text("DELETE FROM public.dania_knowledge_chunks WHERE version_id=ANY(CAST(:vids AS varchar[]))"), bind)
        db.execute(text("DELETE FROM public.dania_knowledge_audit_events WHERE document_id=:did"), bind)
        db.execute(text("UPDATE public.dania_knowledge_versions SET supersedes_version_id=NULL WHERE document_id=:did"), bind)
        db.execute(text("DELETE FROM public.dania_knowledge_versions WHERE document_id=:did"), bind)
        db.execute(text("DELETE FROM public.dania_knowledge_documents WHERE id=:did"), bind)
    # Commit the disappearance and immutable audit together. External storage
    # cleanup cannot be atomic with PostgreSQL; durable pending paths are retried.
    db.commit()
    return ids


def cleanup_pending(bind, uid):
    with Session(bind=bind) as db:
        try:
            if not ready(db):
                return
            events = db.execute(text("SELECT document_id,pending_storage_paths FROM "+TABLE+
                " WHERE actor_user_id=:uid AND storage_cleaned_at IS NULL ORDER BY deleted_at LIMIT 25 FOR UPDATE SKIP LOCKED"), {"uid": uid}).mappings().all()
            if not events:
                return
            store = storage.store_for(db)
            for row in events:
                paths = row["pending_storage_paths"]
                # Never delete a path currently referenced by any surviving version.
                referenced = db.execute(text("SELECT count(*) FROM public.dania_knowledge_versions WHERE storage_path=ANY(CAST(:paths AS varchar[]))"), {"paths": paths}).scalar()
                if referenced or any(not p.startswith("versions/"+row["document_id"]+"/") for p in paths):
                    continue
                store.remove(paths)
                db.execute(text("UPDATE "+TABLE+" SET pending_storage_paths='[]'::jsonb,storage_cleaned_at=now() WHERE document_id=:did"), {"did": row["document_id"]})
            db.commit()
        except Exception:
            db.rollback()
            LOG.warning("DANIA storage cleanup pending; retry on next management request", exc_info=True)


def history(db, uid):
    require_ready(db)
    return [dict(r) for r in db.execute(text("SELECT document_id,actor_user_id,deleted_at,storage_cleaned_at FROM "+TABLE+
        " WHERE actor_user_id=:uid ORDER BY deleted_at DESC LIMIT 100"), {"uid": uid}).mappings()]
