"""Opt-in, one-notice institutional factual pair pilot.
Separate capped reservation; no bulk, auto execution, person analysis, source discovery,
routing, or raw response persistence. Existing exact source approval is mandatory.
"""
import json
import os
from datetime import datetime,timezone
from sqlalchemy import text
from .assessment_public_notice_pair_20261208 import pair_preview,execute_pair,LAYERS,MAX_REQUESTS,FIELDS
from .assessment_public_notice_eval_20261207 import FLAG,approved_source,_send
from .assessment_public_notice_reference_20261207 import evaluation_identity
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text
from .assessment_provider_v13 import usage_summary

PAIR_FLAG="BAWASLU_DEV1_APPROVED_FACT_PAIR_ENABLED"
KIND="DEV1_APPROVED_INSTITUTIONAL_FACT_PAIR"
LOCK=18382075
# At most one pair ever in this pilot, including uncertain runs.
PAIR_LIMIT=1
STATES=("UNRESOLVED","BOTH_ABSTAINED","AGREEMENT_NOT_VERIFIED")

def _query(db):
    from .models import AuditEvent
    return db.query(AuditEvent).filter_by(subject_type=KIND)

def _key(row):
    return digest_text(canonical_json({"campaign_id":str(row["campaign_id"]),
        "result_id":str(row["result_id"]),"source_digest":row["source_digest"]}))

def _summary(raw,identity):
    if not isinstance(raw,dict) or raw.get("evaluation_digest")!=identity:return None
    scores=raw.get("reference_matches")
    states=raw.get("reconciliation")
    attempted=raw.get("attempted_requests")
    if (not isinstance(scores,dict) or set(scores)!=set(LAYERS)
        or any(type(v) is not int or not 0<=v<=len(FIELDS) for v in scores.values())
        or not isinstance(states,dict) or set(states)!=set(FIELDS)
        or any(v not in STATES for v in states.values())
        or type(attempted) is not int or not 2<=attempted<=MAX_REQUESTS):return None
    return {"evaluation_digest":identity,"reference_matches":dict(scores),
        "reconciliation":dict(states),"attempted_requests":attempted,"field_count":len(FIELDS),
        "independent_truth_verified":False}

def _receipt(db,record_key,identity):
    from .models import AuditEvent
    rows=_query(db).filter_by(subject_id=record_key).order_by(AuditEvent.id).limit(4).all()
    if not rows:return {"status":"NOT_RESERVED"}
    if len(rows)==1 and rows[0].action=="RESERVED":return {"status":"RESERVED_OR_UNCERTAIN"}
    if len(rows)!=2 or rows[0].action!="RESERVED" or rows[1].action not in ("COMPLETED","FAILED_OR_UNCERTAIN"):
        return {"status":"RECEIPT_REVIEW_REQUIRED"}
    try:
        raw=json.loads(rows[1].changes_json or "{}")
        if not isinstance(raw,dict):raise ValueError()
        count=raw.get("attempted_requests")
        return {"status":rows[1].action,"attempted_requests":count if type(count) is int and 0<=count<=MAX_REQUESTS else None,
            "evaluation_summary":_summary(raw.get("evaluation_summary"),identity),
            "token_usage":usage_summary(raw.get("token_usage"))}
    except (ValueError,TypeError,AttributeError):return {"status":"RECEIPT_REVIEW_REQUIRED"}

def blockers(*,enabled,key,protected,remaining,status):
    result=[]
    if not enabled:result.append("PAIR_EXECUTION_DISABLED")
    if not key:result.append("PROVIDER_KEY_NOT_CONFIGURED")
    if not protected:result.append("PROTECTED_ACCOUNTING_REQUIRED")
    if remaining<1:result.append("PAIR_PILOT_ALLOWANCE_EXHAUSTED")
    if status!="NOT_RESERVED":result.append("EXISTING_PAIR_RECEIPT")
    return result

def _write(db,record_key,status,data):
    from .models import AuditEvent
    db.add(AuditEvent(subject_type=KIND,subject_id=record_key,action=status,actor_id="system",
        actor_name="Approved institutional fact pair",changes_json=canonical_json(data),
        occurred_at=datetime.now(timezone.utc).isoformat()))
    db.commit()

