"""Read-only synthetic public-document regression demonstration.
No user-supplied documents, person data, provider execution, storage or routing.
"""
from .assessment_public_document_benchmark_20261207 import load_cases,evaluate
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text

def public_document_demo(profile,data):
    if profile.get("status")!="Active" or profile.get("permissions",{}).get("view_intelligence") is not True or profile.get("permissions",{}).get("administration") is not True:
        raise PermissionError("Active administration access required")
    if not isinstance(data,dict) or not set(data)<={"mode","split"}:
        raise ValueError("Only bundled synthetic demo options accepted")
    mode=data.get("mode","catalog")
    split=data.get("split","validation")
    if mode not in ("catalog","reference","example_errors") or split not in ("refine","validation"):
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
    predictions={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in rows}
    if mode=="example_errors":
        positives=[c for c in rows if c["expected"] is not None]
        negatives=[c for c in rows if c["expected"] is None]
        if positives:
            predictions[positives[0]["id"]]={"value":positives[0]["expected"],"quote":"Deliberately invented example excerpt"}
        if len(positives)>1:
            predictions[positives[1]["id"]]={"value":None,"quote":None}
        if negatives:
            c=negatives[0]
            predictions[c["id"]]={"value":"Illustrative unsupported value","quote":c["text"]}
    out["result"]=evaluate(predictions,split=split)
    out["predictions"]=predictions
    return out
