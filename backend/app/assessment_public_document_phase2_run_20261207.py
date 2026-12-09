"""Optional paid Phase 2 QA of completed advanced fictional document receipts.
Default disabled, configurable bounded lifetime allowance, at most two calls per batch.
No live captures, arbitrary evidence, political classification or routing.
"""
import json
import os
import logging
from datetime import datetime,timezone
from sqlalchemy import text
from .assessment_public_document_phase2_preview_20261207 import plan,validate_revisions,review_revisions
from .assessment_public_document_model_eval_20261207 import _send,_unique_object,MAX_REQUEST_BYTES
from .assessment_public_document_pair_diagnostics_20261207 import saved_diagnostics
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text
from .assessment_provider_v13 import usage_summary
from .assessment_public_document_quota_20261207 import phase2_limits

FLAG="BAWASLU_DEV1_SYNTHETIC_PHASE2_EVAL_ENABLED"
KIND="DEV1_SYNTHETIC_DOCUMENT_PHASE2_QA"
LOCK=18382076
VERSION="FICTIONAL_DOCUMENT_PHASE2_RUN_20261207_V1"
RESULT_VERSION="FICTIONAL_PHASE2_RECEIPT_V2"
log=logging.getLogger(__name__)

def _query(db):
    from .models import AuditEvent
    return db.query(AuditEvent).filter_by(subject_type=KIND)

def _remaining(db):
    return max(0,phase2_limits()["total"]-_query(db).filter_by(action="RESERVED").count())

def _read(db,ident):
    from .models import AuditEvent
    rows=_query(db).filter_by(subject_id=ident).order_by(AuditEvent.id).limit(3).all()
    if not rows:return {"status":"NOT_RESERVED","result":None}
    if len(rows)==1 and rows[0].action=="RESERVED":
        return {"status":"RESERVED_OR_UNCERTAIN","result":None}
    if len(rows)!=2 or rows[0].action!="RESERVED" or rows[1].action not in ("COMPLETED","PARTIAL_COMPLETED","FAILED_OR_UNCERTAIN"):
        return {"status":"RECEIPT_REVIEW_REQUIRED","result":None}
    try:
        packet=json.loads(rows[1].changes_json,object_pairs_hook=_unique_object)
        if not isinstance(packet,dict) or packet.get("execution_digest")!=ident:
            raise ValueError("Invalid receipt")
        return {"status":rows[1].action,"result":packet}
    except (ValueError,TypeError):
        return {"status":"RECEIPT_REVIEW_REQUIRED","result":None}

def _write(db,ident,status,packet):
    from .models import AuditEvent
    db.add(AuditEvent(subject_type=KIND,subject_id=ident,action=status,actor_id="system",
        actor_name="Fictional Phase 2 QA",changes_json=canonical_json(packet),occurred_at=datetime.now(timezone.utc).isoformat()))
    db.commit()

def _reserve(db,ident):
    if db.get_bind().dialect.name!="postgresql":raise PermissionError("Protected PostgreSQL accounting required")
    try:
        if db.connection().get_isolation_level()!="READ COMMITTED":raise PermissionError("READ COMMITTED required")
        db.execute(text("SELECT pg_advisory_xact_lock(:id)"),{"id":LOCK})
        if not _remaining(db) or _read(db,ident)["status"]!="NOT_RESERVED":
            raise PermissionError("Phase 2 batch already reserved or allowance exhausted")
        _write(db,ident,"RESERVED",{})
    except Exception:
        db.rollback()
        raise

