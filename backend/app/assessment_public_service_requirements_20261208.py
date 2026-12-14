"""Reviewed public-service notice requirements; document comparison only.
No electoral rules, person analysis, legal conclusions or production routing.
"""
import json
import os
import re
from datetime import date
from .assessment_public_notice_eval_20261207 import official_url, _unique_object
from .assessment_public_service_schedule_20261208 import _reviewed_reference
from .assessment_registry_snapshot_20261207 import digest_text

CONFIG="BAWASLU_DEV1_PUBLIC_SERVICE_NOTICE_REQUIREMENTS"
FIELDS=("public_service_access_method","public_service_hours")
METHODS={"formulir daring":"ONLINE_FORM","formulir online":"ONLINE_FORM",
         "online form":"ONLINE_FORM","loket layanan":"PUBLIC_COUNTER",
         "public service counter":"PUBLIC_COUNTER"}
TIME=r"(?:[01]?[0-9]|2[0-3])[:.][0-5][0-9]"
HOURS=re.compile(r"("+TIME+r")\s*(?:sampai|hingga|to|[-–])\s*("+TIME+r")",re.I)

def _canonical(field,value):
    if not isinstance(value,str):return None
    value=" ".join(value.strip().casefold().split())
    if field==FIELDS[0]:return METHODS.get(value)
    if field!=FIELDS[1]:return None
    match=HOURS.fullmatch(value)
    if not match:return None
    def clock(raw):
        h,m=re.split(r"[:.]",raw)
        return f"{int(h):02d}:{int(m):02d}"
    start,end=map(clock,match.groups())
    return start+"-"+end if start<end else None

def reviewed_requirements(approval):
    if _reviewed_reference(approval) is None:return None
    try:
        raw=os.getenv(CONFIG,"[]")
        if len(raw)>50000:return None
        rows=json.loads(raw,object_pairs_hook=_unique_object)
        if not isinstance(rows,list) or len(rows)>20:return None
        matches=[r for r in rows if isinstance(r,dict) and
                 r.get("campaign_id")==str(approval["campaign_id"]) and
                 r.get("result_id")==str(approval["result_id"])]
        if len(matches)!=1:return None
        r=matches[0]
        if set(r)!={"campaign_id","result_id","source_digest","excerpt_digest","reviewed_on",
                    "reference_url","same_notice_requirement_reviewed","requirements"}:return None
        if (r["source_digest"]!=approval["source_digest"] or
            r["excerpt_digest"]!=digest_text(approval["excerpt"]) or
            r["same_notice_requirement_reviewed"] is not True or
            not official_url(r["reference_url"]) or r["reference_url"] in
            (approval["source_url"],approval.get("official_document_url"))):return None
        reviewed=date.fromisoformat(r["reviewed_on"])
        if reviewed.isoformat()!=r["reviewed_on"] or reviewed>date.today():return None
        requirements=r["requirements"]
        if not isinstance(requirements,dict) or not requirements or not set(requirements)<=set(FIELDS):return None
        for field,item in requirements.items():
            if not isinstance(item,dict) or set(item)!={"value","quote"}:return None
            value,quote=item["value"],item["quote"]
            if (not _canonical(field,value) or not isinstance(quote,str) or not quote.strip() or
                len(quote)>500 or value not in quote):return None
        return r
    except (ValueError,TypeError,KeyError,AttributeError):return None

def compare_requirements(approval,information,reference):
    out={"status":"NOT_ASSESSED","checks":[],"reference_url":None,
         "legal_violation_assessed":False,"publication_allowed":False}
    if reference is None or not isinstance(information,dict):return out
    for field,expected in reference["requirements"].items():
        actual=information.get("fields",{}).get(field) or {}
        value=actual.get("value")
        quotes=actual.get("quotes")
        normalized=_canonical(field,value)
        supported=(actual.get("status")=="AGREEMENT_NOT_VERIFIED" and normalized is not None
                   and isinstance(quotes,list) and bool(quotes)
                   and all(isinstance(q,str) and q in approval["excerpt"] and value in q for q in quotes))
        status="UNDETERMINED"
        if supported:
            status="MATCH" if normalized==_canonical(field,expected["value"]) else "POSSIBLE_DISCREPANCY"
        out["checks"].append({"field":field,"status":status,
                              "notice_value":value if supported else None,
                              "notice_quotes":list(quotes) if supported else [],
                              "reference_value":expected["value"],"reference_quote":expected["quote"]})
    states={c["status"] for c in out["checks"]}
    out["status"]=("POSSIBLE_DISCREPANCY" if "POSSIBLE_DISCREPANCY" in states else
                   "UNDETERMINED" if "UNDETERMINED" in states else "MATCH")
    out["reference_url"]=reference["reference_url"]
    return out
