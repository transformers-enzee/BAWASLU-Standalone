"""Offline, source-bound diagnostics for fixed fictional administrative documents.
Never changes a stored answer or provider receipt. Not a live assessment engine.
"""
from .assessment_public_document_benchmark_20261207 import load_cases,evaluate,FIELDS
from .assessment_public_document_followup_20261207 import source_candidates,check_fact
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text

VERSION="FICTIONAL_EVIDENCE_REVIEW_20261207_V1"

def exact_quote_candidate(source,quote):
    if not isinstance(quote,str) or not quote or len(quote)>1200:return None
    if quote in source:return None
    # Same-length ASCII/Unicode case-only variation; unique literal match only.
    # Never repair wording, punctuation, whitespace or infer an absent quotation.
    folded=quote.casefold()
    if len(folded)!=len(quote):return None
    matches=[i for i in range(len(source)-len(quote)+1)
        if source[i:i+len(quote)].casefold()==folded]
    if len(matches)!=1:return None
    i=matches[0]
    return {"quote":source[i:i+len(quote)],"start":i,"end":i+len(quote),
        "method":"UNIQUE_CASE_ONLY_SOURCE_MATCH"}

def review_layer(split,predictions):
    scored=evaluate(predictions,split=split)
    cases=[c for c in load_cases(split)["cases"] if c["split"]==split]
    before={r["id"]:r["status"] for r in scored["details"]}
    candidate_answers={k:dict(v) for k,v in predictions.items()}
    rows=[]
    for c in cases:
        ident=c["id"];p=predictions[ident]
        value_ok=p["value"]==c["expected"]
        quote_ok=(p["value"] is None and p["quote"] is None) or (
            p["value"] is not None and isinstance(p["quote"],str) and p["quote"] in c["text"])
        safe={k:c[k] for k in ("id","field","text")}
        proposed=exact_quote_candidate(c["text"],p["quote"]) if p["value"] is not None else None
        if proposed:
            repaired={"value":p["value"],"quote":proposed["quote"]}
            check=check_fact(safe,repaired)
            if check["reason"] in ("EXACT_QUOTE_REQUIRED","DATE_NOT_SUPPORTED_BY_QUOTE","DOCUMENT_ID_NOT_SUPPORTED_BY_QUOTE","LOCATION_NOT_VERBATIM"):
                proposed=None
            else:candidate_answers[ident]=repaired
        # Context hints are literal source excerpts, not inferred answers.
        clues=source_candidates(safe)
        rows.append({"id":ident,"field":c["field"],"value_correct":value_ok,"exact_quote_or_paired_null":quote_ok,
            "strict_status":before[ident],"quote_repair_proposal":proposed,
            "source_clues":[{"value":x["value"],"quote":x["quote"]} for x in clues] if len(clues)>1 else [],
            "context_review_required":len({x["value"] for x in clues})>1})
    after=evaluate(candidate_answers,split=split)
    statuses={x["id"]:x["status"] for x in after["details"]}
    for row in rows:row["proposed_strict_status"]=statuses[row["id"]]
    def stats(items):
        return {"count":len(items),"value_correct":sum(x["value_correct"] for x in items),
            "exact_quote_or_paired_null":sum(x["exact_quote_or_paired_null"] for x in items),
            "strict_correct":sum(x["strict_status"] in ("MATCH","CORRECT_ABSTENTION") for x in items),
            "proposed_strict_correct":sum(x["proposed_strict_status"] in ("MATCH","CORRECT_ABSTENTION") for x in items)}
    return {"summary":stats(rows),"by_field":{f:stats([x for x in rows if x["field"]==f]) for f in FIELDS},
        "cases":rows,"original_digest":digest_text(canonical_json(predictions)),
        "original_answers_modified":False}

def evidence_review(split,a,b,*,basis):
    if basis not in ("PREPARED_EXAMPLES","SAVED_MODEL_FIXTURES"):raise ValueError("Invalid basis")
    layers=[review_layer(split,p) for p in (a,b)]
    # Agreement on a correct value with bad evidence is not a shared wrong value.
    cases=[c for c in load_cases(split)["cases"] if c["split"]==split]
    shared_wrong=sum(a[c["id"]]["value"]==b[c["id"]]["value"] and a[c["id"]]["value"]!=c["expected"] for c in cases)
    return {"version":VERSION,"basis":basis,"layers":layers,"shared_incorrect_value_count":shared_wrong,
        "new_provider_requests":0,"original_answers_modified":False,
        "proposal_only":True,"real_world_accuracy_measured":False}
