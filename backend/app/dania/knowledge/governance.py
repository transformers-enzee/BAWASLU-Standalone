"""DANIA document governance; dedicated reviewer authorization and auditable approval."""
from datetime import datetime,date
from zoneinfo import ZoneInfo
import re
import uuid
from fastapi import HTTPException
from sqlalchemy import text
from . import private_processing

CLASSIFICATIONS={"PUBLIC_REFERENCE","INTERNAL","RESTRICTED"}
GEO="""(d.scope='NATIONAL' OR :nation OR
 (d.scope='PROVINCE' AND :pc<>'' AND d.province_code=:pc) OR
 (d.scope='REGENCY_CITY' AND :pc<>'' AND d.province_code=:pc AND
 (:province_scope OR (:rc<>'' AND d.regency_city_code=:rc))))"""
REVIEW_SCOPE="""(:review AND (:nation OR
 (d.scope<>'NATIONAL' AND :pc<>'' AND d.province_code=:pc AND
 (:province_scope OR (d.scope='REGENCY_CITY' AND :rc<>'' AND d.regency_city_code=:rc)))))"""
OWNER="(d.uploaded_by=:uid AND v.uploaded_by=:uid)"
VISIBLE=GEO+" AND ("+OWNER+" OR "+REVIEW_SCOPE+")"
PROVENANCE="""((NOT :qa_auto AND v.approval_method='HUMAN' AND v.reviewed_by IS NOT NULL AND v.reviewed_by<>v.uploaded_by AND v.reviewed_at IS NOT NULL AND v.authority_rank IS NOT NULL)
 OR (:qa_auto AND :qa_auto_active AND v.approval_method='AUTO_QA' AND v.reviewed_by IS NULL AND v.processed_at IS NOT NULL
 AND v.content_sha256=ANY(CAST(:qa_hashes AS varchar[]))
 AND v.authority_rank IS NOT NULL AND v.validation_results->>'policy'='DANIA-QA-SYNTHETIC-V1'))"""
CURRENT="""v.review_status='APPROVED' AND v.ai_processing_allowed IS TRUE
 AND v.classification<>'RESTRICTED' AND """+PROVENANCE+"""
 AND (v.effective_date IS NULL OR v.effective_date<=:today)
 AND (v.expires_on IS NULL OR v.expires_on>=:today)"""

# Use the old human-review constraint on pre-191.5 databases. Never
# authorize an automatic decision without the new provenance schema.
LEGACY_PROVENANCE="(NOT :qa_auto AND v.reviewed_by IS NOT NULL AND v.reviewed_by<>v.uploaded_by AND v.reviewed_at IS NOT NULL AND v.authority_rank IS NOT NULL)"

SYSTEM_PROVENANCE="""(:system_active AND v.approval_method='SYSTEM_AUTO' AND v.reviewed_by IS NULL
 AND v.reviewed_at IS NULL AND v.processed_at IS NOT NULL AND v.authority_rank IS NULL
 AND v.validation_results->>'policy'=:system_policy
 AND v.validation_results->>'embedding_algorithm'='LOCAL_HASHED_LEXICAL_V1'
 AND v.validation_results->>'file_integrity'='PASS'
 AND v.validation_results->>'readability'='PASS'
 AND v.validation_results->>'storage_and_index'='PASS'
 AND EXISTS (SELECT 1 FROM public.dania_knowledge_chunks ec WHERE ec.version_id=v.id AND ec.embedding IS NOT NULL)
 AND NOT EXISTS (SELECT 1 FROM public.dania_knowledge_chunks ec WHERE ec.version_id=v.id AND ec.embedding IS NULL))"""

SELF_REVIEW_NOTE="Authorized reviewer self-approval via dedicated DANIA login."