def parse_revision_response(raw):
    if not isinstance(raw,dict) or not isinstance(raw.get("choices"),list) or len(raw["choices"])!=1:
        raise ValueError("Invalid provider response")
    choice=raw["choices"][0]
    if choice.get("finish_reason")!="stop" or choice["message"].get("refusal"):
        raise ValueError("Incomplete revision response")
    content=choice["message"]["content"]
    if not isinstance(content,str) or len(content.encode("utf-8"))>MAX_REQUEST_BYTES:
        raise ValueError("Invalid revision response size")
    packet=json.loads(content,object_pairs_hook=_unique_object)
    if not isinstance(packet,dict) or set(packet)!={"predictions"} or not isinstance(packet["predictions"],dict):
        raise ValueError("Invalid revision contract")
    return packet["predictions"]

def _originals(db):
    from .assessment_public_document_pair_20261207 import prepare,_read as read_pair
    _,p=prepare("challenge")
    receipt=read_pair(db,p["pair_digest"])
    if receipt["status"]!="COMPLETED":return p,None
    result=receipt["result"]
    saved_diagnostics("challenge",result,p)
    rows=result["comparison"]["cases"]
    return p,{layer:{r["id"]:{k:r[layer][k] for k in ("value","quote")} for r in rows}
        for layer in ("layer1","layer2")}

def _comparison(originals,plans,revisions,*,partial=False,variant="original"):
    return [{"layer":p["layer"],**validate_revisions("challenge",originals[p["layer"]],p["layer"],
        p["plan_digest"],revisions.get(p["layer"],{}),allow_partial=partial,variant=variant)} for p in plans]

def failure_info(receipt):
    if receipt["status"] not in ("FAILED_OR_UNCERTAIN","PARTIAL_COMPLETED"):return None
    packet=receipt.get("result") or {}
    attempted=packet.get("attempted_requests",packet.get("actual_provider_requests"))
    if type(attempted) is not int or attempted not in (0,1,2):attempted=None
    rows=packet.get("token_usage",[])
    if not isinstance(rows,list):rows=[]
    usage=[]
    for row in rows[:2]:
        if not isinstance(row,dict) or row.get("layer") not in ("layer1","layer2"):continue
        usage.append({k:row.get(k) if type(row.get(k)) is int and row[k]>=0 else None for k in ("input_tokens","output_tokens")}|{"layer":row["layer"]})
    stage=packet.get("failure_stage")
    if stage not in ("PROVIDER_REQUEST","RESPONSE_PARSE","REVISION_VALIDATION","COMPARISON","CASE_VALIDATION"):stage="NOT_RECORDED"
    layer=packet.get("failure_layer")
    return {"attempted_requests":attempted,"token_usage":usage,"stage":stage,
        "layer":layer if layer in ("layer1","layer2") else None,
        "reason":packet.get("failure_code") if packet.get("failure_code") in ("PROVIDER_HTTP_ERROR","PROVIDER_TRANSPORT_OR_UNKNOWN","INVALID_RESPONSE_CONTRACT","UNEXPECTED_REVISION_IDS_OR_VALIDATION_ERROR","COMPARISON_ERROR","REVISIONS_REJECTED") else "NOT_RECORDED"}

