"""Compact wire contract for Phase 1, expanded into the canonical record.

The draft contract asks the model for 111 answer objects, each carrying a state, an
English reason, an Indonesian reason and a quote. The response schema alone was 36,052
characters - 76.7% of the instruction block - and most of the answer objects describe a
violation type the post does not mention.

This module keeps the same twelve relevance criteria, the same four screening questions
for all 24 named violation types and the same context block, but changes how the model
reports them:

* ``states`` answers every criterion and every violation type with one letter per
  question: N (no), Y (yes), U (undetermined). A violation type is four letters, so an
  unmentioned type costs four characters instead of a nested object with two reasons.
* ``support`` carries the bilingual reasons and the verbatim quote, and only for the
  answers that need them (a relevance criterion answered Y or U, a screening question
  answered Y or U, or an Others question answered Y or U).

Nothing downstream changes: the wire answer is expanded into the canonical object and
validated by the existing canonical validator, so screening statuses, evidence quotes,
relevance classification, storage shape and the Phase 2 plan are produced by exactly the
same code as before. The compact contract never decides relevance or a violation itself;
it only decides how the model writes its answer down.

Deployment switch: ``BAWASLU_LAYER1_COMPACT_CONTRACT`` (off unless set to 1/true/yes/on).
"""
from .assessment_contextual_phase1_20261207 import (
    CONTEXT_CONTRACT, CLUE_TYPES, MAX_CLUES, validate_contextual_phase1,
)
from .assessment_methodology_20261207 import ER, BR, VIOLATIONS, STATES
from .assessment_phase1_contract_20261207 import (
    NAMED, SCREEN_QUESTIONS, _object, _keys,
    REASON_ABSENT_EN, REASON_ABSENT_ID, REASON_OMITTED_EN, REASON_OMITTED_ID,
)
from .incident_context_v13 import LOCATION_ROLES, ACTIVITY_TYPES

COMPACT_CONTRACT="PHASE1_CONTEXT_20261223_C1"
LETTERS={"N":"NO","Y":"YES","U":"UNDETERMINED"}
CRITERIA=tuple(ER+BR)
OTHERS=("specific_conduct","in_scope","not_covered")

SCHEMA_NOTE=(
    "HOW TO ANSWER (compact encoding)\n"
    "- states: one entry for every code listed in the schema, in the same order.\n"
    "  Relevance criteria take one letter; every violation type takes four letters, one "
    "per screening question in this fixed order: VS01 conduct, VS02 electoral scope, "
    "VS03 in-text support, VS04 exclusion applies.\n"
    "  Letters: N = no, Y = yes, U = undetermined.\n"
    "  A violation type the post does not describe is exactly \"NNNN\". Do not invent a "
    "reason for it and do not leave the code out.\n"
    "- support: add an entry only where the answer needs explaining - a relevance "
    "criterion answered Y or U, a screening question answered Y or U, or an Others "
    "question answered Y or U. Use ref \"ER02\" for a criterion, \"V08.VS01\" for a "
    "screening question, \"others.in_scope\" for an Others question. Every support entry "
    "needs reason_en, reason_id, and, when the answer is Y, a quote copied character for "
    "character from the POST.\n"
    "- context: always present. Use [] for a list the post does not support and null for "
    "a date or anchor it does not state. Never omit a key and never paraphrase a quote.\n"
    "- An opinion, criticism, insult, satire or general grievance about standards is not "
    "a specific conduct. Answer VS01 N unless the post describes who did what; do not "
    "turn criticism of an institution into a violation type.\n"
    "- An allegation the post states is screened even when it is unverified, but screening "
    "never turns an allegation into an established fact."
)

SCREENING_QUESTIONS_COMPACT=(
    ("VS01","conduct","Does the post describe a specific act, with an actor and something done?"),
    ("VS02","scope","Is that act within electoral or Bawaslu supervision scope?"),
    ("VS03","support","Does the post's own wording support it, without inference?"),
    ("VS04","exclusion","Does the post itself show this type's excluded situation?"),
)

