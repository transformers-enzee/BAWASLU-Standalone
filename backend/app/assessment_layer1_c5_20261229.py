"""C5 execution: prompt assembly, one provider call, validation and the unified C5 record.

The execution half of the C5 contract whose shape lives in
:mod:`assessment_c5_contract_20261229`. It is additive: the C4 layer, the C4 prompt, the C4
schema and the C4 cache identity are untouched, so every stored C4 answer keeps its own
contract and a C5 request is a different request under a different version.

What the C5 request is, exactly:

* the **same** C4 system prompt (its date and anchor wording is asserted here, not rewritten),
  followed by the C5 actor and claim instructions;
* the **same** C4 user message - relevance criteria, violation vocabulary, screening note,
  interpretation note, schema note, anchor/role/geo/date/province blocks - followed by the C5
  instructions and the **C5** schema, with the post last;
* one attempt. No repair message, no retry, no fallback mode: a contract rejection is a
  technical failure recorded with its diagnostics, because a paid post is authorised for one
  attempt only.

The runner then does what the C4 runner does - validate the C4 part with the frozen C4
validator, record diagnostics, assemble the unified record - and adds the two C5 blocks through
:func:`assessment_unified_c5_20261229.assess`. It writes nothing unless the caller explicitly
asks for the evaluation store, and it never touches the Human Review module.

Versions a run records (read from the objects that own them):

    wire contract   PHASE1_CONTEXT_20261229_C5
    contract        C5_CONTRACT_20261229_3
    prompt          LAYER1_PROMPT_20261229_12
    actor block     C5_ACTOR_RESOLUTION_20261229_1
    claim block     C5_CLAIM_INTERPRETATION_20261229_2
    unified record  C5_UNIFIED_ASSESSMENT_20261229_1
"""
import json
import os
import time

from . import ai_provider_config
from .assessment_context_c4_20261225 import (
    ANCHOR_CHECKS_VERSION, ANCHOR_NOTE, DATE_CHECKS_VERSION, DATE_NOTE, GEO_CHECKS_VERSION,
    GEO_NOTE, PROVINCE_NOTE, ROLE_NOTE, WIRE_CONTRACT as C4_WIRE_CONTRACT,
    system_prompt as context_prompt,
)
from .assessment_c5_contract_20261229 import (
    CONTRACT, CONTRACT_VERSION, PROMPT_VERSION, SUPERSEDES, additions, strict_wire_schema,
    wire_schema,
)
from .assessment_layer1_20261209 import (
    MAX_POST_CHARS, RELEVANCE_NOTE, SCHEMA_MODE_OBJECT, SCHEMA_MODE_STRICT, SCREENING_NOTE,
    SYSTEM_PROMPT_COMPACT, assessment_diagnostics, _combined_usage, _json_content, _truncated,
    reference_brief,
)
from .assessment_layer1_c4_20261225 import C4_SYSTEM_MARKER, SYSTEM_PROMPT as C4_SYSTEM_PROMPT
from .assessment_layer1_compact_20261223 import (
    FALLBACK_CODE, INTERPRETATION_NOTE, SCHEMA_NOTE, validate_strict_schema,
)

MAX_ATTEMPTS = 1

ACTOR_NOTE = """PUBLIC PEOPLE (actors)
Name a person only when the post names them, and copy the name as the post writes it. "quote"
must be copied verbatim from the post and must contain the name. "relationship" is what the
post does with the person: MENTIONED (named, nothing more), DISCUSSED (talked about),
PARTICIPANT (took part in a reported activity), AFFECTED (harmed or disadvantaged),
ALLEGED_ACTOR (the post reports the person did the alleged act), ALLEGATION_SUBJECT (an
allegation concerns the person without saying they did it), CRITICISED (criticised or blamed).
A person named in a post is not thereby an alleged actor: if the post does not say the person
did the act, use ALLEGATION_SUBJECT, AFFECTED, CRITICISED, DISCUSSED or MENTIONED.
"identity_hint" is the role, office or ballot reference the post itself states, copied from the
post, and is empty when the post states none; never add a party, an affiliation, a motive or a
characterisation the post does not state. "event_ref" is the one event the person is tied to -
the event_anchor value or a reported activity's mention - and is empty when the post reports no
event; never attach a person to every event, and never treat an account's authorship as
participation. "confidence" is HIGH, MEDIUM or LOW. At most eight people. Record no finding, no
motive and no legal conclusion."""

