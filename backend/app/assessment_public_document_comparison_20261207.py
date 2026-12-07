"""Offline comparison of two prepared fixture prediction batches, not AI accuracy."""
from .assessment_public_document_benchmark_20261207 import evaluate

def compare_prepared(left,right,*,split):
    a=evaluate(left,split=split);b=evaluate(right,split=split)
    if a["dataset_digest"]!=b["dataset_digest"]:
        raise ValueError("Dataset mismatch")
    good={"MATCH","CORRECT_ABSTENTION"}
    rows=[]
    for x,y in zip(a["details"],b["details"]):
        if x["id"]!=y["id"] or x["field"]!=y["field"]:
            raise ValueError("Fixture identity mismatch")
        l=x["status"] in good;r=y["status"] in good
        rows.append({"id":x["id"],"field":x["field"],"left_status":x["status"],"right_status":y["status"],
            "change":"BOTH_CORRECT" if l and r else "IMPROVED" if r else "REGRESSED" if l else "BOTH_INCORRECT"})
    return {"status":"PREPARED_COMPARISON_ONLY","split":split,"dataset_digest":a["dataset_digest"],
        "left":a["summary"],"right":b["summary"],
        "changes":{s:sum(x["change"]==s for x in rows) for s in ("BOTH_CORRECT","IMPROVED","REGRESSED","BOTH_INCORRECT")},
        "details":rows,"actual_provider_requests":0,"real_world_accuracy_measured":False}
