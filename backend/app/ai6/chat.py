"""AI-6 free-text chat: AI-5 answer engine, isolated public-only history.

No AI-5/DANIA state or persistence writes and no internal data retrieval.
"""
import logging
import os
import secrets
from datetime import datetime, timezone
from time import monotonic

from fastapi import HTTPException

from app.ai5 import engine as ai5_engine, web as ai5_web
from app.ai5.api import needs_tools
from app.ai4.core import profile_context
from app.unified_ai.contract import safe_for_public
from . import context as followup, history, reasoning, research, verification
from . import evidence_guidance, qa04_full_process, followup_quality, performance

LOG = logging.getLogger(__name__)


def answer_quality_status(synthesis_status, verification_state, read_count):
    """Additive API-only answer assessment; protocol success != QA pass.

    Never expose source passages, prompts, private chat or credentials.
    """
    details = verification_state if isinstance(verification_state, dict) else {}
    status = str(details.get("status") or "NOT_RUN")
    coverage = str(details.get("ai5_scope_review")
                   or details.get("recovery_scope_review") or "NOT_RUN")
    if synthesis_status != "COMPLETE":
        level = "GENERATION_INCOMPLETE"
    elif status == "MODEL_REVIEW_NO_ISSUES":
        level = ("VERIFIED_COMPLETE" if coverage == "COVERED" else
                 "VERIFIED_COVERAGE_UNASSESSED" if coverage in ("NOT_RUN", "UNAVAILABLE")
                 else "VERIFIED_PARTIAL")
    elif status == "PARTIAL_SOURCED_ANSWER":
        level = "VERIFIED_PARTIAL"
    elif status in ("QUESTION_SCOPE_MISMATCH", "RECOVERY_SCOPE_MISMATCH",
                    "EVIDENCE_LIMITED"):
        level = "EVIDENCE_LIMITED"
    elif status in ("SOURCE_BOUNDED_OFFICIAL",
                    "SOURCE_BOUNDED_PRIMARY_UNAUDITED",
                    "SOURCE_BOUNDED_PARTIAL_UNAUDITED",
                    "DIRECT_READ_EXCERPTS_UNAUDITED"):
        level = "SOURCE_BOUNDED_UNAUDITED"
    else:
        level = "NOT_INDEPENDENTLY_VERIFIED"
    reason = str(details.get("initial_audit_status")
                 or details.get("original_audit_failure")
                 or details.get("reason") or status)
    return {"status": level,
            "generation_completed": synthesis_status == "COMPLETE",
            "claim_verification": status,
            "claim_failure_category": verification.failure_category(reason),
            "coverage_review": coverage,
            "read_public_pages": int(read_count),
            "independently_verified": level.startswith("VERIFIED_")}


