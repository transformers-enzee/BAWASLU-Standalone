"""Integrated synthetic contract replay. No model calls, storage, monitoring or routing.
Caller supplies two independent fixture packets, not an AI execution adapter.
No conclusion about real-world independence or model accuracy can be drawn.
"""
import copy
from .assessment_contextual_phase1_20261207 import validate_contextual_phase1
from .assessment_phase2_contract_20261207 import validate_phase2
from .assessment_document_review_20261207 import review_relevance
from .assessment_phase1_compact_20261207 import encode,decode,payload_comparison
from .assessment_registry_manifest_20261207 import manifest_identity
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text

def _packet(layer):
    if not isinstance(layer,dict) or set(layer)!={"phase1","phase2","relevance_updates"}:
        raise ValueError("Explicit fixture inputs required for each layer")
    return copy.deepcopy(layer)

def replay_fixture(*,source,layer1,layer2,cache,max_requests):
    if type(max_requests) is not int or not 2<=max_requests<=4:
        raise ValueError("Explicit simulated request ceiling 2–4 required")
    if not isinstance(source,str) or not source.strip():
        raise ValueError("Synthetic source text required")
    packets=(_packet(layer1),_packet(layer2))
    if max_requests < 2+sum(p["phase2"] is not None or p["relevance_updates"] is not None for p in packets):
        raise ValueError("Insufficient simulated request ceiling")
    manifest=manifest_identity(cache)
    layers=[]
    for i,packet in enumerate(packets,1):
        raw=packet["phase1"]
        # Encode/decode round trip confirms all 111 answers survive compact transport.
        compact=encode(raw["assessment"],source)
        decoded=decode(compact,source)
        if decoded!=raw["assessment"]:
            raise ValueError("Lossy response encoding")
        validated=validate_contextual_phase1(raw,source,cache)
        plan=validated["phase2_plan"]
        detail=None;revision=None
        if packet["phase2"] is not None:
            detail=validate_phase2(packet["phase2"],raw,source,cache)
        if packet["relevance_updates"] is not None:
            revision=review_relevance(raw,source,cache,packet["relevance_updates"])
        # One hypothetical follow-up request can contain both supplied subparts.
        count=1+int(detail is not None or revision is not None)
        outstanding=[]
        if plan["status"]=="SCOPE_CONSISTENCY_REQUIRED":
            outstanding.append("SCOPE_CONSISTENCY_REQUIRED")
        if plan["targeted_types"] and detail is None:outstanding.append("DETAILED_REVIEW_NOT_SUPPLIED")
        if "P201" in plan["triggers"] and revision is None:outstanding.append("RELEVANCE_REVIEW_NOT_SUPPLIED")
        if "P202" in plan["triggers"]:outstanding.append("CONTEXT_LOOKUP_NOT_EXECUTED")
        if "P204" in plan["triggers"]:outstanding.append("VERIFICATION_NOT_EXECUTED")
        if plan["unresolved_types"]:outstanding.append("UNRESOLVED_SCREENING")
        layers.append({"layer":i,"phase1":validated,"phase1_digest":digest_text(canonical_json(raw)),
            "phase2":detail,"relevance_revision":revision,"outstanding":outstanding,
            "simulated_requests":count,"payload_comparison":payload_comparison(raw["assessment"],source)})
    used=sum(x["simulated_requests"] for x in layers)
    if used>max_requests:raise ValueError("Simulated budget exceeded")
    # Compare contract outputs only; do not derive a merged accusation or action.
    a,b=(x["phase1"]["assessment"] for x in layers)
    disagreements=[key for key in a["screening"] if a["screening"][key]!=b["screening"][key]]
    return {"status":"SYNTHETIC_REPLAY_ONLY","active":False,
        "source_digest":digest_text(source),"manifest_version":manifest[0],"manifest_digest":manifest[1],
        "base_registry_version":cache.identity[0],"base_registry_digest":cache.identity[1],
        "layers":layers,"comparison":{"relevance_differs":a["relevance"]!=b["relevance"],
            "screening_difference_ids":disagreements,"independence_verified":False},
        "simulated_requests":used,"simulated_ceiling":max_requests,"actual_provider_requests":0,
        "publication_allowed":False,"legal_rule_execution_allowed":False}