def execute_plans(originals,plans,key,sender,*,variant="original"):
    attempted=0;usage=[];revisions={};issues={}
    stage="PROVIDER_REQUEST";layer=None
    try:
        for p2 in plans:
            layer=p2["layer"]
            if p2["request"] is None:
                revisions[layer]={};issues[layer]={}
                continue
            stage="PROVIDER_REQUEST"
            attempted+=1
            raw=sender(p2["request"],key)
            usage.append({"layer":layer,**usage_summary(raw.get("usage") if isinstance(raw,dict) else None)})
            stage="RESPONSE_PARSE"
            proposed=parse_revision_response(raw)
            stage="REVISION_VALIDATION"
            accepted,rejected=review_revisions("challenge",originals[layer],layer,p2["plan_digest"],proposed,variant=variant)
            revisions[layer]=accepted
            issues[layer]=rejected
        stage="COMPARISON"
        comparison=_comparison(originals,plans,revisions,partial=True,variant=variant)
    except Exception as exc:
        import httpx
        code={"PROVIDER_REQUEST":"PROVIDER_HTTP_ERROR" if isinstance(exc,httpx.HTTPStatusError) else "PROVIDER_TRANSPORT_OR_UNKNOWN",
              "RESPONSE_PARSE":"INVALID_RESPONSE_CONTRACT","REVISION_VALIDATION":"UNEXPECTED_REVISION_IDS_OR_VALIDATION_ERROR",
              "COMPARISON":"COMPARISON_ERROR"}[stage]
        # Do not log response text, credentials, headers or arbitrary exception strings.
        log.warning("Fictional Phase 2 failed: stage=%s layer=%s code=%s attempted=%d",stage,layer,code,attempted)
        return "FAILED_OR_UNCERTAIN",{"receipt_version":RESULT_VERSION,"attempted_requests":attempted,
            "token_usage":usage,"revisions":revisions,"revision_issues":issues,
            "failure_stage":stage,"failure_layer":layer,"failure_code":code}
    partial=any(issues.values())
    return ("PARTIAL_COMPLETED" if partial else "COMPLETED"),{"receipt_version":RESULT_VERSION,
        "attempted_requests":attempted,"actual_provider_requests":attempted,"token_usage":usage,
        "revisions":revisions,"revision_issues":issues,
        **({"failure_stage":"CASE_VALIDATION","failure_code":"REVISIONS_REJECTED"} if partial else {})}

def _execution_identity(source,plans):
    return digest_text(canonical_json({"version":VERSION,"phase1":source["pair_digest"],
        "plans":[x["plan_digest"] for x in plans]}))

