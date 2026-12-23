"""Offline contextual and transition contract for the draft 20261207 methodology.
No provider, network, DB writes, routing, personal profiling or live execution.
Only source-reported public events and administrative geography are supported.

Validation is strict by default. The opt-in ``tolerant`` mode keeps a record whose
context contains one unusable entry: the entry is dropped, everything that is
supported survives, and the drop is reported in ``diagnostics``. Nothing is ever
invented to replace a dropped entry.
"""
import copy
from .assessment_phase1_contract_20261207 import (
    phase1_schema, validate_phase1, _object, _keys, _answer, _diag,
)
from .assessment_methodology_20261207 import ER, BR, VIOLATIONS
from .incident_context_v13 import clean_context, LOCATION_ROLES, ACTIVITY_TYPES
from .assessment_registry_cache_20261207 import read_bundled_review
from .assessment_registry_projection_20261207 import detailed_review

CONTEXT_CONTRACT="PHASE1_CONTEXT_20261207_DRAFT_1"
CLUE_TYPES=("RELEVANCE","GEOGRAPHY","ELECTION_PERIOD","EVIDENCE_VERIFICATION")
CLUE_REGISTRIES={"RELEVANCE":("R06",),"GEOGRAPHY":("R02",),
                 "ELECTION_PERIOD":("R06",),"EVIDENCE_VERIFICATION":("R04","R06")}
MAX_CLUES=8

def contextual_schema():
    s={"type":"string"}
    nullable={"type":["string","null"]}
    def array(item):
        return {"type":"array","items":item}
    quote_value=_object({"value":s,"quote":s})
    location=_object({"mention":s,"quote":s,"role":{"type":"string","enum":sorted(LOCATION_ROLES)},"province":s})
    activity=_object({"mention":s,"quote":s,"activity_type":{"type":"string","enum":sorted(ACTIVITY_TYPES)},"activity_quote":s})
    clue=_object({"kind":{"type":"string","enum":list(CLUE_TYPES)},"quote":s,"question":s})
    return _object({"contract":{"type":"string","enum":[CONTEXT_CONTRACT]},
        "assessment":phase1_schema(),
        "context":_object({"locations":array(location),"activities":array(activity),
            "incident_date":{"anyOf":[quote_value,{"type":"null"}]},
            "event_anchor":{"anyOf":[quote_value,{"type":"null"}]},
            "summary_en":s,"summary_id":s,
            "clues":array(clue)})})

def _text(value,max_length=1200):
    if not isinstance(value,str) or not value.strip() or len(value)>max_length:
        raise ValueError("Missing or excessive text")
    return value

def _quote(value,source):
    if _text(value) not in source:
        raise ValueError("Exact original source excerpt required")
    return value

def _context_row(key,row,source):
    """Validate one location or activity row. Raises ValueError when unusable."""
    fields=("mention","quote","role","province") if key=="locations" else \
           ("mention","quote","activity_type","activity_quote")
    _keys(row,fields,key)
    _quote(row["quote"],source)
    for f in fields:
        if f=="province" and row[f]=="":
            continue
        _text(row[f])
    return row

