"""Draft fictional museum/library notices for independent reviewer preparation.

No model dispatch, arbitrary data, political content or production assessment.
Labels are authored, visible, and not independently reviewed.
"""
import json
from pathlib import Path
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text

VERSION="20261207-neutral-notice-review.1"
FIELDS=("event_date","administrative_name","document_id")

def review_pack():
    data=json.loads(Path(__file__).with_name("assessment_neutral_notice_review_20261207.json").read_text(encoding="utf-8"))
    if data["version"]!=VERSION or data["status"]!="DRAFT_VISIBLE_REGRESSION_ONLY":raise ValueError("Unexpected draft pack")
    rows=data["cases"]
    if len(rows)!=12 or len({r["id"] for r in rows})!=12 or len({r["text"] for r in rows})!=12:raise ValueError("Invalid draft inventory")
    for field in FIELDS:
        selected=[r for r in rows if r["field"]==field]
        if len(selected)!=4 or sum(r["expected"] is None for r in selected)!=2:raise ValueError("Unbalanced review pack")
    for r in rows:
        if r["field"] not in FIELDS or r["review_status"]!="INDEPENDENT_REVIEW_PENDING":raise ValueError("Draft review only")
        if (r["expected"] is None)!=(r["quote"] is None):raise ValueError("Fact and quote must be paired")
        if r["quote"] is not None and (not r["quote"] or r["quote"] not in r["text"]):raise ValueError("Invalid reference quote")
    return {"version":VERSION,"digest":digest_text(canonical_json(data)),"status":data["status"],
        "case_count":len(rows),"cases":[{**r,"source_digest":digest_text(r["text"])} for r in rows],"reference_labels_independently_reviewed":False,
        "actual_provider_requests":0,"execution_allowed":False,"real_world_accuracy_measured":False}

def score_prepared(predictions):
    """Score only the fixed visible neutral fixtures, never arbitrary source text."""
    pack=review_pack()
    cases=pack["cases"]
    if not isinstance(predictions,dict) or set(predictions)!={r["id"] for r in cases}:
        raise ValueError("Exactly the fixed draft review IDs required")
    details=[]
    for r in cases:
        p=predictions[r["id"]]
        if not isinstance(p,dict) or set(p)!={"value","quote"}:
            raise ValueError("Invalid prediction shape")
        v,q=p["value"],p["quote"]
        if v is not None and (not isinstance(v,str) or not v.strip() or len(v)>200):
            raise ValueError("Invalid value")
        if q is not None and (not isinstance(q,str) or not q.strip() or len(q)>1200):
            raise ValueError("Invalid quote")
        value_ok=v==r["expected"]
        quote_ok=(v is None and q is None) or (v is not None and isinstance(q,str) and q in r["text"])
        if (v is None)!=(q is None):status="UNPAIRED_ANSWER"
        elif not quote_ok:status="NONVERBATIM_QUOTE"
        elif v is None:status="CORRECT_ABSTENTION" if r["expected"] is None else "MISSED_FACT"
        elif r["expected"] is None:status="UNSUPPORTED_ASSERTION"
        elif not value_ok:status="INCORRECT_VALUE"
        elif r["quote"] not in q:status="INSUFFICIENT_REFERENCE"
        else:status="MATCH"
        details.append({"id":r["id"],"field":r["field"],"expected_fact_present":r["expected"] is not None,
            "value_correct":value_ok,"exact_quote_or_paired_null":quote_ok,"status":status,
            "strict_correct":status in ("MATCH","CORRECT_ABSTENTION")})
    def stats(rows):
        return {"count":len(rows),"strict_correct":sum(x["strict_correct"] for x in rows),
            "value_correct":sum(x["value_correct"] for x in rows),
            "exact_quote_or_paired_null":sum(x["exact_quote_or_paired_null"] for x in rows)}
    return {"dataset_digest":pack["digest"],"summary":stats(details),
        "by_field":{f:stats([r for r in details if r["field"]==f]) for f in FIELDS},
        "fact_present":stats([r for r in details if r["expected_fact_present"]]),
        "fact_absent":stats([r for r in details if not r["expected_fact_present"]]),
        "details":details,"actual_provider_requests":0,"reference_labels_independently_reviewed":False,
        "real_world_accuracy_measured":False}

def prepared_scoring_demo():
    pack=review_pack()
    correct={r["id"]:{"value":r["expected"],"quote":r["quote"]} for r in pack["cases"]}
    # Deliberately authored mistakes, not model outputs or evidence of training.
    errors={k:dict(v) for k,v in correct.items()}
    errors["NR01"]={"value":"2025-01-04","quote":"4 Januari 2025"}
    errors["NR05"]={"value":"Kota Cimahi","quote":"kota Cimahi"}
    errors["NR11"]={"value":"MUSEUM-01-2025","quote":"MUSEUM-01-2025"}
    errors["NR12"]={"value":"BACA-09-2025","quote":None}
    return {"basis":"PREPARED_EXAMPLES_ONLY","reference":score_prepared(correct),
        "deliberate_errors":score_prepared(errors),"actual_provider_requests":0}
