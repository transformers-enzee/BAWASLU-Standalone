"""Deterministic follow-up for fixed fictional administrative document QA only.
Checks explicit evidence and draft metadata. No source collection, inference of
personal attributes or legal applicability, provider calls, or production routing.
No reference labels are used in the individual follow-up check.
"""
import re
from datetime import date
from .assessment_public_document_benchmark_20261207 import load_cases
from .assessment_public_notice_reference_20261207 import reference_match
from .assessment_geographic_directory_20261207 import _load
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text

VERSION="FICTIONAL_DOCUMENT_REFERENCE_FOLLOWUP_20261207_V1"
MONTHS={s:i for i,s in enumerate(("januari","februari","maret","april","mei","juni","juli","agustus","september","oktober","november","desember"),1)}
DATE_RE=re.compile(r"\b([0-9]{1,2})\s+("+"|".join(MONTHS)+r")\s+([0-9]{4})\b",re.I)
DOC_RE=re.compile(r"\bPKPU\s+(?:Nomor|No\.?)\s*([1-9][0-9]{0,2})\s*(?:Tahun\s*|/)\s*(20[0-9]{2})\b",re.I)

def _dates(text):
    values=set()
    for day,month,year in DATE_RE.findall(text):
        try:values.add(date(int(year),MONTHS[month.lower()],int(day)).isoformat())
        except ValueError:continue
    return values

def _documents(text):
    return {"PKPU-"+n+"-"+y for n,y in DOC_RE.findall(text)}

def _geo(value):
    name=value.strip()
    if name.startswith("Kab. "):name="Kabupaten "+name[5:]
    provinces,grouped,digest=_load()
    matches=[{"code":code,"name":n,"province_code":parent,"province_name":provinces[parent]}
        for parent,children in grouped.items() for code,n in children if n.casefold()==name.casefold()]
    return {"status":"UNIQUE_DRAFT_NAME_MATCH" if len(matches)==1 else "NO_UNIQUE_DRAFT_MATCH",
        "record":matches[0] if len(matches)==1 else None,"source_digest":digest,"approval_status":"SOURCE_APPROVAL_PENDING"}

def check_fact(case,prediction):
    field,source=case["field"],case["text"]
    value,quote=prediction["value"],prediction["quote"]
    out={"status":"FOLLOWUP_REVIEW_REQUIRED","reason":None,"reference":None,"original_value":value}
    if value is None and quote is None:
        return {**out,"status":"ABSTENTION_RETAINED","reason":"NO_ASSERTION_TO_VERIFY"}
    if not isinstance(value,str) or not isinstance(quote,str) or not quote or quote not in source:
        return {**out,"reason":"EXACT_QUOTE_REQUIRED"}
    if field=="date":
        if value not in _dates(quote):return {**out,"reason":"DATE_NOT_SUPPORTED_BY_QUOTE"}
        if len(_dates(source))>1:return {**out,"reason":"MULTIPLE_EXPLICIT_DATES_CONTEXT_REVIEW"}
        return {**out,"status":"EXPLICIT_FORM_CHECKED","reason":"DATE_FORM_MATCH_NOT_EVENT_VERIFIED"}
    if field=="document_id":
        if value not in _documents(quote):return {**out,"reason":"DOCUMENT_ID_NOT_SUPPORTED_BY_QUOTE"}
        match=reference_match(value)
        out["reference"]=match
        if len(_documents(source))>1:return {**out,"reason":"MULTIPLE_DOCUMENT_IDS_CONTEXT_REVIEW"}
        if match["document"] is None:return {**out,"reason":"NO_DRAFT_DOCUMENT_METADATA"}
        return {**out,"status":"DRAFT_REFERENCE_MATCH","reason":"DOCUMENT_ID_MATCH_NOT_APPLICABILITY"}
    if field=="administrative_name":
        if value not in quote:return {**out,"reason":"LOCATION_NOT_VERBATIM"}
        match=_geo(value)
        out["reference"]=match
        if match["record"] is None:return {**out,"reason":"NO_UNIQUE_DRAFT_LOCATION"}
        # This confirms a name exists, not that it is the event location.
        return {**out,"status":"DRAFT_REFERENCE_MATCH","reason":"NAME_MATCH_NOT_EVENT_LOCATION"}
    raise ValueError("Unknown fictional document field")

def followup(split,a,b,*,basis):
    if basis not in ("PREPARED_EXAMPLES","SAVED_MODEL_FIXTURES"):raise ValueError("Invalid follow-up basis")
    data=load_cases(split)
    cases=[c for c in data["cases"] if c["split"]==split]
    from .assessment_public_document_benchmark_20261207 import evaluate
    # Validate the bounded schema, but do not use correctness labels in check_fact.
    evaluate(a,split=split);evaluate(b,split=split)
    rows=[]
    for c in cases:
        safe_case={k:c[k] for k in ("id","field","text")}
        l=check_fact(safe_case,a[c["id"]]);r=check_fact(safe_case,b[c["id"]])
        rows.append({"id":c["id"],"field":c["field"],"layer1":l,"layer2":r,
            "review_required":l["status"]=="FOLLOWUP_REVIEW_REQUIRED" or r["status"]=="FOLLOWUP_REVIEW_REQUIRED" or a[c["id"]]["value"]!=b[c["id"]]["value"]})
    return {"version":VERSION,"basis":basis,"dataset_digest":digest_text(canonical_json(data)),
        "case_count":len(rows),"cases":rows,"review_required":sum(r["review_required"] for r in rows),
        "new_provider_requests":0,"original_answers_modified":False,"legal_applicability":"NOT_ESTABLISHED",
        "real_world_accuracy_measured":False}