def self_approval_ready(db):
    if db.bind.dialect.name!="postgresql":return False
    return bool(db.execute(text("""SELECT EXISTS (SELECT 1 FROM pg_constraint
      WHERE conrelid=to_regclass('public.dania_knowledge_versions')
      AND conname='dania_knowledge_review_provenance' AND convalidated
      AND strpos(pg_get_constraintdef(oid),:marker)>0)"""),{"marker":SELF_REVIEW_NOTE}).scalar())

def provenance(args):
    has_method=args.get("approval_schema_ready",False)
    base=PROVENANCE if has_method else LEGACY_PROVENANCE
    if has_method and args.get("system_active",False):
        base="("+base+" OR "+SYSTEM_PROVENANCE+")"
    if not args.get("self_approval_ready",False):return base
    own="(NOT :qa_auto AND v.reviewed_by IS NOT NULL AND v.reviewed_by=v.uploaded_by AND v.reviewed_at IS NOT NULL AND v.authority_rank IS NOT NULL AND v.review_note='"+SELF_REVIEW_NOTE+"'"
    if has_method:own+=" AND v.approval_method='HUMAN'"
    return "("+base+" OR "+own+"))"

def current(args):
    return CURRENT.replace(PROVENANCE,provenance(args))

def distribution_eligible(args):
    """A manual original-only approval may be distributed as a file, never as AI evidence."""
    if not args.get("screening_ready"):return current(args)
    original_only="""(v.review_status='APPROVED' AND v.ai_processing_allowed IS FALSE
      AND v.classification<>'RESTRICTED' AND """+provenance(args)+"""
      AND (v.effective_date IS NULL OR v.effective_date<=:today)
      AND (v.expires_on IS NULL OR v.expires_on>=:today)
      AND EXISTS (SELECT 1 FROM public.dania_knowledge_screening ds WHERE ds.version_id=v.id
        AND ds.content_sha256=v.content_sha256 AND ds.human_decision->>'manual_review'='true'
        AND ds.human_decision->>'original_verified'='true'))"""
    return "("+current(args)+" OR "+original_only+")"

def owner_draft(args):
    # Explicit personal analysis only; never an institutional approval or distribution grant.
    if not args.get("private_mode") or not args.get("screening_ready"):return "FALSE"
    return "(" + OWNER + """ AND (v.review_status='PENDING_REVIEW' OR
      (v.review_status='APPROVED' AND v.reviewed_by IS NULL))
      AND v.classification<>'RESTRICTED' AND v.pages=v.readable_pages
      AND EXISTS (SELECT 1 FROM public.dania_knowledge_chunks dc WHERE dc.version_id=v.id)
      AND EXISTS (SELECT 1 FROM public.dania_knowledge_screening ds WHERE ds.version_id=v.id
        AND ds.content_sha256=v.content_sha256 AND ds.status IN ('RELEVANT','UNCERTAIN','IRRELEVANT','ERROR')))"""

def chat_eligible(args):
    return "("+current(args)+" OR "+owner_draft(args)+")"

def assignment_schema_ready(db):
    if db.bind.dialect.name!="postgresql":return False
    return bool(db.execute(text("SELECT to_regclass('public.dania_knowledge_assignments') IS NOT NULL")).scalar())

def department_schema_ready(db):
    if not assignment_schema_ready(db):return False
    return bool(db.execute(text("""SELECT to_regclass('public.dania_knowledge_departments') IS NOT NULL
      AND to_regclass('public.dania_knowledge_department_memberships') IS NOT NULL
      AND EXISTS(SELECT 1 FROM information_schema.columns WHERE table_schema='public'
        AND table_name='dania_knowledge_assignments' AND column_name='department_id')""")).scalar())

def owner_access(args):
    # The original uploader retains ordinary access even after an authorized
    # account's jurisdiction changes. Legacy review mode is unchanged.
    return OWNER if args.get("private_mode") else GEO+" AND "+OWNER

