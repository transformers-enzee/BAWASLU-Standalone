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
from .assessment_public_notice_location_20261208 import institutional_location_reference
from .assessment_public_service_schedule_20261208 import public_service_schedule_comparison, _reviewed_reference
from .assessment_public_service_requirements_20261208 import reviewed_requirements, compare_requirements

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

# Extra neutral document facts are permitted only for the exact, separately
# reviewed PPID public-information service appointment document.
SERVICE_FIELDS=("public_service_access_method","public_service_hours")
SERVICE_PROMPT="""For the additional public service fields only, report the notice's explicit generic access method (for example, online form or public service counter) and explicit service hours (not the event date). Return a short verbatim value within an exact supporting quote, or paired null if absent, ambiguous, or identifying a person, account, contact detail or private location. Do not classify conduct, legal compliance, or people."""
def _initial_fields(row):
    return FIELDS+SERVICE_FIELDS if _reviewed_reference(row) is not None else FIELDS

def _validate_service_fact(field,item,excerpt):
    if not isinstance(item,dict) or set(item)!={"value","quote"}:
        raise ValueError("Invalid public-service fact shape")
    value,quote=item["value"],item["quote"]
    if value is None and quote is None:return
    if (not isinstance(value,str) or not value.strip() or len(value)>100 or
        not isinstance(quote,str) or not quote.strip() or len(quote)>300 or
        quote not in excerpt or value not in quote):
        raise ValueError("Public-service fact requires a verbatim source quote")
    # Do not extract direct contact details or account identifiers.
    if re.search(r"@|https?://|www\.|\b[0-9][0-9 .()+-]{6,}[0-9]\b",value,re.I):
        raise ValueError("Contact details are outside the scope")
    if field=="public_service_hours" and not re.search(r"\b(?:[01]?[0-9]|2[0-3])[:.][0-5][0-9]\b",value):
        raise ValueError("Explicit clock time required")

def _service_information(final,fields):
    if not all(f in fields for f in SERVICE_FIELDS):
        return None
    out={}
    for field in SERVICE_FIELDS:
        a,b=(final[layer][field] for layer in LAYERS)
        if a["value"]!=b["value"]:
            out[field]={"status":"UNRESOLVED","value":None,"quotes":[]}
        elif a["value"] is None:
            out[field]={"status":"NOT_ESTABLISHED","value":None,"quotes":[]}
        else:
            out[field]={"status":"AGREEMENT_NOT_VERIFIED","value":a["value"],
                        "quotes":list(dict.fromkeys([a["quote"],b["quote"]]))}
    return {"fields":out,"legal_compliance_assessed":False,"additional_provider_requests":0}

def _request(row,layer,phase,fields,original=None):
    if layer not in LAYERS or phase not in (1,2):raise ValueError("Invalid layer or phase")
    if not fields or len(set(fields))!=len(fields) or any(f not in (FIELDS+SERVICE_FIELDS if phase==1 and _reviewed_reference(row) is not None else FIELDS) for f in fields):raise ValueError("Invalid fields")
    req,_=build_notice_request(row)
    req["messages"][0]["content"]=PROMPT+"\n"+LAYER_PROMPTS[layer]
    if any(f in SERVICE_FIELDS for f in fields):
        req["messages"][0]["content"]+="\n"+SERVICE_PROMPT
    if phase==2:
        req["messages"][0]["content"]+="\nRecheck only the requested facts using your own provisional answers and the same excerpt. Return paired null when unsupported. Never assume that the publisher is the event location. No external search or new facts."
    body={"notice":row["excerpt"],"requested_fields":list(fields)}
    if phase==2:body["own_provisional_answers"]={f:deepcopy(original[f]) for f in fields}
    req["messages"][1]["content"]=canonical_json(body)
    schema=req["response_format"]["json_schema"]["schema"]
    item=schema["properties"][FIELDS[0]]
    schema["properties"]={f:deepcopy(schema["properties"].get(f,item)) for f in fields}
    schema["required"]=list(fields)
    return req

