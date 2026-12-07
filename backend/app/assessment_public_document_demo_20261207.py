"""Read-only synthetic public-document regression demonstration.
No user-supplied documents, person data, provider execution, storage or routing.
"""
from .assessment_public_document_benchmark_20261207 import load_cases,evaluate
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text
from .assessment_public_document_model_eval_20261207 import preview
from .assessment_public_document_comparison_20261207 import compare_prepared

def public_document_demo(profile,data):
    if profile.get("status")!="Active" or profile.get("permissions",{}).get("view_intelligence") is not True or profile.get("permissions",{}).get("administration") is not True:
        raise PermissionError("Active administration access required")
    if not isinstance(data,dict) or not set(data)<={"mode","split"}:
        raise ValueError("Only bundled synthetic demo options accepted")
    mode=data.get("mode","catalog")
    split=data.get("split","validation")
    if mode not in ("catalog","reference","example_errors","request_preview","compare_prepared") or split not in ("refine","validation"):
        raise ValueError("Invalid demonstration option")
    dataset=load_cases()
    rows=[c for c in dataset["cases"] if c["split"]==split]
    out={"version":dataset["version"],"dataset_digest":digest_text(canonical_json(dataset)),
        "status":"SYNTHETIC_REGRESSION_ONLY","mode":mode,"split":split,
        "cases":[{k:c[k] for k in ("id","field","text","expected","quote")} for c in rows],
        "provider_enabled":False,"actual_provider_requests":0,
        "real_world_accuracy_measured":False,"publication_allowed":False,
        "counts":{s:sum(c["split"]==s for c in dataset["cases"]) for s in ("refine","validation")}}
    if mode=="catalog":
        return out
    if mode=="request_preview":
        out["preview"]=preview(split,"gpt-4o-mini")
        out["shared_accounting_status"]="PROPOSED_NOT_PROVISIONED"
        out["browser_paid_execution_enabled"]=False
        return out
    predictions={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in rows}
    reference_predictions={k:dict(v) for k,v in predictions.items()}
    if mode in ("example_errors","compare_prepared"):
        positives=[c for c in rows if c["expected"] is not None]
        negatives=[c for c in rows if c["expected"] is None]
        if positives:
            predictions[positives[0]["id"]]={"value":positives[0]["expected"],"quote":"Deliberately invented example excerpt"}
        if len(positives)>1:
            predictions[positives[1]["id"]]={"value":None,"quote":None}
        if negatives:
            c=negatives[0]
            predictions[c["id"]]={"value":"Illustrative unsupported value","quote":c["text"]}
    if mode=="compare_prepared":
        out["comparison"]=compare_prepared(predictions,reference_predictions,split=split)
        return out
    out["result"]=evaluate(predictions,split=split)
    out["predictions"]=predictions
    return out