def _recover_initial_evidence(cfg, answer, status, sources, public_query,
                              web_status, scope, key, model, base,
                              authorized_history, *, researcher=None,
                              synthesizer=None):
    """One bounded in-request research recovery after a genuine audit fallback.

    A second USER submission must not be the only way to obtain missing READ
    public evidence. Never retry a reviewer outage, a verified answer, a
    specialist-law path, or an empty/private source packet. No model draft
    or earlier chat text is sent to public search. New claims undergo the
    exact same independent audit when synthesized the second time.
    """
    evidence = cfg.get("source_verification") or {}
    decision = str(evidence.get("status") or "")
    diagnostic = {"attempted": False, "reason": "NOT_REQUIRED",
                  "added_read_sources": 0, "verified_after_retry": False}
    cfg["first_attempt_recovery"] = diagnostic
    # Live Phase 4.1 QA exposed a missed recovery branch: an independently
    # REJECTED draft with two uncovered user obligations was replaced by
    # SOURCE_BOUNDED_PARTIAL_UNAUDITED. That status was absent from the retry
    # gate, so the user had to submit the SAME question twice.
    incomplete_bounded = (
        decision == "SOURCE_BOUNDED_PARTIAL_UNAUDITED"
        and evidence.get("recovery_scope_review") == "GAPS_FOUND"
        and type(evidence.get("remaining_scope_count")) is int
        and evidence["remaining_scope_count"] > 0
        and evidence.get("reason") in ("UNSUPPORTED_CLAIMS",
                                      "UNCITED_SPECIFIC_CLAIMS",
                                      "NO_CITED_CLAIMS",
                                      "INVALID_CITATION_REFERENCE",
                                      "AUDIT_LIMIT_EXCEEDED"))
    recoverable = (decision in ("EVIDENCE_LIMITED",
                                "RECOVERY_SCOPE_MISMATCH",
                                "DIRECT_READ_EXCERPTS_UNAUDITED")
                   or incomplete_bounded)
    if (status != "COMPLETE" or not isinstance(answer, dict)
            or not sources or len(sources) >= 34 or not key
            or not isinstance(public_query, str)
            or cfg.get("qa04_plenary_comparison")
            or qa04_full_process.wants_full_report_process(cfg.get("question"))
            or not recoverable):
        return answer, status, sources
    if (evidence.get("initial_audit_status") == "AUDIT_UNAVAILABLE"
            or evidence.get("post_correction_audit_status") == "AUDIT_UNAVAILABLE"
            or evidence.get("reason") == "AUDIT_UNAVAILABLE"):
        diagnostic["reason"] = "REVIEWER_UNAVAILABLE_NO_RESEARCH_RETRY"
        return answer, status, sources
    # Never restart the entire WWW + answer + audit sequence once a request
    # is near its deadline. Preserve the previously bounded safe answer.
    if performance.active() and not performance.has_time(75):
        diagnostic["reason"] = "SKIPPED_LATENCY_BUDGET"
        return answer, status, sources
    # Find public evidence for each requested facet, rather than repeating a
    # generic search that tends to retrieve the same high-ranked pages. The
    # labels below come from fixed question patterns, NEVER prior model text.
    requested = evidence_guidance.requested_part_evidence(
        cfg["question"], sources,
        selection_followup=bool(cfg.get("ai6_selection_followup")))
    facet_labels = [str(row["requested_part"]).replace("_", " ")
                    for row in requested if isinstance(row, dict)
                    and row.get("requested_part")][:6]
    facets = ", ".join(facet_labels) or "all separately requested details"
    institutional = any(word in public_query.lower() for word in (
        "bawaslu", "panwaslu", "perbawaslu"))
    source_priority = (
        "Prioritize RELEVANT BAWASLU primary publications for BAWASLU "
        "claims, but search the wider public WWW too: KPU, Indonesian "
        "missions abroad, independent credible news and other public "
        "sources for additional documented facts. Never require every "
        "claim to cite BAWASLU. "
        if institutional else
        "Prefer directly relevant primary material where available "
        "and independently credible public WWW sources for corroboration. ")
    # The original question and fixed public instructions are the only WWW
    # inputs. Neither rejected drafts nor private prior chat are searched.
    supplemental_query = (
        public_query[:2220] + " Find independently readable evidence for "
        + facets + ". " + source_priority
        + "Use exact original passages, identify named entities/dates, "
        + "distinguish historical events from current facts when relevant; "
        + "do not use URL titles or snippets alone as proof.")
    if not safe_for_public(supplemental_query):
        diagnostic["reason"] = "PUBLIC_QUERY_BLOCKED"
        return answer, status, sources
    diagnostic.update(attempted=True, reason="NO_NEW_READ_SOURCES")
    try:
        extra = (researcher or research.collect_public)(
            supplemental_query, as_of=cfg["today"], key=key,
            model=model, base=base)
    except Exception:
        diagnostic["reason"] = "SUPPLEMENTAL_RESEARCH_UNAVAILABLE"
        return answer, status, sources
    if not isinstance(extra, dict):
        return answer, status, sources
    combined = followup.append_supplemental_public_sources(
        sources, extra.get("sources") or [])
    count = len(combined) - len(sources)
    diagnostic["added_read_sources"] = count
    # A rejected draft can miss already READ evidence even without new URLs.
    # Permit one evidence-FIRST rewrite of the existing public packet if the
    # scope reviewer explicitly found omissions. Never loop unboundedly.
    existing_read_support = (
        decision in ("EVIDENCE_LIMITED", "RECOVERY_SCOPE_MISMATCH")
        and len(sources) >= 2
        and any(
            isinstance(part, dict)
            and part.get("evidence_status") == "READ_PASSAGE_FOUND"
            for part in requested)
    )
    if not count and not (incomplete_bounded or existing_read_support):
        return answer, status, sources
    if not count:
        diagnostic["reason"] = "RETRY_EXISTING_READ_EVIDENCE"
    # The first failed response is never fed back as an authority.
    initial_state = cfg.get("source_verification")
    previous_revision = cfg.get("answer_revision")
    cfg["source_verification"] = {}
    cfg["answer_revision"] = (
        "Produce an evidence-first complete answer for every requested "
        "part. Give concrete names and dates only when supported by the "
        "actual READ public passages and cite the supporting original "
        "source ID at the end of each material assertion. Use relevant "
        "official evidence first and other trustworthy public WWW reports "
        "when relevant. State a specific gap only if its facts are truly "
        "unsupported. Previous failed drafts are not source evidence.")
    try:
        candidate, candidate_status = (synthesizer or reasoning.synthesize)(
            cfg, combined, web_status, scope, key, model, base,
            history=authorized_history)
    except Exception:
        cfg["source_verification"] = initial_state
        diagnostic["reason"] = "REGENERATION_UNAVAILABLE"
        return answer, status, sources
    finally:
        if previous_revision is None:
            cfg.pop("answer_revision", None)
        else:
            cfg["answer_revision"] = previous_revision
    if candidate_status != "COMPLETE" or not isinstance(candidate, dict):
        cfg["source_verification"] = initial_state
        diagnostic["reason"] = "REGENERATION_INCOMPLETE"
        return answer, status, sources
    second_verification = cfg.get("source_verification") or {}
    verified = second_verification.get("status") in (
        "MODEL_REVIEW_NO_ISSUES", "PARTIAL_SOURCED_ANSWER")
    earlier_missing = evidence.get("remaining_scope_count") or 0
    remaining = second_verification.get("remaining_scope_parts") or []
    improved_coverage = (
        second_verification.get("ai5_scope_review") != "GAPS_FOUND"
        or (earlier_missing > 0 and isinstance(remaining, list)
            and 0 < len(remaining) < earlier_missing))
    diagnostic["verified_after_retry"] = bool(verified)
    if not verified or (incomplete_bounded and not improved_coverage):
        # Never exchange a limited, honest answer for a still-unsupported
        # response or another equally incomplete one merely to hide fallback.
        cfg["source_verification"] = initial_state
        diagnostic["reason"] = (
            "REGENERATION_NOT_INDEPENDENTLY_VERIFIED" if not verified
            else "NO_COVERAGE_IMPROVEMENT")
        return answer, status, sources
    diagnostic["reason"] = "VERIFIED_RECOVERY"
    return candidate, candidate_status, combined


