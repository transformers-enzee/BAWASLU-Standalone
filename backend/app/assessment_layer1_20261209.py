"""Layer 1 execution: prompt, provider call, validation and reconciliation input.

Runs the draft Phase 1 contract (12 relevance criteria + 25 violation screening
blocks) and returns a validated result. No database write, no routing and no
publication: the caller decides what to persist. A provider failure is returned
as an explicit technical failure so it is never treated as a clear.
"""
import json
import os
import time

from . import ai_provider_config
from . import assessment_diagnostics_20261223 as assessment_diagnostics
from .assessment_context_c2_20261223 import (
    DATE_NOTE as C2_DATE_NOTE, WIRE_CONTRACT as C2_WIRE_CONTRACT,
    strict_wire_schema as strict_wire_schema_c2, validate_compact_phase1_c2,
    wire_schema as wire_schema_c2,
)
from .assessment_contextual_phase1_20261207 import (
    CONTEXT_CONTRACT, contextual_schema, validate_contextual_phase1,
)
from .assessment_cue_guard_20261209 import escalate
from .assessment_layer1_compact_20261223 import (
    COMPACT_CONTRACT, FALLBACK_CODE, INTERPRETATION_NOTE as COMPACT_INTERPRETATION_NOTE,
    SCHEMA_NOTE as COMPACT_SCHEMA_NOTE, strict_wire_schema, validate_compact_phase1,
    wire_schema,
)
from .assessment_provider_v13 import usage_summary
from .assessment_registry_cache_20261207 import DraftRegistryCache, read_bundled_review
from .assessment_registry_projection_20261207 import compact_review
from .assessment_scope_20261209 import phase1_record


def _compact_enabled():
    """Deployment switch for the compact wire contract. Off unless explicitly enabled."""
    return os.getenv("BAWASLU_LAYER1_COMPACT_CONTRACT", "0").strip().lower() in (
        "1", "true", "yes", "on")


def _strict_enabled():
    """Deployment switch for provider-enforced schema validation. Off unless enabled."""
    return os.getenv("BAWASLU_LAYER1_STRICT_SCHEMA", "0").strip().lower() in (
        "1", "true", "yes", "on")


def _context_c2_enabled():
    """Deployment switch for the C2 context contract. Off unless set to C2."""
    return os.getenv("BAWASLU_LAYER1_CONTEXT_CONTRACT", "").strip().upper() == "C2"


SCHEMA_MODE_STRICT = "STRICT_JSON_SCHEMA"
SCHEMA_MODE_OBJECT = "JSON_OBJECT"


def schema_mode():
    """The schema mode a run asks the provider for, recorded with the run."""
    return SCHEMA_MODE_STRICT if (_strict_enabled() and COMPACT) else SCHEMA_MODE_OBJECT


class ProviderRejection(RuntimeError):
    """A provider response the layer does not retry. Carries its own status and body."""

    def __init__(self, status, body, mode):
        self.status = status
        self.body = body
        self.schema_mode = mode
        super().__init__("Provider rejected request (HTTP %d): %s" % (status, body[:400]))


# The compact contract is a different response format, so it is a different contract
# and a different prompt version: a run record must show which one produced an answer,
# and a cached answer from one must never satisfy the other.
def identifiers(compact=None, c2=None):
    """(contract, prompt version) for a mode. Pure, so a test can read both.

    C2 is the approximate-date context contract. It keeps the compact wire format and is
    a different contract and prompt, so an answer produced by one pair is never reused
    for the other: COMPACT_3 / PROMPT_20261223_6 are the C2 pair.
    """
    compact = _compact_enabled() if compact is None else compact
    c2 = (_context_c2_enabled() and compact) if c2 is None else c2
    if c2:
        return "LAYER1_20261223_COMPACT_3", "LAYER1_PROMPT_20261223_6"
    return ("LAYER1_20261223_COMPACT_2" if compact else "LAYER1_20261209_DRAFT_1",
            "LAYER1_PROMPT_20261223_5" if compact else "LAYER1_PROMPT_20261223_2")


