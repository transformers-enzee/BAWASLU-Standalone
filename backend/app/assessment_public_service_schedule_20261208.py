"""Read-only comparison of an approved public information service notice and
a separately reviewed official schedule. No legal, electoral conduct, personal
data, provider, casework or routing decisions.
"""
import json
import os
import re
from datetime import date
from .assessment_public_notice_eval_20261207 import official_url, REPRODUCED_SCOPE, _unique_object
from .assessment_registry_snapshot_20261207 import digest_text

CONFIG="BAWASLU_DEV1_PUBLIC_SERVICE_SCHEDULE_REFERENCES"
PURPOSE="PPID_PUBLIC_INFORMATION_SERVICE_APPOINTMENT"
MONTHS={name:i for i,name in enumerate(("januari","februari","maret","april","mei","juni","juli","agustus","september","oktober","november","desember"),1)}
DATE_RE=re.compile(r"(?<!\w)([0-9]{1,2})\s+("+"|".join(MONTHS)+r")\s+([0-9]{4})(?!\w)",re.I)
ISO_RE=re.compile(r"(?<![0-9])[0-9]{4}-[0-9]{2}-[0-9]{2}(?![0-9])")

def _dates(text):
    values=set()
    for raw in ISO_RE.findall(text):
        try:values.add(date.fromisoformat(raw).isoformat())
        except ValueError:return set()
    for day,month,year in DATE_RE.findall(text):
        try:values.add(date(int(year),MONTHS[month.casefold()],int(day)).isoformat())
        except ValueError:return set()
    return values

def _reviewed_reference(approval):
    # Only exact, already approved, non-personal public administrative
    # procedure reproductions; never expand the source approval set.
    if approval.get("scope")!=REPRODUCED_SCOPE or approval.get("document_kind")!="PUBLIC_ADMINISTRATIVE_PROCEDURE":
        return None
    try:
        raw=os.getenv(CONFIG,"[]")
        if len(raw)>50000:return None
        rows=json.loads(raw,object_pairs_hook=_unique_object)
        if not isinstance(rows,list) or len(rows)>20:return None
        matching=[r for r in rows if isinstance(r,dict) and
                  r.get("campaign_id")==str(approval["campaign_id"]) and
                  r.get("result_id")==str(approval["result_id"])]
        if len(matching)!=1:return None
        r=matching[0]
        if set(r)!={"campaign_id","result_id","source_digest","approved_excerpt_digest","purpose","reference_url","reference_date","reference_quote","reviewed_on","same_public_service_event_reviewed"}:
            return None
        if (r["purpose"]!=PURPOSE or r["same_public_service_event_reviewed"] is not True or
            r["source_digest"]!=approval["source_digest"] or
            r["approved_excerpt_digest"]!=digest_text(approval["excerpt"]) or
            not official_url(r["reference_url"]) or r["reference_url"] in
            (approval["source_url"],approval.get("official_document_url"))):
            return None
        reviewed=date.fromisoformat(r["reviewed_on"])
        if reviewed.isoformat()!=r["reviewed_on"] or reviewed>date.today():return None
        quote=r["reference_quote"]
        value=r["reference_date"]
        if not isinstance(quote,str) or not quote.strip() or len(quote)>500 or not isinstance(value,str):return None
        if date.fromisoformat(value).isoformat()!=value or _dates(quote)!={value}:return None
        return r
    except (ValueError,TypeError,KeyError,AttributeError):return None

def public_service_schedule_comparison(approval, event):
    result={"status":"NOT_ASSESSED","issue_type":None,"reason":"NO_REVIEWED_PUBLIC_SERVICE_REFERENCE",
            "notice_date":None,"reference_date":None,"reference_url":None,
            "reference_quote":None,"notice_quotes":[],"legal_violation_assessed":False,
            "publication_allowed":False}
    ref=_reviewed_reference(approval)
    if ref is None:return result
    result.update(reference_date=ref["reference_date"],reference_url=ref["reference_url"],
                  reference_quote=ref["reference_quote"])
    value=event.get("value")
    quotes=event.get("quotes")
    expected=approval["expected"]["event_date"]
    if (event.get("status")!="AGREEMENT_NOT_VERIFIED" or not isinstance(value,str) or
        expected["value"]!=value or not isinstance(quotes,list) or not quotes or
        any(not isinstance(q,str) or q not in approval["excerpt"] or _dates(q)!={value} for q in quotes)):
        return {**result,"status":"UNDETERMINED","reason":"NOTICE_DATE_NOT_ESTABLISHED"}
    result.update(notice_date=value,notice_quotes=list(quotes))
    if value==ref["reference_date"]:
        return {**result,"status":"NO_DISCREPANCY","reason":"REVIEWED_DATES_MATCH"}
    return {**result,"status":"POSSIBLE_DISCREPANCY","issue_type":"PUBLIC_SERVICE_SCHEDULE_DATE_MISMATCH",
            "reason":"REVIEWED_DATES_DIFFER"}
