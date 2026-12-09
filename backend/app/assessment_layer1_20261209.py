"""Layer 1 execution: prompt, provider call, validation and reconciliation input.

Runs the draft Phase 1 contract (12 relevance criteria + 25 violation screening
blocks) and returns a validated result. No database write, no routing and no
publication: the caller decides what to persist. A provider failure is returned
as an explicit technical failure so it is never treated as a clear.
"""
import json
import os

from .assessment_contextual_phase1_20261207 import (
    CONTEXT_CONTRACT, contextual_schema, validate_contextual_phase1,
)
from .assessment_provider_v13 import usage_summary
from .assessment_registry_cache_20261207 import DraftRegistryCache, read_bundled_review
from .assessment_registry_projection_20261207 import compact_review

CONTRACT = "LAYER1_20261209_DRAFT_1"
MAX_POST_CHARS = 20000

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


def build_messages(post_text, cache=None):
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
        f"VIOLATION TYPES\n{violations}\n\n"
        f"RESPONSE SCHEMA (all keys required, exact nesting)\n{schema}\n\n"
        f"POST\n{post_text}"
    )
    return [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user}]


def normalise(result):
    """Map a validated result to the reconciliation layer shape."""
    assessment = result["assessment"]
    geography = result["context"].get("incident_geography")
    location = None
    if geography:
        location = {"province_code": geography["province_code"],
                    "regency_code": geography.get("regency_city_code")}
    return {"relevance": assessment["relevance"],
            "screening": assessment["screening"],
            # R01 is not populated yet; an empty set is agreement, not a mismatch.
            "candidates": [],
            "location": location,
            "critical_missing": []}


def run_layer1(post_text, send, cache=None):
    """Execute one Layer 1 pass. Returns ok/False with an explicit error on failure."""
    cache = cache or DraftRegistryCache()
    messages = build_messages(post_text, cache)
    try:
        raw = send(messages)
        content = raw["choices"][0]["message"]["content"]
        parsed = json.loads(content) if isinstance(content, str) else content
        result = validate_contextual_phase1(parsed, post_text, cache)
    except Exception as exc:  # provider, transport, JSON or contract failure
        return {"ok": False, "contract": CONTRACT, "error": type(exc).__name__,
                "detail": str(exc)[:300], "usage": None, "layer": None}
    return {"ok": True, "contract": CONTRACT, "error": None, "detail": None,
            "usage": usage_summary(raw.get("usage")), "result": result,
            "layer": normalise(result)}


def layer_sender(model_env="OPENAI_MODEL"):
    """Deployment-configured sender for the Layer 1 prompt contract."""
    import httpx
    key = os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv(model_env, "").strip()
    configured = os.getenv("OPENAI_BASE_URL", "").strip()
    if configured and "://" not in configured:
        configured = "https://" + configured
    base = (configured or "https://api.openai.com/v1").rstrip("/")
    if not key or not model or not base.startswith("https://"):
        raise ValueError("Valid deployment-configured AI provider required")

    def send(messages):
        if (not isinstance(messages, list) or len(messages) != 2
                or messages[0].get("role") != "system"
                or messages[0].get("content") != SYSTEM_PROMPT
                or messages[1].get("role") != "user"):
            raise ValueError("Invalid layer prompt contract")
        with httpx.Client(timeout=httpx.Timeout(90.0, connect=8.0),
                          follow_redirects=False,
                          transport=httpx.HTTPTransport(retries=0)) as client:
            response = client.post(base + "/chat/completions",
                                   headers={"Authorization": "Bearer " + key},
                                   json={"model": model,
                                         "max_completion_tokens": 20000,
                                         "response_format": {"type": "json_object"},
                                         "messages": messages})
            if response.status_code >= 400:
                raise ValueError("Provider rejected request: " + response.text[:200])
            raw = response.json()
        if not isinstance(raw, dict):
            raise ValueError("Invalid assessment response")
        return raw

    return send