def assigned_access(args,kind=None):
    # Fail closed before the optional app-owned schema exists. Reviewer
    # authority is deliberately not an ordinary reading/AI access grant.
    if not args.get("private_mode") or not args.get("assignment_schema_ready"):
        return "FALSE"
    if kind not in (None,"USER","REGION","DEPARTMENT","ALL_USERS"):
        raise ValueError("Invalid internal audience kind")
    if kind=="DEPARTMENT" and not args.get("department_schema_ready"):
        return "FALSE"
    kind_clause="" if kind is None else " AND da.audience_kind='"+kind+"'"
    department_clause=""
    if args.get("department_schema_ready"):
        department_clause=""" OR (da.audience_kind='DEPARTMENT' AND EXISTS (
          SELECT 1 FROM public.dania_knowledge_department_memberships dm
          JOIN public.dania_knowledge_departments dd ON dd.id=dm.department_id
          WHERE dm.department_id=da.department_id AND dm.user_id=:uid AND dm.revoked_at IS NULL))"""
    return "(" + distribution_eligible(args) + """ AND EXISTS (
      SELECT 1 FROM public.dania_knowledge_assignments da
      WHERE da.version_id=v.id AND da.revoked_at IS NULL"""+kind_clause+""" AND (
        (da.audience_kind='USER' AND da.recipient_user_id=:uid)
        OR (da.audience_kind='REGION' AND NOT :nation AND :pc<>'' AND da.region_province_code=:pc
          AND (da.region_regency_code='' OR (:rc<>'' AND da.region_regency_code=:rc)))
        OR da.audience_kind='ALL_USERS' """+department_clause+"""
      )))"""

def document_access(args):
    return "(" + owner_access(args) + " OR " + assigned_access(args) + ")"

def ordinary_visible(args):
    return document_access(args) if args.get("private_mode") else VISIBLE

def today():
    return datetime.now(ZoneInfo("Asia/Jakarta")).date()

def audit(db,did,vid,uid,action,note=""):
    db.execute(text("""INSERT INTO public.dania_knowledge_audit_events
      (id,document_id,version_id,actor_user_id,action,note)
      VALUES (:id,:did,:vid,:uid,:action,:note)"""),
      {"id":str(uuid.uuid4()),"did":did,"vid":vid,"uid":uid,"action":action,"note":note})

def revise_family(db,args,version_id):
    row=db.execute(text("""SELECT d.id,d.title,d.issuer,d.document_number,d.document_type,
      d.scope,d.province_code,d.regency_city_code,v.id AS previous_id,
      v.review_status,v.classification FROM public.dania_knowledge_documents d
      JOIN public.dania_knowledge_versions v ON v.document_id=d.id
      WHERE v.id=:previous AND d.uploaded_by=:uid AND """+GEO+" FOR UPDATE OF d"),
      dict(args,previous=version_id)).mappings().first()
    if not row:raise HTTPException(404,"Revision source unavailable")
    if row["review_status"] not in ("APPROVED","REJECTED","WITHDRAWN","SUPERSEDED"):
        raise HTTPException(409,"Finish review of the previous version first")
    active=db.execute(text("SELECT id FROM public.dania_knowledge_versions WHERE document_id=:did AND review_status='APPROVED'"),{"did":row["id"]}).scalar()
    if active and active!=version_id:raise HTTPException(409,"Start revision from the current approved version")
    return row