COMPACT = _compact_enabled()
# C2 needs the compact wire format: it extends that context block, it does not replace it.
C2 = _context_c2_enabled() and COMPACT
# Contract and prompt are versioned apart and recorded apart: COMPACT_2 changed the
# letter-count rule the schema states and how a malformed letter string is reported,
# PROMPT_20261223_4 added the opinion/allegation register rule. A run record names both,
# and the cache key covers both, so an answer from the previous pair is never reused.
CONTRACT = identifiers(COMPACT, C2)[0]
# The contract identifier is validated inside the model's answer, so the prompt is
# versioned separately: an instruction change must be visible in a run record and must
# not silently reuse a cached answer produced by the previous wording.
# LAYER1_PROMPT_20261209_1 was the wording before the relevance decision rule below.
# PROMPT_20261223_5 stops listing the registry's fallback category as a violation type,
# so the prompt and the schema agree on which codes ``states`` carries; that mismatch is
# what made the model write ``states.V99`` in the first V3 round. PROMPT_20261223_4 is
# the previous baseline, reproducible from git and from the recorded V3 round 1 answers.
PROMPT_VERSION = identifiers(COMPACT, C2)[1]
MAX_POST_CHARS = 20000
MAX_ATTEMPTS = 2

REPAIR_NOTE = (
    "\n\nCORRECTION: the previous answer was rejected by the contract validator "
    "({reason}). Return the complete JSON object again, with the same structure and key "
    "names. Every quote must be copied character for character from the POST above. A "
    "location, activity, date or event anchor that cannot be quoted exactly must be "
    "returned as an empty list or null, never paraphrased or inferred."
)

SCREENING_QUESTIONS = (
    ("VS01", "specific conduct",
     "Does the post describe a specific conduct that matches this violation type's definition?"),
    ("VS02", "electoral scope",
     "Is that conduct within electoral or Bawaslu supervision scope?"),
    ("VS03", "in-text support",
     "Does the post's own wording support it, without inference from links, media or context "
     "the post does not contain?"),
    ("VS04", "exclusion applies",
     "Does an exclusion stated for this type clearly apply to the described conduct? Answer YES "
     "only when the post itself shows the excluded situation; an exclusion that merely could "
     "apply in other circumstances is not a reason to answer YES."),
)

SCREENING_NOTE = (
    "Screening question meanings (answer all four for every violation type):\n"
    + "\n".join(f"- {code} {name}: {text}" for code, name, text in SCREENING_QUESTIONS)
    + "\nA report that money, goods or benefits were given, promised or conditioned on voting, on "
    "showing an identity document, or on attending a campaign event is a specific indication of "
    "money politics: VS01 YES, VS02 YES, VS03 YES when the post states it, and VS04 NO unless the "
    "post itself shows the distribution was unrelated to an electoral choice."
)

RELEVANCE_NOTE = (
    "RELEVANCE DECISION RULE (how to answer the twelve criteria above)\n"
    "Decide each criterion from the POST's own visible text only. A link, an attachment or a "
    "quoted excerpt you cannot read is not evidence and must not supply missing context.\n"
    "- Terms whose ordinary meaning is already electoral (election, campaign, vote, ballot, "
    "polling station, candidate, money politics, Bawaslu) may support YES directly.\n"
    "- A word, hashtag, metaphor or idiom that carries an electoral meaning only in some "
    "settings - for example a slang phrase for handing out money before voting day, or "
    "\"cheating\", \"attack\" or \"envelope\" - does not establish a criterion on its own. Answer "
    "YES only when the post's own text also places it in an electoral setting.\n"
    "- Answer NO when the visible text places the subject outside electoral life: fiction, "
    "fandom or fan writing, gaming, celebrity or personal life, advertising, or an unrelated "
    "news topic. One ambiguous phrase inside such a text is still NO.\n"
    "- Answer UNDETERMINED when the visible text is too short or too ambiguous to decide "
    "either way and nothing in it excludes an electoral reading. A bare phrase, a slogan "
    "without context, or a caption with no subject belongs here.\n"
    "- The twelve criteria combine as OR: any YES makes the post relevant, and irrelevant "
    "requires all twelve NO. Answer each criterion on its own merits - never YES as a "
    "precaution, and never NO merely to keep a post out of scope.\n"
    "This rule governs the relevance criteria only. Violation screening keeps its own "
    "standard: an allegation the post states is screened even when it is unverified, and "
    "screening never turns an allegation into an established fact."
)