def _reserve(db,record_key,identity):
    if db.get_bind().dialect.name!="postgresql":raise PermissionError("Protected accounting required")
    try:
        if db.connection().get_isolation_level()!="READ COMMITTED":raise PermissionError("READ COMMITTED required")
        db.execute(text("SELECT pg_advisory_xact_lock(:id)"),{"id":LOCK})
        if _query(db).filter_by(action="RESERVED").count()>=PAIR_LIMIT or _query(db).filter_by(subject_id=record_key).first():
            raise PermissionError("Pair allowance exhausted or existing receipt")
        _write(db,record_key,"RESERVED",{"evaluation_digest":identity,"maximum_requests":MAX_REQUESTS})
    except Exception:
        db.rollback()
        raise

def action(db,*,campaign_id,result_id,url,source,mode,data):
    # Called only after existing national administrator, project and captured-record
    # authorization. Recheck exact deployment approval rather than trust client data.
    args=dict(campaign_id=campaign_id,result_id=result_id,url=url,source=source)
    row=approved_source(**args)
    if row is None:raise PermissionError("Exact institutional source approval required")
    plan=pair_preview(**args)
    identity=evaluation_identity(row,plan["plan_digest"])
    record_key=_key(row)
    enabled=os.getenv(FLAG,"").lower()=="true" and os.getenv(PAIR_FLAG,"").lower()=="true"
    key=os.getenv("OPENAI_API_KEY","").strip()
    protected=db.get_bind().dialect.name=="postgresql"
    remaining=max(0,PAIR_LIMIT-_query(db).filter_by(action="RESERVED").count())
    receipt=_receipt(db,record_key,identity)
    reasons=blockers(enabled=enabled,key=bool(key),protected=protected,remaining=remaining,status=receipt["status"])
    out={**plan,"plan_digest":identity,"execution_available":not reasons,
        "execution_blockers":reasons,"remaining_pilot_pairs":remaining,"receipt":receipt}
    if mode=="pair_preview":return out
    if mode!="pair_run" or reasons or data.get("confirmed") is not True or data.get("request_digest")!=identity:
        raise PermissionError("Exact confirmed pair plan required")
    _reserve(db,record_key,identity)
    attempts=0
    usages=[]
    def totals():
        if len(usages)!=attempts or not all(u["usage_reported"] for u in usages):
            return usage_summary(None)
        return usage_summary({"input_tokens":sum(u["input_tokens"] for u in usages),
            "output_tokens":sum(u["output_tokens"] for u in usages)})
    def sender(req):
        nonlocal attempts
        if attempts>=MAX_REQUESTS:raise PermissionError("Request ceiling reached")
        if os.getenv(FLAG,"").lower()!="true" or os.getenv(PAIR_FLAG,"").lower()!="true":
            raise PermissionError("Pair disabled")
        if approved_source(**args)!=row:raise PermissionError("Approval changed")
        attempts+=1
        response=_send(req,key)
        usages.append(usage_summary(response.get("usage") if isinstance(response,dict) else None))
        return response
    try:
        result=execute_pair(**args,sender=sender)
        summary=_summary({"evaluation_digest":identity,"reference_matches":result["reference_matches"],
            "reconciliation":{f:r["status"] for f,r in result["reconciled"].items()},
            "attempted_requests":attempts},identity)
        if summary is None:raise ValueError("Invalid pair summary")
    except Exception:
        try:_write(db,record_key,"FAILED_OR_UNCERTAIN",{"attempted_requests":attempts,"token_usage":totals()})
        except Exception:db.rollback()
        raise ValueError("Pair evaluation failed or uncertain; do not retry") from None
    try:_write(db,record_key,"COMPLETED",{"attempted_requests":attempts,"evaluation_summary":summary,"token_usage":totals()})
    except Exception:
        db.rollback()
        raise ValueError("Pair receipt uncertain; do not retry") from None
    return {**out,"actual_provider_requests":attempts,"execution_available":False,"remaining_pilot_pairs":0,
        "execution_blockers":["PAIR_PILOT_ALLOWANCE_EXHAUSTED","EXISTING_PAIR_RECEIPT"],
        "receipt":{"status":"COMPLETED","attempted_requests":attempts,"evaluation_summary":summary,"token_usage":totals()},
        "results":result,"results_persisted":False,"publication_allowed":False}