def review(db,args,vid,body,*,one_click=False,screening_review=None):
    # The one-click path is server-defined, never controlled by client fields.
    if args.get("private_mode") or args.get("qa_auto"):raise HTTPException(403,"Manual document approval is disabled in the private repository")
    if one_click:
        body={"decision":"APPROVE","note":"Independent one-click approval; default authority priority (not a verified legal ranking)."}
    decision=body.get("decision")
    if decision not in ("APPROVE","REJECT","WITHDRAW"):raise HTTPException(422,"Invalid review decision")
    note=body.get("note")
    if not isinstance(note,str) or not 1<=len(note.strip())<=1000:raise HTTPException(422,"Review reason required (1–1000 characters)")
    if not args["review"]:raise HTTPException(403,"Human validation permission required")
    row=db.execute(text("""SELECT d.id,d.document_type,d.uploaded_by AS owner,
     v.id AS version_id,v.uploaded_by,v.review_status,v.classification,v.effective_date,
     v.expires_on,v.supersedes_version_id,v.reviewed_by FROM public.dania_knowledge_documents d
     JOIN public.dania_knowledge_versions v ON v.document_id=d.id
     WHERE v.id=:vid AND """+GEO+" AND "+REVIEW_SCOPE+" FOR UPDATE OF d,v"),
     dict(args,vid=vid)).mappings().first()
    if not row:raise HTTPException(404,"Document unavailable for review")
    own=row["uploaded_by"]==args["uid"] or row["owner"]==args["uid"]
    if own:
        if not (one_click and args.get("dedicated_reviewer") and args["nation"]):
            raise HTTPException(403,"Dedicated authorized reviewer login required for own-document approval")
        if row["uploaded_by"]!=args["uid"] or row["owner"]!=args["uid"]:
            raise HTTPException(409,"Document ownership records are inconsistent")
        if not args.get("self_approval_ready"):
            raise HTTPException(503,"Reviewer self-approval policy database update is required")
        note=SELF_REVIEW_NOTE
    status=row["review_status"];did=row["id"]
    if args.get("dedicated_reviewer") and row["classification"]=="RESTRICTED":raise HTTPException(422,"Restricted documents are not eligible for AI approval")
    if decision=="WITHDRAW":
        if status not in ("APPROVED","SUPERSEDED"):raise HTTPException(409,"Only reviewed versions can be withdrawn")
        db.execute(text("UPDATE public.dania_knowledge_versions SET review_status='WITHDRAWN',ai_processing_allowed=false,review_note=:note WHERE id=:vid"),{"vid":vid,"note":note.strip()})
    elif status!="PENDING_REVIEW" and not (one_click and args.get("dedicated_reviewer") and status=="APPROVED" and row["reviewed_by"] is None):
        raise HTTPException(409,"Only pending versions can be approved or rejected")
    elif decision=="REJECT":
        db.execute(text("""UPDATE public.dania_knowledge_versions SET review_status='REJECTED',ai_processing_allowed=false,
         reviewed_by=:uid,reviewed_at=now(),review_note=:note WHERE id=:vid"""),{"vid":vid,"uid":args["uid"],"note":note.strip()})
    else:
        from . import screening
        indexed=screening.authorize(db,vid,did,args["uid"],screening_review if one_click else body.get("screening_review"),
                                    manual_allowed=bool(args.get("dedicated_reviewer")))
        rank=7 if one_click else body.get("authority_rank")
        consent=(row["classification"]!="RESTRICTED" and indexed is not False) if one_click else body.get("ai_processing_allowed")
        if type(rank) is not int or not 1<=rank<=7 or type(consent) is not bool:
            raise HTTPException(422,"Explicit reviewer-assigned authority rank and AI consent required")
        if row["classification"]=="RESTRICTED" and consent:
            raise HTTPException(422,"Restricted documents cannot be processed by AI")
        def day(key):
            value=body.get(key)
            if value in (None,""):return None
            if not isinstance(value,str):raise HTTPException(422,"Invalid applicability date")
            try:return date.fromisoformat(value)
            except ValueError:raise HTTPException(422,"Invalid applicability date")
        effective=day("effective_date") or row["effective_date"];expiry=row["expires_on"] if one_click else day("expires_on")
        if row["document_type"]=="REGULATION" and effective is None:
            raise HTTPException(422,"Verify and record the regulation effective date")
        if (effective and effective>today()) or (expiry and expiry<today()) or (expiry and effective and expiry<effective):
            raise HTTPException(422,"Approve only currently applicable versions; verify dates")
        old=db.execute(text("SELECT id FROM public.dania_knowledge_versions WHERE document_id=:did AND review_status='APPROVED' FOR UPDATE"),{"did":did}).scalar()
        if old and old!=row["supersedes_version_id"] and not (args.get("dedicated_reviewer") and old==vid and row["reviewed_by"] is None):
            raise HTTPException(409,"Current version changed; create a revision from the current version")
        if old and old!=vid:
            db.execute(text("UPDATE public.dania_knowledge_versions SET review_status='SUPERSEDED' WHERE id=:id"),{"id":old})
            audit(db,did,old,args["uid"],"SUPERSEDED_BY_REVIEW",vid)
        db.execute(text("""UPDATE public.dania_knowledge_versions SET review_status='APPROVED',
          authority_rank=:rank,ai_processing_allowed=:consent,reviewed_by=:uid,
          """+("approval_method='HUMAN',processed_at=now()," if args.get("approval_schema_ready") else "")+"""reviewed_at=now(),review_note=:note,effective_date=:effective,expires_on=:expiry WHERE id=:vid"""),
          {"vid":vid,"rank":rank,"consent":consent,"uid":args["uid"],"note":note.strip(),"effective":effective,"expiry":expiry})
    audit(db,did,vid,args["uid"],decision,note.strip())
    result={"version_id":vid,"review_status":{"APPROVE":"APPROVED","REJECT":"REJECTED","WITHDRAW":"WITHDRAWN"}[decision]}
    if one_click:
        recorded=db.execute(text("SELECT ai_processing_allowed,reviewed_by,reviewed_at FROM public.dania_knowledge_versions WHERE id=:vid"),{"vid":vid}).mappings().one()
        result.update(dict(recorded))
    return result