SYSTEM_PROMPT_FULL = (
    "You are a bounded evidence-screening assistant for Bawaslu. You answer exactly two things: "
    "whether a public post falls within electoral or Bawaslu relevance, and whether it shows a "
    "specific indication of any listed violation type. You never decide guilt, legality or outcome, "
    "and you never guess. Return one JSON object only, matching the supplied schema exactly "
    "(same nesting and key names, no extra keys, no prose). "
    "For every criterion use exactly one state: YES, NO or UNDETERMINED. YES requires a 'quote' that "
    "is an exact substring of the post; otherwise set quote to null. Give a short reason in both "
    "English (reason_en) and Indonesian (reason_id). Answer all twelve relevance criteria and all "
    "four screening questions for every listed violation type. For the 'others' block, answer only "
    "whether the post shows a specific conduct not covered by any listed type; do not use it as a "
    "general uncertainty bucket. Copy the contract identifier exactly as instructed. "
    "Quoting rules are strict: every quote must be a verbatim substring of the POST; a location "
    "mention must be a verbatim substring of its quote; a location province must be either an "
    "empty string or a verbatim substring of the same quote; an activity_quote must be a verbatim "
    "substring of its quote and at least eight characters long; an incident_date or event_anchor "
    "value must be a verbatim substring of its quote. When a field cannot satisfy these rules, "
    "return an empty list or null instead of guessing."
)

# Same guarantees as the full prompt, expressed for the compact encoding: the answer is
# letters plus a small support list, and a quote is still required before a YES.
SYSTEM_PROMPT_COMPACT = (
    "You are a bounded evidence-screening assistant for Bawaslu. You answer exactly two things: "
    "whether a public post falls within electoral or Bawaslu relevance, and whether it shows a "
    "specific indication of any listed violation type. You never decide guilt, legality or outcome, "
    "and you never guess. Return one JSON object only, matching the supplied schema exactly "
    "(same nesting and key names, no extra keys, no prose). "
    "Answer every relevance criterion and every screening question with one letter: N no, Y yes, "
    "U undetermined. Every code in the schema must be present; a violation type the post does not "
    "describe is exactly \"NNNN\". Explain an answer only in the support list, and only for an "
    "answer that needs it, with a short reason in English (reason_en) and Indonesian (reason_id). "
    "A YES requires a 'quote' in its support entry that is an exact substring of the post; when you "
    "cannot quote the post exactly, answer U instead of Y. Decide first what the post is doing "
    "- general opinion or criticism, factual statement, specific allegation, or documented "
    "finding - and screen only an act the post itself describes: an opinion, criticism or "
    "general grievance is not a specific conduct, so answer VS01 N and record no incident for "
    "it. Copy the contract identifier "
    "exactly as instructed. "
    "Quoting rules are strict: every quote must be a verbatim substring of the POST; a location "
    "mention must be a verbatim substring of its quote; a location province must be either an "
    "empty string or a verbatim substring of the same quote; an activity_quote must be a verbatim "
    "substring of its quote and at least eight characters long; an incident_date or event_anchor "
    "value must be a verbatim substring of its quote. When a field cannot satisfy these rules, "
    "return an empty list or null instead of guessing."
)

SYSTEM_PROMPT = SYSTEM_PROMPT_COMPACT if COMPACT else SYSTEM_PROMPT_FULL


def layer1_schema():
    if C2:
        return wire_schema_c2()
    return wire_schema() if COMPACT else contextual_schema()


def reference_brief(cache=None):
    """Draft criteria and violation definitions for the prompt."""
    return compact_review(read_bundled_review(cache or DraftRegistryCache()))


