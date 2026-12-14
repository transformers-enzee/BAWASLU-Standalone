"""Manually invoked anonymous aggregate research assessment only.

No application routes, database access, post/profile inputs, free-text inputs,
individual results, investigative recommendations, or operational queue integration.
The caller must independently establish that counts are anonymous, non-overlapping
and prepared solely for non-investigative research. Thresholds alone do not prove
anonymity. No calls on import or preview; no automatic retry.
"""
import argparse
import json
import os
from pathlib import Path

from .assessment_provider_v13 import usage_summary

TOPICS = (
    "election_calendar", "voter_education", "election_administration",
    "public_election_information", "bawaslu_public_services",
    "bawaslu_public_information", "civic_education",
    "general_public_services", "general_news", "other",
)
LABELS = ("ELECTORAL", "BAWASLU", "BOTH", "NEITHER", "UNCERTAIN")
MODELS = ("gpt-4o-mini", "gpt-4o-mini-2024-07-18")
MIN_CELL = 20
MIN_TOTAL = 100
MAX_TOTAL = 100000000
SYSTEM = (
    "Describe the subject-matter relevance of the entire anonymous aggregate "
    "research histogram. Do not assess people, wrongdoing, or investigative "
    "significance. The labels describe topics, not conduct or risk. "
    "Return only the overall relevance label and whether the topic mix is "
    "clear or uncertain. Do not classify individual bins or recommend actions."
)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def validated_counts(counts):
    if not isinstance(counts, dict) or not counts or set(counts) - set(TOPICS):
        raise ValueError("Only predefined anonymous aggregate topic counts accepted")
    if any(type(n) is not int or not MIN_CELL <= n <= MAX_TOTAL for n in counts.values()):
        raise ValueError("Every supplied aggregate cell must contain at least 20 observations")
    total = sum(counts.values())
    if not MIN_TOTAL <= total <= MAX_TOTAL:
        raise ValueError("Aggregate total outside permitted range")
    return {key: counts[key] for key in TOPICS if key in counts}


def build_request(counts, model):
    if model not in MODELS:
        raise ValueError("Unsupported research model")
    counts = validated_counts(counts)
    # Send coarse proportions rather than raw frequencies. No time, location,
    # source or identity fields are transmitted.
    total = sum(counts.values())
    mix = {k: round(100 * n / total) for k, n in counts.items()}
    properties = {
        "overall_relevance": {"type": "string", "enum": list(LABELS)},
        "topic_mix": {"type": "string", "enum": ["CLEAR", "UNCERTAIN"]},
    }
    return {
        "model": model, "temperature": 0, "max_tokens": 100,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": json.dumps({"rounded_topic_percentages": mix})},
        ],
        "response_format": {"type": "json_schema", "json_schema": {
            "name": "anonymous_aggregate_research",
            "strict": True,
            "schema": {"type": "object", "properties": properties,
                       "required": list(properties), "additionalProperties": False},
        }},
    }


def preview(counts, model=MODELS[0]):
    build_request(counts, model)
    return {"status": "PREVIEW_ONLY", "model": model, "provider_requests": 0,
            "output_scope": "WHOLE_ANONYMOUS_RESEARCH_AGGREGATE"}


def _send(request, key):
    import httpx
    with httpx.Client(timeout=httpx.Timeout(45, connect=8), follow_redirects=False,
                      transport=httpx.HTTPTransport(retries=0)) as client:
        response = client.post("https://api.openai.com/v1/chat/completions",
                               headers={"Authorization": "Bearer " + key}, json=request)
        response.raise_for_status()
        return response.json()


def parse_response(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get("choices"), list) or len(raw["choices"]) != 1:
        raise ValueError("Invalid research response")
    choice = raw["choices"][0]
    if not isinstance(choice, dict) or choice.get("finish_reason") != "stop":
        raise ValueError("Incomplete research response")
    message = choice.get("message")
    if not isinstance(message, dict) or message.get("refusal"):
        raise ValueError("Research response unavailable")
    content = message.get("content")
    if not isinstance(content, str) or len(content) > 1000:
        raise ValueError("Invalid research output")
    data = json.loads(content, object_pairs_hook=_unique)
    if not isinstance(data, dict) or set(data) != {"overall_relevance", "topic_mix"}:
        raise ValueError("Invalid research result shape")
    if data["overall_relevance"] not in LABELS or data["topic_mix"] not in ("CLEAR", "UNCERTAIN"):
        raise ValueError("Invalid research result values")
    return data


def run_paid(counts, *, model=MODELS[0], confirm=False, anonymous_research=False, sender=None):
    request = build_request(counts, model)
    if confirm is not True or anonymous_research is not True:
        raise PermissionError("Explicit paid request and anonymous research confirmation required")
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        raise PermissionError("Provider key not configured")
    raw = (sender or _send)(request, key)
    result = parse_response(raw)
    return {"status": "AGGREGATE_RESEARCH_RESULT", "provider_requests": 1,
            "scope": "WHOLE_ANONYMOUS_RESEARCH_AGGREGATE", "result": result,
            "token_usage": usage_summary(raw.get("usage"))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("histogram", type=Path, help="Private JSON file of predefined aggregate topic counts")
    parser.add_argument("--model", choices=MODELS, default=MODELS[0])
    parser.add_argument("--confirm-paid", action="store_true")
    parser.add_argument("--confirm-anonymous-non-investigative-research", action="store_true")
    args = parser.parse_args(argv)
    with args.histogram.open("rb") as f:
        payload = f.read(4097)
    if len(payload) > 4096:
        raise ValueError("Input exceeds aggregate histogram size limit")
    counts = json.loads(payload, object_pairs_hook=_unique)
    if args.confirm_paid:
        result = run_paid(counts, model=args.model, confirm=True,
                          anonymous_research=args.confirm_anonymous_non_investigative_research)
    else:
        result = preview(counts, args.model)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