CLAIM_NOTE = """POTENTIAL VIOLATION CLAIMS (type_claims)
Propose a type only from the post's own words, using a code from VIOLATION TYPES.
"claim_nature" says what kind of statement carried it: ALLEGATION (the post reports an alleged
act), OFFICIAL_FINDING (the post reports a decision or finding by an institution),
GENERAL_DISCUSSION (misconduct is discussed in general), TRAINING_OR_EDUCATION (the type appears
as a topic of training or education), HYPOTHETICAL (a hypothetical or illustrative example),
UNCLEAR (the claim cannot be characterised). "quote" must be copied verbatim from the post and
must carry the claim. "reported_act" says what the post reports was done, in one short sentence
drawn from the quote; a bare "dugaan pelanggaran" with no act is not a claim, so use UNCLEAR or
omit it. "actors" lists the mentions from your actors block that the claim is about, or is
empty. "event_ref" is the event the claim belongs to, or empty. "taxonomy_gap" is filled only for V99
(Others): one sentence naming the conduct the post reports and why it falls outside every named
type; leave it empty for a named type. V99 is never a fallback - do not use it because you are
unsure, because the post is vague, or because no named type fits loosely. An allegation the post
does not characterise, such as "dugaan pelanggaran", is UNCLEAR and gets no claim. A claim is a
proposal for officer review, never a legal finding: do not decide that a violation occurred.
At most eight claims, one per type; never propose the same type twice."""

CONFIDENCE_NOTE = """CONFIDENCE
Report "confidence" for relevance, geography, screening and actors as HIGH, MEDIUM, LOW or
NOT_APPLICABLE when the post carries nothing to judge. Confidence never substitutes for an
excerpt."""

SYSTEM_PROMPT = "\n\n".join((C4_SYSTEM_PROMPT, ACTOR_NOTE, CLAIM_NOTE, CONFIDENCE_NOTE))


def identifiers():
    """Every version a C5 run records, read from the objects that own them."""
    from .assessment_c5_contract_20261229 import identifiers as contract_identifiers

    loaded = contract_identifiers()
    loaded.update({"anchor_checks": ANCHOR_CHECKS_VERSION, "date_checks": DATE_CHECKS_VERSION,
                   "geo_checks": GEO_CHECKS_VERSION})
    return loaded


def schema_mode():
    """The schema mode a C5 run asks the provider for, recorded with the run."""
    return (SCHEMA_MODE_STRICT if os.getenv("BAWASLU_LAYER1_STRICT_SCHEMA", "0").strip().lower()
            in ("1", "true", "yes", "on") else SCHEMA_MODE_OBJECT)


def layer1_schema():
    """The C5 wire schema, the exact object the request advertises."""
    return wire_schema()


def strict_layer1_schema():
    """The C5 wire schema in the form a strict provider enforces."""
    return strict_wire_schema()


def build_messages(post_text, cache=None, system_prompt=None):
    """Assemble the C5 request: the C4 blocks, the C5 blocks, the C5 schema, then the post."""
    if not isinstance(post_text, str) or not post_text.strip():
        raise ValueError("Post text required")
    if len(post_text) > MAX_POST_CHARS:
        raise ValueError("Post text exceeds contract limit")
    brief = reference_brief(cache)
    relevance = "\n".join(
        "- %s %s / %s: %s" % (r["id"], r["name_en"], r["name_id"], r["definition"])
        for r in brief["relevance"])
    violations = "\n".join(
        "- %s %s / %s: %s (Excluded: %s)" % (v["id"], v["name_en"], v["name_id"],
                                             v["definition_en"], v["exclusion_en"])
        for v in brief["violations"] if v["id"] != FALLBACK_CODE)
    schema = json.dumps(layer1_schema(), separators=(",", ":"))
    user = (
        "contract: %s\n\n" % CONTRACT
        + "RELEVANCE CRITERIA\n%s\n\n" % relevance
        + "%s\n\n" % RELEVANCE_NOTE
        + "VIOLATION TYPES\n%s\n\n" % violations
        + "%s\n\n" % SCREENING_NOTE
        + "%s\n\n" % INTERPRETATION_NOTE
        + "%s\n\n" % SCHEMA_NOTE
        + "%s\n\n" % context_prompt()
        + "%s\n\n" % ACTOR_NOTE
        + "%s\n\n" % CLAIM_NOTE
        + "%s\n\n" % CONFIDENCE_NOTE
        + "RESPONSE SCHEMA (all keys required, exact nesting)\n%s\n\n" % schema
        + "POST\n%s" % post_text
    )
    return [{"role": "system", "content": system_prompt or SYSTEM_PROMPT},
            {"role": "user", "content": user}]