def build_messages(post_text, cache=None, system_prompt=None):
    if not isinstance(post_text, str) or not post_text.strip():
        raise ValueError("Post text required")
    if len(post_text) > MAX_POST_CHARS:
        raise ValueError("Post text exceeds contract limit")
    brief = reference_brief(cache)
    relevance = "\n".join(
        f"- {r['id']} {r['name_en']} / {r['name_id']}: {r['definition']}" for r in brief["relevance"])
    # The registry's fallback category is not a screening type: ``others`` answers it and
    # ``states`` stops at the last named type. Listing it as a violation type is what made
    # the model write ``states.V99`` and lose the post, so the two lists now agree.
    violations = "\n".join(
        f"- {v['id']} {v['name_en']} / {v['name_id']}: {v['definition_en']} "
        f"(Excluded: {v['exclusion_en']})" for v in brief["violations"]
        if v["id"] != FALLBACK_CODE)
    schema = json.dumps(layer1_schema(), separators=(",", ":"))
    # The C2 date rules are an added instruction block: C1 prompt bytes stay untouched.
    extra = (C2_DATE_NOTE + "\n\n") if C2 else ""
    if COMPACT:
        user = (
            f"contract: {C2_WIRE_CONTRACT if C2 else COMPACT_CONTRACT}\n\n"
            f"RELEVANCE CRITERIA\n{relevance}\n\n"
            f"{RELEVANCE_NOTE}\n\n"
            f"VIOLATION TYPES\n{violations}\n\n"
            f"{SCREENING_NOTE}\n\n"
            f"{COMPACT_INTERPRETATION_NOTE}\n\n"
            f"{COMPACT_SCHEMA_NOTE}\n\n"
            f"{extra}"
            f"RESPONSE SCHEMA (all keys required, exact nesting)\n{schema}\n\n"
            f"POST\n{post_text}"
        )
        return [{"role": "system", "content": system_prompt or SYSTEM_PROMPT},
                {"role": "user", "content": user}]
    user = (
        f"contract: {CONTEXT_CONTRACT}\n\n"
        f"RELEVANCE CRITERIA\n{relevance}\n\n"
        f"{RELEVANCE_NOTE}\n\n"
        f"VIOLATION TYPES\n{violations}\n\n"
        f"{SCREENING_NOTE}\n\n"
        f"RESPONSE SCHEMA (all keys required, exact nesting)\n{schema}\n\n"
        f"POST\n{post_text}"
    )
    return [{"role": "system", "content": system_prompt or SYSTEM_PROMPT},
            {"role": "user", "content": user}]


def normalise(result, post_text=None, cache=None):
    """Map a validated result to the reconciliation layer shape.

    A cleared state that contradicts an explicit cue in the text is raised to
    NEEDS_CONTEXT so the post is reviewed instead of auto-cleared; the guard
    never asserts a violation.
    """
    assessment = result["assessment"]
    geography = result["context"].get("incident_geography")
    location = None
    if geography:
        location = {"province_code": geography["province_code"],
                    "regency_code": geography.get("regency_city_code")}
    screening = assessment["screening"]
    raised = []
    if post_text:
        screening, raised = escalate(screening, post_text)
    return {"relevance": assessment["relevance"],
            "screening": screening,
            "cue_escalated": raised,
            # R01 is not populated yet; an empty set is agreement, not a mismatch.
            "candidates": [],
            "location": location,
            "critical_missing": [],
            # Framework relevance and potential-violation record; NOT_ASSESSED
            # for a capability that this deployment has switched off.
            "scope": phase1_record(result, cache)}


def _combined_usage(usages):
    """Sum the billable usage of every attempt actually sent."""
    if not usages:
        return None
    if len(usages) == 1:
        return usages[0]
    reported = all(u["usage_reported"] for u in usages)
    return {"input_tokens": sum(u["input_tokens"] for u in usages) if reported else None,
            "output_tokens": sum(u["output_tokens"] for u in usages) if reported else None,
            "usage_reported": reported, "cost_usd": None,
            "cost_status": "NOT_REPORTED_BY_PROVIDER"}


def _completion_tokens(raw):
    try:
        return int((raw.get("usage") or {}).get("completion_tokens") or 0)
    except (TypeError, ValueError):
        return 0


def _json_content(content):
    """The JSON object the model wrote, with a surrounding wrapper removed.

    Object mode usually returns bare JSON, but a fenced block or a one-line preamble
    still carries the same object. Only the wrapper is removed here: the object is then
    validated exactly as before, so a truncated or invented answer is never repaired and
    no field is ever added.
    """
    if not isinstance(content, str):
        return content
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
        text = text.strip()
    if not text.startswith("{"):
        start = text.find("{")
        if start < 0:
            # An answer with no object at all is the same parse failure json.loads
            # would report, so it keeps the JSONDecodeError name and the single repair
            # re-ask instead of becoming a new kind of error.
            raise json.JSONDecodeError("No JSON object in the provider answer", text, 0)
        text = text[start:]
    if not text.endswith("}"):
        end = text.rfind("}")
        if end < 0:
            raise json.JSONDecodeError("No JSON object in the provider answer", text, 0)
        text = text[:end + 1]
    return text