# Explicit library-level requests are distinct from failed topical searches.
LIBRARY_OVERVIEW=re.compile(
    r"^\s*(?:"
    r"(?:please\s+)?(?:summari[sz]e|give me an overview of|provide a summary of|list)\s+(?:all\s+)?(?:the\s+)?approved\s+(?:institutional\s+)?documents"
    r"|(?:tolong\s+)?(?:ringkas(?:kan)?|rangkum|buat ringkasan|daftar(?:kan)?)\s+(?:semua\s+|seluruh\s+)?dokumen\s+(?:institusional\s+)?yang\s+(?:telah\s+)?disetujui"
    r")\s*[.!?]?\s*$",re.I)

def is_library_overview(question):
    return bool(LIBRARY_OVERVIEW.fullmatch(question))

def has_eligible_documents(db,args):
    return bool(db.execute(text("SELECT EXISTS (SELECT 1 FROM public.dania_knowledge_documents d JOIN public.dania_knowledge_versions v ON v.document_id=d.id WHERE "+document_access(args)+" AND "+current(args)+")"),dict(args,today=today())).scalar())

def retrieval_scope(args,ids,historical):
    scope=document_access(args)+" AND "+current(args)
    if args.get("owner_draft_chat") and ids and not historical:
        scope=document_access(args)+" AND "+chat_eligible(args)
    if historical:
        if not ids:raise HTTPException(422,"Select specific versions for historical comparison")
        scope=owner_access(args)+""" AND v.review_status IN ('APPROVED','SUPERSEDED') AND
            v.ai_processing_allowed IS TRUE AND v.classification<>'RESTRICTED'
            AND """+provenance(args)
    return scope

def visual_originals(db,args,ids,historical=False):
    """Same version authorization predicate as passage retrieval; never expose bytes to clients."""
    if not ids:return []
    scope=retrieval_scope(args,ids,historical)
    return [dict(r) for r in db.execute(text("""SELECT v.id AS version_id,v.storage_path,v.file_size_bytes,
        v.content_sha256,v.content_bytes FROM public.dania_knowledge_documents d
        JOIN public.dania_knowledge_versions v ON v.document_id=d.id WHERE """+scope+
        " AND v.file_format='PDF' AND v.id=ANY(CAST(:ids AS varchar[]))"),
        dict(args,today=today(),ids=ids)).mappings().all()]

