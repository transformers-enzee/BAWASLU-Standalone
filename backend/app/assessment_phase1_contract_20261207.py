"""Offline draft Phase 1 contract, deterministic screening and validation.

This module is for synthetic regression and reference review only. It has no
provider, database, identity matching, person-level scoring or publication path.
Draft questions are not approved legal tests; no finding is a legal conclusion.

Validation is strict by default: an answer that breaks the quoting or field rules
rejects the whole record, which is what the operational path has always done. The
``tolerant`` mode is opt-in for the developer test set and the compact contract. It
never accepts evidence the post does not contain - a quote that cannot be located
in the source is dropped and a YES that depended on it becomes UNDETERMINED - but
it keeps the rest of the record instead of discarding it, and it reports what it
dropped in ``diagnostics``.
"""
from .assessment_methodology_20261207 import ER, BR, VIOLATIONS, STATES, classify_relevance
from .assessment_registry_cache_20261207 import read_bundled_review
from .assessment_registry_projection_20261207 import compact_review

CONTRACT="PHASE1_20261207_DRAFT_1"
SCREEN_QUESTIONS=("VS01","VS02","VS03","VS04")
NAMED=VIOLATIONS[:-1]

# Deterministic stand-ins used only when a tolerant record omits a rationale.
# They state what the record does and does not contain; they are never evidence.
REASON_ABSENT_EN="No indication in the post text."
REASON_ABSENT_ID="Tidak ada indikasi dalam teks unggahan."
REASON_OMITTED_EN="Reason not supplied by the model."
REASON_OMITTED_ID="Alasan tidak disediakan oleh model."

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

def _diag(diagnostics,code,path,detail="",**extra):
    """Record what a tolerant pass dropped, without inventing any information.

    ``extra`` carries structured facts for a diagnostic a review has to act on (the
    field, the reference that should have supported it, why it did not, and the states
    before and after). Absent values are left out rather than written as blanks.
    """
    if diagnostics is None:
        return
    row={"code":code,"path":path,"detail":str(detail)[:200]}
    for key,value in extra.items():
        if value not in (None,""):
            row[key]=value
    diagnostics.append(row)

def _norm_ws(value):
    return " ".join(str(value).split())

def _locate(quote,source):
    """Exact source substring for a quote that differs only in whitespace.

    Returns None when the quote is not in the source at all, so a paraphrased or
    invented excerpt is never accepted. Only whitespace differences (line breaks,
    repeated spaces) are bridged, and the returned text is always a real slice of
    the source, so a stored quote stays a verbatim excerpt.
    """
    target=_norm_ws(quote)
    if not target:
        return None
    chars=[];index=[]
    previous_space=False
    for position,char in enumerate(source):
        if char.isspace():
            if previous_space:
                continue
            chars.append(" ");index.append(position);previous_space=True
        else:
            chars.append(char);index.append(position);previous_space=False
    flat="".join(chars)
    found=flat.find(target)
    if found<0:
        return None
    start=index[found];end=index[found+len(target)-1]+1
    return source[start:end]

def _brief(value,max_length=60):
    """A bounded rendering of one value, for an error message and its diagnostic."""
    text=" ".join(str(value if isinstance(value,str) else repr(value)).split())
    if len(text)>max_length:
        text=text[:max_length]+"..."
    return '"'+text+'"' if isinstance(value,str) else text

def _keys(value, expected, path="", diagnostics=None):
    """Exact key set. A mismatch names every missing and unexpected key, with its value.

    The names and values are what makes a failed round diagnosable: they reach the
    caller and the diagnostic, so a rejected answer no longer has to be guessed at.
    Nothing here adds, drops or fills a field.
    """
    missing=[];unexpected=[]
    if isinstance(value,dict):
        missing=[key for key in expected if key not in value]
        unexpected=[key for key in value if key not in expected]
        if not missing and not unexpected:
            return
        parts=[]
        if missing:
            parts.append("missing "+", ".join(str(key) for key in missing))
        if unexpected:
            parts.append("unexpected "+", ".join(str(key)+"="+_brief(value[key])
                                                 for key in unexpected))
        detail="; ".join(parts)
    elif value is None:
        detail="no object returned; expected "+", ".join(str(key) for key in expected)
    else:
        detail="not an object: "+_brief(value)
    _diag(diagnostics,"CONTRACT_KEYS_INVALID",path or "root",detail)
    raise ValueError((path+": " if path else "")+"Missing or unexpected contract fields"
                     +" ("+detail+")")