def _truncated(choice, content, raw):
    """True when the answer was cut off by the output-token limit.

    The provider reports it as finish_reason 'length'. A provider that omits that field
    still shows it in the usage: unparseable content that used the whole completion
    budget is a cut answer, not a badly written one.
    """
    if isinstance(choice, dict) and choice.get("finish_reason") == "length":
        return True
    if not isinstance(content, str):
        return False
    try:
        json.loads(_json_content(content))
    except ValueError:
        return _completion_tokens(raw) >= ai_provider_config.max_output_tokens()
    return False


def _run_layer1(post_text, send, cache=None, system_prompt=None, max_attempts=MAX_ATTEMPTS):
    """Execute one Layer 1 pass. Returns ok/False with an explicit error on failure.

    A provider or transport failure is never retried. A contract or JSON rejection is
    re-asked once with the rejection reason appended, because the validator's quoting
    rules are strict and a good answer is otherwise thrown away; the validator itself
    stays unchanged. A caller that must bound its own spend (the developer test set)
    passes max_attempts=1 and gets exactly one provider request per post.
    """
    cache = cache or DraftRegistryCache()
    messages = build_messages(post_text, cache, system_prompt)
    usages = []
    diagnostics = []
    allowed = max(1, int(max_attempts))
    for attempt in range(allowed):
        try:
            raw = send(messages)
        except Exception as exc:  # provider or transport failure: never retried
            # The provider's own status and body are kept: a refused schema has to be
            # reportable exactly as the provider stated it, not paraphrased.
            return {"ok": False, "contract": CONTRACT, "prompt_version": PROMPT_VERSION,
                    "error": type(exc).__name__, "detail": str(exc)[:500],
                    "provider_status": getattr(exc, "status", None),
                    "usage": _combined_usage(usages), "layer": None, "attempts": attempt}
        usages.append(usage_summary(raw.get("usage")))
        choice = (raw.get("choices") or [{}])[0] if isinstance(raw.get("choices"), list) else {}
        content = choice.get("message", {}).get("content") if isinstance(choice, dict) else None
        if _truncated(choice, content, raw):
            # A cut-off answer is a technical failure, not a repairable contract
            # rejection: re-asking would spend another full answer for the same cut.
            return {"ok": False, "contract": CONTRACT, "prompt_version": PROMPT_VERSION,
                    "error": "TRUNCATED_OUTPUT",
                    "detail": "Provider stopped at the output-token limit; the JSON answer is "
                              "incomplete and was not parsed. Treated as a technical failure.",
                    "usage": _combined_usage(usages), "layer": None, "attempts": attempt + 1}
        try:
            body = _json_content(content) if isinstance(content, str) else content
            if isinstance(content, str) and body != content.strip():
                diagnostics.append({"code": "JSON_WRAPPER_STRIPPED", "path": "answer",
                                    "detail": "A fenced block or preamble was removed "
                                              "before parsing; the object is unchanged."})
            parsed = json.loads(body) if isinstance(body, str) else body
            result = (validate_compact_phase1_c2(parsed, post_text, cache, diagnostics)
                      if C2 else validate_compact_phase1(parsed, post_text, cache, diagnostics)
                      if COMPACT else validate_contextual_phase1(parsed, post_text, cache))
        except ValueError as exc:  # JSON or contract failure: repairable once
            if attempt + 1 >= allowed:
                # The diagnostics collected before the rejection name the field, the
                # value and any normalisation, so a failed round is diagnosable even
                # though the raw answer itself is never stored.
                return {"ok": False, "contract": CONTRACT, "prompt_version": PROMPT_VERSION, "error": type(exc).__name__,
                        "detail": str(exc)[:300], "usage": _combined_usage(usages),
                        "layer": None, "attempts": attempt + 1,
                        "diagnostics": diagnostics}
            messages = [messages[0], {"role": "user",
                                      "content": messages[1]["content"]
                                      + REPAIR_NOTE.format(reason=str(exc)[:200])}]
            continue
        except Exception as exc:  # unexpected provider response shape
            return {"ok": False, "contract": CONTRACT, "prompt_version": PROMPT_VERSION, "error": type(exc).__name__,
                    "detail": str(exc)[:300], "usage": _combined_usage(usages), "layer": None}
        return {"ok": True, "contract": CONTRACT, "prompt_version": PROMPT_VERSION, "error": None, "detail": None,
                "usage": _combined_usage(usages), "result": result, "diagnostics": diagnostics,
                "raw": parsed,
                "layer": normalise(result, post_text, cache), "attempts": len(usages)}