def retrieve(db,args,question,version_ids=None,historical=False,limit=16,*,verify_only=False):
    """Current consented passages by default. Explicit historical comparison only."""
    ids=version_ids or []
    tokens=list(dict.fromkeys(re.findall(r"[^\W_]{2,}",question.casefold())))
    stop={"apa","yang","dan","untuk","dari","dalam","tolong","jelaskan","bagaimana","the","and","what","how","for","with","from","summarize","summarise","explain","compare","document","documents","dokumen","please","about","can","you","approved","institutional","internal","disetujui","institusional","repository","depository","knowledge","all","semua","seluruh","give","overview","list","ringkas","rangkum"}
    terms=[x for x in tokens if x not in stop][:24]
    overview=not ids and not historical and is_library_overview(question)
    query="" if overview else " | ".join(terms)
    scope=retrieval_scope(args,ids,historical)
    args=dict(args,today=today(),query=query,ids=ids,lim=limit)
    if args.get("private_mode") and not ids:raise HTTPException(422,"Specify an authorized private document")
    if ids:
        eligible=db.execute(text("SELECT count(DISTINCT v.id) FROM public.dania_knowledge_documents d JOIN public.dania_knowledge_versions v ON v.document_id=d.id WHERE "+scope+" AND v.id=ANY(CAST(:ids AS varchar[]))"),args).scalar()
        if eligible!=len(ids):raise HTTPException(403,"One or more selected versions are unavailable for AI processing")
    if verify_only:
        if not ids:raise HTTPException(422,"Explicit versions required for permission verification")
        return []
    if not terms and not ids and not overview:return []
    query_sql="""SELECT v.id AS version_id,d.id AS document_id,d.title,d.issuer,d.document_number,
      d.document_type,d.scope,d.province_code,d.regency_city_code,v.filename,v.version_label,v.effective_date,
      v.expires_on,v.review_status,v.authority_rank,v.classification,v.file_format,v.pages,v.readable_pages,c.id AS chunk_id,c.page,c.sequence,
      (SELECT count(*) FROM public.dania_knowledge_chunks allc WHERE allc.version_id=v.id) AS version_chunk_count,
      c.locator_kind,c.section_label,c.text_content,
      CASE WHEN :query='' THEN 0 ELSE
        ts_rank_cd(to_tsvector('simple',c.section_label||' '||c.text_content),to_tsquery('simple',:query))
        + 0.5 * ts_rank_cd(to_tsvector('simple',d.title||' '||d.document_number||' '||d.issuer),to_tsquery('simple',:query))
      END AS relevance
      FROM public.dania_knowledge_documents d JOIN public.dania_knowledge_versions v ON v.document_id=d.id
      JOIN public.dania_knowledge_chunks c ON c.version_id=v.id WHERE """
    if args.get("system_schema") and ids:
        args["embedding"]=private_processing.embedding(question)
        query_sql=query_sql.replace("END AS relevance", "END + COALESCE((SELECT sum(pair.x*pair.y) FROM unnest(c.embedding,CAST(:embedding AS real[])) AS pair(x,y)),0) AS relevance")
    query_sql+=scope+""" AND (cardinality(CAST(:ids AS varchar[]))=0 OR v.id=ANY(CAST(:ids AS varchar[])))
      AND (cardinality(CAST(:ids AS varchar[]))>0 OR :query='' OR
        to_tsvector('simple',d.title||' '||d.document_number||' '||d.issuer||' '||c.section_label||' '||c.text_content) @@ to_tsquery('simple',:query))
"""
    if ids or overview:
        query_sql='WITH matches AS ('+query_sql+') SELECT * FROM (SELECT matches.*, row_number() OVER (PARTITION BY version_id ORDER BY relevance DESC,page,sequence) AS position FROM matches) ranked ORDER BY position,relevance DESC,authority_rank,version_id LIMIT :lim'
    else:
        query_sql+=' ORDER BY relevance DESC,v.authority_rank ASC,v.id,c.page,c.sequence LIMIT :lim'
    return [dict(x) for x in db.execute(text(query_sql),args).mappings().all()]
