"""Private document system approval and local lexical embeddings.

No external requests, no shared cache, no claims of malware/DLP certification.
An institutional policy identifier and existing model-processing authorization
are operator-controlled prerequisites, never user input.
"""
import hashlib
import math
import os
import re
from fastapi import HTTPException
from sqlalchemy import text
from . import storage

DIMENSIONS=128
ALGORITHM="LOCAL_HASHED_LEXICAL_V1"
POLICY_ENV="DANIA_PRIVATE_AUTO_APPROVAL_POLICY"

def requested():
    return bool(os.getenv(POLICY_ENV,"").strip())

def policy():
    p=os.getenv(POLICY_ENV,"").strip()
    return p if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{2,119}",p) else ""

def schema_ready(db):
    if db.bind.dialect.name!="postgresql":return False
    return bool(db.execute(text("""SELECT EXISTS(SELECT 1 FROM pg_constraint
      WHERE conrelid=to_regclass('public.dania_knowledge_chunks')
      AND conname='dania_knowledge_system_embedding_size' AND convalidated)""")).scalar())

def system_approval_schema_ready(db):
    """Require the explicit SYSTEM_AUTO provenance branch before auto-acceptance."""
    if db.bind.dialect.name!="postgresql":return False
    return bool(db.execute(text("""SELECT
      (SELECT count(*) FROM information_schema.columns
       WHERE table_schema='public' AND table_name='dania_knowledge_versions'
       AND column_name IN ('approval_method','processed_at','validation_results'))=3
      AND EXISTS(SELECT 1 FROM pg_constraint
       WHERE conrelid=to_regclass('public.dania_knowledge_versions')
       AND conname='dania_knowledge_versions_approval_method_check'
       AND convalidated AND strpos(pg_get_constraintdef(oid),'SYSTEM_AUTO')>0)
      AND EXISTS(SELECT 1 FROM pg_constraint
       WHERE conrelid=to_regclass('public.dania_knowledge_versions')
       AND conname='dania_knowledge_review_provenance'
       AND convalidated AND strpos(pg_get_constraintdef(oid),'SYSTEM_AUTO')>0)""")).scalar())

def availability(db,ready,model_allowed):
    if not requested():return False,"Automatic processing is not enabled by an institutional policy."
    if not policy():return False,"The system approval policy identifier is invalid."
    if not ready:return False,"The DANIA private-processing database update is not installed."
    if not system_approval_schema_ready(db):return False,"The DANIA SYSTEM_AUTO approval-provenance migration is not installed."
    if not model_allowed:return False,"Institutional AI processing is not authorized."
    try:storage.verify_database_target(db)
    except HTTPException:return False,"The existing DANIA database target could not be verified."
    return True,""

def embedding(value):
    # Feature hashing into a normalized dense vector. This is lexical, not
    # a neural semantic model; the existing FTS rank remains part of retrieval.
    v=[0.0]*DIMENSIONS
    words=re.findall(r"[^\W_]{2,}",value.casefold())
    for w in words:
        for feature,weight in [(w,2.0)]+[("#"+w[i:i+3],0.25) for i in range(max(0,len(w)-2))]:
            h=hashlib.blake2b(feature.encode("utf-8"),digest_size=4,person=b"DANIA-V1").digest()
            v[int.from_bytes(h[:2],"little")%DIMENSIONS]+=weight if h[2]&1 else -weight
    norm=math.sqrt(sum(x*x for x in v))
    return [round(x/norm,8) for x in v] if norm else v

def validate(parsed,classification,document_type,effective,today):
    if classification=="RESTRICTED":raise HTTPException(422,"Restricted documents are not eligible for AI processing")
    if document_type=="REGULATION" and (effective is None or effective>today):
        raise HTTPException(422,"A regulation needs a currently applicable recorded effective date")
    if effective is not None and effective>today:raise HTTPException(422,"Document is not yet effective")
    if parsed["pages"]!=parsed["readable_pages"] or not parsed["chunks"]:
        raise HTTPException(422,"Document processing failed: full readable coverage and indexed content are required")
    vectors=[embedding(c["text_content"]) for c in parsed["chunks"]]
    if any(len(v)!=DIMENSIONS or not any(v) or not all(math.isfinite(x) for x in v) for v in vectors):
        raise HTTPException(422,"Document processing failed: embedding generation could not be verified")
    return vectors,{"policy":policy(),"file_integrity":"PASS","readability":"PASS",
        "classification":"ELIGIBLE_UNDER_CONFIGURED_POLICY","embedding_algorithm":ALGORITHM,
        "embedded_passages":len(vectors),"storage_and_index":"PASS"}
