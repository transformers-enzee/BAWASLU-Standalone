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

The provider is called in JSON-object mode, so the letter pattern in the schema is
advisory and the provider never enforces it. Two deviations that carry no meaning are
therefore accepted (letter case, whitespace anywhere in the string - ``"YYY N"`` is the
same four answers as ``"YYYN"``) and recorded as a diagnostic; anything else - a wrong
length, an unknown letter, a non-string - is rejected with the offending value, so the
repair re-ask can name it and a failed run keeps the evidence. A key set that does not
match the schema is rejected naming every missing and unexpected key with its value.

The first V3 round showed the one gap that mode leaves: the prompt listed the registry's
fallback category (V99) among the violation types while ``states`` stops at V24, so the
model answered a code the schema never asked for and the whole post was lost to an
"unexpected key". The prompt no longer lists it, and ``expand`` drops a ``V99`` entry
with a diagnostic instead of failing the post, because ``others`` already answers that
category. Every other unexpected key is still a contract error.
"""
import json

from .assessment_contextual_phase1_20261207 import (
    CONTEXT_CONTRACT, CLUE_TYPES, MAX_CLUES, validate_contextual_phase1,
)
from .assessment_methodology_20261207 import ER, BR, VIOLATIONS, STATES
from .assessment_phase1_contract_20261207 import (
    NAMED, SCREEN_QUESTIONS, _object, _keys,
    REASON_ABSENT_EN, REASON_ABSENT_ID, REASON_OMITTED_EN, REASON_OMITTED_ID,
)
from .incident_context_v13 import LOCATION_ROLES, ACTIVITY_TYPES

# The identifier the model echoes back inside its answer. It names the answer semantics,
# which are unchanged since the first compact draft; the wire contract the run record
# stores (LAYER1_20261223_COMPACT_*) is versioned separately in assessment_layer1_20261209.
COMPACT_CONTRACT="PHASE1_CONTEXT_20261223_C1"
LETTERS={"N":"NO","Y":"YES","U":"UNDETERMINED"}
# The registry's fallback category: answered by ``others``, never a screening type.
FALLBACK_CODE="V99"
CRITERIA=tuple(ER+BR)
OTHERS=("specific_conduct","in_scope","not_covered")

SCHEMA_NOTE=(
    "HOW TO ANSWER (compact encoding)\n"
    "- states: one entry for every code listed in the schema, in the same order.\n"
    "  Relevance criteria take one letter; every violation type takes exactly four "
    "letters, one per screening question in this fixed order: VS01 conduct, VS02 "
    "electoral scope, VS03 in-text support, VS04 exclusion applies. Exactly four - never "
    "three, five or a word.\n"
    "  Letters: N = no, Y = yes, U = undetermined.\n"
    "  A violation type the post does not describe is exactly \"NNNN\". Do not invent a "
    "reason for it and do not leave the code out.\n"
    "  states holds exactly the codes listed in the schema: the fallback category is "
    "answered by the others block, so never add it - or any other key - to states.\n"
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

INTERPRETATION_NOTE=(
    "WHAT THE POST IS DOING (decide this before you answer any screening question)\n"
    "- General opinion or criticism: the writer judges, complains about or laments standards, "
    "morality, performance or integrity. Nobody is described doing a specific act. Answer VS01 N "
    "for every violation type and record no incident: no possible type, no incident date, no "
    "event anchor, no place the post does not name. The relevance criteria are answered on their "
    "own merits, so such a post can still be relevant.\n"
    "- Factual statement: the post reports what happened, was announced or was decided, without "
    "accusing anyone. It may carry a date or an event anchor, but a violation type still needs an "
    "act the post describes; a figure, a wealth or tenure detail is not one.\n"
    "- Specific allegation: the post states who did what, in an electoral setting, attributed to a "
    "source or presented as a claim. Screen the type it describes and record the incident as "
    "reported, never as established.\n"
    "- Verified finding: the post reports a decision, ruling or finding by an institution. "
    "Attribute it to that institution in the summary and keep every legal reading out of the "
    "answer.\n"
    "Only a specific allegation or a verified finding can shortlist a violation type. A grievance "
    "about standards never does, and no register turns an allegation into a fact."
)

SCREENING_QUESTIONS_COMPACT=(
    ("VS01","conduct","Does the post describe a specific act, with an actor and something done?"),
    ("VS02","scope","Is that act within electoral or Bawaslu supervision scope?"),
    ("VS03","support","Does the post's own wording support it, without inference?"),
    ("VS04","exclusion","Does the post itself show this type's excluded situation?"),
)

def _letters_schema(length,strict):
    """One letter block. Strict mode rejects ``pattern``, so it enumerates instead.

    A criterion is a single letter, so strict mode can name all three. A violation type
    is four letters; enumerating 81 combinations would cost more prompt than it saves,
    so strict mode leaves it a string and ``_letters`` still judges length and letters.
    """
    if strict:
        return {"type":"string","enum":list(LETTERS)} if length==1 else {"type":"string"}
    return {"type":"string","pattern":"^[NYU]$" if length==1 else "^[NYU]{%d}$"%length}

def wire_schema(strict=False):
    """The compact response schema. Complete coverage, minimal per-answer cost.

    ``strict`` returns the same answer shape for a provider that enforces it at
    generation time: every object is closed and every key required, so a missing or
    invented key becomes a provider-side rejection instead of a lost post.
    """
    states={code:_letters_schema(1,strict) for code in CRITERIA}
    states.update({code:_letters_schema(4,strict) for code in NAMED})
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
        "others":_letters_schema(3,strict),
        "support":{"type":"array","items":support},
        "context":_object({"locations":{"type":"array","items":location},
            "activities":{"type":"array","items":activity},
            "incident_date":{"anyOf":[quote_value,{"type":"null"}]},
            "event_anchor":{"anyOf":[quote_value,{"type":"null"}]},
            "summary_en":s,"summary_id":s,
            "clues":{"type":"array","items":clue}})})

def strict_wire_schema():
    """The enforced form of :func:`wire_schema`, for provider-side schema validation."""
    return wire_schema(strict=True)

# Keywords a strict structured-output mode does not accept. A schema that carries one is
# refused by the provider, so it is caught here instead of costing a paid attempt.
STRICT_UNSUPPORTED=("pattern","patternProperties","minLength","maxLength","minimum",
                    "maximum","exclusiveMinimum","exclusiveMaximum","multipleOf","format",
                    "minItems","maxItems","uniqueItems","minProperties","maxProperties",
                    "prefixItems","propertyNames","dependentRequired","dependentSchemas",
                    "if","then","else","oneOf","not","const","default","examples")

def validate_strict_schema(schema=None):
    """Every way this schema could be refused before a paid request is sent.

    Checked against the rules a strict mode enforces: the root is an object, every object
    is closed with ``additionalProperties: false``, every property is listed in
    ``required`` exactly once, no keyword outside the supported subset appears, a nullable
    value is written as a type union with null or an ``anyOf`` containing null, and an
    enum's values match its type. An empty list means the schema uses only supported
    constructs; it does not promise the provider accepts the model.
    """
    schema=strict_wire_schema() if schema is None else schema
    problems=[]
    def bad(path,problem):
        problems.append({"path":path or "/","problem":problem})
    def walk(node,path):
        if not isinstance(node,dict):
            bad(path,"schema node is not an object");return
        for keyword in STRICT_UNSUPPORTED:
            if keyword in node:
                bad(path,"unsupported keyword "+keyword)
        types=node.get("type")
        if isinstance(types,list):
            if len([t for t in types if t!="null"])!=1 or types.count("null")!=1:
                bad(path,"a type union must be exactly one type plus null")
        if "properties" in node or types=="object":
            properties=node.get("properties")
            if not isinstance(properties,dict) or not properties:
                bad(path,"object without properties");return
            if node.get("additionalProperties") is not False:
                bad(path,"object must set additionalProperties false")
            required=node.get("required")
            if not isinstance(required,list) or sorted(required)!=sorted(properties):
                bad(path,"required must list every property exactly once")
            for name,child in properties.items():
                walk(child,path+"/properties/"+name)
            return
        if "enum" in node:
            values=node["enum"]
            if not isinstance(values,list) or not values:
                bad(path,"empty enum")
            elif types=="string" and any(not isinstance(v,str) for v in values):
                bad(path,"enum value does not match the string type")
        if "anyOf" in node:
            options=node["anyOf"]
            if not isinstance(options,list) or len(options)<2:
                bad(path,"anyOf needs at least two options")
            else:
                for index,option in enumerate(options):
                    walk(option,path+"/anyOf/"+str(index))
            return
        if types=="array":
            items=node.get("items")
            if not isinstance(items,dict):
                bad(path,"array without an item schema")
            else:
                walk(items,path+"/items")
            return
        if types is None and "enum" not in node:
            bad(path,"node has neither a type nor an enum")
    if not isinstance(schema,dict) or schema.get("type")!="object":
        bad("","the root schema must be an object")
    else:
        walk(schema,"")
    return problems

def _shown(value):
    """The offending value, quoted and bounded, for the error and the repair re-ask."""
    text=value if isinstance(value,str) else repr(value)
    text=str(text).replace("\n"," ")
    return json.dumps(text[:40]+("..." if len(text)>40 else ""))

def _letters(value,length,path,diagnostics=None):
    """Letters for one code. Letter case and whitespace are tolerated, nothing else.

    Whitespace is removed wherever it sits, because "YYY N" and "YYYN" are the same four
    answers and the space carries no meaning: the first V3 round lost a whole post to
    that space alone. Only the length and the letters are judged afterwards, so a
    missing, extra or unknown letter is still never padded, guessed or read as "no":
    it raises with the path and the offending value, so the caller can re-ask with that
    reason and a failed run keeps the evidence of what the model wrote.
    """
    text="".join(value.split()).upper() if isinstance(value,str) else None
    if text is None or len(text)!=length or any(c not in LETTERS for c in text):
        raise ValueError(path+": expected "+str(length)+" letter(s) from N, Y, U, got "
                         +_shown(value))
    if text!=value and diagnostics is not None:
        diagnostics.append({"code":"LETTERS_NORMALISED","path":path,"value":_shown(value),
                            "normalised":text})
    return [LETTERS[c] for c in text]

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

def _without_fallback(states,diagnostics=None):
    """Drop the fallback category from ``states``, and nothing else.

    ``others`` already answers the fallback category, so a ``V99`` entry carries no
    answer this contract can use. It is dropped with a diagnostic instead of being read,
    so it can never influence the accepted assessment, and every other unexpected key
    is still a contract error.
    """
    if not isinstance(states,dict) or FALLBACK_CODE not in states:
        return states
    if diagnostics is not None:
        diagnostics.append({"code":"UNEXPECTED_KEY_IGNORED",
                            "path":"states."+FALLBACK_CODE,
                            "value":_shown(states[FALLBACK_CODE]),
                            "detail":"fallback category answered by others; value ignored"})
    return {key:value for key,value in states.items() if key!=FALLBACK_CODE}

def expand(parsed,diagnostics=None):
    """Wire answer -> canonical raw object for the existing validator.

    Raises ValueError with an explicit path when the wire answer is incomplete, so a
    missing code is reported as a contract problem instead of being read as 'no'.
    """
    _keys(parsed,("contract","states","others","support","context"),"",diagnostics)
    if parsed["contract"]!=COMPACT_CONTRACT:
        raise ValueError("Wrong compact contract")
    states=_without_fallback(parsed["states"],diagnostics)
    _keys(states,CRITERIA+NAMED,"states",diagnostics)
    support=_support_index(parsed["support"])
    known=set(CRITERIA)|{c+"."+q for c in NAMED for q in SCREEN_QUESTIONS}| \
          {"others."+k for k in OTHERS}
    unknown=[ref for ref in support if ref not in known]
    if unknown:
        raise ValueError("unknown support ref: "+unknown[0])
    relevance={code:_answer(code,_letters(states[code],1,"states."+code,diagnostics)[0],support)
               for code in CRITERIA}
    named={}
    for code in NAMED:
        answers=_letters(states[code],4,"states."+code,diagnostics)
        named[code]={q:_answer(code+"."+q,answers[i],support)
                     for i,q in enumerate(SCREEN_QUESTIONS)}
    others=_letters(parsed["others"],3,"others",diagnostics)
    return {"contract":CONTEXT_CONTRACT,
            "assessment":{"contract":"PHASE1_20261207_DRAFT_1","relevance":relevance,
                          "named_screening":named,
                          "others":{k:_answer("others."+k,others[i],support)
                                    for i,k in enumerate(OTHERS)}},
            "context":parsed["context"]}

def validate_compact_phase1(parsed,source,cache,diagnostics=None):
    """Expand and validate. Same canonical output, plus what the tolerant pass dropped."""
    diagnostics=diagnostics if diagnostics is not None else []
    return validate_contextual_phase1(expand(parsed,diagnostics),source,cache,
                                      tolerant=True,diagnostics=diagnostics)

def answered_count(states):
    """How many answers the wire format actually carries, for the size comparison."""
    return len(states)+1