def run(body, db, user, grant, *, researcher=None, synthesizer=None):
    started = monotonic()
    if not isinstance(body, dict):
        raise HTTPException(422, "AI-6 request must be an object")
    if body.get("sourceMode", "WEB_ONLY") != "WEB_ONLY":
        raise HTTPException(422, "AI-6 currently supports public WWW research only")
    cfg = ai5_engine.validate({**body, "sourceMode": "WEB_ONLY"}, grant)
    if not safe_for_public(cfg["question"]):
        raise HTTPException(422, "This AI-6 preview accepts public research questions only")
    cid = history.conversation_id(body.get("conversationId"))
    rid = history.conversation_id(body.get("requestId"))
    prior = history.current_turns(db, user, grant, cid)
    for turn in prior:
        if turn.get("request_id") == rid:
            if (turn.get("question") != cfg["question"] or
                    turn.get("mode") != cfg["mode"] or
                    turn.get("action_mode") != cfg["action_mode"]):
                raise HTTPException(409, "Request ID was already used for a different question or mode")
            saved = history._by_conversation(db, user, cid)
            return history._reply(turn, cid, saved.id if saved else None)

    # The prior context is retrieved from an owner- and grant-checked AI-6 table.
    # Client-supplied conversation history is ignored, never trusted.
    cfg["source_mode"] = "WEB_ONLY"
    # Production AI6 uses the pinned AI5 brain replica. Historical AI6
    # reasoning remains available for isolated comparison/regression tests,
    # not as an automatic model fallback or an unapproved behavior change.
    cfg["brain_profile"] = "AI5_REPLICA_V1"
    # AI5's generic recency heuristic flags every 2022 reference as recent.
    # For an explicitly historical Perbawaslu 7/2022 comparison, this
    # accidentally prevents owner-authorized READ source continuity.
    # Keep genuine current-law and current-event questions recent.
    stable_law = followup.is_stable_plenary_law_followup(cfg["question"])
    if stable_law:
        cfg["recent"] = False
    # Evaluate freshness BEFORE old READ sources may be appended. Previously
    # stale history could enter synthesis before the recency gate ran.
    fresh_request = bool(
        cfg["recent"] or (not stable_law
                          and ai5_web.needs_recent(cfg["question"])))
    cfg["evidence_intent"] = ai5_web.evidence_intent(cfg["question"])
    previous = prior[-1] if prior else None
    public_query, antecedent = followup.research_query(cfg["question"], prior)
    # Selection/comparison follow-ups must resolve the previous owner-checked
    # public answer's actual candidates, not merely its generic topic.
    # Earlier assistant text is a discourse cue, NEVER source evidence or
    # a WWW search-query ingredient.
    selection_followup = bool(
        antecedent is not None
        and followup_quality.decision_request(cfg["question"]))
    cfg["ai6_selection_followup"] = selection_followup
    if selection_followup:
        cfg["followup_reference_not_evidence"] = (
            followup_quality.reference_context(antecedent))
        cfg["followup_referent_names"] = (
            followup_quality.referent_names(antecedent))
    attached = []  # Intentionally no private attachments or SmartRadar records.
    # Explicit Pemilu plenary follow-ups require fresh primary legal text
    # even when AI5's generic follow-up heuristic would skip WWW research.
    # Only the AI6 public-only path changes; no AI5 routing is modified.
    search = (needs_tools(cfg, previous, attached)
              or followup.is_plenary_followup(cfg["question"]))
    key = os.getenv("OPENAI_API_KEY", "").strip()
    model = (os.getenv("OPENAI_AI6_MODEL") or os.getenv("OPENAI_AI5_MODEL")
             or os.getenv("OPENAI_MODEL") or "gpt-4.1-mini").strip()
    base = (os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").strip()
    research_started = monotonic()
    if search:
        public = (researcher or research.collect_public)(
            public_query, as_of=cfg["today"], key=key, model=model, base=base)
    else:
        # No-search follow-ups may reuse only the immediate, owner-authorized
        # and topic-matched PUBLIC READ antecedent. Never supply unrelated
        # or stale previous-turn evidence to a new/current question.
        old_sources = ((antecedent or {}).get("sources", [])
                       if not fresh_request else [])
        public = {"status": "PRIOR_READ_SNAPSHOT" if old_sources else "NOT_NEEDED",
                  "sources": old_sources, "read_count": len(old_sources)}
    research_ms = int((monotonic() - research_started) * 1000)
    sources = [s for s in public.get("sources", []) if isinstance(s, dict)
               and str(s.get("type", "")).startswith("PUBLIC_")
               and s.get("read_status") == "READ" and s.get("excerpt")]
    # Explicit historical-vs-current follow-ups need both evidence periods.
    # Prior READ material supports only historic events, never present status.
    historical_context = bool(
        fresh_request and not followup.is_plenary_followup(cfg["question"])
        and followup.needs_historical_read_context(
            cfg["question"], antecedent))
    # A selection follow-up should retain actual READ articles cited by the
    # preceding answer, not only whichever six articles happened to be first
    # in an older search response. Reserve a small source budget for those
    # earlier citations without displacing normal independent new questions.
    # New/current-fact requests do not revive stale old evidence.
    selection_reuse = selection_followup and not fresh_request
    previous_public = (
        followup_quality.prioritized_prior_sources(antecedent)
        if selection_reuse else antecedent)
    sources = followup.append_prior_public_sources(
        sources[:26 if selection_reuse else 34],
        previous_public if (not fresh_request or historical_context) else None,
        max_old=8 if selection_reuse else 6,
        historical_only=historical_context,
        remap_collisions=historical_context or selection_reuse)
    cfg["research_dimensions"] = public.get("dimensions", [])
    cfg["research_coverage"] = public.get("coverage", [])
    cfg["comparative_coverage"] = public.get("comparative_coverage")
    cfg["country_coverage"] = public.get("country_coverage", {})
    cfg["legal_evidence"] = public.get("legal_evidence", {})
    # Public-only, non-sensitive QA diagnostics for the actual AI6 /chat
    # endpoint. These are observable source-read outcomes, NOT proof of
    # citation support or a substitute for claim-level source auditing.
    qa04_retrieval = {
        "primary_pdf": public.get("ai6_direct_primary_pdf_read", "NOT_CHECKED"),
        "primary_pdf_source_url": next(
            (str(s.get("resolved_url") or s.get("url") or "")
             for s in sources
             if s.get("document_type") == "PDF_VERIFIED_SELECTED_ARTICLE_PAGES"
             and s.get("read_status") == "READ"), ""),
        "later_plenary_pdf": public.get(
            "ai6_direct_later_plenary_pdf_read", "NOT_CHECKED"),
        "later_plenary_pdf_source_url": next(
            (str(s.get("resolved_url") or s.get("url") or "")
             for s in sources
             if s.get("document_type") == "PDF_VERIFIED_PLENARY_ARTICLE_PAGES"
             and s.get("read_status") == "READ"), ""),
        "national_pemilu_case": public.get(
            "ai6_direct_pemilu_case_read", "NOT_CHECKED"),
        "national_case_source_id": public.get(
            "ai6_priority_pemilu_case_id", ""),
        "case_read_probes": list(public.get("ai6_pemilu_case_probes") or [])[:2],
    }
    cfg["qa04_plenary_comparison"] = followup.is_plenary_followup(
        cfg["question"])
    if cfg["qa04_plenary_comparison"]:
        # The 21-page source count seen in staging only establishes generic
        # WWW retrieval. It does NOT establish that both exact enacted-law
        # groups required by QA04B were read. Include machine-readable
        # evidence provenance in the *actual* authenticated chat response.
        from .plenary_recovery import (
            verified_early_source, verified_later_source,
        )
        qa04_retrieval["plenary_source_groups"] = {
            "early": "VERIFIED_READ" if verified_early_source(sources)
            else "NOT_VERIFIED",
            "later": "VERIFIED_READ" if verified_later_source(sources)
            else "NOT_VERIFIED",
        }
        qa04_retrieval["source_pair_ready"] = all(
            status == "VERIFIED_READ"
            for status in qa04_retrieval["plenary_source_groups"].values())
    cfg["ai6_qa04_retrieval"] = qa04_retrieval
    # A no-search answer using previously READ public passages is still a
    # factual synthesis. It needs the same independent source-content audit
    # as a fresh WWW answer; search activity is not evidence quality.
    cfg["source_support_audit_required"] = synthesizer is None and bool(sources)
    # Mirror AI5's read-only multi-part completeness review even when the
    # current turn reuses owner-authorized READ evidence without new WWW.
    # Injected offline synthesizers and no-source turns remain excluded;
    # protected QA04/QA04B legal flows are gated inside the replica.
    cfg["ai6_ai5_scope_review"] = bool(
        synthesizer is None and sources)
    cfg["recent"] = fresh_request
    synthesis_started = monotonic()
    status = "CURRENT_EVIDENCE_UNAVAILABLE" if cfg["recent"] and not sources else ""
    answer = None
    if not status:
        answer, status = (synthesizer or reasoning.synthesize)(
            cfg, sources, public.get("status", "NO_READABLE_PAGES"),
            profile_context(grant) if cfg["mode"] == "BAWASLU_ACTION" else {},
            key, model, base, history=history.context(prior))
    synthesis_ms = int((monotonic() - synthesis_started) * 1000)
    recovery_started = monotonic()
    if search and status == "COMPLETE" and isinstance(answer, dict):
        answer, status, sources = _recover_initial_evidence(
            cfg, answer, status, sources, public_query,
            public.get("status", "NO_READABLE_PAGES"),
            profile_context(grant) if cfg["mode"] == "BAWASLU_ACTION" else {},
            key, model, base, history.context(prior),
            researcher=researcher, synthesizer=synthesizer)
    recovery_ms = int((monotonic() - recovery_started) * 1000)
    response = {"assistant": "AI-6", "conversation_id": cid, "request_id": rid,
                "mode": cfg["mode"], "action_mode": cfg["action_mode"],
                "source_mode": "WEB_ONLY", "answer": answer,
                "research_status": public.get("status"), "synthesis_status": status,
                "latency_diagnostics": {
                    "research_ms": research_ms,
                    "generation_and_audit_ms": synthesis_ms,
                    "additional_recovery_ms": recovery_ms,
                    "total_before_save_ms": int((monotonic() - started) * 1000),
                },
                "sources": [{k: v for k, v in s.items() if k != "excerpt"} for s in sources],
                "country_coverage": cfg.get("country_coverage", {}),
                "legal_evidence": cfg.get("legal_evidence", {}),
                "ai6_qa04_retrieval": qa04_retrieval,
                "first_attempt_recovery": cfg.get("first_attempt_recovery",
                    {"attempted": False, "reason": "NOT_REQUIRED"}),
                "source_verification": cfg.get("source_verification", {
                    "status": "NOT_RUN"}),
                # Expose bounded decision-path statuses for live QA. Without
                # these, a generic fallback conceals whether actual READ
                # passages were found, explanatory recovery ran, or the
                # independent reviewer failed. No drafts, prompts, source
                # passages, private history, URLs or credentials are exposed.
                "answer_recovery_diagnostics": {
                    "read_facets_found": min(
                        8, int((cfg.get("general_recovery_evidence") or {})
                               .get("requested_read_facets") or 0)),
                    "focused_read_passages": min(
                        7, int((cfg.get("general_recovery_evidence") or {})
                               .get("focused_read_passages") or 0)),
                    "multi_part_recovery_eligible": bool(
                        (cfg.get("general_recovery_evidence") or {})
                        .get("multi_part_read_recovery")),
                    "explanatory_attempted": bool(
                        (cfg.get("explanatory_recovery") or {})
                        .get("attempted")),
                    "explanatory_generation_status": str(
                        (cfg.get("explanatory_recovery") or {})
                        .get("generation_status") or "NOT_RUN")[:64],
                    "explanatory_audit_status": str(
                        (cfg.get("explanatory_recovery") or {})
                        .get("audit_status") or "NOT_RUN")[:64],
                    "evidence_rebuild_attempted": bool(
                        (cfg.get("evidence_rebuild_diagnostics") or {})
                        .get("attempted")),
                    "evidence_rebuild_audit_status": str(
                        (cfg.get("evidence_rebuild_diagnostics") or {})
                        .get("audit_status") or "NOT_RUN")[:64],
                },
                "answer_quality": answer_quality_status(
                    status, cfg.get("source_verification"), len(sources)),
                "followup_quality": {
                    "selection_followup": selection_followup,
                    "requested_parts": (
                        followup_quality.requested_obligations(cfg["question"])
                        if selection_followup else []),
                    "missing_parts": (
                        followup_quality.missing_obligations(
                            cfg["question"], answer,
                            referents=cfg.get("followup_referent_names") or ())
                        if selection_followup and isinstance(answer, dict)
                        else []),
                    "previous_read_sources_reused": bool(selection_reuse),
                },
                "actions_executed": False, "save_status": "NOT_SAVED"}
    if status != "COMPLETE" or not isinstance(answer, dict):
        return response
    record = {"turn_id": secrets.token_hex(16), "request_id": rid,
              "question": cfg["question"], "mode": cfg["mode"],
              "action_mode": cfg["action_mode"], "answer": answer,
              "research_status": public.get("status"), "sources": sources,
              "created_at": datetime.now(timezone.utc).isoformat()}
    try:
        saved = history.append(db, user, grant, cid, record)
        response.update(turn_id=record["turn_id"], save_status=saved["status"],
                        saved_chat_id=saved["saved_chat_id"])
    except HTTPException as exc:
        # History capacity must not turn a completed, researched answer into
        # HTTP 409/413. Keep the answer visible, with an explicit UNSAVED
        # status; do not delete or silently rotate private saved chats.
        # Permission/access errors and unrelated conflicts still fail closed.
        capacity = (
            exc.status_code in (409, 413)
            and str(exc.detail).startswith((
                "AI-6 saved-chat limit reached;",
                "AI-6 conversation reached 50 answers;",
                "AI-6 conversation is too large;",
            ))
        )
        if not capacity:
            raise
        db.rollback()
        response.update(
            turn_id=record["turn_id"], saved_chat_id=None,
            save_status="HISTORY_FULL",
            save_error=(
                "AI-6 answered your question, but the conversation was not saved "
                "because saved history is full. You may ask another independent "
                "question. For follow-ups requiring earlier context, open an "
                "existing saved chat with space, or delete an old saved chat. "
                "Unsaved turns are not available as server-side context."
            ),
        )
        return response
    except Exception:
        db.rollback()
        LOG.exception("AI6_AUTO_SAVE_FAILED")
        response.update(turn_id=record["turn_id"], save_status="COULD_NOT_SAVE",
                        save_error="Chat could not be saved. Copy your response before leaving.")
    return response
