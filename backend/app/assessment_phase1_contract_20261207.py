"""Offline draft Phase 1 contract, deterministic screening and validation.

This module is for synthetic regression and reference review only. It has no
provider, database, identity matching, person-level scoring or publication path.
Draft questions are not approved legal tests; no finding is a legal conclusion.
"""
from .assessment_methodology_20261207 import ER, BR, VIOLATIONS, STATES, classify_relevance
from .assessment_registry_cache_20261207 import read_bundled_review
from .assessment_registry_projection_20261207 import compact_review

CONTRACT="PHASE1_20261207_DRAFT_1"
SCREEN_QUESTIONS=("VS01","VS02","VS03","VS04")
NAMED=VIOLATIONS[:-1]

def _object(properties):
    return {"type":"object","properties":properties,"required":list(properties),"additionalProperties":False}

def phase1_schema():
    answer=_object({"state":{"type":"string","enum":sorted(STATES)},
                    "reason_en":{"type":"string"},"reason_id":{"type":"string"},
                    "quote":{"type":["string","null"]}})
    screen=_object({key:answer for key in SCREEN_QUESTIONS})
    fallback=_object({"specific_conduct":answer,"in_scope":answer,"not_covered":answer})
    return _object({"contract":{"type":"string","enum":[CONTRACT]},
        "relevance":_object({key:answer for key in ER+BR}),
        "named_screening":_object({key:screen for key in NAMED}),
        "others":fallback})

def prepare_draft_reference(cache):
    snapshot=read_bundled_review(cache)
    return {"contract":CONTRACT,"registry_version":snapshot["version"],
            "registry_digest":cache.identity[1],"active":False,
            "reference":compact_review(snapshot)}

def _keys(value, expected):
    if not isinstance(value,dict) or set(value)!=set(expected):
        raise ValueError("Missing or unexpected contract fields")

def _answer(value, source):
    _keys(value,("state","reason_en","reason_id","quote"))
    state=value["state"]
    if not isinstance(state,str) or state not in STATES:
        raise ValueError("Invalid three-state answer")
    for key in ("reason_en","reason_id"):
        reason=value[key]
        if not isinstance(reason,str) or not reason.strip() or len(reason)>800:
            raise ValueError("Nonempty bounded bilingual rationale required")
    quote=value["quote"]
    if quote is not None and (not isinstance(quote,str) or not quote.strip() or len(quote)>1200 or quote not in source):
        raise ValueError("Evidence must be an exact source excerpt")
    if state=="YES" and quote is None:
        raise ValueError("YES requires supporting source excerpt")
    return state

def screen_status(answers):
    _keys(answers, SCREEN_QUESTIONS)
    if any(not isinstance(v,str) or v not in STATES for v in answers.values()):
        raise ValueError("Invalid screening state")
    conduct,scope,evidence,excluded=(answers[k] for k in SCREEN_QUESTIONS)
    if excluded=="YES" or scope=="NO":
        return "NOT_APPLICABLE"
    if conduct=="NO":
        return "NO_INDICATION"
    if conduct=="YES" and scope=="YES" and evidence=="YES" and excluded=="NO":
        return "POSSIBLE"
    # A specific indication or evidence can justify unresolved context;
    # uncertainty alone with no supported indication is not a shortlist.
    if conduct=="YES" or evidence=="YES":
        return "NEEDS_CONTEXT"
    return "UNDETERMINED"

def validate_phase1(raw, source):
    if not isinstance(source,str) or not source.strip() or len(source)>20000:
        raise ValueError("Bounded original text required")
    _keys(raw,("contract","relevance","named_screening","others"))
    if raw["contract"]!=CONTRACT:
        raise ValueError("Wrong assessment contract")
    _keys(raw["relevance"],ER+BR)
    relevance=classify_relevance({k:_answer(v,source) for k,v in raw["relevance"].items()})
    _keys(raw["named_screening"],NAMED)
    statuses={};evidence={}
    for code in NAMED:
        answers=raw["named_screening"][code]
        _keys(answers,SCREEN_QUESTIONS)
        statuses[code]=screen_status({k:_answer(v,source) for k,v in answers.items()})
        # Validated above, so each quote is already an exact source excerpt.
        evidence[code]=next((answers[q]["quote"] for q in ("VS01","VS03")
                             if isinstance(answers[q].get("quote"),str)),None)
    other=raw["others"]
    _keys(other,("specific_conduct","in_scope","not_covered"))
    o={k:_answer(v,source) for k,v in other.items()}
    # Never use Others as a generic uncertainty bucket. A named finding does
    # not automatically exclude a distinct additional incident, but this
    # draft contract lacks incident-level separation, so conservatively hold.
    if all(v=="YES" for v in o.values()):
        statuses["V99"]="NEEDS_CONTEXT" if any(v in ("POSSIBLE","NEEDS_CONTEXT") for v in statuses.values()) else "POSSIBLE"
    elif "NO" in o.values():
        statuses["V99"]="NOT_APPLICABLE"
    else:
        statuses["V99"]="UNDETERMINED"
    shortlist=[k for k in VIOLATIONS if statuses[k]=="POSSIBLE"]
    context=[k for k in VIOLATIONS if statuses[k]=="NEEDS_CONTEXT"]
    contradiction=relevance["relevance"]=="IRRELEVANT" and bool(shortlist)
    return {"contract":CONTRACT,"status":"DRAFT_OFFLINE_ONLY","active":False,
            "relevance":relevance,"screening":statuses,"possible_types":shortlist,
            "context_review_types":context,"scope_consistency_required":contradiction,
            "screening_evidence":evidence,
            "legal_status":"NOT_ASSESSED","publication_allowed":False}
