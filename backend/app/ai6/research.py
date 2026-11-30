"""AI6 public research boundary, reusing the AI5 read-only WWW engine."""
from typing import Callable, Optional


def collect_public(
    public_query: Optional[str], *, as_of: str, key: str, model: str, base: str,
    enabled: bool = True, private_context: bool = False,
    provider: Optional[Callable] = None, public_guard: Optional[Callable] = None,
) -> dict:
    """Accept only a separately selected public query, never conversation history.

    The caller must classify the query and set private_context before invoking
    this boundary. The legacy lexical guard is an extra check, not a DLP system.
    Source discovery leads are not eligible evidence unless actually read.
    """
    def unavailable(status):
        return {"status": status, "sources": [], "read_count": 0,
                "as_of": None, "attempts": [], "dimensions": [], "coverage": []}

    if not enabled:
        return unavailable("NOT_SELECTED")
    if private_context:
        return unavailable("PUBLIC_QUERY_BLOCKED")
    if public_query is None:
        return unavailable("PUBLIC_QUERY_NOT_PROVIDED")
    if not isinstance(public_query, str) or not public_query.strip() or len(public_query) > 3200:
        return unavailable("INVALID_PUBLIC_QUERY")
    query = public_query.strip()
    if public_guard is None:
        from app.unified_ai.contract import safe_for_public
        public_guard = safe_for_public
    if not public_guard(query):
        return unavailable("PUBLIC_QUERY_BLOCKED")
    if not key:
        return unavailable("SEARCH_NOT_CONFIGURED")
    if provider is None:
        from app.ai5.web import research
        provider = research
    try:
        result = provider(query, key, model, base, as_of)
    except Exception:
        # Never expose exceptions that could contain credentials or query text.
        return unavailable("SEARCH_FAILED")
    if not isinstance(result, dict) or not isinstance(result.get("sources"), list):
        return unavailable("INVALID_PROVIDER_RESPONSE")
    eligible = []
    seen = set()
    for row in result["sources"]:
        if not isinstance(row, dict):
            continue
        sid = row.get("id")
        if (not isinstance(sid, str) or not sid or sid in seen
                or not str(row.get("type", "")).startswith("PUBLIC_")
                or row.get("read_status") != "READ"
                or not isinstance(row.get("excerpt"), str)
                or not row["excerpt"].strip()):
            continue
        eligible.append(dict(row))
        seen.add(sid)
    status = result.get("status")
    if eligible:
        status = "READ_SOURCES_AVAILABLE"
    elif not isinstance(status, str) or status == "READ_SOURCES_AVAILABLE":
        status = "NO_READABLE_PAGES"
    return {**result, "status": status, "sources": eligible,
            "read_count": len(eligible)}