def _validate_context(raw,source,tolerant=False,diagnostics=None):
    _keys(raw,("locations","activities","incident_date","event_anchor","summary_en","summary_id","clues"))
    kept={}
    for key in ("locations","activities"):
        rows=raw[key]
        if not isinstance(rows,list) or len(rows)>20:
            raise ValueError("Context list exceeds bounded contract")
        if not tolerant:
            for row in rows:
                _context_row(key,row,source)
            kept[key]=rows
            continue
        kept[key]=[]
        for row in rows:
            try:
                kept[key].append(_context_row(key,row,source))
            except ValueError as exc:
                _diag(diagnostics,"CONTEXT_ENTRY_REJECTED",key,exc)
    raw=dict(raw)
    raw["locations"],raw["activities"]=kept["locations"],kept["activities"]
    for key in ("incident_date","event_anchor"):
        row=raw[key]
        if row is None:
            continue
        try:
            _keys(row,("value","quote"),key)
            _quote(row["quote"],source)
            _text(row["value"])
        except ValueError as exc:
            if not tolerant:
                raise
            _diag(diagnostics,"CONTEXT_ENTRY_REJECTED",key,exc)
            raw[key]=None
    cleaned=clean_context(raw,source)
    if cleaned["rejected"] and not tolerant:
        raise ValueError("Unsupported contextual proposal")
    if cleaned["rejected"]:
        _diag(diagnostics,"CONTEXT_ENTRIES_DROPPED","context",cleaned["rejected"])
    clues=raw["clues"]
    if not isinstance(clues,list) or len(clues)>MAX_CLUES:
        raise ValueError("Too many retrieval clues")
    seen=set();kept_clues=[]
    for c in clues:
        try:
            _keys(c,("kind","quote","question"),"clues")
            if not isinstance(c["kind"],str) or c["kind"] not in CLUE_TYPES:
                raise ValueError("Unknown retrieval clue kind")
            _quote(c["quote"],source)
            _text(c["question"],400)
        except ValueError as exc:
            if not tolerant:
                raise
            _diag(diagnostics,"CLUE_REJECTED","clues",exc)
            continue
        key=(c["kind"],c["quote"],c["question"])
        if key in seen:
            if not tolerant:
                raise ValueError("Duplicate retrieval clue")
            _diag(diagnostics,"CLUE_DUPLICATE","clues",c["kind"])
            continue
        seen.add(key);kept_clues.append(c)
    # Source-quoted administrative matches are proposals, not verified facts.
    # Publisher and mention-only geography cannot establish incident location.
    options=[r for r in cleaned["locations"] if r["role"]=="INCIDENT"]
    keys={(o["province_code"],o["regency_city_code"]) for r in options for o in r["options"]}
    resolved=None
    if options and all(r["options"] for r in options):
        provinces={p for p,_ in keys}
        if len(provinces)==1:
            regencies={r for _,r in keys if r is not None}
            resolved={"province_code":next(iter(provinces)),
                      "regency_city_code":next(iter(regencies)) if len(regencies)==1 and all(len(r["options"])==1 for r in options) else None,
                      "status":"SOURCE_REPORTED_REFERENCE_MATCH_UNVERIFIED"}
    return {"locations":cleaned["locations"],"activities":cleaned["activities"],
            "incident_date":cleaned["incident_date"],"event_anchor":cleaned["event_anchor"],
            "incident_geography":resolved,
            "summary_en":_text(raw["summary_en"],800),"summary_id":_text(raw["summary_id"],800),
            "clues":copy.deepcopy(kept_clues)}

def reject_out_of_scope_context(context,relevance,diagnostics=None):
    """An electorally irrelevant post cannot report an electoral incident.

    The model can still fill an event anchor, a date or a place for the ordinary
    economic or administrative event the post is really about - the first V3 round did
    exactly that with a central-bank meeting and the country name. Those fields are not
    electoral incident information, so they leave the accepted context.
    They are not discarded: every rejected field, its value and its quote stay under
    ``rejected_unsupported`` and in ``diagnostics``, so the QA comparison still sees
    what the model claimed while nothing downstream reads it as an incident.
    """
    rejected=list(context.get("rejected_unsupported") or [])
    if relevance!="IRRELEVANT":
        if rejected:
            context["rejected_unsupported"]=rejected
        return context
    for key in ("incident_date","event_anchor"):
        row=context.get(key)
        if not row:
            continue
        rejected.append({"field":key,"value":row.get("value"),"quote":row.get("quote"),
                         "reason":"POST_OUT_OF_ELECTORAL_SCOPE"})
        context[key]=None
    for row in context.get("locations") or []:
        rejected.append({"field":"locations","value":row.get("mention"),
                         "quote":row.get("quote"),
                         "reason":"POST_OUT_OF_ELECTORAL_SCOPE"})
    context["locations"]=[]
    if rejected:
        # Nothing in this context describes an electoral incident any more.
        context["incident_geography"]=None
        context["rejected_unsupported"]=rejected
        _diag(diagnostics,"CONTEXT_REJECTED_OUT_OF_SCOPE","context",
              "; ".join(sorted({str(item["field"]) for item in rejected})))
    return context

