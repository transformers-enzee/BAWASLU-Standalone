"""Reuse existing, source-anchored AI annotations without a new provider call.

No claim verification, topic frequency ranking, incident clustering, or routing.
Annotations are context only. Officer decisions remain authoritative.
"""
import json
import re
from .intelligence_assessment_v11 import PRELIMINARY_MODELS

def _list(value):
    try:
        value=json.loads(value) if isinstance(value,str) else value
    except (TypeError,ValueError):
        return []
    return value if isinstance(value,list) else []

def _text(value,n):
    return re.sub(r"\s+"," ",value).strip()[:n] if isinstance(value,str) else ""

def saved_context(assessment,source_text,record):
    if not assessment or str(getattr(assessment,"model_version","") or "").upper() in PRELIMINARY_MODELS:
        return []
    # Reviewed records use the officer decision as their primary classification;
    # do not resurrect potentially superseded AI interpretations.
    if record.get("reviewed"):
        return []
    body=str(source_text or "")
    items=[]
    for field,kind,description in (
        ("public_concern_signals_json","SAVED_CONCERN","concern"),
        ("potential_issue_signals_json","SAVED_ISSUE","description"),
        ("player_summaries_json","SAVED_SUMMARY","summary"),
    ):
        for row in _list(getattr(assessment,field,None))[:8]:
            if not isinstance(row,dict):continue
            quote=row.get("evidence_quote")
            text=_text(row.get(description) or row.get("explanation"),240)
            if not isinstance(quote,str) or not text:continue
            quote=quote.strip()
            if not 12<=len(quote)<=400 or quote not in body:continue
            items.append({"kind":kind,"description":text,"quote":quote})
            if len(items)>=3:return items
    return items

def empty_saved():
    return {"annotated_records":0,"reviewed_records":0,"observations":[]}

def add_saved(out,context,record,case_key):
    if record.get("reviewed"):out["reviewed_records"]+=1
    if not context:return
    out["annotated_records"]+=1
    for row in context:
        # Keep distinct descriptions and exact evidence; never call frequency urgency.
        key=row["description"].casefold()
        if any(o["description"].casefold()==key or o["quote"]==row["quote"] for o in out["observations"]):continue
        if len(out["observations"])<3:
            out["observations"].append({**row,"case_key":case_key,"publication_date":record.get("date") or None})
