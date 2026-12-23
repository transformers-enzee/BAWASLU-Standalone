"""Layer 1 execution: prompt, provider call, validation and reconciliation input.

Runs the draft Phase 1 contract (12 relevance criteria + 25 violation screening
blocks) and returns a validated result. No database write, no routing and no
publication: the caller decides what to persist. A provider failure is returned
as an explicit technical failure so it is never treated as a clear.
"""
import json
import os

from . import ai_provider_config
from .assessment_contextual_phase1_20261207 import (
    CONTEXT_CONTRACT, contextual_schema, validate_contextual_phase1,
)
from .assessment_cue_guard_20261209 import escalate
from .assessment_provider_v13 import usage_summary
from .assessment_registry_cache_20261207 import DraftRegistryCache, read_bundled_review
from .assessment_registry_projection_20261207 import compact_review
from .assessment_scope_20261209 import phase1_record

CONTRACT = "LAYER1_20261209_DRAFT_1"
# The contract identifier is validated inside the model's answer, so the prompt is
# versioned separately: an instruction change must be visible in a run record and must
# not silently reuse a cached answer produced by the previous wording.
# LAYER1_PROMPT_20261209_1 was the wording before the relevance decision rule below.
PROMPT_VERSION = "LAYER1_PROMPT_20261223_2"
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

SYSTEM_PROMPT = (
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


def layer1_schema():
    return contextual_schema()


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
    violations = "\n".join(
        f"- {v['id']} {v['name_en']} / {v['name_id']}: {v['definition_en']} "
        f"(Excluded: {v['exclusion_en']})" for v in brief["violations"])
    schema = json.dumps(layer1_schema(), separators=(",", ":"))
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


def run_layer1(post_text, send, cache=None, system_prompt=None, max_attempts=MAX_ATTEMPTS):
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
    allowed = max(1, int(max_attempts))
    for attempt in range(allowed):
        try:
            raw = send(messages)
        except Exception as exc:  # provider or transport failure: never retried
            return {"ok": False, "contract": CONTRACT, "prompt_version": PROMPT_VERSION, "error": type(exc).__name__,
                    "detail": str(exc)[:300], "usage": _combined_usage(usages),
                    "layer": None, "attempts": attempt}
        usages.append(usage_summary(raw.get("usage")))
        try:
            content = raw["choices"][0]["message"]["content"]
            parsed = json.loads(content) if isinstance(content, str) else content
            result = validate_contextual_phase1(parsed, post_text, cache)
        except ValueError as exc:  # JSON or contract failure: repairable once
            if attempt + 1 >= allowed:
                return {"ok": False, "contract": CONTRACT, "prompt_version": PROMPT_VERSION, "error": type(exc).__name__,
                        "detail": str(exc)[:300], "usage": _combined_usage(usages),
                        "layer": None, "attempts": attempt + 1}
            messages = [messages[0], {"role": "user",
                                      "content": messages[1]["content"]
                                      + REPAIR_NOTE.format(reason=str(exc)[:200])}]
            continue
        except Exception as exc:  # unexpected provider response shape
            return {"ok": False, "contract": CONTRACT, "prompt_version": PROMPT_VERSION, "error": type(exc).__name__,
                    "detail": str(exc)[:300], "usage": _combined_usage(usages), "layer": None}
        return {"ok": True, "contract": CONTRACT, "prompt_version": PROMPT_VERSION, "error": None, "detail": None,
                "usage": _combined_usage(usages), "result": result,
                "layer": normalise(result, post_text, cache), "attempts": len(usages)}


def layer_sender(model_env="OPENAI_MODEL", system_prompt=None):
    """Deployment-configured sender for one layer's prompt contract.

    The request carries a fixed seed to bound run-to-run drift. A provider that
    does not support the seed parameter is asked once more without it, so an
    unsupported knob degrades to plain sampling instead of failing the layer.
    """
    import httpx
    key = os.getenv("OPENAI_API_KEY", "").strip()
    model = ai_provider_config.model(model_env)
    base = ai_provider_config.base_url()
    prompt = system_prompt or SYSTEM_PROMPT
    if not key or not base.startswith("https://"):
        raise ValueError("Valid deployment-configured AI provider required")

    def _post(client, messages, seeded):
        body = {"model": model,
                "max_completion_tokens": ai_provider_config.max_output_tokens(),
                "response_format": {"type": "json_object"}, "messages": messages}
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
            response = _post(client, messages, ai_provider_config.seed())
            if response.status_code == 400 and "seed" in response.text.lower():
                response = _post(client, messages, None)
            if response.status_code >= 400:
                raise ValueError("Provider rejected request: " + response.text[:200])
            raw = response.json()
        if not isinstance(raw, dict):
            raise ValueError("Invalid assessment response")
        return raw

    return send