def _run(post_text, send, cache=None, system_prompt=None):
    """Execute exactly one C5 pass. No retry, no repair message, no fallback."""
    messages = build_messages(post_text, cache, system_prompt)
    usages = []
    diagnostics = []
    try:
        raw = send(messages)
    except Exception as exc:
        return {"ok": False, "contract": CONTRACT, "prompt_version": PROMPT_VERSION,
                "error": type(exc).__name__, "detail": str(exc)[:500],
                "provider_status": getattr(exc, "status", None),
                "usage": _combined_usage(usages), "attempts": 1, "diagnostics": diagnostics}
    usages.append(usage_safe(raw))
    choice = (raw.get("choices") or [{}])[0] if isinstance(raw.get("choices"), list) else {}
    content = choice.get("message", {}).get("content") if isinstance(choice, dict) else None
    if _truncated(choice, content, raw):
        return {"ok": False, "contract": CONTRACT, "prompt_version": PROMPT_VERSION,
                "error": "TRUNCATED_OUTPUT",
                "detail": "Provider stopped at the output-token limit; the JSON answer is "
                          "incomplete and was not parsed.",
                "raw_text": content, "usage": _combined_usage(usages), "attempts": 1,
                "diagnostics": diagnostics}
    try:
        body = _json_content(content) if isinstance(content, str) else content
        parsed = json.loads(body) if isinstance(body, str) else body
    except ValueError as exc:
        return {"ok": False, "contract": CONTRACT, "prompt_version": PROMPT_VERSION,
                "error": type(exc).__name__, "detail": "the answer is not JSON: %s"
                % str(exc)[:200], "raw_text": content,
                "usage": _combined_usage(usages), "attempts": 1, "diagnostics": diagnostics}
    try:
        from . import assessment_unified_c5_20261229 as unified

        record = unified.assess(post_text, parsed, cache=cache,
                                diagnostics=diagnostics,
                                **getattr(send, "c5_kwargs", {}) or {})
    except ValueError as exc:
        return {"ok": False, "contract": CONTRACT, "prompt_version": PROMPT_VERSION,
                "error": type(exc).__name__, "detail": str(exc)[:400],
                "raw": parsed, "raw_text": content, "usage": _combined_usage(usages),
                "attempts": 1, "diagnostics": diagnostics}
    return {"ok": True, "contract": CONTRACT, "prompt_version": PROMPT_VERSION,
            "error": None, "detail": None, "usage": _combined_usage(usages),
            "record": record, "raw": parsed, "raw_text": content, "attempts": 1,
            "diagnostics": diagnostics}


def usage_safe(raw):
    """Token usage from a provider response, tolerating a response without one."""
    from .assessment_provider_v13 import usage_summary

    try:
        return usage_summary((raw or {}).get("usage"))
    except Exception:  # a usage block is never worth failing a paid answer over
        return usage_summary(None)


