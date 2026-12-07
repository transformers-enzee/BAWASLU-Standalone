"""Synthetic public-document extraction regression. No social-post or person scoring.
No provider execution, training, legal judgments, or production routing.
Validation fixtures are public regression examples, not a blinded holdout.
"""
import json
from pathlib import Path
from .assessment_registry_snapshot_20261207 import digest_text,canonical_json

FIELDS=("date","administrative_name","document_id")
VERSION="20261207-public-document-benchmark.1"

def load_cases():
    data=json.loads(Path(__file__).with_name("assessment_public_document_benchmark_20261207.json").read_text(encoding="utf-8"))
    if data["version"]!=VERSION or data["status"]!="SYNTHETIC_REGRESSION_ONLY":
        raise ValueError("Synthetic regression data required")
    groups={};ids=set();texts=set()
    for c in data["cases"]:
        if c["id"] in ids or digest_text(c["text"]) in texts or c["field"] not in FIELDS or c["split"] not in ("refine","validation"):
            raise ValueError("Invalid or repeated fixture")
        ids.add(c["id"]);texts.add(digest_text(c["text"]))
        if c["group"] in groups and groups[c["group"]]!=c["split"]:
            raise ValueError("Fixture group crosses split")
        groups[c["group"]]=c["split"]
        if (c["expected"] is None)!=(c["quote"] is None):
            raise ValueError("Expected fact and evidence must be paired")
        if c["quote"] is not None and (not c["quote"] or c["quote"] not in c["text"]):
            raise ValueError("Invalid reference excerpt")
    return data

def evaluate(predictions, *, split):
    data=load_cases()
    cases=[c for c in data["cases"] if c["split"]==split]
    if not cases or not isinstance(predictions,dict) or set(predictions)!={c["id"] for c in cases}:
        raise ValueError("Exactly the selected split's predictions required")
    details=[]
    for c in cases:
        p=predictions[c["id"]]
        if not isinstance(p,dict) or set(p)!={"value","quote"}:
            raise ValueError("Prediction must have value and quote")
        value,quote=p["value"],p["quote"]
        if value is not None and (not isinstance(value,str) or not value.strip() or len(value)>200):
            raise ValueError("Invalid predicted value")
        if quote is not None and (not isinstance(quote,str) or not quote.strip() or len(quote)>1200):
            raise ValueError("Invalid predicted excerpt")
        if value is None and quote is not None:status="UNSUPPORTED_ABSTENTION"
        elif value is not None and (quote is None or quote not in c["text"]):status="UNSUPPORTED_EVIDENCE"
        elif c["expected"] is None:status="CORRECT_ABSTENTION" if value is None else "FALSE_ASSERTION"
        elif value is None:status="MISSED_FACT"
        elif value!=c["expected"]:status="INCORRECT_VALUE"
        elif c["quote"] not in quote:status="INSUFFICIENT_REFERENCE"
        else:status="MATCH"
        details.append({"id":c["id"],"field":c["field"],"status":status})
    def stats(rows):
        count=len(rows);correct=sum(r["status"] in ("MATCH","CORRECT_ABSTENTION") for r in rows)
        return {"count":count,"correct":correct,"exact_with_abstention":correct/count if count else None,
                "errors":{s:sum(r["status"]==s for r in rows) for s in sorted({r["status"] for r in rows})}}
    return {"version":VERSION,"dataset_digest":digest_text(canonical_json(data)),"split":split,
        "status":"SYNTHETIC_REGRESSION_ONLY","summary":stats(details),
        "by_field":{f:stats([r for r in details if r["field"]==f]) for f in FIELDS},
        "details":details,"actual_provider_requests":0,"real_world_accuracy_measured":False}