def _reason(value, key, state, path, tolerant, diagnostics):
    reason=value.get(key)
    if isinstance(reason,str) and reason.strip() and len(reason)<=800:
        return reason
    if not tolerant:
        raise ValueError((path+": " if path else "")+"Nonempty bounded bilingual rationale required")
    if state=="NO":
        _diag(diagnostics,"REASON_ABSENT_FILLED",path+"/"+key)
        return REASON_ABSENT_EN if key=="reason_en" else REASON_ABSENT_ID
    _diag(diagnostics,"REASON_OMITTED_FILLED",path+"/"+key)
    return REASON_OMITTED_EN if key=="reason_en" else REASON_OMITTED_ID

def _answer(value, source, path="", tolerant=False, diagnostics=None):
    """Validate one three-state answer and return its state.

    The quote is rewritten in place to the exact source slice that supports it, or
    to None when it cannot be located, so every stored quote is a verbatim excerpt.
    """
    _keys(value,("state","reason_en","reason_id","quote"),path)
    state=value["state"]
    if not isinstance(state,str) or state not in STATES:
        raise ValueError((path+": " if path else "")+"Invalid three-state answer")
    quote=value["quote"]
    # Why a YES loses its support, recorded with the downgrade itself: a review must not
    # have to reconstruct the reason from the raw answer.
    quote_reason=("no supporting quote supplied" if quote is None
                  else "quote is not a verbatim part of the post")
    if quote is not None:
        if not isinstance(quote,str) or not quote.strip() or len(quote)>1200:
            quote_reason="quote is empty or longer than 1200 characters"
            if not tolerant:
                raise ValueError((path+": " if path else "")+"Evidence must be an exact source excerpt")
            _diag(diagnostics,"QUOTE_UNUSABLE",path)
            value["quote"]=quote=None
        elif quote in source:
            pass
        else:
            exact=_locate(quote,source)
            if exact is not None:
                value["quote"]=quote=exact
                _diag(diagnostics,"QUOTE_WHITESPACE_NORMALISED",path)
            elif not tolerant:
                raise ValueError((path+": " if path else "")+"Evidence must be an exact source excerpt")
            else:
                _diag(diagnostics,"QUOTE_NOT_IN_SOURCE",path)
                value["quote"]=quote=None
    if state=="YES" and quote is None:
        if not tolerant:
            raise ValueError((path+": " if path else "")+"YES requires supporting source excerpt")
        # The claim is kept, its unverifiable support is not: it stays unresolved
        # rather than becoming an unsupported YES or a silent NO. The diagnostic names
        # the field, the reference that should have carried the excerpt, why it did not,
        # the original answer and the accepted state.
        _diag(diagnostics,"YES_DOWNGRADED_TO_UNDETERMINED",path,
              "original YES, accepted UNDETERMINED: "+quote_reason,
              field=path,reference=path,reason=quote_reason,
              original_state="YES",final_state="UNDETERMINED")
        state="UNDETERMINED"
        value["state"]=state
    _reason(value,"reason_en",state,path,tolerant,diagnostics)
    _reason(value,"reason_id",state,path,tolerant,diagnostics)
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

def validate_phase1(raw, source, tolerant=False, diagnostics=None):
    if not isinstance(source,str) or not source.strip() or len(source)>20000:
        raise ValueError("Bounded original text required")
    _keys(raw,("contract","relevance","named_screening","others"))
    if raw["contract"]!=CONTRACT:
        raise ValueError("Wrong assessment contract")
    _keys(raw["relevance"],ER+BR,"relevance")
    relevance=classify_relevance({k:_answer(v,source,k,tolerant,diagnostics)
                                 for k,v in raw["relevance"].items()})
    _keys(raw["named_screening"],NAMED,"named_screening")
    statuses={};evidence={}
    for code in NAMED:
        answers=raw["named_screening"][code]
        _keys(answers,SCREEN_QUESTIONS,code)
        statuses[code]=screen_status({q:_answer(answers[q],source,code+"."+q,tolerant,diagnostics)
                                     for q in SCREEN_QUESTIONS})
        # Validated above, so each quote is already an exact source excerpt.
        evidence[code]=next((answers[q]["quote"] for q in ("VS01","VS03")
                             if isinstance(answers[q].get("quote"),str)),None)
    other=raw["others"]
    _keys(other,("specific_conduct","in_scope","not_covered"),"others")
    o={k:_answer(other[k],source,"others."+k,tolerant,diagnostics)
       for k in ("specific_conduct","in_scope","not_covered")}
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
