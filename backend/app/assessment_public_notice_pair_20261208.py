"""Independent factual evaluation of one explicitly approved institutional excerpt.

No discovery, bulk processing, person data, external queries or automatic routing.
This module prepares bounded requests and validates outputs; no provider transport
or live execution authorization is provided here.
"""
import json
import re
from copy import deepcopy
from .assessment_public_notice_eval_20261207 import (
    FIELDS, MODEL, PROMPT, build_notice_request, _validate_value, _unique_object,
    approved_source,
)
from .assessment_registry_snapshot_20261207 import canonical_json, digest_text

VERSION="APPROVED_INSTITUTIONAL_FACT_PAIR_V1"
LAYERS=("layer1","layer2")
MAX_REQUESTS=4
LAYER_PROMPTS={
    "layer1":"Extract the requested neutral facts directly. Distinguish the event from the publication and the location from the publisher.",
    "layer2":"Independently audit the source text for explicit support. Consider missing and ambiguous facts before reporting a value.",
}
# A clue is not evidence that a fact is established. It only justifies a
# focused review of this already approved excerpt, never a new source search.
CLUES={
    "event_date":re.compile(r"\b(?:[0-9]{1,2}\s+(?:januari|februari|maret|april|mei|juni|juli|agustus|september|oktober|november|desember)|[0-9]{1,2}[/.-][0-9]{1,2}|20[0-9]{2}-[0-9]{2}-[0-9]{2})\b",re.I),
    "administrative_location":re.compile(r"\b(?:kabupaten|kota|provinsi)\b",re.I),
    "regulation_id":re.compile(r"\bPKPU\b",re.I),
}
def _approved(campaign_id,result_id,url,source):
    row=approved_source(campaign_id=campaign_id,result_id=result_id,url=url,source=source)
    if row is None:raise PermissionError("Exact institutional approval required")
    return row

def _request(row,layer,phase,fields,original=None):
    if layer not in LAYERS or phase not in (1,2):raise ValueError("Invalid layer or phase")
    if not fields or len(set(fields))!=len(fields) or any(f not in FIELDS for f in fields):raise ValueError("Invalid fields")
    req,_=build_notice_request(row)
    req["messages"][0]["content"]=PROMPT+"\n"+LAYER_PROMPTS[layer]
    if phase==2:
        req["messages"][0]["content"]+="\nRecheck only the requested facts using your own provisional answers and the same excerpt. Return paired null when unsupported. Never assume that the publisher is the event location. No external search or new facts."
    body={"notice":row["excerpt"],"requested_fields":list(fields)}
    if phase==2:body["own_provisional_answers"]={f:deepcopy(original[f]) for f in fields}
    req["messages"][1]["content"]=canonical_json(body)
    schema=req["response_format"]["json_schema"]["schema"]
    schema["properties"]={f:schema["properties"][f] for f in fields}
    schema["required"]=list(fields)
    return req

def pair_preview(*,campaign_id,result_id,url,source):
    row=_approved(campaign_id,result_id,url,source)
    requests={layer:_request(row,layer,1,FIELDS) for layer in LAYERS}
    identity=digest_text(canonical_json({"version":VERSION,"campaign_id":str(campaign_id),
        "result_id":str(result_id),"source_digest":row["source_digest"],"scope":row["scope"],
        "requests":requests,"reference_digest":digest_text(canonical_json(row["expected"]))}))
    # Preview does not return raw prompts, expected answers or any paid authorization.
    return {"version":VERSION,"plan_digest":identity,"model":MODEL,"phase1_requests":2,
        "conditional_phase2_requests_max":2,"maximum_requests":MAX_REQUESTS,
        "maximum_output_tokens":MAX_REQUESTS*600,"actual_provider_requests":0,
        "execution_available":False,"scope":"APPROVED_INSTITUTIONAL_FACTS_ONLY"}

def parse_facts(raw,excerpt,fields):
    if not isinstance(raw,dict) or not isinstance(raw.get("choices"),list) or len(raw["choices"])!=1:raise ValueError("Invalid response")
    choice=raw["choices"][0]
    if not isinstance(choice,dict) or choice.get("finish_reason")!="stop":raise ValueError("Incomplete response")
    message=choice.get("message")
    if not isinstance(message,dict) or message.get("refusal"):raise ValueError("Model refusal")
    content=message.get("content")
    if not isinstance(content,str) or len(content)>10000:raise ValueError("Invalid response content")
    packet=json.loads(content,object_pairs_hook=_unique_object)
    if not isinstance(packet,dict) or set(packet)!=set(fields):raise ValueError("Invalid response fields")
    for field in fields:_validate_value(field,packet[field],excerpt)
    return packet

def followup_fields(excerpt,facts):
    # Recheck reported values and abstentions with a literal contextual clue.
    # A clue alone must never be converted into an asserted fact.
    return tuple(f for f in FIELDS if facts[f]["value"] is not None or CLUES[f].search(excerpt))

def execute_pair(*,campaign_id,result_id,url,source,sender):
    """Internal contract only. Caller must provide a separately authorized,
    accounting-protected sender. No route or actual transport is installed.
    The injected sender is used for unit tests without provider requests.
    """
    row=_approved(campaign_id,result_id,url,source)
    originals={}
    for layer in LAYERS:
        originals[layer]=parse_facts(sender(_request(row,layer,1,FIELDS)),row["excerpt"],FIELDS)
    final=deepcopy(originals)
    followups={}
    for layer in LAYERS:
        fields=followup_fields(row["excerpt"],originals[layer])
        followups[layer]=list(fields)
        if fields:
            response=sender(_request(row,layer,2,fields,originals[layer]))
            final[layer].update(parse_facts(response,row["excerpt"],fields))
    reconciled={}
    for f in FIELDS:
        a,b=(final[layer][f] for layer in LAYERS)
        if a["value"]!=b["value"]:
            reconciled[f]={"status":"UNRESOLVED","value":None,"quotes":[]}
        elif a["value"] is None:
            reconciled[f]={"status":"BOTH_ABSTAINED","value":None,"quotes":[]}
        else:
            reconciled[f]={"status":"AGREEMENT_NOT_VERIFIED","value":a["value"],"quotes":list(dict.fromkeys([a["quote"],b["quote"]]))}
    # Reference answers are consulted only after all independent requests.
    scores={layer:sum(final[layer][f]["value"]==row["expected"][f]["value"] and
        (row["expected"][f]["quote"] is None or (final[layer][f]["quote"] is not None and row["expected"][f]["quote"] in final[layer][f]["quote"]))
        for f in FIELDS) for layer in LAYERS}
    return {"version":VERSION,"phase1":originals,"final":final,"followup_fields":followups,
        "reconciled":reconciled,"reference_matches":scores,"field_count":len(FIELDS),
        "sender_calls":2+sum(bool(fields) for fields in followups.values()),
        "independent_truth_verified":False,"publication_allowed":False}
