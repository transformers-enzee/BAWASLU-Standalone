"""Independent DANIA institutional repository and governance API."""
import hashlib
import json
import os
import uuid
from datetime import date
from urllib.parse import quote
from fastapi import APIRouter,Depends,File,Form,HTTPException,UploadFile,Query,Header,BackgroundTasks
from fastapi.responses import Response,JSONResponse
from fastapi.encoders import jsonable_encoder
from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from app.auth import current_user
from app.access import profile,has
from app.db import get_db
from app.models import User,AccessGrant
from app.geography import PROVINCE_BY_CODE,REGENCY_BY_CODE,profile_region_codes
from .ingestion import MAX_BYTES,extract_document,recover_pdf
from . import storage,governance,orchestrator,internal,qa_approval,private_processing,screening,deletion

def knowledge_enabled():
    return all(os.getenv(k,"").strip().lower() in ("true","1") for k in
               ("BAWASLU_DANIA_ENABLED","BAWASLU_DANIA_KNOWLEDGE_ENABLED"))

def require_enabled():
    if not knowledge_enabled():raise HTTPException(404,"Knowledge Depository is disabled")

router=APIRouter(prefix="/api/dania-knowledge",tags=["DANIA D3.2 Knowledge Depository"],dependencies=[Depends(require_enabled)])
CATEGORY_TYPES={"LEGAL","POLICY","SOP","GUIDANCE","REPORT","CASE_ENFORCEMENT","ADMIN_FORMS","TRAINING","CORRESPONDENCE","STRATEGY"}
TYPES=CATEGORY_TYPES | {"REGULATION","REPORT_TEMPLATE","OTHER"}
TABLES=("dania_knowledge_documents","dania_knowledge_versions","dania_knowledge_chunks","dania_knowledge_audit_events")

def grant(db,user):
    p=profile(db,user)
    if not has(p,"view_intelligence"):raise HTTPException(403,"Active officer access required")
    return p

def own_scope(p):
    if p.get("geographic_scope")=="Nationwide":return ("NATIONAL","","")
    pc=p.get("province_code") or ""
    rc=p.get("regency_city_code") or ""
    if p.get("geographic_scope")=="Province" and pc:return ("PROVINCE",pc,"")
    if p.get("geographic_scope") in ("Regency/City","Regency / City") and pc and rc:return ("REGENCY_CITY",pc,rc)
    raise HTTPException(403,"A valid assigned jurisdiction is required to upload")

def can_upload(p):
    if not (has(p,"upload_evidence") and has(p,"add_intelligence")):return False
    try:own_scope(p);return True
    except HTTPException:return False

def approval_schema_ready(db):
    if db.bind.dialect.name!="postgresql":return False
    count=db.execute(text("SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='dania_knowledge_versions' AND column_name IN ('approval_method','processed_at','validation_results')")).scalar()
    if count not in (0,3):
        raise HTTPException(503,"Incomplete automatic approval migration; administrator must repair it")
    return count==3

def ensure_schema(db):
    # Separate from Base.metadata: no startup DDL, no automatic migration.
    if db.bind.dialect.name!="postgresql":
        raise HTTPException(503,"Knowledge database requires PostgreSQL")
    for name in TABLES:
        if db.execute(text("SELECT to_regclass(:name)"),{"name":"public."+name}).scalar() is None:
            raise HTTPException(503,"Knowledge Depository migration has not been applied")
    if db.execute(text("SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='dania_knowledge_versions' AND column_name IN ('file_format','storage_path','file_size_bytes')")).scalar()!=3:
        raise HTTPException(503,"Knowledge Storage migration has not been applied")
    if db.execute(text("SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='dania_knowledge_versions' AND column_name IN ('classification','reviewed_by','uploaded_by')")).scalar()!=3:
        raise HTTPException(503,"Knowledge Governance migration has not been applied")
    approval_schema_ready(db)
    # Optional approval authorization must not gate owner-scoped reads.
    if storage.configured_backend()=="DATABASE":
        storage.verify_database_target(db)
        if not db.execute(text("SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='public.dania_knowledge_versions'::regclass AND conname='dania_knowledge_original_location_v2' AND convalidated)")).scalar():
            raise HTTPException(503,"Database original-file compatibility migration has not been applied")

def private_mode():
    # No reviewer workflow or administrator content override in this build.
    return True

def qa_requested():
    return False

def params(user,p,db=None):
    ready=approval_schema_ready(db) if db is not None else False
    active,reason=qa_approval.availability(db,ready) if db is not None and qa_requested() else (False,"")
    system_schema=db is not None and private_processing.schema_ready(db)
    # Human verification is mandatory for institutional approval and shared access.
    system_active,system_reason=False,"Human reviewer approval required."
    screen_ready=db is not None and screening.required() and screening.ready(db)
    return {"uid":user.id,"nation":p.get("geographic_scope")=="Nationwide",
            "today":governance.today(),"assignment_schema_ready":governance.assignment_schema_ready(db) if db is not None else False,
            "department_schema_ready":governance.department_schema_ready(db) if db is not None else False,
            "pc":p.get("province_code") or "","rc":p.get("regency_city_code") or "",
            "province_scope":p.get("geographic_scope")=="Province",
            "review":has(p,"human_validation") and not private_mode() and not qa_requested(),
            "private_mode":private_mode(),"self_approval_ready":governance.self_approval_ready(db) if db is not None else False,
            "system_schema":system_schema,"system_active":system_active,"screening_ready":screen_ready,
            "system_policy":private_processing.policy(),"system_reason":system_reason,
            "approval_schema_ready":ready,"qa_auto":qa_requested(),"qa_auto_active":active,"qa_auto_reason":reason,"qa_hashes":list(qa_approval.HASHES) if active else []}

VISIBLE=governance.VISIBLE
META="""d.id,d.title,d.document_type,d.issuer,d.document_number,d.scope,d.province_code,d.regency_city_code,
 d.created_at,v.created_at AS uploaded_at,d.uploaded_by AS owner_user_id,("""+governance.OWNER+""") AS is_owner,
 v.id AS version_id,v.version_label,v.filename,v.pages,v.readable_pages,v.extracted_chars,
 v.review_status,(v.ai_processing_allowed AND """+governance.PROVENANCE+""") AS ai_processing_allowed,v.effective_date,v.expires_on,v.authority_rank,v.classification,v.file_format,v.file_size_bytes,
 v.reviewed_by,v.reviewed_at,v.approval_method,v.processed_at,v.validation_results,
 CASE WHEN """+governance.OWNER+" OR "+governance.REVIEW_SCOPE+""" THEN v.review_note ELSE '' END AS review_note,
 (NOT :private_mode AND NOT :qa_auto AND d.uploaded_by=:uid AND v.review_status IN ('APPROVED','REJECTED','WITHDRAWN','SUPERSEDED') AND
 (v.review_status='APPROVED' OR NOT EXISTS (SELECT 1 FROM public.dania_knowledge_versions currentv WHERE currentv.document_id=d.id AND currentv.review_status='APPROVED'))) AS can_revise,
 (v.uploaded_by<>:uid AND d.uploaded_by<>:uid AND """+governance.REVIEW_SCOPE+""") AS can_review,
 CASE WHEN v.storage_path IS NULL THEN 'DATABASE' ELSE 'PRIVATE_BUCKET' END AS storage_backend,
 (SELECT count(*) FROM public.dania_knowledge_chunks c WHERE c.version_id=v.id) AS indexed_chunks"""
JOIN=" FROM public.dania_knowledge_documents d JOIN public.dania_knowledge_versions v ON v.document_id=d.id "

def metadata(args):
    if args["approval_schema_ready"]:return META.replace(governance.PROVENANCE,governance.provenance(args))
    return META.replace(governance.PROVENANCE,governance.provenance(args)).replace("v.approval_method,v.processed_at,v.validation_results,", "CASE WHEN v.reviewed_by IS NOT NULL AND v.review_status IN ('APPROVED','SUPERSEDED','WITHDRAWN') THEN 'HUMAN' ELSE NULL END AS approval_method,v.reviewed_at AS processed_at,'{}'::jsonb AS validation_results,")