def run_layer1(post_text, send, cache=None, system_prompt=None, max_attempts=MAX_ATTEMPTS):
    """One Layer 1 pass, plus what a run record needs to describe the attempt.

    The schema mode and the provider status come from the sender that was actually used,
    and the duration covers every request the attempt made, so a canary reports what it
    sent instead of what it intended to send.
    """
    started = time.monotonic()
    out = _run_layer1(post_text, send, cache, system_prompt, max_attempts)
    out["schema_mode"] = getattr(send, "last_schema_mode", None) or schema_mode()
    out["provider_status"] = getattr(send, "last_status", None)
    out["duration_ms"] = int((time.monotonic() - started) * 1000)
    # Restricted diagnostics: raw answer, validated answer, rejected and normalised fields
    # with their reasons, and the versions that produced them. Written outside the
    # repository, never logged, and only when BAWASLU_ASSESSMENT_DIAGNOSTICS is on.
    out["diagnostics_file"] = assessment_diagnostics.record(
        source=post_text, contract=out.get("contract"),
        prompt_version=out.get("prompt_version"), schema_mode=out["schema_mode"],
        ok=bool(out.get("ok")), error=out.get("error"), detail=out.get("detail"),
        raw=out.get("raw"), validated=out.get("result") or out.get("layer"),
        diagnostics=out.get("diagnostics") or [])
    return out


def layer_sender(model_env="OPENAI_MODEL", system_prompt=None):
    """Deployment-configured sender for one layer's prompt contract.

    The request carries a fixed seed to bound run-to-run drift. A provider that
    does not support the seed parameter is asked once more without it, so an
    unsupported knob degrades to plain sampling instead of failing the layer.

    ``BAWASLU_LAYER1_STRICT_SCHEMA`` (off unless set to 1/true/yes/on) asks the provider
    to enforce the compact schema at generation time. Strict mode makes a missing or
    invented key the provider's error instead of a lost post, which is the class of
    defect that cost a post in the first V3 round.

    Strict mode never degrades. A provider that refuses the schema is not asked again in
    another mode and not retried without the seed: the caller receives the provider's own
    status and error text and the layer stops. A benchmark that changed mode by itself
    would measure a contract it never named.
    """
    import httpx
    key = os.getenv("OPENAI_API_KEY", "").strip()
    model = ai_provider_config.model(model_env)
    base = ai_provider_config.base_url()
    prompt = system_prompt or SYSTEM_PROMPT
    if not key or not base.startswith("https://"):
        raise ValueError("Valid deployment-configured AI provider required")
    mode = schema_mode()
    enforced = ((strict_wire_schema_c2() if C2 else strict_wire_schema())
                if mode == SCHEMA_MODE_STRICT else None)

    def _post(client, messages, seeded, strict):
        format_ = ({"type": "json_schema",
                    "json_schema": {"name": "bawaslu_phase1_compact", "strict": True,
                                    "schema": enforced}} if strict
                   else {"type": "json_object"})
        body = {"model": model,
                "max_completion_tokens": ai_provider_config.max_output_tokens(),
                "response_format": format_, "messages": messages}
        if seeded is not None:
            body["seed"] = seeded
        return client.post(base + "/chat/completions",
                           headers={"Authorization": "Bearer " + key}, json=body)

    def send(messages):
        if (not isinstance(messages, list) or len(messages) != 2
                or messages[0].get("role") != "system"
                or messages[0].get("content") != prompt
                or messages[1].get("role") != "user"):
            raise ValueError("Invalid layer prompt contract")
        with httpx.Client(timeout=httpx.Timeout(240.0, connect=8.0),
                          follow_redirects=False,
                          transport=httpx.HTTPTransport(retries=0)) as client:
            response = _post(client, messages, ai_provider_config.seed(), bool(enforced))
            send.last_status = response.status_code
            if (not enforced and response.status_code == 400
                    and "seed" in response.text.lower()):
                # Object mode keeps its documented tolerance for a provider that does not
                # accept the seed. Strict mode does not: a refusal there is reported.
                response = _post(client, messages, None, False)
                send.last_status = response.status_code
            if response.status_code >= 400:
                raise ProviderRejection(response.status_code, response.text, mode)
            raw = response.json()
        if not isinstance(raw, dict):
            raise ValueError("Invalid assessment response")
        return raw

    send.last_status = None
    send.last_schema_mode = mode

    return send