def run(post_text, send, cache=None, system_prompt=None, diagnostic_context=None,
        persist=False, evaluation_directory=None, persist_kwargs=None):
    """One C5 pass plus what a run record needs: schema mode, status, duration, diagnostics.

    ``send`` carries the caller's assessment options in ``c5_kwargs`` (candidate rows,
    authorization records, classification mode), so a replay sender and a deployment sender are
    interchangeable. ``persist`` writes the evaluation record through the restricted store; it
    is off by default and never on a route.
    """
    started = time.monotonic()
    out = _run(post_text, send, cache, system_prompt)
    out["schema_mode"] = getattr(send, "last_schema_mode", None) or schema_mode()
    out["provider_status"] = getattr(send, "last_status", None)
    out["duration_ms"] = int((time.monotonic() - started) * 1000)
    out["identifiers"] = identifiers()
    context = dict(diagnostic_context or {})
    out["diagnostics_file"] = assessment_diagnostics.record(
        source=post_text, contract=out.get("contract"),
        prompt_version=out.get("prompt_version"), schema_mode=out["schema_mode"],
        ok=bool(out.get("ok")), error=out.get("error"), detail=out.get("detail"),
        raw=out.get("raw"), raw_text=out.get("raw_text"), validated=out.get("record"),
        diagnostics=out.get("diagnostics") or [],
        run_id=context.get("run_id"), test_key=context.get("test_key"),
        dataset_id=context.get("dataset_id"))
    if out.get("ok") and persist:
        from . import assessment_c5_persistence_20261229 as store

        out["evaluation_record"] = store.save(
            out["record"], raw=out.get("raw"), override_directory=evaluation_directory,
            **(persist_kwargs or {}))
    return out