def wire_schema():
    """The compact response schema. Complete coverage, minimal per-answer cost."""
    states={code:{"type":"string","pattern":"^[NYU]$"} for code in CRITERIA}
    states.update({code:{"type":"string","pattern":"^[NYU]{4}$"} for code in NAMED})
    support=_object({"ref":{"type":"string"},
                     "reason_en":{"type":"string"},"reason_id":{"type":"string"},
                     "quote":{"type":["string","null"]}})
    s={"type":"string"}
    quote_value=_object({"value":s,"quote":s})
    location=_object({"mention":s,"quote":s,"role":{"type":"string","enum":sorted(LOCATION_ROLES)},"province":s})
    activity=_object({"mention":s,"quote":s,"activity_type":{"type":"string","enum":sorted(ACTIVITY_TYPES)},"activity_quote":s})
    clue=_object({"kind":{"type":"string","enum":list(CLUE_TYPES)},"quote":s,"question":s})
    return _object({"contract":{"type":"string","enum":[COMPACT_CONTRACT]},
        "states":_object(states),
        "others":{"type":"string","pattern":"^[NYU]{3}$"},
        "support":{"type":"array","items":support},
        "context":_object({"locations":{"type":"array","items":location},
            "activities":{"type":"array","items":activity},
            "incident_date":{"anyOf":[quote_value,{"type":"null"}]},
            "event_anchor":{"anyOf":[quote_value,{"type":"null"}]},
            "summary_en":s,"summary_id":s,
            "clues":{"type":"array","items":clue}})})

def _letters(value,length,path):
    if not isinstance(value,str) or len(value)!=length or any(c not in LETTERS for c in value):
        raise ValueError(path+": expected "+str(length)+" letter(s) from N, Y, U")
    return [LETTERS[c] for c in value]

def _support_index(entries):
    """ref -> support entry. A duplicate ref is a contract error, not a last-wins."""
    if not isinstance(entries,list):
        raise ValueError("support must be a list")
    index={}
    for entry in entries:
        if not isinstance(entry,dict):
            raise ValueError("support entry must be an object")
        ref=entry.get("ref")
        if not isinstance(ref,str) or not ref.strip():
            raise ValueError("support entry needs a ref")
        if ref in index:
            raise ValueError("duplicate support ref: "+ref)
        index[ref]=entry
    return index

def _answer(ref,state,support):
    entry=support.get(ref) or {}
    quote=entry.get("quote")
    if state=="NO":
        reason_en,reason_id=REASON_ABSENT_EN,REASON_ABSENT_ID
        quote=None
    else:
        reason_en=entry.get("reason_en") or REASON_OMITTED_EN
        reason_id=entry.get("reason_id") or REASON_OMITTED_ID
    return {"state":state,"reason_en":reason_en,"reason_id":reason_id,
            "quote":quote if isinstance(quote,str) else None}

def expand(parsed):
    """Wire answer -> canonical raw object for the existing validator.

    Raises ValueError with an explicit path when the wire answer is incomplete, so a
    missing code is reported as a contract problem instead of being read as 'no'.
    """
    _keys(parsed,("contract","states","others","support","context"))
    if parsed["contract"]!=COMPACT_CONTRACT:
        raise ValueError("Wrong compact contract")
    states=parsed["states"]
    _keys(states,CRITERIA+NAMED,"states")
    support=_support_index(parsed["support"])
    known=set(CRITERIA)|{c+"."+q for c in NAMED for q in SCREEN_QUESTIONS}| \
          {"others."+k for k in OTHERS}
    unknown=[ref for ref in support if ref not in known]
    if unknown:
        raise ValueError("unknown support ref: "+unknown[0])
    relevance={code:_answer(code,_letters(states[code],1,"states."+code)[0],support)
               for code in CRITERIA}
    named={}
    for code in NAMED:
        answers=_letters(states[code],4,"states."+code)
        named[code]={q:_answer(code+"."+q,answers[i],support)
                     for i,q in enumerate(SCREEN_QUESTIONS)}
    others=_letters(parsed["others"],3,"others")
    return {"contract":CONTEXT_CONTRACT,
            "assessment":{"contract":"PHASE1_20261207_DRAFT_1","relevance":relevance,
                          "named_screening":named,
                          "others":{k:_answer("others."+k,others[i],support)
                                    for i,k in enumerate(OTHERS)}},
            "context":parsed["context"]}

def validate_compact_phase1(parsed,source,cache,diagnostics=None):
    """Expand and validate. Same canonical output, plus what the tolerant pass dropped."""
    diagnostics=diagnostics if diagnostics is not None else []
    return validate_contextual_phase1(expand(parsed),source,cache,
                                      tolerant=True,diagnostics=diagnostics)

def answered_count(states):
    """How many answers the wire format actually carries, for the size comparison."""
    return len(states)+1
