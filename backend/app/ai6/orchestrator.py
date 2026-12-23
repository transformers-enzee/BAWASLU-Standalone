"""AI6 research planning and synthesis boundary (not yet registered as an API).

The application must supply server-verified public clearance and an authorized
office scope. Never derive clearance from an untrusted request flag or model
output. Private document/history retrieval is not wired in this milestone.
"""
import re
from app.ai6.research import collect_public

REWRITE = re.compile(
    r"^\s*(?:please\s+)?(?:rewrite|rephrase|translate|shorten|reformat|"
    r"ringkas(?:kan|lah)?|persingkat|terjemahkan|paraphrase)\b", re.I)
CREATIVE = re.compile(
    r"^\s*(?:please\s+)?(?:write|create|buat)\s+(?:a\s+|an\s+)?"
    r"(?:poem|fictional story|pantun|puisi|cerita fiksi)\b", re.I)
FRESH = re.compile(
    r"\b(?:latest|current|today|recent|verify online|search the web|"
    r"terbaru|terkini|hari ini|cek online|cari di web)\b", re.I)
LEADERS = frozenset({"National Administrator", "National Leadership",
                     "Provincial Administrator"})


def plan_research(question, *, public_clearance="UNCLASSIFIED", has_prior=False,
                  allow_web=True):
    """Default to live web for cleared factual questions, not pure rewriting."""
    if not isinstance(question, str) or not question.strip() or len(question) > 3200:
        raise ValueError("Question must contain 1–3200 characters")
    if not allow_web:
        return {"search": False, "reason": "NOT_SELECTED"}
    if public_clearance != "PUBLIC":
        return {"search": False, "reason": "PUBLIC_QUERY_BLOCKED"}
    if not FRESH.search(question) and (
            (has_prior and REWRITE.search(question)) or CREATIVE.search(question)):
        return {"search": False, "reason": "NOT_NEEDED"}
    return {"search": True, "reason": "PUBLIC_RESEARCH_DEFAULT"}


def respond(question, *, as_of, key, model, base, public_clearance="UNCLASSIFIED",
            allow_web=True, has_prior=False, history=(), scope=None,
            action_mode=None, researcher=None, synthesizer=None):
    """Run one isolated research/answer turn; no writes or external actions.

    History is server-authorized synthesis context only, never a public query.
    Until private retrieval is connected this service is public-evidence-only.
    """
    plan = plan_research(question, public_clearance=public_clearance,
                         has_prior=has_prior, allow_web=allow_web)
    question = question.strip()
    scope = scope or {}
    if action_mode not in (None, "OPERATIONAL", "MANAGEMENT"):
        raise ValueError("Invalid action mode")
    if action_mode == "MANAGEMENT" and scope.get("role") not in LEADERS:
        raise PermissionError("Management requires an authorized leadership role")
    if plan["search"]:
        research = (researcher or collect_public)(
            question, as_of=as_of, key=key, model=model, base=base)
    else:
        research = {"status": plan["reason"], "sources": [], "read_count": 0}
    # Only this boundary's eligible public evidence reaches synthesis.
    sources = [s for s in research.get("sources", []) if isinstance(s, dict)
               and isinstance(s.get("id"), str) and s["id"]
               and str(s.get("type", "")).startswith("PUBLIC_")
               and s.get("read_status") == "READ" and not s.get("duplicate_of")
               and isinstance(s.get("excerpt"), str) and s["excerpt"].strip()]
    # The provider packet is bounded to the same maximum as the AI5 model.
    sources = list({s["id"]: s for s in reversed(sources)}.values())[::-1][:34]
    cfg = {"question": question, "today": as_of,
           "mode": "BAWASLU_ACTION" if action_mode else "GENERAL_RESEARCH",
           "action_mode": action_mode or "OPERATIONAL", "source_mode": "WEB_ONLY",
           "recent": bool(FRESH.search(question)),
           "research_dimensions": research.get("dimensions", []),
           "research_coverage": research.get("coverage", []),
           "comparative_coverage": research.get("comparative_coverage"),
           "evidence_intent": research.get("evidence_intent", "GENERAL"),
           "ai6_qa04_retrieval": {
               "primary_pdf": research.get("ai6_direct_primary_pdf_read",
                                           "NOT_CHECKED"),
               "national_pemilu_case": research.get(
                   "ai6_direct_pemilu_case_read", "NOT_CHECKED"),
               "priority_national_case_id": research.get(
                   "ai6_priority_pemilu_case_id", ""),
               "case_read_probes": list(
                   research.get("ai6_pemilu_case_probes") or [])[:2],
           }}
    if public_clearance != "PUBLIC":
        # No external synthesis call either until the data is cleared.
        answer, status = None, "PRIVATE_CONTEXT_NOT_SUPPORTED"
    elif research["status"] in ("PUBLIC_QUERY_BLOCKED", "INVALID_PUBLIC_QUERY"):
        answer, status = None, "PUBLIC_QUERY_BLOCKED"
    elif cfg["recent"] and not sources:
        answer, status = None, "CURRENT_EVIDENCE_UNAVAILABLE"
    else:
        # No private history is accepted by this public-only milestone.
        # Authorized history adapters will be implemented separately.
        if history:
            answer, status = None, "HISTORY_INTEGRATION_PENDING"
        else:
            if synthesizer is None:
                from app.ai6.reasoning import synthesize
                synthesizer = synthesize
            answer, status = synthesizer(cfg, sources, research["status"],
                                         scope, key, model, base)
    return {"assistant": "AI-6", "answer": answer, "synthesis_status": status,
            "research_status": research["status"], "research_plan": plan,
            "read_public_count": len(sources),
            "ai6_qa04_retrieval": cfg.get("ai6_qa04_retrieval", {}),
            "sources": [{k: row.get(k) for k in ("id", "title", "type", "url",
                         "resolved_url", "published_at", "consulted_at", "read_status")}
                        for row in sources],
            "knowledge_status": "NOT_CONNECTED", "internal_status": "NOT_CONNECTED",
            "actions_executed": False}