def replay_sender(answer, **c5_kwargs):
    """A sender that returns one recorded C5 answer for the real C5 prompt.

    It enforces the same message contract as the deployment sender, so a replay cannot pass an
    answer off as the output of a prompt that was never assembled.
    """
    if not isinstance(answer, dict) or answer.get("contract") != CONTRACT:
        raise ValueError("A recorded %s answer is required" % CONTRACT)
    content = json.dumps(answer, ensure_ascii=False)

    def send(messages):
        if (not isinstance(messages, list) or len(messages) != 2
                or messages[0].get("role") != "system"
                or messages[0].get("content") != SYSTEM_PROMPT
                or messages[1].get("role") != "user"
                or ("contract: %s" % CONTRACT) not in messages[1].get("content", "")):
            raise ValueError("Invalid C5 layer prompt contract")
        return {"choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0}}

    send.last_status = 200
    send.last_schema_mode = "RECORDED_REPLAY"
    send.c5_kwargs = dict(c5_kwargs)
    return send


def layer_sender(system_prompt=None, **c5_kwargs):
    """Deployment-configured sender for the C5 prompt contract. One request per call.

    Like the C4 sender it refuses a message list that is not the C5 prompt and never degrades a
    strict-schema refusal into another mode. Nothing in this milestone calls it: a paid request
    needs its own authorization.
    """
    import httpx

    key = os.getenv("OPENAI_API_KEY", "").strip()
    model = ai_provider_config.model("OPENAI_MODEL")
    base = ai_provider_config.base_url()
    prompt = system_prompt or SYSTEM_PROMPT
    if not key or not base.startswith("https://"):
        raise ValueError("Valid deployment-configured AI provider required")
    mode = schema_mode()
    enforced = strict_layer1_schema() if mode == SCHEMA_MODE_STRICT else None

    def send(messages):
        if (not isinstance(messages, list) or len(messages) != 2
                or messages[0].get("role") != "system"
                or messages[0].get("content") != prompt
                or messages[1].get("role") != "user"
                or ("contract: %s" % CONTRACT) not in messages[1].get("content", "")):
            raise ValueError("Invalid C5 layer prompt contract")
        body = {"model": model,
                "max_completion_tokens": ai_provider_config.max_output_tokens(),
                "response_format": ({"type": "json_schema",
                                     "json_schema": {"name": "bawaslu_phase1_c5", "strict": True,
                                                     "schema": enforced}} if enforced
                                    else {"type": "json_object"}),
                "messages": messages}
        seed = ai_provider_config.seed()
        if seed is not None:
            body["seed"] = seed
        with httpx.Client(timeout=httpx.Timeout(240.0, connect=8.0),
                          follow_redirects=False,
                          transport=httpx.HTTPTransport(retries=0)) as client:
            response = client.post(base + "/chat/completions",
                                   headers={"Authorization": "Bearer " + key}, json=body)
            send.last_status = response.status_code
            if response.status_code >= 400:
                raise RuntimeError("Provider rejected request (HTTP %d): %s"
                                   % (response.status_code, response.text[:400]))
            raw = response.json()
        if not isinstance(raw, dict):
            raise ValueError("Invalid assessment response")
        return raw

    send.last_status = None
    send.last_schema_mode = mode
    send.c5_kwargs = dict(c5_kwargs)
    return send


def preflight():
    """Read back what a C5 request would send and name every mismatch.

    ``problems`` empty means the load is C5: the schema's contract enum is C5's, both schema
    forms carry the three added blocks, the strict form uses only supported constructs, the
    assembled request carries the C4 blocks *and* the C5 instructions, the system prompt is the
    C4 wording plus the C5 additions, and the frozen C4 wire contract is still what C5
    supersedes.
    """
    schema = layer1_schema()
    strict = strict_layer1_schema()
    messages = build_messages("preflight probe")
    system = messages[0]["content"]
    user = messages[1]["content"]
    properties = schema.get("properties") or {}
    loaded = {"contract": CONTRACT, "contract_version": CONTRACT_VERSION,
              "prompt_version": PROMPT_VERSION, "supersedes": SUPERSEDES,
              "schema_contract": list((properties.get("contract") or {}).get("enum") or []),
              "strict_schema_contract": list(((strict.get("properties") or {}).get("contract")
                                              or {}).get("enum") or []),
              "schema_blocks": sorted(key for key in properties if key in
                                      ("actors", "type_claims", "confidence")),
              "strict_schema_blocks": sorted(key for key in (strict.get("properties") or {})
                                             if key in ("actors", "type_claims", "confidence")),
              "strict_schema_problems": validate_strict_schema(strict),
              "schema_mode": schema_mode(),
              "prompt_contract_line": ("contract: %s" % CONTRACT) in user,
              "prompt_has_actor_note": ACTOR_NOTE.splitlines()[0] in user,
              "prompt_has_claim_note": CLAIM_NOTE.splitlines()[0] in user,
              "prompt_has_c4_anchor_note": ANCHOR_NOTE.splitlines()[0] in user,
              "prompt_has_c4_role_note": ROLE_NOTE.splitlines()[0] in user,
              "prompt_has_c4_geo_note": GEO_NOTE.splitlines()[0] in user,
              "prompt_has_c4_date_note": DATE_NOTE.splitlines()[0] in user,
              "prompt_has_c4_province_note": PROVINCE_NOTE.splitlines()[0] in user,
              "system_prompt_is_c4_plus_c5": (C4_SYSTEM_MARKER in system
                                              and ACTOR_NOTE in system
                                              and CLAIM_NOTE in system),
              "supersedes_frozen_c4": SUPERSEDES == C4_WIRE_CONTRACT,
              "additions": sorted(additions())}
    problems = []
    if loaded["schema_contract"] != [CONTRACT]:
        problems.append("schema enum %s" % ",".join(loaded["schema_contract"]))
    if loaded["strict_schema_contract"] != [CONTRACT]:
        problems.append("strict schema enum %s" % ",".join(loaded["strict_schema_contract"]))
    if loaded["schema_blocks"] != ["actors", "confidence", "type_claims"]:
        problems.append("schema blocks %s" % ",".join(loaded["schema_blocks"]))
    if loaded["strict_schema_blocks"] != ["actors", "confidence", "type_claims"]:
        problems.append("strict schema blocks %s" % ",".join(loaded["strict_schema_blocks"]))
    if loaded["strict_schema_problems"]:
        problems.append("strict schema unsupported: %d problem(s)"
                        % len(loaded["strict_schema_problems"]))
    for key in ("prompt_contract_line", "prompt_has_actor_note", "prompt_has_claim_note",
                "prompt_has_c4_anchor_note", "prompt_has_c4_role_note",
                "prompt_has_c4_geo_note", "prompt_has_c4_date_note",
                "prompt_has_c4_province_note", "system_prompt_is_c4_plus_c5",
                "supersedes_frozen_c4"):
        if not loaded[key]:
            problems.append("%s is false" % key)
    return {"loaded": loaded, "problems": problems}


__all__ = ["ACTOR_NOTE", "CLAIM_NOTE", "CONFIDENCE_NOTE", "CONTRACT", "MAX_ATTEMPTS",
           "SYSTEM_PROMPT", "build_messages", "identifiers", "layer1_schema", "layer_sender",
           "preflight", "replay_sender", "run", "schema_mode", "strict_layer1_schema"]
