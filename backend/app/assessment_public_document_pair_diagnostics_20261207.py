"""Post-evaluation diagnostics for bundled fictional administrative documents.
No provider calls, arbitrary inputs at the API boundary, person-level data,
legal conclusions or live assessment routing. Draft document references are
displayed after scoring only; reference answers are never supplied to either AI.
"""
from .assessment_public_document_benchmark_20261207 import load_cases,evaluate,FIELDS
from .assessment_public_notice_reference_20261207 import reference_match
from .assessment_public_document_followup_20261207 import followup
from .assessment_public_document_evidence_review_20261207 import evidence_review
from .assessment_neutral_notice_review_20261207 import review_pack,prepared_scoring_demo
from .assessment_neutral_notice_readiness_20261207 import readiness as neutral_readiness
from .assessment_public_document_phase2_preview_20261207 import preview as phase2_preview,prepared_revision_demo
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text

VERSION="PUBLIC_DOCUMENT_PAIR_DIAGNOSTICS_20261207_V1"
GOOD={"MATCH","CORRECT_ABSTENTION"}
GUIDANCE={
    "UNSUPPORTED_ABSTENTION":"Check that unavailable facts return null for both fields.",
    "UNSUPPORTED_EVIDENCE":"Check verbatim supporting quotations.",
    "FALSE_ASSERTION":"Check abstention when the requested fact is absent.",
    "MISSED_FACT":"Check explicit facts overlooked by extraction.",
    "INCORRECT_VALUE":"Check field meaning and normalization.",
    "INSUFFICIENT_REFERENCE":"Check whether the quote supports the complete fact.",
}

def reference_context(split):
    data=load_cases(split)
    cases=[c for c in data["cases"] if c["split"]==split]
    if not cases:raise ValueError("Unknown fixture split")
    manifest=reference_match(None)
    rows=[]
    geography=[]
    from .assessment_geographic_directory_20261207 import _load
    provinces,grouped,geo_digest=_load()
    for c in cases:
        if c["field"]=="document_id" and c["expected"] is not None:
            match=reference_match(c["expected"])
            rows.append({"id":c["id"],"document":match["document"],"status":match["status"]})
        if c["field"]=="administrative_name" and c["expected"] is not None:
            # Exact match after explicit Kabupaten abbreviation expansion only.
            # No fuzzy search or inference from publisher or venue.
            name=c["expected"].strip()
            if name.startswith("Kab. "):name="Kabupaten "+name[5:]
            matches=[{"code":code,"name":n,"province_code":parent,"province_name":provinces[parent]}
                for parent,children in grouped.items() for code,n in children if n.casefold()==name.casefold()]
            geography.append({"id":c["id"],"status":"UNIQUE_DRAFT_NAME_MATCH" if len(matches)==1 else "NO_UNIQUE_DRAFT_MATCH",
                "reference":matches[0] if len(matches)==1 else None})
    return {"version":manifest["version"],"digest":manifest["digest"],
        "status":"DRAFT_METADATA_ONLY","used_in_model_prompt":False,
        "legal_applicability":"NOT_ESTABLISHED","document_examples":rows,
        "geographic_examples":geography,"geographic_source_digest":geo_digest,"geographic_source_status":"SOURCE_APPROVAL_PENDING"}

