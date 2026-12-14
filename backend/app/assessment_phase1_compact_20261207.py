"""Lossless offline encoding of validated draft Phase 1 answers.

No model or provider, no default/fill-in answers, no change to existing schemas.
Reason pairs and quotes are interned, never inferred or dropped.
"""
from .assessment_methodology_20261207 import ER, BR
from .assessment_phase1_contract_20261207 import CONTRACT, NAMED, SCREEN_QUESTIONS, validate_phase1, _keys
from .assessment_registry_snapshot_20261207 import canonical_json

FORMAT="PHASE1_COMPACT_DRAFT_1"
STATES=("NO","YES","UNDETERMINED")
OTHER=("specific_conduct","in_scope","not_covered")
ORDER=tuple(("relevance",k) for k in ER+BR)+tuple(("named_screening",v,q) for v in NAMED for q in SCREEN_QUESTIONS)+tuple(("others",k) for k in OTHER)
COUNT=len(ORDER)

def _get(obj,path):
    for part in path:obj=obj[part]
    return obj

def _put(obj,path,value):
    for part in path[:-1]:obj=obj.setdefault(part,{})
    obj[path[-1]]=value

def encode(raw,source):
    validate_phase1(raw,source)
    pairs=[];quotes=[];pair_index={};quote_index={};answers=[]
    for path in ORDER:
        a=_get(raw,path)
        pair=(a["reason_en"],a["reason_id"])
        if pair not in pair_index:
            pair_index[pair]=len(pairs);pairs.append(list(pair))
        q=a["quote"]
        if q is not None and q not in quote_index:
            quote_index[q]=len(quotes);quotes.append(q)
        answers.append([STATES.index(a["state"]),pair_index[pair],None if q is None else quote_index[q]])
    return {"format":FORMAT,"contract":CONTRACT,"reasons":pairs,"quotes":quotes,"answers":answers}

def _index(value,size):
    if type(value) is not int or not 0<=value<size:
        raise ValueError("Invalid compact table index")
    return value

def decode(packet,source):
    _keys(packet,("format","contract","reasons","quotes","answers"))
    if packet["format"]!=FORMAT or packet["contract"]!=CONTRACT:
        raise ValueError("Wrong compact format")
    pairs=packet["reasons"];quotes=packet["quotes"];answers=packet["answers"]
    if not isinstance(pairs,list) or not 1<=len(pairs)<=COUNT or not isinstance(quotes,list) or len(quotes)>COUNT or not isinstance(answers,list) or len(answers)!=COUNT:
        raise ValueError("Incomplete or oversized compact packet")
    for pair in pairs:
        if not isinstance(pair,list) or len(pair)!=2 or any(not isinstance(v,str) or not v.strip() or len(v)>800 for v in pair):
            raise ValueError("Invalid bilingual reason pair")
    if len({tuple(p) for p in pairs})!=len(pairs):
        raise ValueError("Duplicate reason pair")
    for q in quotes:
        if not isinstance(q,str) or not q.strip() or len(q)>1200 or q not in source:
            raise ValueError("Invalid source excerpt")
    if len(set(quotes))!=len(quotes):
        raise ValueError("Duplicate source excerpt")
    raw={"contract":CONTRACT};used_pairs=set();used_quotes=set()
    for path,row in zip(ORDER,answers):
        if not isinstance(row,list) or len(row)!=3:
            raise ValueError("Invalid compact answer")
        s=_index(row[0],len(STATES));r=_index(row[1],len(pairs));q=row[2]
        if q is not None:
            q=_index(q,len(quotes));used_quotes.add(q)
        used_pairs.add(r)
        _put(raw,path,{"state":STATES[s],"reason_en":pairs[r][0],"reason_id":pairs[r][1],"quote":None if q is None else quotes[q]})
    if used_pairs!=set(range(len(pairs))) or used_quotes!=set(range(len(quotes))):
        raise ValueError("Unused compact reference")
    validate_phase1(raw,source)
    return raw

def payload_comparison(raw,source):
    packet=encode(raw,source)
    before=len(canonical_json(raw).encode("utf-8"))
    after=len(canonical_json(packet).encode("utf-8"))
    return {"original_bytes":before,"compact_bytes":after,"bytes_saved":before-after,
            "metric":"CANONICAL_JSON_BYTES_NOT_PROVIDER_TOKENS"}
