"""Resolve deployment AI provider settings defensively.

A secret that still holds a placeholder must never take the assessment pipeline
down. An unusable base URL or model id falls back to the documented default so
the pipeline keeps working, while a real configured value always wins.
"""
import os

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_SEED = 7
# Smallest completion ceiling among the supported chat models, so one layer
# never fails on a model that cannot accept a larger cap.
DEFAULT_MAX_OUTPUT_TOKENS = 16000
_KNOWN_PREFIXES = ("gpt", "o1", "o3", "o4", "chatgpt", "text-embedding")


def _clean(value):
    return (value or "").strip()


def base_url(env="OPENAI_BASE_URL"):
    """Usable provider base URL, or the default when the value is a placeholder."""
    raw = _clean(os.getenv(env, ""))
    if not raw:
        return DEFAULT_BASE_URL
    candidate = raw if "://" in raw else "https://" + raw
    host = candidate.split("://", 1)[1].split("/", 1)[0]
    if "." not in host or " " in host or host.startswith("-"):
        return DEFAULT_BASE_URL
    return candidate.rstrip("/")


def model(env="OPENAI_MODEL", default=DEFAULT_MODEL):
    """Usable model id, or the default when the value is a placeholder."""
    raw = _clean(os.getenv(env, ""))
    if not raw or " " in raw or not raw.startswith(_KNOWN_PREFIXES):
        return default
    return raw


def max_output_tokens():
    """Completion-token ceiling that every supported chat model accepts."""
    raw = _clean(os.getenv("BAWASLU_AI_MAX_OUTPUT_TOKENS", ""))
    if raw:
        try:
            return max(1, int(raw))
        except ValueError:
            pass
    return DEFAULT_MAX_OUTPUT_TOKENS


def seed():
    """Fixed sampling seed that bounds run-to-run drift."""
    raw = _clean(os.getenv("BAWASLU_AI_SEED", ""))
    try:
        return int(raw) if raw else DEFAULT_SEED
    except ValueError:
        return DEFAULT_SEED