@router.get("/documents")
def documents(background_tasks:BackgroundTasks,q:str=Query("",max_length=200),offset:int=Query(0,ge=0,le=100000),
              view:str=Query("all",pattern="^(all|mine|assigned)$"),
              category:str=Query("",max_length=24),
              user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=grant(db,user);ensure_schema(db)
    args=params(user,p,db);args.update({"q":q.strip(),"offset":offset,"category":category.strip().upper()})
    screen_ready=screening.required() and screening.ready(db)
    deletion_ready=deletion.ready(db)
    if deletion_ready:background_tasks.add_task(deletion.cleanup_pending,db.get_bind(),user.id)
    if screen_ready:background_tasks.add_task(screening.run_pending,db.get_bind())
    visible=screening.hidden_sql() if screen_ready else (" AND v.review_status<>'REJECTED'" if screening.required() else "")
    audience_filter={"all":"TRUE","mine":governance.OWNER,"assigned":"(NOT "+governance.OWNER+" AND "+governance.assigned_access(args)+")"}[view]
    # Explain only the current caller's effective access paths. Never return
    # other recipients, grant reasons, or unrelated audience membership.
    path_columns=", ".join("("+governance.assigned_access(args,kind)+") AS access_"+kind.lower()
      for kind in ("USER","REGION","DEPARTMENT","ALL_USERS"))
    rows=db.execute(text("SELECT "+metadata(args)+", ("+governance.current(args)+") AS ai_version_ready, ("+governance.owner_draft(args)+") AS owner_draft_ready, "+path_columns+JOIN+" WHERE "+governance.ordinary_visible(args)+visible+" AND "+audience_filter+
       """ AND (:category='' OR d.document_type=:category OR (:category='LEGAL' AND d.document_type='REGULATION') OR (:category='ADMIN_FORMS' AND d.document_type='REPORT_TEMPLATE')) AND (:q='' OR strpos(lower(d.title),lower(:q))>0 OR strpos(lower(d.issuer),lower(:q))>0
       OR strpos(lower(d.document_number),lower(:q))>0 OR strpos(lower(v.filename),lower(:q))>0 OR strpos(lower(d.id),lower(:q))>0
       OR strpos(lower(d.document_type),lower(:q))>0 OR EXISTS
       (SELECT 1 FROM public.dania_knowledge_chunks c WHERE c.version_id=v.id
        AND to_tsvector('simple',c.text_content) @@ plainto_tsquery('simple',:q)))
       ORDER BY d.created_at DESC,d.id,v.created_at DESC,v.id LIMIT 51 OFFSET :offset"""),args).mappings().all()
    backend=storage.configured_backend()
    assistant_ready=orchestrator.enabled() and orchestrator.processing_allowed()
    documents_out=[]
    for row in rows[:50]:
        item=dict(row)
        item["can_delete"]=bool(deletion_ready and item["is_owner"])
        paths=["OWNER"] if item["is_owner"] else []
        for kind in ("USER","REGION","DEPARTMENT","ALL_USERS"):
            if item.pop("access_"+kind.lower()):paths.append(kind)
        item["access_paths"]=paths
        draft_ready=item.pop("owner_draft_ready")
        item["can_ask_privately"]=bool(assistant_ready and draft_ready)
        item["can_ask_dania"]=bool(assistant_ready and (item.pop("ai_version_ready") or draft_ready) and
            (paths or not args["private_mode"]))
        # The raw readiness flag is not part of the public response.
        item.pop("ai_version_ready",None)
        if screen_ready and item["classification"]!="RESTRICTED":
            item_pending=item["review_status"]=="PENDING_REVIEW" or (item["review_status"]=="APPROVED" and item["reviewed_by"] is None)
            sr=db.execute(text("SELECT status AS screening_status,assessment->>'category' AS suggested_category,assessment->>'document_nature' AS document_nature,human_decision->>'category_label' AS category_label,assessment->>'summary' AS document_summary, assessment->>'assessment_source' AS assessment_source, assessment->>'outcome' AS screening_outcome, "+screening.available_sql("s")+" AS ai_assessment_available, "+screening.complete_sql("s")+" AS ai_analysis_complete FROM "+screening.TABLE+" s WHERE version_id=:vid AND EXISTS (SELECT 1 FROM public.dania_knowledge_versions v WHERE v.id=s.version_id AND v.content_sha256=s.content_sha256)"),{"vid":item["version_id"]}).mappings().first()
            if sr:item.update(dict(sr))
            elif item_pending:
                # A missing legacy job is automatically repaired by the worker;
                # an existing hash mismatch is not treated as a missing job.
                mismatch=db.execute(text("SELECT EXISTS (SELECT 1 FROM "+screening.TABLE+" WHERE version_id=:vid)"),{"vid":item["version_id"]}).scalar()
                item.update(screening_status="BLOCKED" if mismatch else "QUEUED",ai_assessment_available=False,ai_analysis_complete=False)
            if item_pending and item.get("screening_status")!="BLOCKED" and not item.get("ai_assessment_available") and item["indexed_chunks"]:
                preview=screening.preview_for_version(db,item["version_id"],item["readable_pages"],item["pages"])
                if preview:
                    item.update(suggested_category=preview["category"],document_summary=preview["summary"],assessment_source=preview["assessment_source"],ai_assessment_available=True,screening_outcome="UNCERTAIN")
            if item_pending and item.get("ai_assessment_available") and item.get("suggested_category") in (*screening.CATEGORIES,"OTHER"):item["document_type"]=item["suggested_category"]
        if item["review_status"]=="APPROVED" and item["reviewed_by"] is None:
            item["review_status"]="PENDING_REVIEW"
        documents_out.append(item)
    return private_json({"documents":documents_out,"has_more":len(rows)>50,"document_management_ready":deletion_ready,
            "assignment_schema_ready":args["assignment_schema_ready"],
            "can_upload":can_upload(p) and bool(backend),"screening_ready":screen_ready,"upload_scope":own_scope(p)[0] if can_upload(p) else None,
            "storage_enabled":bool(backend),"storage_backend":backend,
            "qa_auto_approval":args["qa_auto_active"],"qa_auto_reason":args["qa_auto_reason"],
            "qa_auto_requested":args["qa_auto"],"approval_schema_ready":args["approval_schema_ready"],
            "private_mode":args["private_mode"],"reviewer_workflow":args["private_mode"],"system_auto_approval":args["system_active"],"system_auto_reason":args["system_reason"],"assistant_ready":orchestrator.enabled() and orchestrator.processing_allowed()})

@router.get("/documents/manageable")
def manageable_documents(user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=grant(db,user);ensure_schema(db)
    return private_json({"documents":deletion.manageable(db,params(user,p,db))})

@router.post("/documents/delete")
def delete_documents(body:dict,background_tasks:BackgroundTasks,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=grant(db,user);ensure_schema(db)
    try:
        ids=deletion.delete(db,params(user,p,db),body)
    except HTTPException:
        db.rollback();raise
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(409,"Document deletion could not be completed; no selection was committed")
    background_tasks.add_task(deletion.cleanup_pending,db.get_bind(),user.id)
    return private_json({"deleted_ids":ids,"deleted_count":len(ids),"storage_cleanup":"PENDING_OR_COMPLETE"})

@router.get("/documents/deletion-history")
def deletion_history(user:User=Depends(current_user),db:Session=Depends(get_db)):
    grant(db,user);ensure_schema(db)
    return private_json({"events":deletion.history(db,user.id)})

def intake_ready(db):
    return db.execute(text("SELECT to_regclass('public.dania_knowledge_intake') IS NOT NULL")).scalar() is True

def fail_intake(db,receipt,reason):
    if not receipt:return
    db.rollback()
    db.execute(text("""UPDATE public.dania_knowledge_intake SET status='PROCESSING_FAILED',
      failure_reason=:reason,updated_at=now() WHERE id=:id AND status='PROCESSING'"""),
      {"id":receipt,"reason":reason})
    db.commit()

@router.post("/upload",status_code=201)
def upload(background_tasks:BackgroundTasks,file:UploadFile=File(...),title:str=Form(""),document_type:str=Form(""),
           issuer:str=Form(""),document_number:str=Form(""),version_label:str=Form(""),
           effective_date:str=Form(""),classification:str=Form("INTERNAL"),previous_version_id:str=Form(""),
           user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=grant(db,user)
    if not can_upload(p):raise HTTPException(403,"Document upload permission required")
    ensure_schema(db)
    screen_ready=screening.required() and screening.ready(db)
    if screening.required() and not screen_ready:raise HTTPException(503,"DANIA screening database update required")
    backend=storage.configured_backend()
    if not backend:raise HTTPException(503,"Private Knowledge original-file storage is not enabled; new uploads are paused")
    store=storage.store_for(db) if backend=="PRIVATE_BUCKET" else None
    scope,pc,rc=own_scope(p)
    if private_mode():
        classification={"PUBLIC":"PUBLIC_REFERENCE","CONFIDENTIAL":"RESTRICTED","OTHER":"RESTRICTED","UNSPECIFIED":"RESTRICTED","":"RESTRICTED"}.get(classification.strip().upper(),classification.strip().upper())
        if classification not in governance.CLASSIFICATIONS:classification="RESTRICTED"
        document_type=document_type.strip().upper()
        if not screen_ready and document_type not in CATEGORY_TYPES:
            raise HTTPException(422,"Choose a valid document category before uploading")
    else:
        document_type=document_type.strip().upper() or "OTHER"
    if screen_ready:document_type="OTHER" # provisional, server-owned category
    if classification not in governance.CLASSIFICATIONS:raise HTTPException(422,"Invalid document classification")
    filename=(file.filename or "").replace(chr(92),"/").split("/")[-1][:220]
    title=" ".join(title.split()) or filename;issuer=" ".join(issuer.split()) or "Unspecified (pending verification)"
    document_number=document_number.strip();version_label=version_label.strip() or ("v1" if not previous_version_id else "revision-"+uuid.uuid4().hex[:12])
    if not (1<=len(title)<=240 and 1<=len(issuer)<=220 and 1<=len(version_label)<=120 and len(document_number)<=120 and document_type in TYPES):
        raise HTTPException(422,"Provide valid title, issuer, version and document type")
    try:effective=date.fromisoformat(effective_date) if effective_date else None
    except ValueError:raise HTTPException(422,"Invalid effective date")
    raw=file.file.read(MAX_BYTES+1)
    settings=params(user,p,db)
    if settings["private_mode"] and previous_version_id:raise HTTPException(422,"Upload a new private document")
    digest=hashlib.sha256(raw).hexdigest()
    if screen_ready and db.execute(text("SELECT EXISTS (SELECT 1 FROM public.dania_knowledge_documents d JOIN public.dania_knowledge_versions v ON v.document_id=d.id WHERE d.uploaded_by=:uid AND d.scope=:scope AND d.province_code=:pc AND d.regency_city_code=:rc AND v.content_sha256=:digest)"),{"uid":user.id,"scope":scope,"pc":pc,"rc":rc,"digest":digest}).scalar():
        raise HTTPException(409,"You already uploaded this exact file in your assigned scope")
    receipt=None
    if settings["private_mode"] and intake_ready(db) and 0<len(raw)<=MAX_BYTES:
        receipt=str(uuid.uuid4())
        db.execute(text("""INSERT INTO public.dania_knowledge_intake
            (id,uploaded_by,filename,title,document_type,classification,scope,issuer,document_number,content_sha256,original_bytes,status)
            VALUES (:id,:uid,:filename,:title,:type,:classification,:scope,:issuer,:number,:digest,:raw,'PROCESSING')"""),
            {"id":receipt,"uid":user.id,"filename":filename,"title":title,"type":document_type,"classification":classification,
             "scope":scope,"issuer":issuer,"number":document_number,"digest":digest,"raw":raw})
        db.commit()
    try:
        # Valid but unreadable PDFs can be held as real versions after the
        # narrowly scoped zero-extraction migration; malformed files remain quarantined.
        parsed=extract_document(filename,raw,allow_empty_pdf=bool(screen_ready and classification!="RESTRICTED" and filename.lower().endswith(".pdf") and screening.zero_pdf_ready(db)))
        fmt=parsed["file_format"]
        if receipt and parsed["readable_pages"]!=parsed["pages"] and classification=="RESTRICTED":
            raise HTTPException(422,"Incomplete restricted document extraction")
        vectors=None
        if settings["system_schema"] and classification!="RESTRICTED":
            vectors=[private_processing.embedding(c["text_content"]) for c in parsed["chunks"]]
            if any(len(v)!=128 or not any(v) for v in vectors):
                raise HTTPException(422,"Embedding generation failed")
    except HTTPException:
        fail_intake(db,receipt,"Document validation, extraction or embedding failed")
        raise
    except Exception:
        fail_intake(db,receipt,"Document processing failed")
        raise HTTPException(503,"Document processing failed") from None
    # Serialize same-scope uploads for a digest; duplicate checks never disclose
    # the existence of records outside the uploader's own account.
    lock=str(user.id)+":"+scope+":"+pc+":"+rc+":"+digest
    try:
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),{"key":lock})
        existing=db.execute(text("SELECT d.id FROM public.dania_knowledge_documents d JOIN public.dania_knowledge_versions v ON v.document_id=d.id WHERE d.uploaded_by=:uid AND d.scope=:scope AND d.province_code=:pc AND d.regency_city_code=:rc AND v.content_sha256=:digest"),
          {"uid":user.id,"scope":scope,"pc":pc,"rc":rc,"digest":digest}).scalar()
        if existing:raise HTTPException(409,"You already uploaded this exact file in your assigned scope")
        did=str(uuid.uuid4());vid=str(uuid.uuid4());previous=None
        if previous_version_id:
            family=governance.revise_family(db,params(user,p,db),previous_version_id)
            if (scope,pc,rc)!=(family["scope"],family["province_code"],family["regency_city_code"]):raise HTTPException(403,"Revision jurisdiction differs from assignment")
            if (title,issuer,document_number,document_type)!=(family["title"],family["issuer"],family["document_number"],family["document_type"]):raise HTTPException(422,"A revision must retain the document family metadata")
            if classification!=family["classification"]:raise HTTPException(422,"Revision must retain document classification")
            did=family["id"];previous=family["previous_id"]
            if db.execute(text("SELECT id FROM public.dania_knowledge_versions WHERE document_id=:did AND version_label=:label"),{"did":did,"label":version_label}).scalar():raise HTTPException(409,"Version label already exists")
        else:db.execute(text("""INSERT INTO public.dania_knowledge_documents
        (id,title,document_type,issuer,document_number,scope,province_code,regency_city_code,uploaded_by)
        VALUES (:id,:title,:type,:issuer,:number,:scope,:pc,:rc,:uid)"""),
        {"id":did,"title":title,"type":document_type,"issuer":issuer,"number":document_number,"scope":scope,"pc":pc,"rc":rc,"uid":user.id})
        path=f"versions/{did}/{vid}.{fmt.lower()}" if store is not None else None
        db.execute(text("""INSERT INTO public.dania_knowledge_versions
        (id,document_id,version_label,filename,content_sha256,content_bytes,pages,readable_pages,extracted_chars,effective_date,file_format,storage_path,file_size_bytes,uploaded_by,classification,supersedes_version_id)
        VALUES (:id,:did,:version,:filename,:digest,:content,:pages,:readable,:chars,:effective,:fmt,:path,:size,:uid,:classification,:previous)"""),
        {"id":vid,"did":did,"version":version_label,"filename":filename,"digest":digest,"fmt":fmt,"path":path,"size":len(raw),"content":None if store is not None else raw,
         "pages":parsed["pages"],"readable":parsed["readable_pages"],"chars":parsed["extracted_chars"],"effective":effective,"uid":user.id,"classification":classification,"previous":previous})
        if parsed["chunks"] and vectors is not None:
            db.execute(text("""INSERT INTO public.dania_knowledge_chunks(id,version_id,page,sequence,section_label,text_content,locator_kind,embedding)
              VALUES (:id,:vid,:page,:sequence,:section_label,:text_content,:locator_kind,CAST(:embedding AS real[]))"""),
              [dict(c,id=str(uuid.uuid4()),vid=vid,embedding=vector) for c,vector in zip(parsed["chunks"],vectors)])
        elif parsed["chunks"]:
            db.execute(text("""INSERT INTO public.dania_knowledge_chunks(id,version_id,page,sequence,section_label,text_content,locator_kind)
              VALUES (:id,:vid,:page,:sequence,:section_label,:text_content,:locator_kind)"""),
              [dict(c,id=str(uuid.uuid4()),vid=vid) for c in parsed["chunks"]])
        db.execute(text("INSERT INTO public.dania_knowledge_audit_events(id,document_id,version_id,actor_user_id,action) VALUES (:id,:did,:vid,:uid,:action)"),
          {"id":str(uuid.uuid4()),"did":did,"vid":vid,"uid":user.id,"action":"UPLOADED_PRIVATE" if settings["private_mode"] else "UPLOADED_PENDING_REVIEW"})
        # Do not commit until the object is uploaded and checksum verified.
        # An ambiguous network or commit error may leave an orphan. Do not
        # delete automatically: reconcile with committed DB references first.
        if store is not None:store.put(path,raw,fmt)
        # Link receipt in the same transaction as the actual indexed version.
        if receipt:
            db.execute(text("""UPDATE public.dania_knowledge_intake SET status='LINKED',
               version_id=:vid,original_bytes=NULL,updated_at=now() WHERE id=:id AND status='PROCESSING'"""),
               {"id":receipt,"vid":vid})
        if screen_ready:screening.enqueue(db,vid,digest,screening.local_preview(parsed["chunks"],parsed["readable_pages"],parsed["pages"]) if classification!="RESTRICTED" else None)
        db.commit()
    except HTTPException as exc:
        db.rollback();fail_intake(db,receipt,"Duplicate upload" if screen_ready and exc.status_code==409 else "Upload rejected or original storage failed");raise
    except SQLAlchemyError:
        db.rollback();fail_intake(db,receipt,"Document record or index could not be confirmed")
        raise HTTPException(503,"Document record could not be confirmed; contact administrator before retrying")
    if screen_ready:background_tasks.add_task(screening.run_pending,db.get_bind())
    return {"id":did,"version_id":vid,"review_status":"PENDING_REVIEW","ai_processing_allowed":False,"screening_status":"QUEUED" if screen_ready else None,
            "processing_status":"PENDING_APPROVAL","approval_method":None,"validation_results":{},
            "pages":parsed["pages"],"readable_pages":parsed["readable_pages"],"indexed_chunks":len(parsed["chunks"]),"file_format":fmt,"storage_backend":backend}

@router.get("/versions/{version_id}/download")
def download(version_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=grant(db,user);ensure_schema(db)
    args=params(user,p,db);args["vid"]=version_id
    visible=screening.hidden_sql() if screening.required() and screening.ready(db) else ""
    row=db.execute(text("SELECT v.filename,v.content_bytes,v.storage_path,v.file_size_bytes,v.content_sha256,v.file_format"+JOIN+" WHERE "+governance.ordinary_visible(args)+visible+" AND v.id=:vid"),args).mappings().first()
    if row is None:raise HTTPException(404,"Document unavailable")
    return original_response(db,row)

def original_response(db,row):
    if row["storage_path"]:
        if not storage.enabled():raise HTTPException(503,"Private Knowledge Storage is not enabled")
        raw=storage.store_for(db).get(row["storage_path"],row["file_size_bytes"],row["content_sha256"])
    else:
        raw=bytes(row["content_bytes"])
        if len(raw)!=row["file_size_bytes"] or hashlib.sha256(raw).hexdigest()!=row["content_sha256"]:
            raise HTTPException(503,"Stored database file integrity check failed")
    return Response(raw,media_type=storage.MIME[row["file_format"]],
        headers={"Content-Disposition":"attachment; filename*=UTF-8''"+quote(row["filename"],safe=""),
                 "Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})

@router.post("/versions/{version_id}/approve")
def approve_version(version_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=grant(db,user);ensure_schema(db)
    try:
        result=governance.review(db,params(user,p,db),version_id,{},one_click=True)
        db.commit()
        return result
    except HTTPException:
        db.rollback();raise
    except SQLAlchemyError:
        db.rollback();raise HTTPException(503,"Approval could not be confirmed")

@router.post("/versions/{version_id}/review")
def review_version(version_id:str,body:dict,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=grant(db,user);ensure_schema(db)
    try:
        result=governance.review(db,params(user,p,db),version_id,body)
        db.commit()
        return result
    except HTTPException:
        db.rollback();raise
    except SQLAlchemyError:
        db.rollback();raise HTTPException(503,"Review could not be confirmed")

@router.get("/capabilities")
def capabilities(user:User=Depends(current_user),db:Session=Depends(get_db)):
    grant(db,user)
    return {"unified_enabled":orchestrator.enabled(),
            "document_processing_allowed":orchestrator.processing_allowed(),
            "internal_processing_allowed":internal.enabled(),
            "model_configured":bool(os.getenv("OPENAI_API_KEY","").strip())}

@router.post("/ask")
def ask(body:dict,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=grant(db,user)
    if not orchestrator.enabled():raise HTTPException(503,"Unified Intelligence Orchestrator is not enabled")
    if qa_approval.requested():ensure_schema(db)
    result=orchestrator.answer(db,user,p,body,params(user,p,db),ensure_schema)
    from fastapi.responses import JSONResponse
    from fastapi.encoders import jsonable_encoder
    return JSONResponse(jsonable_encoder(result),headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})

@router.get("/versions/{version_id}/audit")
def version_audit(version_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=grant(db,user);ensure_schema(db)
    args=params(user,p,db);args["vid"]=version_id
    # Distribution grants are read/AI grants, not access to private audit notes.
    audit_scope=governance.OWNER if args["private_mode"] else governance.VISIBLE
    row=db.execute(text("SELECT v.id"+JOIN+" WHERE v.id=:vid AND "+audit_scope),args).first()
    if not row:raise HTTPException(404,"Document audit unavailable")
    events=db.execute(text("""SELECT action,note,created_at,actor_user_id FROM public.dania_knowledge_audit_events
       WHERE version_id=:vid ORDER BY created_at DESC,id LIMIT 100"""),args).mappings().all()
    from fastapi.responses import JSONResponse
    from fastapi.encoders import jsonable_encoder
    return JSONResponse(jsonable_encoder({"events":[dict(x) for x in events]}),headers={"Cache-Control":"private, no-store"})

# Reviewer management uses only the existing DANIA officer session.
# No dedicated reviewer credentials or session issuance are supported.

def private_json(data):
    return JSONResponse(jsonable_encoder(data),headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})

def reviewer_grant(db,user):
    p=grant(db,user)
    if not has(p,"human_validation"):raise HTTPException(403,"Authorized Reviewer access required")
    if p.get("geographic_scope")!="Nationwide":raise HTTPException(403,"Centralized Reviewer access requires Nationwide review authority")
    return p

def reviewer_identity(authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    # Reject both legacy wire tokens and their stored-key namespace here.
    # Do not modify the shared authentication implementation or session table.
    supplied=authorization[7:] if authorization and authorization.startswith("Bearer ") else ""
    if supplied.startswith(("dania-reviewer.","dania-reviewer:")):
        raise HTTPException(401,"Use your existing DANIA session")
    return current_user(authorization,db)

@router.get("/reviewer/access")
def reviewer_access_status(user:User=Depends(reviewer_identity),db:Session=Depends(get_db)):
    p=reviewer_grant(db,user)
    return private_json({"authorized":True,"reviewer":{"name":user.full_name,"scope":p["geographic_scope"]}})

def reviewer_access(user:User=Depends(reviewer_identity),db:Session=Depends(get_db)):
    p=reviewer_grant(db,user);ensure_schema(db)
    args=params(user,p,db);args.update(review=True,private_mode=False,qa_auto=False,qa_auto_active=False,system_active=False)
    return user,args

# All uploaded documents require a human decision. Preserve old system-approved
# records, but route them to review and deny further shared access until verified.
REVIEW_PENDING="(v.review_status='PENDING_REVIEW' OR (v.review_status='APPROVED' AND v.reviewed_by IS NULL))"
REVIEW_VISIBLE="(:review AND :nation)"

@router.get("/reviewer/documents")
def reviewer_documents(background_tasks:BackgroundTasks,q:str=Query("",max_length=200),offset:int=Query(0,ge=0,le=100000),status:str=Query("ALL",pattern="^(ALL|PENDING|APPROVED|REJECTED)$"),space:str=Query("ALL",pattern="^(ALL|RELEVANT|PENDING|IRRELEVANT|REJECTED)$"),identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    p=profile(db,user)
    can_manage_departments=has(p,"manage_users") and has(p,"administration")
    # All persisted versions, including the reviewer's own and approved/history.
    # The global privilege is explicitly checked on every reviewer request.
    ready=intake_ready(db)
    screen_ready=screening.required() and screening.ready(db)
    if screen_ready:background_tasks.add_task(screening.run_pending,db.get_bind())
    query="""SELECT d.id,v.id AS version_id,d.title,v.filename,d.document_type,v.classification,d.scope,
      d.province_code,d.regency_city_code,d.issuer,d.document_number,v.file_format,v.pages,v.readable_pages,
      v.created_at AS uploaded_at,v.reviewed_by,v.reviewed_at,v.review_status,
      (SELECT count(*) FROM public.dania_knowledge_chunks c WHERE c.version_id=v.id) AS indexed_chunks,
      CASE WHEN v.readable_pages<v.pages OR NOT EXISTS(SELECT 1 FROM public.dania_knowledge_chunks c WHERE c.version_id=v.id)
        THEN 'PROCESSING FAILED' ELSE 'PROCESSED' END AS processing_status,
      CASE WHEN v.review_status='APPROVED' AND v.reviewed_by IS NOT NULL THEN 'APPROVED'
           WHEN """+REVIEW_PENDING+""" THEN 'PENDING APPROVAL' ELSE replace(v.review_status,'_',' ') END AS approval_status,
      d.uploaded_by AS owner_user_id,(d.uploaded_by=:uid OR v.uploaded_by=:uid) AS own_upload,
      ("""+REVIEW_PENDING+"""
       AND v.classification<>'RESTRICTED' AND v.readable_pages=v.pages AND EXISTS
         (SELECT 1 FROM public.dania_knowledge_chunks c WHERE c.version_id=v.id)) AS can_approve,
      ''::varchar AS failure_reason
      """+JOIN+" WHERE "+REVIEW_VISIBLE
    if ready:
        query+=""" UNION ALL SELECT i.id,NULL::varchar AS version_id,i.title,i.filename,i.document_type,i.classification,i.scope,
          ''::varchar,''::varchar,i.issuer,i.document_number,''::varchar,0,0,i.created_at,NULL::integer,NULL::timestamptz,
          NULL::varchar,0::bigint,CASE WHEN i.status='PROCESSING' THEN 'PROCESSING' ELSE 'PROCESSING FAILED' END,
          'NOT ELIGIBLE',i.uploaded_by,i.uploaded_by=:uid,false,i.failure_reason
          FROM public.dania_knowledge_intake i WHERE :review AND :nation AND i.status<>'LINKED'"""
    select_extra=""
    screen_filter=""
    # Separate queues even before the screening migration is installed.
    if screening.required():
        screen_filter=" AND coalesce(failure_reason,'')<>'Duplicate upload'"
        if space!="REJECTED" and status!="REJECTED":screen_filter+=" AND approval_status<>'REJECTED'"
    relevant="(approval_status='APPROVED')"
    irrelevant="FALSE"
    if screen_ready:
        digest_match="s.content_sha256=(SELECT v.content_sha256 FROM public.dania_knowledge_versions v WHERE v.id=queue.version_id)"
        sc="(SELECT CASE WHEN "+digest_match+" AND queue.classification<>'RESTRICTED' THEN status ELSE 'BLOCKED' END FROM "+screening.TABLE+" s WHERE s.version_id=queue.version_id)"
        select_extra=", "+sc+" AS screening_status, (SELECT assessment FROM "+screening.TABLE+" s WHERE s.version_id=queue.version_id AND "+digest_match+" AND queue.classification<>'RESTRICTED') AS screening_assessment"
        # Relevant means a confident taxonomy match awaiting human approval OR an
        # already approved document. Unmatched requires positive institutional
        # relevance AND independent agreement; unrelated documents stay pending.
        full="queue.pages=queue.readable_pages AND queue.indexed_chunks>0"
        matched="EXISTS (SELECT 1 FROM "+screening.TABLE+" s WHERE s.version_id=queue.version_id AND "+digest_match+" AND queue.classification<>'RESTRICTED' AND s.status='RELEVANT' AND "+screening.complete_sql("s")+" AND s.assessment->>'category' IN ("+",".join("'"+c+"'" for c in screening.CATEGORIES)+"))"
        unmatched="EXISTS (SELECT 1 FROM "+screening.TABLE+" s WHERE s.version_id=queue.version_id AND "+digest_match+" AND queue.classification<>'RESTRICTED' AND s.status='IRRELEVANT' AND "+screening.complete_sql("s")+" AND s.assessment->>'outcome'='UNMATCHED' AND s.assessment->'verification'->>'outcome'='UNMATCHED' AND s.assessment->>'category'='OTHER')"
        relevant="(approval_status='APPROVED' OR (approval_status='PENDING APPROVAL' AND "+full+" AND "+matched+"))"
        irrelevant="(approval_status='PENDING APPROVAL' AND "+full+" AND "+unmatched+")"
    pending="((approval_status='PENDING APPROVAL' OR (version_id IS NULL AND approval_status='NOT ELIGIBLE')) AND NOT "+relevant+" AND NOT "+irrelevant+")"
    select_extra+=", CASE WHEN approval_status='REJECTED' THEN 'REJECTED' WHEN "+relevant+" THEN 'RELEVANT' WHEN "+irrelevant+" THEN 'IRRELEVANT' WHEN "+pending+" THEN 'PENDING' ELSE 'OTHER' END AS review_space"
    if space=="RELEVANT":screen_filter+=" AND "+relevant
    if space=="IRRELEVANT":screen_filter+=" AND "+irrelevant
    if space=="REJECTED":screen_filter+=" AND approval_status='REJECTED'"
    if space=="PENDING":screen_filter+=" AND "+pending
    rows=db.execute(text("SELECT queue.*"+select_extra+" FROM ("+query+""") queue WHERE (:q='' OR strpos(lower(concat_ws(' ',id,version_id,title,filename,document_type,classification,scope,issuer,document_number,processing_status,approval_status)),lower(:q))>0)
      AND (:status='ALL' OR (:status='PENDING' AND approval_status='PENDING APPROVAL') OR approval_status=:status)
      """+screen_filter+" ORDER BY uploaded_at DESC,id,version_id LIMIT 51 OFFSET :offset"),dict(args,q=q.strip(),offset=offset,status=status)).mappings().all()
    documents=[dict(x) for x in rows[:50]]
    for d in documents:
        pending=bool(d["version_id"] and d["approval_status"]=="PENDING APPROVAL")
        screen_status=d.get("screening_status")
        d["can_retry_processing"]=bool(pending and d["review_status"]=="PENDING_REVIEW" and d["file_format"]=="PDF" and d["classification"]!="RESTRICTED" and d["processing_status"]=="PROCESSING FAILED")
        assessment=d.get("screening_assessment")
        if pending and screen_ready and d["classification"]!="RESTRICTED" and not screen_status:
            screen_status=d["screening_status"]="QUEUED"
        # All reviewer-visible versions can show a read-only local evidence
        # preview, even if historical approval/rejection predates screening.
        # Pending integrity-blocked jobs remain fail-closed; historical fallback
        # is also bound to the current version digest by preview_for_version.
        if screen_ready and d["version_id"] and d["classification"]!="RESTRICTED" and (not pending or screen_status!="BLOCKED") and not screening.available(assessment) and d["indexed_chunks"]:
            preview=screening.preview_for_version(db,d["version_id"],d["readable_pages"],d["pages"])
            if preview:
                assessment={**(assessment or {}),**preview}
                d["screening_assessment"]=assessment
        d["ai_assessment_available"]=screening.available(assessment)
        d["ai_analysis_complete"]=screening.complete(screen_status,assessment)
        d["can_retry_screening"]=False
        full=d["readable_pages"]==d["pages"] and d["indexed_chunks"]>0
        d["manual_review_required"]=bool(pending and screen_ready and screen_status in (*screening.COMPLETE_STATUSES,"INCOMPLETE","ERROR") and screening.manual_review_required(screen_status,assessment,full))
        if screen_ready and d["version_id"] and not full:
            d["processing_status"]="PARTIAL EXTRACTION" if d["indexed_chunks"] else "NO READABLE CONTENT"
        reasons=[]
        if pending:
            if d["classification"]=="RESTRICTED":reasons.append("Restricted documents are not eligible for AI approval.")
            if d["own_upload"] and not args["self_approval_ready"]:reasons.append("Reviewer self-approval database update is required.")
            if not orchestrator.enabled() or not orchestrator.processing_allowed():reasons.append("Institutional AI processing is not authorized at system level.")
            if screening.required():
                if not screen_ready:reasons.append("DANIA screening database update required.")
                elif screen_status not in (*screening.COMPLETE_STATUSES,"INCOMPLETE","ERROR"):reasons.append("Automatic analysis is in progress or document integrity is unverified.")
                # Partial/failed extraction is eligible for an explicit manual
                # decision after an attempt; the approval endpoint verifies the original.
                d["can_approve"]=bool(screen_ready and not reasons)
            else:
                if not full:reasons.append("Complete PDF extraction and indexed content are required before approval.")
                d["can_approve"]=bool(d["can_approve"] and not reasons)
        d["approval_blocker"]=" ".join(reasons)
        if screen_ready and d["version_id"] and d["classification"]!="RESTRICTED":
            extra=db.execute(text("SELECT assessment->>'document_nature' AS document_nature,human_decision->>'category_label' AS category_label FROM "+screening.TABLE+" s WHERE version_id=:vid AND EXISTS (SELECT 1 FROM public.dania_knowledge_versions v WHERE v.id=s.version_id AND v.content_sha256=s.content_sha256)"),{"vid":d["version_id"]}).mappings().first()
            if extra:d.update(dict(extra))
            suggested=(d.get("screening_assessment") or {}).get("category")
            if pending and d["ai_assessment_available"] and suggested in (*screening.CATEGORIES,"OTHER"):d["document_type"]=suggested
        if d["review_status"]=="REJECTED" and d["version_id"]:
            d["rejection_reason"]=db.execute(text("SELECT review_note FROM public.dania_knowledge_versions WHERE id=:vid"),{"vid":d["version_id"]}).scalar()
        if d["classification"]!="RESTRICTED" and pending and screen_ready:
            if d["manual_review_required"]:
                d["review_guidance"]="Inspect the original, explicitly confirm the category and record verification remarks. AI will retry missing extraction automatically; a preliminary assessment does not establish full coverage."
            elif d["review_space"]=="IRRELEVANT":
                d["review_guidance"]="Related to BAWASLU, but no existing category matched. Select a suitable category and explain your decision."
            elif screen_status in ("UNCERTAIN","IRRELEVANT"):
                d["review_guidance"]="Institutional relevance or category requires confirmation. Inspect the original and record the reason for your decision."
            else:d["review_guidance"]=""
        else:d["review_guidance"]=""
    if args["assignment_schema_ready"]:
        version_ids=[d["version_id"] for d in documents if d["version_id"]]
        summaries={}
        if version_ids:
            for row in db.execute(text("""SELECT version_id,audience_kind,count(*) AS total
              FROM public.dania_knowledge_assignments WHERE revoked_at IS NULL
              AND version_id=ANY(CAST(:ids AS varchar[])) GROUP BY version_id,audience_kind"""),{"ids":version_ids}).mappings():
                summaries.setdefault(row["version_id"],{})[row["audience_kind"]]=row["total"]
        for d in documents:
            if d["version_id"]:
                d["saved_access_counts"]=summaries.get(d["version_id"],{})
    custom_categories=[]
    if screen_ready:
        custom_categories=list(db.execute(text("SELECT DISTINCT s.human_decision->>'category_label' AS label FROM "+screening.TABLE+" s JOIN public.dania_knowledge_versions v ON v.id=s.version_id WHERE v.review_status='APPROVED' AND v.reviewed_by IS NOT NULL AND coalesce(s.human_decision->>'category_label','')<>'' ORDER BY label LIMIT 500")).scalars())
    return private_json({"documents":documents,"custom_categories":custom_categories,"screening_ready":screen_ready,"has_more":len(rows)>50,"intake_tracking_ready":ready,"self_approval_ready":args["self_approval_ready"],"assignment_schema_ready":args["assignment_schema_ready"],
      "department_schema_ready":args["department_schema_ready"],"can_manage_departments":can_manage_departments})

def review_row(db,args,vid,lock=False):
    row=db.execute(text("SELECT d.id AS document_id,v.filename,v.content_bytes,v.storage_path,v.file_size_bytes,v.content_sha256,v.file_format,v.classification,v.pages,v.readable_pages,d.title,v.review_status,v.reviewed_by,d.uploaded_by AS owner,v.uploaded_by"+JOIN+
        " WHERE "+REVIEW_VISIBLE+" AND v.id=:vid"+(" FOR UPDATE OF d,v" if lock else "")),dict(args,vid=vid)).mappings().first()
    if not row:raise HTTPException(404,"Document unavailable for review")
    return row

@router.get("/reviewer/documents/{version_id}/preview")
def reviewer_preview(version_id:str,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    _,args=identity
    row=review_row(db,args,version_id)
    chunks=db.execute(text("SELECT c.page,c.sequence,c.locator_kind,c.section_label,c.text_content"+JOIN+
        " JOIN public.dania_knowledge_chunks c ON c.version_id=v.id WHERE "+REVIEW_VISIBLE+
        " AND v.id=:vid ORDER BY c.page,c.sequence LIMIT 1001"),dict(args,vid=version_id)).mappings().all()
    if not chunks and not (screening.required() and screening.ready(db)):raise HTTPException(409,"No indexed passages available for review")
    return private_json({"title":row["title"],"pages":row["pages"],"readable_pages":row["readable_pages"],
        "passages":[dict(c) for c in chunks[:1000]],"truncated":len(chunks)>1000})

@router.get("/reviewer/documents/{version_id}/download")
def reviewer_download(version_id:str,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    _,args=identity
    return original_response(db,review_row(db,args,version_id))

@router.post("/reviewer/documents/{version_id}/retry-processing")
def reviewer_retry_processing(version_id:str,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    try:
        row=review_row(db,args,version_id)
        if row["review_status"]!="PENDING_REVIEW" or row["file_format"]!="PDF" or row["classification"]=="RESTRICTED":
            raise HTTPException(409,"Only eligible pending PDFs can be reprocessed")
        if row["readable_pages"]>=row["pages"]:
            raise HTTPException(409,"This PDF does not have incomplete page coverage")
        raw=original_response(db,row).body
        existing=db.execute(text("SELECT DISTINCT page FROM public.dania_knowledge_chunks WHERE version_id=:vid"),{"vid":version_id}).scalars().all()
        original_chars=db.execute(text("SELECT extracted_chars FROM public.dania_knowledge_versions WHERE id=:vid"),{"vid":version_id}).scalar()
        if len(existing)!=row["readable_pages"] or not existing or not set(existing)<=set(range(1,row["pages"]+1)):
            raise HTTPException(409,"Existing PDF index is inconsistent; contact administrator")
        baseline=(row["content_sha256"],row["pages"],row["readable_pages"],row["classification"],row["owner"],row["uploaded_by"])
        filename=row["filename"];pages=row["pages"]
        # Release the read transaction while local extraction runs.
        db.rollback()
        recovered=recover_pdf(filename,raw,set(existing),pages,original_chars)
        locked=review_row(db,args,version_id,lock=True)
        args=reviewer_refresh(db,user,args)
        current=(locked["content_sha256"],locked["pages"],locked["readable_pages"],locked["classification"],locked["owner"],locked["uploaded_by"])
        current_pages=db.execute(text("SELECT DISTINCT page FROM public.dania_knowledge_chunks WHERE version_id=:vid"),{"vid":version_id}).scalars().all()
        current_chars=db.execute(text("SELECT extracted_chars FROM public.dania_knowledge_versions WHERE id=:vid"),{"vid":version_id}).scalar()
        if locked["review_status"]!="PENDING_REVIEW" or current!=baseline or set(current_pages)!=set(existing) or current_chars!=original_chars:
            raise HTTPException(409,"Document changed during recovery; refresh before retrying")
        chunks=recovered["chunks"]
        if args["system_schema"]:
            vectors=[private_processing.embedding(c["text_content"]) for c in chunks]
            if any(len(vec)!=128 or not any(vec) for vec in vectors):raise HTTPException(422,"Recovered passages could not be indexed")
            if chunks:db.execute(text("""INSERT INTO public.dania_knowledge_chunks(id,version_id,page,sequence,section_label,text_content,locator_kind,embedding)
                VALUES (:id,:vid,:page,:sequence,:section_label,:text_content,:locator_kind,CAST(:embedding AS real[]))"""),
                [dict(c,id=str(uuid.uuid4()),vid=version_id,embedding=vec) for c,vec in zip(chunks,vectors)])
        elif chunks:
            db.execute(text("""INSERT INTO public.dania_knowledge_chunks(id,version_id,page,sequence,section_label,text_content,locator_kind)
                VALUES (:id,:vid,:page,:sequence,:section_label,:text_content,:locator_kind)"""),
                [dict(c,id=str(uuid.uuid4()),vid=version_id) for c in chunks])
        # readable_pages is the existing coverage gate. Structurally blank
        # pages are accounted for, but never become artificial text passages.
        db.execute(text("""UPDATE public.dania_knowledge_versions SET readable_pages=pages,extracted_chars=:chars
            WHERE id=:vid"""),{"vid":version_id,"chars":recovered["extracted_chars"]})
        doc=assignment_document(db,args,version_id)
        note="PDF coverage completed; added "+str(len(chunks))+" passages; verified blank pages: "+(",".join(map(str,recovered["blank_pages"])) or "none")+"; OCR pages: "+(",".join(map(str,recovered["ocr_pages"])) or "none")+". Pending human review."
        governance.audit(db,doc["id"],version_id,user.id,"PDF_REPROCESSED",note)
        if screening.required() and screening.ready(db):screening.reset(db,version_id)
        db.commit()
        return private_json({"version_id":version_id,"processing_status":"PROCESSED","review_status":"PENDING_REVIEW","added_passages":len(chunks),"blank_pages":recovered["blank_pages"],"ocr_pages":recovered["ocr_pages"],"pages":pages})
    except HTTPException:
        db.rollback();raise
    except SQLAlchemyError:
        db.rollback();raise HTTPException(503,"PDF recovery could not be confirmed")

@router.post("/reviewer/documents/{version_id}/approve")
def reviewer_approve(version_id:str,background_tasks:BackgroundTasks,body:dict|None=None,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    try:
        row=review_row(db,args,version_id,lock=True)
        if (row["owner"]==args["uid"] or row["uploaded_by"]==args["uid"]) and not args["self_approval_ready"]:
            raise HTTPException(503,"Reviewer self-approval policy database update is required")
        if row["review_status"]!="PENDING_REVIEW" and not (row["review_status"]=="APPROVED" and row["reviewed_by"] is None):raise HTTPException(409,"Only pending documents can be approved here")
        if row["classification"]=="RESTRICTED":raise HTTPException(422,"Restricted documents are not eligible for AI approval")
        if not orchestrator.enabled() or not orchestrator.processing_allowed():raise HTTPException(503,"Institutional AI processing must be authorized at system level")
        indexed=bool(db.execute(text("SELECT EXISTS(SELECT 1 FROM public.dania_knowledge_chunks WHERE version_id=:vid)"),{"vid":version_id}).scalar())
        if row["readable_pages"]!=row["pages"] or not indexed:
            if not (screening.required() and screening.ready(db) and isinstance(body,dict) and body.get("original_verified") is True):
                raise HTTPException(422,"Incomplete extraction: inspect the original and confirm the category and verification remarks for manual approval")
        # Check original bytes/checksum on both automated and manual review paths.
        original_response(db,row)
        # Re-read active reviewer grant before the consequential write.
        db.expire_all()
        fresh=reviewer_grant(db,user)
        fresh_args=params(user,fresh,db)
        for key in ("uid","nation","pc","rc","province_scope"):
            if fresh_args[key]!=args[key]:
                raise HTTPException(403,"Reviewer jurisdiction changed during approval")
        fresh_args.update(review=True,private_mode=False,qa_auto=False,qa_auto_active=False,system_active=False,dedicated_reviewer=True)
        result=governance.review(db,fresh_args,version_id,{},one_click=True,screening_review=body)
        db.commit()
        if fresh_args.get("screening_ready") and row["readable_pages"]<row["pages"]:
            background_tasks.add_task(screening.run_pending,db.get_bind())
        return private_json(result)
    except HTTPException:
        db.rollback();raise
    except SQLAlchemyError:
        db.rollback();raise HTTPException(503,"Approval could not be confirmed")


@router.post("/reviewer/documents/{version_id}/retry-screening")
def reviewer_retry_screening(version_id:str,background_tasks:BackgroundTasks,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    try:
        row=review_row(db,args,version_id,lock=True)
        if row["review_status"]!="PENDING_REVIEW":raise HTTPException(409,"Only pending exception documents can be rescreened")
        if row["classification"]=="RESTRICTED":raise HTTPException(422,"Restricted documents are not eligible for AI screening")
        if row["pages"]!=row["readable_pages"]:raise HTTPException(422,"Recover complete document extraction before AI screening")
        if not db.execute(text("SELECT EXISTS(SELECT 1 FROM public.dania_knowledge_chunks WHERE version_id=:vid)"),{"vid":version_id}).scalar():
            raise HTTPException(422,"No indexed passages available for screening")
        if not screening.ready(db):raise HTTPException(503,"DANIA screening database update required")
        status=db.execute(text("SELECT status FROM "+screening.TABLE+" WHERE version_id=:vid FOR UPDATE"),{"vid":version_id}).scalar()
        if status not in ("ERROR","UNCERTAIN"):raise HTTPException(409,"Only failed or uncertain screening can be retried")
        screening.reset(db,version_id,preserve_assessment=True)
        governance.audit(db,row["document_id"],version_id,user.id,"AI_SCREENING_RETRY","Authorized reviewer requested a fresh independent AI screening.")
        db.commit()
        background_tasks.add_task(screening.run_pending,db.get_bind())
        return private_json({"version_id":version_id,"screening_status":"QUEUED"})
    except HTTPException:
        db.rollback();raise
    except SQLAlchemyError:
        db.rollback();raise HTTPException(503,"AI screening retry could not be confirmed")


# V2.1 Stage 02: centralized reviewers manage version-specific distribution.
# Existing DANIA session authentication and reviewer authorization are mandatory.
def assignment_required(args):
    if not args["assignment_schema_ready"]:
        raise HTTPException(503,"DANIA assignment database update required")

def assignment_document(db,args,vid,*,lock=False):
    row=db.execute(text("SELECT d.id,d.uploaded_by AS owner_user_id,v.id AS version_id,v.review_status,("+governance.distribution_eligible(args)+") AS eligible"+JOIN+
        " WHERE "+REVIEW_VISIBLE+" AND v.id=:vid"+(" FOR UPDATE OF d,v" if lock else "")),dict(args,vid=vid)).mappings().first()
    if not row:raise HTTPException(404,"Document unavailable for review")
    return row

def assignment_reason(body):
    reason=body.get("reason")
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=1000:
        raise HTTPException(422,"Assignment reason required (1–1000 characters)")
    return reason.strip()

def assignment_audience(db,body):
    kind=body.get("audience_kind")
    if kind not in ("USER","REGION","DEPARTMENT","ALL_USERS"):
        raise HTTPException(422,"Select a valid assignment audience")
    department=body.get("department_id")
    if kind!="DEPARTMENT" and department is not None:
        raise HTTPException(422,"Department cannot be combined with another audience")
    recipient=body.get("recipient_user_id")
    pc=body.get("region_province_code","")
    rc=body.get("region_regency_code","")
    if not isinstance(pc,str) or not isinstance(rc,str):
        raise HTTPException(422,"Use canonical region codes")
    if kind=="USER":
        if type(recipient) is not int or recipient<=0 or pc or rc:
            raise HTTPException(422,"Select exactly one recipient user")
        account=db.get(User,recipient)
        if not account or not has(profile(db,account),"view_intelligence"):
            raise HTTPException(422,"Recipient is not an active authorized officer")
    elif kind=="REGION":
        if recipient is not None or pc not in PROVINCE_BY_CODE or (rc and (rc not in REGENCY_BY_CODE or str(REGENCY_BY_CODE[rc].get("province_code"))!=pc)):
            raise HTTPException(422,"Select a valid province or district within it")
    elif kind=="DEPARTMENT":
        if not governance.department_schema_ready(db):
            raise HTTPException(422,"Department membership is not configured")
        if recipient is not None or pc or rc or not isinstance(department,str) or not db.execute(text("SELECT id FROM public.dania_knowledge_departments WHERE id=:id"),{"id":department}).scalar():
            raise HTTPException(422,"Select a registered department")
    elif recipient is not None or pc or rc or body.get("confirm_all") is not True:
        raise HTTPException(422,"Explicit all-users confirmation required without other audience selectors")
    return {"kind":kind,"recipient":recipient,"pc":pc,"rc":rc,"department":department}

def reviewer_refresh(db,user,args):
    db.expire_all()
    p=reviewer_grant(db,user)
    fresh=params(user,p,db)
    if any(fresh[k]!=args[k] for k in ("uid","nation","pc","rc","province_scope")):
        raise HTTPException(403,"Reviewer jurisdiction changed")
    fresh.update(review=True,private_mode=False,qa_auto=False,qa_auto_active=False,system_active=False)
    return fresh

def eligible_assignment_users(db,q,offset):
    """Page the actual eligible registered users, not the pre-filtered accounts."""
    import re
    rows=db.query(User,AccessGrant).join(AccessGrant,AccessGrant.user_id==User.id).filter(AccessGrant.status=="Active")
    value=q.strip()
    if value:
        match=User.full_name.icontains(value,autoescape=True)|User.email.icontains(value,autoescape=True)
        account_id=re.fullmatch(r"(?:account(?:\s+id)?\s*[:#]?\s*|#)?([0-9]{1,10})",value,re.I)
        if account_id and 0<int(account_id[1])<=2147483647:
            match=match|(User.id==int(account_id[1]))
        rows=rows.filter(match)
    recipients=[];eligible_seen=0
    for account,access in rows.order_by(User.id).yield_per(200):
        # Match profile()/has() and the existing assignment preview exactly.
        # Malformed, missing or non-boolean permissions are never elevated.
        try:permissions=json.loads(access.permissions_json)
        except (TypeError,ValueError):continue
        if not isinstance(permissions,dict) or permissions.get("view_intelligence") is not True:continue
        eligible_seen+=1
        if eligible_seen<=offset:continue
        pc,rc=profile_region_codes(access.province,access.regency_city)
        recipients.append({"id":account.id,"name":account.full_name or account.email,"email":account.email,
            "province_code":pc,"regency_city_code":rc,"geographic_scope":access.geographic_scope})
        if len(recipients)==51:break
    return recipients[:50],len(recipients)>50


@router.get("/reviewer/assignment-audiences")
def assignment_audiences(q:str=Query("",max_length=200),offset:int=Query(0,ge=0,le=100000),identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    _,args=identity
    # Reviewer authorization and assignment eligibility remain unchanged.
    recipients,more=eligible_assignment_users(db,q,offset)
    return private_json({"users":recipients,"has_more":more,"next_offset":offset+len(recipients),
      "regions":[{"code":code,"name":row.get("name","")} for code,row in PROVINCE_BY_CODE.items()],
      "districts":[{"code":code,"name":row.get("name",""),"province_code":str(row.get("province_code",""))} for code,row in REGENCY_BY_CODE.items()],
      "assignment_schema_ready":args["assignment_schema_ready"],"department_ready":args["department_schema_ready"],
      "departments":department_directory(db) if args["department_schema_ready"] else []})

@router.get("/reviewer/documents/{version_id}/access-history")
def reviewer_access_history(version_id:str,q:str=Query("",max_length=200),event_type:str=Query("ALL"),offset:int=Query(0,ge=0,le=100000),identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    args=reviewer_refresh(db,user,args)
    doc=assignment_document(db,args,version_id)
    if event_type not in ("ALL","GRANTED","REVOKED","POLICY","REVIEW","UPLOAD"):
        raise HTTPException(422,"Invalid history event type")
    # Lifecycle entries are available even before the assignment migration.
    # Individual permission events use the original assignment rows, which
    # contain the full reason and actor; audit IDs are not counted twice.
    events="""SELECT 'audit:'||ae.id AS event_id,ae.created_at AS occurred_at,
      CASE WHEN ae.action='ACCESS_POLICY_UPDATED' THEN 'POLICY'
           WHEN ae.action IN ('UPLOADED_PRIVATE','UPLOADED_PENDING_REVIEW') THEN 'UPLOAD'
           ELSE 'REVIEW' END AS event_type,
      ae.action,ae.actor_user_id AS actor_id,ae.note AS reason,
      NULL::varchar AS audience_kind,NULL::integer AS recipient_user_id,
      ''::varchar AS province_code,''::varchar AS district_code,NULL::varchar AS department_id,
      NULL::varchar AS assignment_id
      FROM public.dania_knowledge_audit_events ae WHERE ae.version_id=:vid
      AND ae.action IN ('UPLOADED_PRIVATE','UPLOADED_PENDING_REVIEW','APPROVE','REJECT','WITHDRAW','SUPERSEDED_BY_REVIEW','ACCESS_POLICY_UPDATED','PDF_REPROCESSED')"""
    if args["assignment_schema_ready"]:
        department="da.department_id" if args["department_schema_ready"] else "NULL::varchar"
        events+=""" UNION ALL SELECT 'grant:'||da.id,da.granted_at,'GRANTED','ACCESS_GRANTED',da.granted_by,da.grant_reason,
          da.audience_kind,da.recipient_user_id,da.region_province_code,da.region_regency_code,"""+department+""",da.id
          FROM public.dania_knowledge_assignments da WHERE da.version_id=:vid
          UNION ALL SELECT 'revoke:'||da.id,da.revoked_at,'REVOKED','ACCESS_REVOKED',da.revoked_by,da.revoke_reason,
          da.audience_kind,da.recipient_user_id,da.region_province_code,da.region_regency_code,"""+department+""",da.id
          FROM public.dania_knowledge_assignments da WHERE da.version_id=:vid AND da.revoked_at IS NOT NULL"""
    department_name="dd.name" if args["department_schema_ready"] else "NULL::varchar"
    department_join=" LEFT JOIN public.dania_knowledge_departments dd ON dd.id=ev.department_id" if args["department_schema_ready"] else ""
    query="""WITH events AS ("""+events+"""), named AS (
      SELECT ev.*,COALESCE(NULLIF(actor.full_name,''),actor.email) AS actor_name,
      COALESCE(NULLIF(recipient.full_name,''),recipient.email) AS recipient_name,"""+department_name+""" AS department_name
      FROM events ev LEFT JOIN public.users actor ON actor.id=ev.actor_id
      LEFT JOIN public.users recipient ON recipient.id=ev.recipient_user_id"""+department_join+"""
    ) SELECT * FROM named WHERE (:kind='ALL' OR event_type=:kind)
      AND (:q='' OR strpos(lower(concat_ws(' ',action,event_type,reason,actor_id,actor_name,recipient_user_id,recipient_name,department_name,audience_kind,province_code,district_code,department_id)),lower(:q))>0)
      ORDER BY occurred_at DESC,event_id DESC LIMIT 51 OFFSET :offset"""
    rows=db.execute(text(query),{"vid":version_id,"kind":event_type,"q":q.strip(),"offset":offset}).mappings().all()
    result=[]
    for record in rows[:50]:
        item=dict(record)
        item["province_name"]=PROVINCE_BY_CODE.get(item["province_code"],{}).get("name","")
        item["district_name"]=REGENCY_BY_CODE.get(item["district_code"],{}).get("name","")
        result.append(item)
    return private_json({"version_id":version_id,"events":result,"offset":offset,"has_more":len(rows)>50,
       "assignment_history_ready":args["assignment_schema_ready"],"names_are_current":True})

@router.get("/reviewer/documents/{version_id}/assignments")
def reviewer_assignments(version_id:str,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    _,args=identity;assignment_required(args)
    doc=assignment_document(db,args,version_id)
    department_col="department_id" if args["department_schema_ready"] else "NULL::varchar AS department_id"
    rows=db.execute(text("""SELECT id,version_id,audience_kind,recipient_user_id,region_province_code,region_regency_code,
      """+department_col+""",granted_by,grant_reason,granted_at,revoked_at,revoked_by,revoke_reason
      FROM public.dania_knowledge_assignments WHERE version_id=:vid ORDER BY granted_at DESC,id DESC LIMIT 501"""),{"vid":version_id}).mappings().all()
    return private_json({"document":dict(doc),"assignments":[dict(r) for r in rows[:500]],"truncated":len(rows)>500})

@router.post("/reviewer/documents/{version_id}/assignments/preview")
def reviewer_assignment_preview(version_id:str,body:dict,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    assignment_required(args)
    args=reviewer_refresh(db,user,args)
    doc=assignment_document(db,args,version_id)
    if not doc["eligible"]:raise HTTPException(409,"Only currently applicable documents with verified human approval may be distributed")
    assignment_reason(body);audience=assignment_audience(db,body)
    return private_json(assignment_preview_result(db,args,version_id,[audience],audience["kind"]))

def assignment_preview_result(db,args,version_id,audiences,kind,*,replace_policy=False):
    # Use the ordinary permission predicate against a batch of current
    # directory attributes. The preview never creates grants or changes data.
    if not private_mode() or qa_requested():
        raise HTTPException(409,"Effective-access preview requires private document mode")
    args=dict(args,private_mode=True)
    profiles=[]
    # Match the shared profile() permission semantics without N+1 queries.
    for account,access in db.query(User,AccessGrant).join(AccessGrant,AccessGrant.user_id==User.id).filter(AccessGrant.status=="Active").order_by(User.id).yield_per(500):
        try:permissions=json.loads(access.permissions_json)
        except (ValueError,TypeError):continue
        if not isinstance(permissions,dict) or permissions.get("view_intelligence") is not True:continue
        pc,rc=profile_region_codes(access.province,access.regency_city)
        profiles.append({"uid":account.id,"name":account.full_name or account.email,"nation":access.geographic_scope=="Nationwide","pc":pc or "","rc":rc or ""})
    # Reuse the actual SQL access policy, substituting only trusted static
    # candidate-column references for the caller's identity bind parameters.
    import re
    existing=re.sub(r":(uid|nation|pc|rc)\b",lambda m:"candidate."+m.group(1),governance.document_access(args))
    # Only static predicates and server-generated integer parameter suffixes.
    # Every actual account is evaluated once, including overlapping audiences.
    predicates=[];bindings={}
    for i,audience in enumerate(audiences):
        predicate={
          "USER":"candidate.uid=:recipient",
          "REGION":"NOT candidate.nation AND candidate.pc<>'' AND candidate.pc=:region_pc AND (:region_rc='' OR (candidate.rc<>'' AND candidate.rc=:region_rc))",
          "ALL_USERS":"TRUE",
          "DEPARTMENT":"""EXISTS (SELECT 1 FROM public.dania_knowledge_department_memberships dm
              JOIN public.dania_knowledge_departments dd ON dd.id=dm.department_id
              WHERE dm.department_id=:department AND dm.user_id=candidate.uid AND dm.revoked_at IS NULL)"""
        }[audience["kind"]]
        predicates.append("("+re.sub(r":(recipient|region_pc|region_rc|department)\b",lambda m:":"+m.group(1)+str(i),predicate)+")")
        bindings.update({"recipient"+str(i):audience["recipient"],"region_pc"+str(i):audience["pc"],"region_rc"+str(i):audience["rc"],"department"+str(i):audience["department"]})
    proposed=" OR ".join(predicates) or "FALSE"
    if replace_policy:
        # In replacement mode the requested grants are the entire future
        # policy. The owner is not a grant and cannot be removed.
        owner=re.sub(r":uid\b","candidate.uid",governance.owner_access(args))
        proposed="("+owner+" OR ("+proposed+"))"
    query="""WITH evaluation AS (
      SELECT candidate.uid,candidate.name,("""+existing+""") AS already_has_access,
      ("""+proposed+""") AS matches_audience"""+JOIN+"""
      CROSS JOIN jsonb_to_recordset(CAST(:profiles AS jsonb)) AS candidate(uid integer,name text,nation boolean,pc text,rc text)
      WHERE v.id=:vid
    ), counts AS (
      SELECT count(*) FILTER (WHERE already_has_access) AS current_access_count,
        count(*) FILTER (WHERE matches_audience) AS audience_count,
        count(*) FILTER (WHERE matches_audience AND already_has_access) AS already_authorized_count,
        count(*) FILTER (WHERE matches_audience AND NOT already_has_access) AS new_access_count,
        count(*) FILTER (WHERE """+("matches_audience" if replace_policy else "already_has_access OR matches_audience")+""") AS resulting_access_count,
        count(*) FILTER (WHERE already_has_access AND NOT matches_audience) AS removed_access_count
      FROM evaluation
    )
    SELECT counts.*,COALESCE((SELECT jsonb_agg(to_jsonb(sample) ORDER BY sample.uid) FROM
      (SELECT uid AS user_id,uid,name,already_has_access,matches_audience AS will_have_access FROM evaluation WHERE """+("matches_audience OR already_has_access" if replace_policy else "matches_audience")+"""
       ORDER BY """+("(already_has_access=matches_audience),uid" if replace_policy else "uid")+""" LIMIT 50) sample),'[]'::jsonb) AS recipients FROM counts"""
    row=db.execute(text(query),dict(args,profiles=json.dumps(profiles),vid=version_id,**bindings)).mappings().one()
    result=dict(row)
    for recipient in result["recipients"]:recipient.pop("uid",None)
    if replace_policy:
        result["recipients_truncated"]=result["resulting_access_count"]+result["removed_access_count"]>50
    else:
        # Preserve the existing additive preview contract.
        result.pop("removed_access_count",None)
        for recipient in result["recipients"]:recipient.pop("will_have_access",None)
        result["recipients_truncated"]=result["audience_count"]>50
    result.update(version_id=version_id,audience_kind=kind,snapshot_only=True)
    return result

@router.post("/reviewer/documents/{version_id}/assignments",status_code=201)
def reviewer_assign(version_id:str,body:dict,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    try:
        assignment_required(args)
        doc=assignment_document(db,args,version_id,lock=True)
        args=reviewer_refresh(db,user,args);assignment_required(args)
        doc=assignment_document(db,args,version_id)
        if not doc["eligible"]:raise HTTPException(409,"Only currently applicable documents with verified human approval may be distributed")
        reason=assignment_reason(body);audience=assignment_audience(db,body)
        result=insert_assignment(db,args,user,doc,version_id,reason,audience)
        db.commit();return JSONResponse(jsonable_encoder(result),status_code=201,headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})
    except HTTPException:
        db.rollback();raise
    except SQLAlchemyError:
        db.rollback();raise HTTPException(503,"Document assignment could not be confirmed")

def insert_assignment(db,args,user,doc,version_id,reason,audience):
    aid=str(uuid.uuid4())
    department_col=",department_id" if args["department_schema_ready"] else ""
    department_val=",:department" if args["department_schema_ready"] else ""
    row=db.execute(text("""INSERT INTO public.dania_knowledge_assignments
      (id,version_id,audience_kind,recipient_user_id,region_province_code,region_regency_code,granted_by,grant_reason"""+department_col+""")
      VALUES (:aid,:vid,:kind,:recipient,:pc,:rc,:uid,:reason"""+department_val+""") ON CONFLICT DO NOTHING
      RETURNING id,version_id,audience_kind,recipient_user_id,region_province_code,region_regency_code,granted_by,grant_reason,granted_at"""+department_col),
      dict(audience,aid=aid,vid=version_id,uid=user.id,reason=reason)).mappings().first()
    if not row:raise HTTPException(409,"An active assignment already exists for this audience")
    governance.audit(db,doc["id"],version_id,user.id,"ACCESS_GRANTED",aid)
    return dict(row)

def combined_audiences(db,body):
    reason=assignment_reason(body)
    raw=body.get("audiences")
    if not isinstance(raw,list) or not 1<=len(raw)<=50 or any(not isinstance(x,dict) for x in raw):
        raise HTTPException(422,"Select 1–50 assignment audiences")
    audiences=[assignment_audience(db,item) for item in raw]
    if len({tuple(a.values()) for a in audiences})!=len(audiences):
        raise HTTPException(422,"Duplicate assignment audiences")
    if any(a["kind"]=="ALL_USERS" for a in audiences) and len(audiences)>1:
        raise HTTPException(422,"All authorized users must be assigned separately")
    return reason,audiences

@router.post("/reviewer/documents/{version_id}/assignments/batch/preview")
def reviewer_combined_preview(version_id:str,body:dict,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    assignment_required(args)
    args=reviewer_refresh(db,user,args);assignment_required(args)
    doc=assignment_document(db,args,version_id)
    if not doc["eligible"]:raise HTTPException(409,"Only currently applicable documents with verified human approval may be distributed")
    _,audiences=combined_audiences(db,body)
    return private_json(assignment_preview_result(db,args,version_id,audiences,"BATCH"))

@router.post("/reviewer/documents/{version_id}/assignments/batch",status_code=201)
def reviewer_combined_assign(version_id:str,body:dict,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    try:
        assignment_required(args)
        assignment_document(db,args,version_id,lock=True)
        args=reviewer_refresh(db,user,args);assignment_required(args)
        doc=assignment_document(db,args,version_id)
        if not doc["eligible"]:raise HTTPException(409,"Only currently applicable documents with verified human approval may be distributed")
        reason,audiences=combined_audiences(db,body)
        results=[insert_assignment(db,args,user,doc,version_id,reason,audience) for audience in audiences]
        db.commit()
        return JSONResponse(jsonable_encoder({"assignments":results}),status_code=201,headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})
    except HTTPException:
        db.rollback();raise
    except SQLAlchemyError:
        db.rollback();raise HTTPException(503,"Combined assignments could not be confirmed")

# The active grant IDs form an optimistic revision token. Every existing
# grant/revoke writer locks the same document/version rows before writing.
# No new table or startup DDL is needed for a replacement policy.
def policy_active(db,args,version_id):
    department_col="department_id" if args["department_schema_ready"] else "NULL::varchar AS department_id"
    rows=db.execute(text("""SELECT id,audience_kind,recipient_user_id,region_province_code,region_regency_code,
      """+department_col+""",granted_by,grant_reason,granted_at
      FROM public.dania_knowledge_assignments WHERE version_id=:vid AND revoked_at IS NULL ORDER BY id LIMIT 501"""),
      {"vid":version_id}).mappings().all()
    if len(rows)>500:raise HTTPException(409,"Too many active assignments for policy editing; use individual revocation first")
    result=[dict(r) for r in rows]
    ids={r["recipient_user_id"] for r in result if r["recipient_user_id"] is not None}
    names={u.id:u.full_name or u.email for u in db.query(User).filter(User.id.in_(ids)).all()} if ids else {}
    for r in result:
        if r["audience_kind"]=="USER":r["recipient_name"]=names.get(r["recipient_user_id"])
    return result

def policy_revision(version_id,active):
    return hashlib.sha256(json.dumps([version_id,sorted(str(x["id"]) for x in active)],separators=(",",":")).encode()).hexdigest()

def policy_key(a):
    return (a["kind"],a["recipient"],a["pc"],a["rc"],a["department"])

def policy_row_key(a):
    return (a["audience_kind"],a["recipient_user_id"],a["region_province_code"] or "",a["region_regency_code"] or "",a["department_id"])

def policy_payload(db,args,version_id,doc,body,active):
    if not private_mode() or qa_requested():
        raise HTTPException(409,"Permission editing requires private document mode")
    revision=policy_revision(version_id,active)
    if body.get("expected_revision")!=revision:
        raise HTTPException(409,"Document permissions changed. Reload before editing.")
    reason=assignment_reason(body)
    raw=body.get("audiences")
    if not isinstance(raw,list) or len(raw)>50 or any(not isinstance(x,dict) for x in raw):
        raise HTTPException(422,"Select 0–50 audiences; empty means private")
    if raw and not doc["eligible"]:
        raise HTTPException(409,"Only currently applicable documents with verified human approval may be distributed")
    audiences=[assignment_audience(db,item) for item in raw]
    keys=[policy_key(a) for a in audiences]
    if len(set(keys))!=len(keys):
        raise HTTPException(422,"Duplicate assignment audiences")
    if any(a["kind"]=="ALL_USERS" for a in audiences) and len(audiences)>1:
        raise HTTPException(422,"Organization-wide access must be selected alone")
    existing={policy_row_key(a):a for a in active}
    additions=[a for a in audiences if policy_key(a) not in existing]
    removals=[a for a in active if policy_row_key(a) not in set(keys)]
    return reason,audiences,additions,removals

@router.get("/reviewer/documents/{version_id}/assignments/effective")
def reviewer_effective_access(version_id:str,q:str=Query("",max_length=200),offset:int=Query(0,ge=0,le=100000),identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    args=reviewer_refresh(db,user,args);assignment_required(args)
    doc=assignment_document(db,args,version_id)
    if not private_mode() or qa_requested():
        raise HTTPException(409,"Effective access requires private document mode")
    args=dict(args,private_mode=True)
    # Same active-officer directory and identity attributes as assignment
    # preview. Review authority alone is not an ordinary access path.
    profiles=[]
    for account,access in db.query(User,AccessGrant).join(AccessGrant,AccessGrant.user_id==User.id).filter(AccessGrant.status=="Active").order_by(User.id).yield_per(500):
        try:permissions=json.loads(access.permissions_json)
        except (ValueError,TypeError):continue
        if not isinstance(permissions,dict) or permissions.get("view_intelligence") is not True:continue
        pc,rc=profile_region_codes(access.province,access.regency_city)
        profiles.append({"uid":account.id,"name":account.full_name or account.email,"nation":access.geographic_scope=="Nationwide","pc":pc or "","rc":rc or ""})
    import re
    def candidate(sql):
        return re.sub(r":(uid|nation|pc|rc)\b",lambda m:"candidate."+m.group(1),sql)
    flags=[("owner",governance.owner_access(args)),("individual",governance.assigned_access(args,"USER")),
      ("region",governance.assigned_access(args,"REGION")),("department",governance.assigned_access(args,"DEPARTMENT")),
      ("organization",governance.assigned_access(args,"ALL_USERS"))]
    fields=",".join("("+candidate(sql)+") AS "+label for label,sql in flags)
    # Keep visibility distinct from AI eligibility for pending or expired
    # owner documents; match the existing retrieval policy for each account.
    draft_args=dict(args,owner_draft_chat=True)
    ai=candidate(governance.chat_eligible(draft_args))
    query="""WITH evaluation AS (
      SELECT candidate.uid AS user_id,candidate.name,candidate.pc,candidate.rc,candidate.nation,"""+fields+""",
      ("""+ai+""") AS ai_eligible"""+JOIN+"""
      CROSS JOIN jsonb_to_recordset(CAST(:profiles AS jsonb)) AS candidate(uid integer,name text,nation boolean,pc text,rc text)
      WHERE v.id=:vid AND ("""+candidate(governance.document_access(args))+""")
    ), filtered AS (
      SELECT * FROM evaluation WHERE :q='' OR strpos(lower(concat_ws(' ',name,user_id)),lower(:q))>0
    )
    SELECT (SELECT count(*) FROM evaluation) AS total,
      (SELECT count(*) FROM filtered) AS matching,
      COALESCE((SELECT jsonb_agg(to_jsonb(sample) ORDER BY sample.user_id) FROM
        (SELECT * FROM filtered ORDER BY user_id LIMIT 50 OFFSET :offset) sample),'[]'::jsonb) AS accounts"""
    result=dict(db.execute(text(query),dict(args,profiles=json.dumps(profiles),vid=version_id,q=q.strip(),offset=offset)).mappings().one())
    labels={"owner":"OWNER","individual":"USER","region":"REGION","department":"DEPARTMENT","organization":"ALL_USERS"}
    for row in result["accounts"]:
        row["access_paths"]=[value for field,value in labels.items() if row.pop(field,False)]
        row["province_name"]=PROVINCE_BY_CODE.get(row.pop("pc",""),{}).get("name","")
        row["district_name"]=REGENCY_BY_CODE.get(row.pop("rc",""),{}).get("name","")
    result.update(version_id=version_id,eligible=bool(doc["eligible"]),has_more=offset+50<result["matching"],offset=offset,snapshot_only=True)
    return private_json(result)

@router.get("/reviewer/documents/{version_id}/assignments/policy")
def reviewer_policy(version_id:str,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    args=reviewer_refresh(db,user,args);assignment_required(args)
    doc=assignment_document(db,args,version_id)
    active=policy_active(db,args,version_id)
    return private_json({"document":dict(doc),"active":active,"revision":policy_revision(version_id,active)})

@router.post("/reviewer/documents/{version_id}/assignments/policy/preview")
def reviewer_policy_preview(version_id:str,body:dict,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    args=reviewer_refresh(db,user,args);assignment_required(args)
    doc=assignment_document(db,args,version_id)
    active=policy_active(db,args,version_id)
    _,audiences,additions,removals=policy_payload(db,args,version_id,doc,body,active)
    result=assignment_preview_result(db,args,version_id,audiences,"POLICY",replace_policy=True)
    result.update(revision=policy_revision(version_id,active),additions_count=len(additions),removals_count=len(removals))
    return private_json(result)

@router.post("/reviewer/documents/{version_id}/assignments/policy")
def reviewer_policy_update(version_id:str,body:dict,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    try:
        assignment_required(args)
        assignment_document(db,args,version_id,lock=True)
        args=reviewer_refresh(db,user,args);assignment_required(args)
        doc=assignment_document(db,args,version_id)
        active=policy_active(db,args,version_id)
        reason,audiences,additions,removals=policy_payload(db,args,version_id,doc,body,active)
        for record in removals:
            changed=db.execute(text("""UPDATE public.dania_knowledge_assignments
              SET revoked_at=now(),revoked_by=:uid,revoke_reason=:reason
              WHERE id=:aid AND version_id=:vid AND revoked_at IS NULL"""),
              {"uid":user.id,"reason":reason,"aid":record["id"],"vid":version_id})
            if changed.rowcount!=1:raise HTTPException(409,"Document permissions changed. Reload before editing.")
            governance.audit(db,doc["id"],version_id,user.id,"ACCESS_REVOKED",record["id"])
        for audience in additions:
            insert_assignment(db,args,user,doc,version_id,reason,audience)
        final=policy_active(db,args,version_id)
        if additions or removals:
            # Explicit transaction summary for future policy updates. Full
            # reasons remain in each grant/revoke record; no guessed grouping
            # or duplicated user reasons in this bounded audit note.
            governance.audit(db,doc["id"],version_id,user.id,"ACCESS_POLICY_UPDATED",
                "Added "+str(len(additions))+" assignment(s); revoked "+str(len(removals))+" assignment(s).")
        result={"active":final,"revision":policy_revision(version_id,final),"additions_count":len(additions),"removals_count":len(removals)}
        db.commit()
        return private_json(result)
    except HTTPException:
        db.rollback();raise
    except SQLAlchemyError:
        db.rollback();raise HTTPException(503,"Document permission update could not be confirmed")

@router.post("/reviewer/documents/{version_id}/assignments/{assignment_id}/revoke")
def reviewer_revoke(version_id:str,assignment_id:str,body:dict,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    try:
        assignment_required(args)
        doc=assignment_document(db,args,version_id,lock=True)
        args=reviewer_refresh(db,user,args);assignment_required(args)
        reason=assignment_reason(body)
        row=db.execute(text("""UPDATE public.dania_knowledge_assignments SET revoked_at=now(),revoked_by=:uid,revoke_reason=:reason
          WHERE id=:aid AND version_id=:vid AND revoked_at IS NULL
          RETURNING id,version_id,revoked_at,revoked_by,revoke_reason"""),
          {"aid":assignment_id,"vid":version_id,"uid":user.id,"reason":reason}).mappings().first()
        if not row:raise HTTPException(404,"Active assignment unavailable")
        governance.audit(db,doc["id"],version_id,user.id,"ACCESS_REVOKED",assignment_id)
        result=dict(row);db.commit();return private_json(result)
    except HTTPException:
        db.rollback();raise
    except SQLAlchemyError:
        db.rollback();raise HTTPException(503,"Document revocation could not be confirmed")

@router.post("/reviewer/documents/{version_id}/reject")
def reviewer_reject(version_id:str,body:dict,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    try:
        doc=assignment_document(db,args,version_id,lock=True)
        args=reviewer_refresh(db,user,args)
        reason=assignment_reason(body)
        legacy_auto=doc["review_status"]=="APPROVED" and db.execute(text("SELECT reviewed_by IS NULL FROM public.dania_knowledge_versions WHERE id=:vid"),{"vid":version_id}).scalar()
        if doc["review_status"]!="PENDING_REVIEW" and not legacy_auto:raise HTTPException(409,"Only pending documents can be rejected")
        # Rejecting (including restricted uploads) does not confer AI consent.
        db.execute(text("""UPDATE public.dania_knowledge_versions SET review_status='REJECTED',
          ai_processing_allowed=false,reviewed_by=:uid,reviewed_at=now(),review_note=:reason
          WHERE id=:vid"""),{"uid":user.id,"vid":version_id,"reason":reason})
        governance.audit(db,doc["id"],version_id,user.id,"REJECT",reason)
        db.commit();return private_json({"version_id":version_id,"review_status":"REJECTED","ai_processing_allowed":False})
    except HTTPException:
        db.rollback();raise
    except SQLAlchemyError:
        db.rollback();raise HTTPException(503,"Document rejection could not be confirmed")


# Department membership is an authoritative DANIA-only administrative attribute.
# Review authority alone is insufficient to create departments or change membership.
def department_admin(db,user,args):
    args=reviewer_refresh(db,user,args)
    p=profile(db,user)
    if not has(p,"manage_users") or not has(p,"administration"):
        raise HTTPException(403,"Department directory administration requires authorized user administration")
    if not args["department_schema_ready"]:
        raise HTTPException(503,"DANIA department database update required")
    return args

def department_directory(db):
    return [dict(row) for row in db.execute(text("""SELECT id,code,name,created_by,created_at
      FROM public.dania_knowledge_departments ORDER BY name,id LIMIT 1000""")).mappings().all()]

def department_record(db,did,lock=False):
    row=db.execute(text("SELECT id FROM public.dania_knowledge_departments WHERE id=:did"+(" FOR UPDATE" if lock else "")),{"did":did}).first()
    if not row:raise HTTPException(404,"Department unavailable")

@router.get("/reviewer/departments")
def reviewer_departments(identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    if not args["department_schema_ready"]:raise HTTPException(503,"DANIA department database update required")
    p=profile(db,user)
    return private_json({"departments":department_directory(db),"can_manage":has(p,"manage_users") and has(p,"administration")})

@router.post("/reviewer/departments",status_code=201)
def create_department(body:dict,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    try:
        department_admin(db,user,args)
        code=body.get("code");name=body.get("name");reason=assignment_reason(body)
        if not isinstance(code,str) or not isinstance(name,str) or not 1<=len(code.strip())<=64 or not 1<=len(name.strip())<=200:
            raise HTTPException(422,"Department code and name required")
        row=db.execute(text("""INSERT INTO public.dania_knowledge_departments
          (id,code,name,created_by,creation_reason) VALUES (:id,:code,:name,:uid,:reason)
          ON CONFLICT DO NOTHING RETURNING id,code,name,created_by,created_at"""),
          {"id":str(uuid.uuid4()),"code":code.strip().upper(),"name":name.strip(),"uid":user.id,"reason":reason}).mappings().first()
        if not row:raise HTTPException(409,"Department code already exists")
        result=dict(row);db.commit()
        return JSONResponse(jsonable_encoder(result),status_code=201,headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})
    except HTTPException:
        db.rollback();raise
    except SQLAlchemyError:
        db.rollback();raise HTTPException(503,"Department creation could not be confirmed")

@router.get("/reviewer/departments/{department_id}/memberships")
def department_memberships(department_id:str,offset:int=Query(0,ge=0,le=100000),identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    department_admin(db,user,args);department_record(db,department_id)
    rows=db.execute(text("""SELECT id,department_id,user_id,granted_by,grant_reason,granted_at,revoked_at,revoked_by,revoke_reason
      FROM public.dania_knowledge_department_memberships WHERE department_id=:did
      ORDER BY granted_at DESC,id DESC LIMIT 51 OFFSET :offset"""),{"did":department_id,"offset":offset}).mappings().all()
    return private_json({"memberships":[dict(row) for row in rows[:50]],"has_more":len(rows)>50})

@router.post("/reviewer/departments/{department_id}/memberships",status_code=201)
def grant_department_membership(department_id:str,body:dict,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    try:
        department_admin(db,user,args);department_record(db,department_id,True)
        department_admin(db,user,args)
        uid=body.get("user_id");reason=assignment_reason(body)
        account=db.get(User,uid) if type(uid) is int and uid>0 else None
        if not account or not has(profile(db,account),"view_intelligence"):
            raise HTTPException(422,"Select an active authorized officer")
        row=db.execute(text("""INSERT INTO public.dania_knowledge_department_memberships
          (id,department_id,user_id,granted_by,grant_reason) VALUES (:id,:did,:uid,:actor,:reason)
          ON CONFLICT DO NOTHING RETURNING id,department_id,user_id,granted_by,grant_reason,granted_at"""),
          {"id":str(uuid.uuid4()),"did":department_id,"uid":uid,"actor":user.id,"reason":reason}).mappings().first()
        if not row:raise HTTPException(409,"Active department membership already exists")
        result=dict(row);db.commit()
        return JSONResponse(jsonable_encoder(result),status_code=201,headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})
    except HTTPException:
        db.rollback();raise
    except SQLAlchemyError:
        db.rollback();raise HTTPException(503,"Department membership could not be confirmed")

@router.post("/reviewer/departments/{department_id}/memberships/{membership_id}/revoke")
def revoke_department_membership(department_id:str,membership_id:str,body:dict,identity=Depends(reviewer_access),db:Session=Depends(get_db)):
    user,args=identity
    try:
        department_admin(db,user,args);department_record(db,department_id,True)
        department_admin(db,user,args);reason=assignment_reason(body)
        row=db.execute(text("""UPDATE public.dania_knowledge_department_memberships
          SET revoked_at=now(),revoked_by=:actor,revoke_reason=:reason
          WHERE id=:id AND department_id=:did AND revoked_at IS NULL
          RETURNING id,department_id,user_id,revoked_by,revoked_at,revoke_reason"""),
          {"id":membership_id,"did":department_id,"actor":user.id,"reason":reason}).mappings().first()
        if not row:raise HTTPException(404,"Active membership unavailable")
        result=dict(row);db.commit();return private_json(result)
    except HTTPException:
        db.rollback();raise
    except SQLAlchemyError:
        db.rollback();raise HTTPException(503,"Department membership revocation could not be confirmed")