def action(db,p,data):
    from .access import has
    if p.get("role")!="National Administrator" or p.get("geographic_scope")!="Nationwide" or not has(p,"administration") or not has(p,"view_intelligence"):
        raise PermissionError("National administrator access required")
    if not isinstance(data,dict) or not set(data)<={"mode","confirmed","execution_digest","variant"}:
        raise ValueError("Only the saved advanced fictional benchmark is supported")
    mode=data.get("mode","preview")
    if mode not in ("preview","run"):raise ValueError("Invalid mode")
    if mode=="preview" and set(data)-{"mode","variant"}:raise ValueError("Preview accepts no execution arguments")
    variant=data.get("variant","original")
    if variant not in ("original","recovery"):raise ValueError("Unknown evaluation version")
    source,originals=_originals(db)
    enabled=os.getenv(FLAG,"").lower()=="true"
    remaining=_remaining(db)
    limits=phase2_limits()
    out={"version":VERSION,"variant":variant,"split":"challenge","phase1_pair_digest":source["pair_digest"],
        "execution_enabled":enabled,"actual_provider_requests":0,"run_available":False,
        "batches_remaining":remaining,"quota_limits":limits,"planned_requests":0,"output_token_cap":0,
        "real_world_accuracy_measured":False,"publication_allowed":False}
    if originals is None:
        if mode=="run":raise PermissionError("Completed advanced fictional benchmark required")
        return {**out,"status":"ADVANCED_PHASE1_REQUIRED","receipt":None,
            "execution_blockers":["ADVANCED_PHASE1_REQUIRED"]+([] if enabled else ["EXECUTION_DISABLED"])+([] if limits["valid"] else ["INVALID_QUOTA_CONFIGURATION"])}
    original_plans=[plan("challenge",originals[l],l) for l in ("layer1","layer2")]
    original_ident=_execution_identity(source,original_plans)
    original_receipt=_read(db,original_ident)
    # Recovery is a fixed new prompt version, not a reset or arbitrary retry.
    recovery_allowed=original_receipt["status"]=="FAILED_OR_UNCERTAIN"
    plans=original_plans if variant=="original" else [plan("challenge",originals[l],l,variant=variant) for l in ("layer1","layer2")]
    count=sum(x["planned_requests"] for x in plans)
    ident=_execution_identity(source,plans)
    receipt=_read(db,ident)
    out.update({"recovery_allowed":recovery_allowed,"original_receipt_status":original_receipt["status"],
        "original_failure_info":failure_info(original_receipt) if variant=="recovery" else None})
    key=os.getenv("OPENAI_API_KEY","").strip()
    blockers=[]
    if variant=="recovery" and not recovery_allowed:blockers.append("ORIGINAL_FAILURE_REQUIRED")
    if not limits["valid"]:blockers.append("INVALID_QUOTA_CONFIGURATION")
    if not enabled:blockers.append("EXECUTION_DISABLED")
    if not key:blockers.append("PROVIDER_KEY_NOT_CONFIGURED")
    if not count:blockers.append("NO_FOLLOWUP_REQUIRED")
    if not remaining:blockers.append("TOTAL_ALLOWANCE_EXHAUSTED")
    if db.get_bind().dialect.name!="postgresql":blockers.append("PROTECTED_ACCOUNTING_REQUIRED")
    if receipt["status"]!="NOT_RESERVED":blockers.append("EXISTING_RECEIPT")
    available=not blockers
    out.update({"execution_digest":ident,"planned_requests":count,"output_token_cap":sum(x["output_token_cap"] for x in plans),
        "selected_counts":{x["layer"]:x["selected_count"] for x in plans},"receipt":receipt,
        "status":"NO_FOLLOWUP_REQUIRED" if not count else "PHASE2_PREVIEW","run_available":available,"execution_blockers":blockers})
    if receipt["status"] in ("COMPLETED","PARTIAL_COMPLETED","FAILED_OR_UNCERTAIN"):
        try:
            packet=receipt["result"]
            if receipt["status"]!="COMPLETED":out["failure_info"]=failure_info(receipt)
            if packet.get("receipt_version")==RESULT_VERSION:
                if packet["phase1_pair_digest"]!=source["pair_digest"]:raise ValueError("Incompatible source")
                if not isinstance(packet["revisions"],dict) or not set(packet["revisions"])<={"layer1","layer2"}:
                    raise ValueError("Incompatible layers")
                if receipt["status"]!="FAILED_OR_UNCERTAIN" and (packet["actual_provider_requests"]!=count or set(packet["revisions"])!={"layer1","layer2"}):
                    raise ValueError("Incompatible completion receipt")
                if receipt["status"]=="COMPLETED" or any(packet["revisions"].values()):
                    out["comparison"]=_comparison(originals,plans,packet["revisions"],partial=receipt["status"]!="COMPLETED",variant=variant)
                out["revision_issues"]=packet["revision_issues"]
            elif receipt["status"]=="COMPLETED":
                if packet["phase1_pair_digest"]!=source["pair_digest"] or packet["actual_provider_requests"]!=count or set(packet["revisions"])!={"layer1","layer2"}:
                    raise ValueError("Incompatible Phase 2 receipt")
                out["comparison"]=_comparison(originals,plans,packet["revisions"],variant=variant)
        except (ValueError,TypeError,KeyError,AttributeError):
            out["receipt"]={"status":"RECEIPT_REVIEW_REQUIRED","result":None}
            out["run_available"]=False
    if mode=="preview":return out
    if not available or data.get("confirmed") is not True or data.get("execution_digest")!=ident:
        raise PermissionError("Separately enabled execution and exact paid confirmation required")
    _reserve(db,ident)
    status,packet=execute_plans(originals,plans,key,_send,variant=variant)
    packet.update({"execution_digest":ident,"phase1_pair_digest":source["pair_digest"]})
    try:_write(db,ident,status,packet)
    except Exception:
        db.rollback()
        raise ValueError("Phase 2 receipt uncertain; do not retry.") from None
    # Re-read the durable receipt through the same path as a subsequent preview.
    result=action(db,p,{"mode":"preview","variant":variant})
    result["actual_provider_requests"]=packet["attempted_requests"]
    result["status"]="PHASE2_"+status
    return result