def diagnose(split,a,b,*,basis):
    if basis not in ("PREPARED_EXAMPLES","SAVED_MODEL_FIXTURES"):
        raise ValueError("Diagnostic basis required")
    scores=[evaluate(p,split=split) for p in (a,b)]
    if scores[0]["dataset_digest"]!=scores[1]["dataset_digest"]:raise ValueError("Dataset mismatch")
    cases=[]
    for x,y in zip(scores[0]["details"],scores[1]["details"]):
        if x["id"]!=y["id"] or x["field"]!=y["field"]:raise ValueError("Case mismatch")
        l=x["status"] in GOOD;r=y["status"] in GOOD
        value_match=a[x["id"]]["value"]==b[x["id"]]["value"]
        cases.append({"id":x["id"],"field":x["field"],"layer1_status":x["status"],"layer2_status":y["status"],
            "value_agreement":value_match,"outcome":"BOTH_CORRECT" if l and r else "LAYER1_ONLY" if l else "LAYER2_ONLY" if r else "BOTH_INCORRECT",
            "shared_wrong_value":not l and not r and value_match})
    counts={k:sum(c["outcome"]==k for c in cases) for k in ("BOTH_CORRECT","LAYER1_ONLY","LAYER2_ONLY","BOTH_INCORRECT")}
    errors={s:{"layer1":sum(c["layer1_status"]==s for c in cases),
        "layer2":sum(c["layer2_status"]==s for c in cases),"review_guidance":g}
        for s,g in GUIDANCE.items() if any(s in (c["layer1_status"],c["layer2_status"]) for c in cases)}
    return {"version":VERSION,"basis":basis,"split":split,"dataset_digest":scores[0]["dataset_digest"],
        "case_count":len(cases),"outcomes":counts,"shared_wrong_value_count":sum(c["shared_wrong_value"] for c in cases),
        "value_disagreement_count":sum(not c["value_agreement"] for c in cases),
        "by_field":{f:{"count":scores[0]["by_field"][f]["count"],
            "layer1_correct":scores[0]["by_field"][f]["correct"],"layer2_correct":scores[1]["by_field"][f]["correct"]} for f in FIELDS},
        "errors":errors,"cases":cases,"reference_context":reference_context(split),
        "followup":followup(split,a,b,basis=basis),
        "evidence_review":evidence_review(split,a,b,basis=basis),
        "neutral_notice_review_pack":review_pack() if split=="challenge" else None,
        "neutral_notice_scoring_demo":prepared_scoring_demo() if split=="challenge" else None,
        "neutral_notice_readiness":neutral_readiness() if split=="challenge" else None,
        "phase2_preview":phase2_preview(split,a,b,basis=basis),
        "prepared_revision_demo":prepared_revision_demo(split,a,b) if basis=="PREPARED_EXAMPLES" else None,
        "new_provider_requests":0,"real_world_accuracy_measured":False}

def prepared_diagnostics(split):
    cases=[c for c in load_cases(split)["cases"] if c["split"]==split]
    a={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in cases}
    b={k:dict(v) for k,v in a.items()}
    pos=[c for c in cases if c["expected"] is not None]
    neg=[c for c in cases if c["expected"] is None]
    # Deliberately prepared errors: both layers miss a fact, one unsupported quote,
    # and one false assertion. These are not generated model outputs.
    a[pos[0]["id"]]={"value":None,"quote":None}
    b[pos[0]["id"]]={"value":None,"quote":None}
    a[pos[1]["id"]]["quote"]="Deliberately unsupported example quote"
    b[neg[0]["id"]]={"value":"Illustrative unsupported value","quote":neg[0]["text"]}
    return diagnose(split,a,b,basis="PREPARED_EXAMPLES")

def saved_diagnostics(split,result,plan):
    if (not isinstance(result,dict) or result.get("pair_digest")!=plan["pair_digest"] or
        result.get("dataset_digest")!=plan["dataset_digest"] or result.get("version")!=plan["version"] or
        result.get("actual_provider_requests")!=2):
        raise ValueError("Incompatible saved fictional result")
    cases=[c for c in load_cases(split)["cases"] if c["split"]==split]
    rows=result["comparison"]["cases"]
    if not isinstance(rows,list) or len(rows)!=len(cases):raise ValueError("Incompatible fixture rows")
    a={};b={}
    for c,r in zip(cases,rows):
        if any(r.get(k)!=c[k] for k in ("id","field","text")) or r.get("reference")!=c["expected"] or r.get("reference_quote")!=c["quote"]:
            raise ValueError("Incompatible fixture provenance")
        a[c["id"]]={k:r["layer1"][k] for k in ("value","quote")}
        b[c["id"]]={k:r["layer2"][k] for k in ("value","quote")}
    diagnostic=diagnose(split,a,b,basis="SAVED_MODEL_FIXTURES")
    diagnostic["pair_digest"]=plan["pair_digest"]
    return diagnostic
