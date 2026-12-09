"""Read-only preparation and coverage of existing source-anchored annotations.

Counts describe saved data, not incident counts or legal findings. Reviewed
records keep their officer decision; prior AI descriptions are not resurrected.
"""
import hashlib
import json
import re
from .intelligence_assessment_v11 import PRELIMINARY_MODELS

KINDS=("SAVED_CONCERN","SAVED_ISSUE","SAVED_SUMMARY")
FIELDS=(("public_concern_signals_json","SAVED_CONCERN","concern"),
        ("potential_issue_signals_json","SAVED_ISSUE","description"),
        ("player_summaries_json","SAVED_SUMMARY","summary"))
# Potential Violations and Needs Attention drafts must not override the direct
# monitoring gate. Count their availability but do not reuse them as findings.
REUSABLE_PLAYERS={"Public Concerns","Emerging Narratives"}

def _list(value):
    try:
        value=json.loads(value) if isinstance(value,str) else value
    except (TypeError,ValueError):
        return []
    return value if isinstance(value,list) else []

def _obj(value):
    try:
        value=json.loads(value) if isinstance(value,str) else value
    except (TypeError,ValueError):
        return {}
    return value if isinstance(value,dict) else {}

def _text(value,n):
    return re.sub(r"\s+"," ",value).strip()[:n] if isinstance(value,str) else ""

def source_quote(quote,body):
    if not isinstance(quote,str):return None
    quote=quote.strip()
    if not 12<=len(quote)<=500:return None
    if quote in body:return quote
    # Existing DEV1 contract permits case-insensitive matching; return only
    # the actual source substring, never the model's altered casing.
    match=re.search(re.escape(quote),body,re.IGNORECASE)
    return match.group(0) if match and match.group(0).casefold()==quote.casefold() else None

def inspect_saved(assessment,source_text,record):
    body=str(source_text or "")
    digest=hashlib.sha256(body.strip().encode("utf-8")).hexdigest()
    complete=bool(assessment and str(getattr(assessment,"model_version","") or "").upper() not in PRELIMINARY_MODELS)
    reviewed=bool(record.get("reviewed"))
    coverage={"saved_assessment":bool(assessment),"nonpreliminary_assessment":complete,
              "source_text":bool(body.strip()),"officer_reviewed":reviewed,
              "sentiment_explanation_present":bool(_text(getattr(assessment,"sentiment_explanation",None),1)),
              "attention_present":False,"attention_source_anchored":False,
              "summary_fingerprint_mismatch":False,"summary_fingerprint_missing":False,
              "summary_nonreusable_player":False,
              "fields":{kind:{"present":False,"source_valid":False,"reusable":False} for kind in KINDS}}
    attention=_obj(getattr(assessment,"attention_assessment_json",None))
    coverage["attention_present"]=bool(attention)
    coverage["attention_source_anchored"]=bool(complete and source_quote(attention.get("evidence_quote"),body))
    items=[]
    for field,kind,description in FIELDS:
        rows=_list(getattr(assessment,field,None))
        state=coverage["fields"][kind]
        state["present"]=bool(rows)
        if not complete:continue
        for row in rows[:8]:
            if not isinstance(row,dict):continue
            quote=source_quote(row.get("source_quote") if kind=="SAVED_SUMMARY" else row.get("evidence_quote"),body)
            text=_text(row.get(description) or row.get("explanation"),500 if kind=="SAVED_SUMMARY" else 400)
            if kind=="SAVED_SUMMARY":
                fingerprint=row.get("source_text_sha256")
                if not fingerprint:
                    coverage["summary_fingerprint_missing"]=True
                    continue
                if fingerprint!=digest:
                    coverage["summary_fingerprint_mismatch"]=True
                    continue
                if row.get("provenance")!="PRODUCTION_AI_PIPELINE" or row.get("status")!="AI_DRAFT_REQUIRES_HUMAN_REVIEW":continue
                if row.get("player") not in REUSABLE_PLAYERS:
                    coverage["summary_nonreusable_player"]=True
                    if quote and text:state["source_valid"]=True
                    continue
            if not quote or not text:continue
            if row.get("legal_violation_confirmed") is True:continue
            state["source_valid"]=True
            if reviewed:continue
            state["reusable"]=True
            items.append({"kind":kind,"description":text,"quote":quote})
    # Prefer already synthesized summaries, then concern/issue context.
    items.sort(key=lambda row:{"SAVED_SUMMARY":0,"SAVED_CONCERN":1,"SAVED_ISSUE":2}[row["kind"]])
    return items[:3],coverage

def saved_context(assessment,source_text,record):
    return inspect_saved(assessment,source_text,record)[0]

def empty_saved():
    return {"annotated_records":0,"reviewed_records":0,"observations":[],
            "coverage":{"eligible_records":0,"saved_assessment":0,"nonpreliminary_assessment":0,
                        "source_text":0,"officer_reviewed":0,"sentiment_explanation_present":0,
                        "attention_present":0,"attention_source_anchored":0,
                        "summary_fingerprint_mismatch":0,"summary_fingerprint_missing":0,
                        "summary_nonreusable_player":0,
                        "fields":{kind:{"present":0,"source_valid":0,"reusable":0} for kind in KINDS}}}

def add_saved(out,context,record,case_key,coverage=None):
    if coverage is not None:
        totals=out["coverage"]
        totals["eligible_records"]+=1
        for key,value in coverage.items():
            if key=="fields":
                for kind,states in value.items():
                    for state,yes in states.items():totals["fields"][kind][state]+=int(yes)
            else:totals[key]+=int(value)
    if record.get("reviewed"):out["reviewed_records"]+=1
    if not context:return
    out["annotated_records"]+=1
    for row in context:
        key=row["description"].casefold()
        if any(o["description"].casefold()==key or o["quote"]==row["quote"] for o in out["observations"]):continue
        if len(out["observations"])<3:
            out["observations"].append({**row,"case_key":case_key,"publication_date":record.get("date") or None})