def prepare_phase2(result,cache):
    """Generate a bounded review plan, never execute it or grant permission."""
    if result.get("active") is not False or result.get("status")!="DRAFT_OFFLINE_ONLY":
        raise ValueError("Offline assessment required")
    assessment=result["assessment"]; context=result["context"]
    relevant=assessment["relevance"]["relevance"]
    possible=assessment["possible_types"]
    needs=assessment["context_review_types"]
    conflict=assessment["scope_consistency_required"]
    clues=context["clues"]
    kinds={c["kind"] for c in clues}
    scope_clue="RELEVANCE" in kinds
    if conflict or (relevant=="IRRELEVANT" and needs):
        # Do not silently discard a contradictory indication. No detailed
        # legal evaluation until the scope question is resolved.
        return {"status":"SCOPE_CONSISTENCY_REQUIRED","active":False,
                "triggers":["P201"],"lookup_registries":[],"targeted_types":[],
                "phase2_ai_candidate":False,"execution_allowed":False,
                "unresolved_types":list(possible)+list(needs)}
    eligible=relevant=="RELEVANT" or (relevant=="UNDETERMINED" and (scope_clue or bool(possible)))
    triggers=[];registries=set();selected=[]
    if eligible:
        if (relevant=="UNDETERMINED" or assessment["relevance"]["pending"]) and scope_clue:
            triggers.append("P201");registries.update(CLUE_REGISTRIES["RELEVANCE"])
        if "GEOGRAPHY" in kinds and (not context["incident_geography"] or not context["incident_geography"]["regency_city_code"]):
            triggers.append("P202");registries.add("R02")
        if "ELECTION_PERIOD" in kinds:
            if "P202" not in triggers:triggers.append("P202")
            registries.add("R06")
        selected=list(possible)
        # NEEDS_CONTEXT types remain unresolved; no blanket promotion to detailed assessment.
        if selected:
            triggers.append("P203");registries.add("R03")
        if "EVIDENCE_VERIFICATION" in kinds:
            triggers.append("P204");registries.update(CLUE_REGISTRIES["EVIDENCE_VERIFICATION"])
    refs=detailed_review(read_bundled_review(cache),selected) if selected else None
    return {"status":"TARGETED_REVIEW_PLANNED" if triggers else "NO_TARGETED_REVIEW_PLANNED",
            "active":False,"triggers":triggers,"lookup_registries":sorted(registries),
            "targeted_types":selected,"unresolved_types":list(needs),
            "draft_violation_references":refs,
            "phase2_ai_candidate":bool(selected or "P201" in triggers or "P204" in triggers),
            "execution_allowed":False}

def note_reference_without_conduct(context,assessment,diagnostics=None):
    """Name a quoted date or anchor that the accepted answer never turns into an incident.

    An electoral incident reference needs an indicated conduct: a possible type, a type
    that needs context, or a specific fallback conduct in ``others``. Without one the same
    quoted date is an ordinary event reference - a publication date, a meeting, an
    economic release - and the record says so. Nothing is dropped or re-read: the values
    and their quotes stay exactly as validated.
    """
    fields=[key for key in ("incident_date","event_anchor") if context.get(key)]
    if not fields:
        return
    if assessment.get("possible_types") or assessment.get("context_review_types"):
        return
    if (assessment.get("others") or {}).get("specific_conduct",{}).get("state")=="YES":
        return
    _diag(diagnostics,"INCIDENT_REFERENCE_WITHOUT_CONDUCT","context",", ".join(fields))

def validate_contextual_phase1(raw,source,cache,tolerant=False,diagnostics=None):
    _keys(raw,("contract","assessment","context"))
    if raw["contract"]!=CONTEXT_CONTRACT:
        raise ValueError("Wrong contextual contract")
    a=validate_phase1(raw["assessment"],source,tolerant,diagnostics)
    c=_validate_context(raw["context"],source,tolerant,diagnostics)
    c=reject_out_of_scope_context(c,a["relevance"]["relevance"],diagnostics)
    note_reference_without_conduct(c,a,diagnostics)
    result={"status":"DRAFT_OFFLINE_ONLY","active":False,"assessment":a,"context":c,
            "registry_version":cache.identity[0],"registry_digest":cache.identity[1],
            "publication_allowed":False}
    result["phase2_plan"]=prepare_phase2(result,cache)
    return result