def pair_preview(*,campaign_id,result_id,url,source):
    row=_approved(campaign_id,result_id,url,source)
    fields=_initial_fields(row)
    requests={layer:_request(row,layer,1,fields) for layer in LAYERS}
    identity_data={"version":VERSION,"campaign_id":str(campaign_id),
        "result_id":str(result_id),"source_digest":row["source_digest"],"scope":row["scope"],
        "requests":requests,"reference_digest":digest_text(canonical_json(row["expected"]))}
    requirements=reviewed_requirements(row)
    if requirements is not None:
        identity_data["service_requirements_digest"]=digest_text(canonical_json(requirements))
    identity=digest_text(canonical_json(identity_data))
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
    for field in fields:
        if field in SERVICE_FIELDS:_validate_service_fact(field,packet[field],excerpt)
        else:_validate_value(field,packet[field],excerpt)
    return packet

def followup_fields(excerpt,facts):
    # Recheck reported values and abstentions with a literal contextual clue.
    # A clue alone must never be converted into an asserted fact.
    return tuple(f for f in FIELDS if facts[f]["value"] is not None or CLUES[f].search(excerpt))

def reference_phase_comparison(expected, originals, final, followups):
    """Session-only match diagnostics against the preapproved reviewer answers.

    Called after all model requests. Never used for selecting follow-ups,
    changing answers, provider inputs, legal conclusions or saved receipts.
    """
    def matches(answer, reference):
        return (answer["value"] == reference["value"] and
                (reference["quote"] is None or
                 (answer["quote"] is not None and reference["quote"] in answer["quote"])))
    report = {}
    for layer in LAYERS:
        fields = {}
        for field in FIELDS:
            before = matches(originals[layer][field], expected[field])
            after = matches(final[layer][field], expected[field])
            fields[field] = {
                "initial_match": before,
                "final_match": after,
                "followup_selected": field in followups[layer],
                "change": ("IMPROVED" if after else "REGRESSED") if before != after
                          else ("MATCH_UNCHANGED" if after else "MISMATCH_UNCHANGED"),
            }
        report[layer] = {
            "initial_matches": sum(f["initial_match"] for f in fields.values()),
            "final_matches": sum(f["final_match"] for f in fields.values()),
            "improved": sum(f["change"] == "IMPROVED" for f in fields.values()),
            "regressed": sum(f["change"] == "REGRESSED" for f in fields.values()),
            "fields": fields,
        }
    return {"basis": "APPROVED_REVIEWER_REFERENCE", "field_count": len(FIELDS),
            "layers": report, "additional_provider_requests": 0,
            "real_world_accuracy_measured": False}

def execute_pair(*,campaign_id,result_id,url,source,sender):
    """Internal contract only. Caller must provide a separately authorized,
    accounting-protected sender. No route or actual transport is installed.
    The injected sender is used for unit tests without provider requests.
    """
    row=_approved(campaign_id,result_id,url,source)
    originals={}
    initial_fields=_initial_fields(row)
    requirements=reviewed_requirements(row)
    for layer in LAYERS:
        originals[layer]=parse_facts(sender(_request(row,layer,1,initial_fields)),row["excerpt"],initial_fields)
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
    comparison=reference_phase_comparison(row["expected"],originals,final,followups)
    scores={layer:comparison["layers"][layer]["final_matches"] for layer in LAYERS}
    service_information=_service_information(final,initial_fields)
    # Fail closed if reviewed requirements changed while requests were in flight.
    if requirements!=reviewed_requirements(row):requirements=None
    return {"version":VERSION,"phase1":originals,"final":final,"followup_fields":followups,
        "reconciled":reconciled,"public_service_information":service_information,
        "public_service_requirements":compare_requirements(row,service_information,requirements),"public_service_schedule_comparison":public_service_schedule_comparison(row,reconciled["event_date"]),"institutional_location_reference":institutional_location_reference(reconciled["administrative_location"]),"reference_matches":scores,"reference_phase_comparison":comparison,"field_count":len(FIELDS),
        "sender_calls":2+sum(bool(fields) for fields in followups.values()),
        "independent_truth_verified":False,"publication_allowed":False}
