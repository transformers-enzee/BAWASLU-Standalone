"""Layer 2: an independent second reviewer over the same Phase 1 contract.

Layer 2 sees only the post and the registry, never Layer 1's answers, so the
two layers stay independent. Its framing is deliberately adversarial: it is
asked to test whether a violation survives its exclusion and whether the
evidence is actually in the post, not to confirm a first impression.
"""
import os

from .assessment_layer1_20261209 import (
    CONTRACT as LAYER1_CONTRACT, build_messages, run_layer1, layer_sender,
)

CONTRACT = "LAYER2_20261209_DRAFT_1"

SYSTEM_PROMPT = (
    "You are a second, independent evidence screener for Bawaslu. Another reviewer's answer is "
    "deliberately withheld from you; do not try to guess it. You answer exactly two things: whether "
    "a public post falls within electoral or Bawaslu relevance, and whether it shows a specific "
    "indication of any listed violation type. You never decide guilt, legality or outcome. "
    "Work as a sceptical checker. For each violation type, ask in order whether the described "
    "conduct matches the definition, whether the post's own words support each of the four "
    "screening questions, and only then whether a stated exclusion actually applies. Never use an "
    "exclusion to clear a post unless the post itself shows the excluded situation. A report that a "
    "described actor did a specific thing is a specific indication even when the report is "
    "unverified and even when the poster is not the actor. Reserve UNDETERMINED for information the "
    "post genuinely does not contain, not for conduct you consider implausible. "
    "Return one JSON object only, matching the supplied schema exactly (same nesting and key names, "
    "no extra keys, no prose). For every criterion use exactly one state: YES, NO or UNDETERMINED. "
    "YES requires a 'quote' that is an exact substring of the post; otherwise set quote to null. "
    "Give a short reason in both English (reason_en) and Indonesian (reason_id). Answer all twelve "
    "relevance criteria and all four screening questions for every listed violation type. For the "
    "'others' block, answer only whether the post shows a specific conduct not covered by any "
    "listed type; never use it as a general uncertainty bucket. Copy the contract identifier "
    "exactly as instructed. Quoting rules are strict: every quote must be a verbatim substring of "
    "the POST; a location mention must be a verbatim substring of its quote; a location province "
    "must be either an empty string or a verbatim substring of the same quote; an activity_quote "
    "must be a verbatim substring of its quote and at least eight characters long; an "
    "incident_date or event_anchor value must be a verbatim substring of its quote. When a field "
    "cannot satisfy these rules, return an empty list or null instead of guessing."
)


def build_layer2_messages(post_text, cache=None):
    return build_messages(post_text, cache, SYSTEM_PROMPT)


def run_layer2(post_text, send, cache=None):
    """Execute one independent Layer 2 pass over the same contract."""
    out = run_layer1(post_text, send, cache, SYSTEM_PROMPT)
    if out.get("ok"):
        out["layer1_contract"] = LAYER1_CONTRACT
        out["contract"] = CONTRACT
    return out


def layer2_sender(model_env="OPENAI_MODEL_LAYER2"):
    """Sender for Layer 2.

    Independence comes from the withheld prompt, not the model, so Layer 2 uses
    the deployment model unless OPENAI_MODEL_LAYER2 pins a different one. The
    smaller default model cannot hold this contract's schema reliably.
    """
    if not (os.getenv(model_env) or "").strip():
        model_env = "OPENAI_MODEL"
    return layer_sender(model_env, SYSTEM_PROMPT)
