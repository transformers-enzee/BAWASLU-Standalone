"""Draft fictional museum/library notices for independent reviewer preparation.

No model dispatch, arbitrary data, political content or production assessment.
Labels are authored, visible, and not independently reviewed.
"""
import json
from pathlib import Path
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text
from .assessment_public_document_evidence_review_20261207 import exact_quote_candidate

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
        "case_count":len(rows),"cases":rows,"reference_labels_independently_reviewed":False,
        "actual_provider_requests":0,"execution_allowed":False,"real_world_accuracy_measured":False}
