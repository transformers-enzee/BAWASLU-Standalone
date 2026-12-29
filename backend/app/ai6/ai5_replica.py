"""AI6-only AI5 brain replica: stable system prompt + AI5 generation contract.

Retains authenticated AI6 conversation/history and PUBLIC_ READ source boundary.
The AI5 prompt, evidence packet, JSON schema and sanitizer are snapshots in
ai5_brain_snapshot.py. No writes or changes to AI5 or DANIA are allowed.

The bounded source audit is a SAFETY CHECK, not a replacement answer generator.
An audit outage must not erase a substantive, positively SOURCE-BOUNDED legal
answer; neither an unaudited draft nor an inaccessible page is called verified.
"""
import json

import httpx

from . import (
    ai5_brain_snapshot as frozen, legal, plenary_recovery, presentation,
    procedure, recovery, verification, qa04_full_process,
    evidence_guidance, followup_quality, performance,
)
from .language import preferred_language, strongly_mismatched


PROFILE = "AI5_REPLICA_V1"
MAX_REPAIR_ATTEMPTS = 1


def _evidence_packet(cfg, sources):
    """AI5 packet, keeping two independently READ enacted-law passages whole."""
    packet = frozen.model_sources(cfg, sources)
    if cfg.get("qa04_plenary_comparison") and plenary_recovery.verified_pair(sources):
        for item in packet:
            for source in sources:
                if (source.get("id") == item.get("id")
                        and source.get("document_type") in (
                            plenary_recovery.EARLY_TYPE,
                            plenary_recovery.LATE_TYPE)
                        and item.get("eligible")):
                    item["excerpt"] = str(source["excerpt"])[:12500]
                    item["source_role"] = "READ_PRIMARY_LEGAL_PROVISION"
                    break
    verified = qa04_full_process.verified_full_sources(sources)
    if (qa04_full_process.wants_full_report_process(cfg.get("question"))
            and verified):
        # Full enacted primary paragraphs, not an AI-generated law summary:
        # generic passage scoring otherwise hides Pasal 26/47/49.
        from .case_evidence import examples_from_sources
        observed = {c["source_id"] for c in examples_from_sources(sources)}
        source_by_id = {s.get("id"): s for s in sources
                        if isinstance(s, dict)}
        for item in packet:
            row = verified.get(item.get("id"))
            if row is not None and item.get("eligible"):
                item["excerpt"] = str(row["excerpt"])[:17500]
                item["source_role"] = "READ_PRIMARY_LEGAL_PROVISION"
            elif item.get("id") in observed and item.get("eligible"):
                # Keep real case/outcome text when the generic AI5 packet
                # would otherwise truncate it. Never treat a headline as
                # verified and never alter cases for unrelated questions.
                item["excerpt"] = str(
                    source_by_id[item["id"]]["excerpt"])[:6500]
                item["source_role"] = "READ_OFFICIAL_REAL_CASE"
    return packet


_AI6_SAFE_AUTH_ERROR_CODES = {
    "invalid_api_key": "INVALID_API_KEY",
    "ip_not_authorized": "IP_NOT_AUTHORIZED",
    "invalid_organization": "INVALID_ORGANIZATION",
    "organization_not_found": "ORGANIZATION_ACCESS",
    "invalid_project": "INVALID_PROJECT",
    "insufficient_permissions": "PERMISSION_DENIED",
}


def _model_http_failure(reply):
    """Return only allowlisted provider codes; never expose response text.

    A provider 401 is an infrastructure/authentication failure, not failed
    AI5 reasoning or missing evidence. Preserve the historical MODEL_HTTP_401
    status when the provider does not supply a known safe error.code.
    """
    status = int(reply.status_code)
    generic = "MODEL_HTTP_" + str(status)
    if status != 401:
        return generic
    try:
        payload = reply.json()
        detail = payload.get("error") if isinstance(payload, dict) else None
        code = detail.get("code") if isinstance(detail, dict) else None
        suffix = _AI6_SAFE_AUTH_ERROR_CODES.get(code) if isinstance(code, str) else None
        return generic + "_" + suffix if suffix else generic
    except (ValueError, TypeError, AttributeError):
        return generic


def _generate_request(context, key, model, base):
    """Mirror AI5's Responses request, except assistant identity/schema name."""
    request = {
        "model": model,
        "store": False,
        "max_output_tokens": 6500,
        "text": {"format": {
            "type": "json_schema", "name": "ai6_ai5_replica_answer",
            "strict": True, "schema": frozen._schema(),
        }},
        "input": [
            {"role": "system", "content": frozen.SYSTEM},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ],
    }
    timeout = performance.request_timeout(90, reserve=12)
    if timeout < 3:
        return None, "MODEL_TIMEOUT"
    try:
        with httpx.Client(timeout=httpx.Timeout(timeout, connect=min(8, timeout))) as client:
            reply = client.post(
                base.rstrip("/") + "/responses", json=request,
                headers={"Authorization": "Bearer " + key,
                         "Content-Type": "application/json"},
            )
        if reply.status_code >= 400:
            return None, _model_http_failure(reply)
        payload = reply.json()
        if payload.get("status") == "incomplete":
            return None, "MODEL_INCOMPLETE"
        raw = json.loads(frozen._text(payload))
        if not isinstance(raw, dict) or not isinstance(raw.get("body"), str):
            return None, "INVALID_MODEL_REPLY"
        return raw, "COMPLETE"
    except httpx.TimeoutException:
        return None, "MODEL_TIMEOUT"
    except httpx.HTTPError:
        return None, "MODEL_NETWORK_ERROR"
    except (ValueError, KeyError, TypeError, AttributeError):
        return None, "MODEL_INVALID_JSON"


def _verified_plenary_recovery(cfg, sources, language, failure_status,
                               key, model, base):
    """Evidence-locked legal explanation; independently audit when possible."""
    if not cfg.get("qa04_plenary_comparison"):
        return None
    raw = plenary_recovery.source_bounded_comparison(sources, language)
    if not raw or verification.invalid_citation_report(raw):
        return None
    # The passages are READ primary-law excerpts, NOT a fresh model claim.
    # An audit outage is never mislabeled as an independent verification pass.
    if failure_status != "AUDIT_UNAVAILABLE":
        report = verification.review(
            raw, sources, cfg["question"], key, model, base)
        if (report.get("status") == "MODEL_REVIEW_NO_ISSUES"
                and not presentation.plenary_comparison_missing_parts(raw)):
            cfg["source_verification"] = {
                **report, "status": "MODEL_REVIEW_NO_ISSUES",
                "primary_evidence_coverage": "BOTH_VERIFIED_GROUPS",
                "source_bound_primary_recovery": True,
                "independently_model_verified": True,
                "brain_profile": PROFILE,
            }
            return raw
    cfg["source_verification"] = {
        "status": "SOURCE_BOUNDED_PRIMARY_UNAUDITED",
        "reason": failure_status,
        "primary_evidence_coverage": "BOTH_VERIFIED_GROUPS",
        "independently_model_verified": False,
        "brain_profile": PROFILE,
    }
    return raw


def _positive_audit(candidate, cfg, sources, key, model, base):
    if verification.has_invalid_citation_marker(candidate):
        return verification.invalid_citation_report(candidate)
    report = verification.review(
        candidate, sources, cfg["question"], key, model, base)
    if report.get("status") == "MODEL_REVIEW_NO_ISSUES":
        # A positive cited-line audit does not cover uncited concrete facts.
        # Require a correction for uncited figures/provisions before claiming
        # the whole candidate is evidence supported.
        uncited = verification.specific_uncited_claims(candidate)
        if uncited:
            return {**report, "status": "UNCITED_SPECIFIC_CLAIMS",
                    "uncited_claims": uncited[:5]}
        gaps = verification.final_case_outcome_gaps(candidate, sources)
        if gaps:
            return {
                **report, "status": "INCOMPLETE_CASE_OUTCOME",
                "missing_case_outcomes": gaps}
        if (cfg.get("qa04_plenary_comparison")
                and plenary_recovery.verified_pair(sources)):
            missing = presentation.plenary_comparison_missing_parts(candidate)
            if missing:
                return {
                    **report,
                    "status": "INCOMPLETE_PLENARY_COMPARISON",
                    "missing_parts": missing}
        incomplete = qa04_full_process.missing_coverage(
            candidate, sources, cfg["question"])
        if incomplete:
            return {
                **report,
                "status": "INCOMPLETE_QA04_PROCEDURE",
                "missing_parts": incomplete}
    return report




def _ai5_completeness_parity(answer, cfg, context, sources, web_status,
                             key, model, base, language):
    """Run AI5's original multi-part completeness behavior in AI6 only.

    AI5's read-only completeness methods are reused byte-for-byte, without
    modifying or writing any AI5 file/state. A revised AI6 answer must pass
    its OWN claim-to-READ-source audit before replacing a verified draft.
    Source retrieval and protected legal QA04/QA04B remain unchanged.
    """
    if (not cfg.get("ai6_ai5_scope_review")
            or cfg.get("qa04_plenary_comparison")
            or qa04_full_process.wants_full_report_process(cfg["question"])):
        return answer
    # Completeness improvement is optional once the underlying claim-level
    # answer was verified. Preserve that audited answer, not an unverified
    # rewrite, if there is not enough time for another model + audit cycle.
    if performance.active() and not performance.has_time(80):
        details = cfg.setdefault("source_verification", {})
        details["ai5_scope_review"] = "UNAVAILABLE"
        details["ai5_scope_revision"] = "LATENCY_BUDGET_RETAINED_AUDITED_DRAFT"
        return answer
    # Topic-neutral completeness is required for every sourced question.
    # The former broad/dimension heuristic silently bypassed single-topic
    # explanations, examples, analytical questions and short follow-ups.
    # Specialist primary-law requests retain their stricter coverage gate.
    from app.ai5 import engine as ai5_engine
    scope = ai5_engine.review_scope(cfg, answer, key, model, base)
    uncovered = list(scope.get("missing_requests") or [])
    uncovered += ai5_engine.main_answer_evidence_gaps(answer)
    uncovered += ai5_engine.undiscussed_comparative_observations(
        cfg, answer, sources)
    # An independently source-verified answer may still omit the user's
    # actual selection, reasons, strengths or practical use case. Detect
    # only obvious missing obligations for explicit referential follow-ups.
    if cfg.get("ai6_selection_followup"):
        uncovered += [
            "Follow-up requirement: " + label.replace("_", " ")
            for label in followup_quality.missing_obligations(
                cfg["question"], answer,
                referents=cfg.get("followup_referent_names") or ())
        ]
    missing = list(dict.fromkeys(
        x for x in uncovered if isinstance(x, str) and x.strip()))[:8]
    if not missing:
        cfg["source_verification"]["ai5_scope_review"] = scope.get("status")
        if scope.get("status") in ("UNAVAILABLE", "NOT_RUN"):
            # A failed completeness review is not a positive coverage pass.
            # Keep the already claim-audited answer, without fabricating
            # missing parts or calling the response scope-verified.
            cfg["source_verification"]["ai5_scope_revision"] = (
                "COVERAGE_NOT_VERIFIED_RETAINED_AUDITED_DRAFT")
        return answer
    # Exactly one substantive AI5-style completeness revision; no new
    # browsing and no unverified source or user-history promotion.
    revision_context = {
        **context,
        "answer_revision": {
            "unanswered_parts_to_address_or_explicitly_disclose": missing,
            "previous_draft_to_rewrite_in_full_not_cite_as_evidence":
                ai5_engine._answer_text(answer)[:9000],
        },
    }
    revised, status = _generate_request(revision_context, key, model, base)
    if status == "COMPLETE" and not strongly_mismatched(revised, language):
        candidate = presentation.remove_adjacent_exact_duplicate_prose(
            frozen.sanitize(revised, sources, cfg, web_status))
        checked = _positive_audit(candidate, cfg, sources, key, model, base)
        if checked.get("status") == "MODEL_REVIEW_NO_ISSUES":
            again = ai5_engine.review_scope(
                cfg, candidate, key, model, base)
            remaining = list(again.get("missing_requests") or [])
            remaining += ai5_engine.main_answer_evidence_gaps(candidate)
            remaining += ai5_engine.undiscussed_comparative_observations(
                cfg, candidate, sources)
            if cfg.get("ai6_selection_followup"):
                remaining += [
                    "Follow-up requirement: " + label.replace("_", " ")
                    for label in followup_quality.missing_obligations(
                        cfg["question"], candidate,
                        referents=cfg.get("followup_referent_names") or ())
                ]
            remaining = list(dict.fromkeys(
                x for x in remaining if isinstance(x, str) and x.strip()))
            # Do not trade a complete and verified answer for a rewrite
            # with the same or more unaddressed user obligations.
            if len(remaining) < len(missing):
                cfg["source_verification"] = {
                    **checked, "brain_profile": PROFILE,
                    "ai5_scope_review": (
                        "GAPS_FOUND" if remaining and cfg.get(
                            "ai6_selection_followup") else again.get("status")),
                    "ai5_scope_revision": "SUPPORTED_AND_IMPROVED",
                    "remaining_scope_parts": remaining[:5],
                    "independently_model_verified": True,
                }
                return candidate
    # A draft can be perfectly cited yet answer none of the user's actual
    # requests. Do not present it as a valid final answer when an independent
    # scope reviewer explicitly marked EVERY obligation omitted and the
    # revised draft failed. Partial matches continue to retain the most
    # useful previously supported material.
    scope_items = [item for item in (scope.get("items") or [])
                   if isinstance(item, dict)
                   and item.get("status") in ("ANSWERED", "DISCLOSED_GAP", "OMITTED")]
    if scope_items and all(
            item.get("status") == "OMITTED" for item in scope_items):
        cfg["source_verification"] = {
            **cfg["source_verification"], "status": "QUESTION_SCOPE_MISMATCH",
            "brain_profile": PROFILE,
            "ai5_scope_review": scope.get("status"),
            "ai5_scope_revision": "UNRELATED_DRAFT_WITHHELD",
            "independently_model_verified": False,
        }
        return recovery.limited_answer(
            cfg["question"], language, "unverified_sources")
    cfg["source_verification"]["ai5_scope_review"] = (
        "GAPS_FOUND" if cfg.get("ai6_selection_followup")
        and any(x.startswith("Follow-up requirement: ") for x in missing)
        else scope.get("status"))
    cfg["source_verification"]["ai5_scope_revision"] = (
        "RETAINED_VERIFIED_ORIGINAL")
    cfg["source_verification"]["remaining_scope_parts"] = missing[:5]
    # Do not replace factual text with a weaker revision or quotations.
    # State unanswered obligations as requests, not assertions of fact.
    result = dict(answer)
    questions = list(result.get("open_questions") or [])
    for part in missing[:4]:
        item = "Unresolved request: " + part
        if item not in questions:
            questions.append(item)
    result["open_questions"] = questions
    return result



def _recover_explanatory_answer(cfg, sources, context, web_status, language,
                                key, model, base):
    """One final SOURCE-CONSTRAINED synthesis, never a verification bypass.

    A full draft may be rejected because individual cited claims were not
    supported; dropping the entire answer to four source quotes is not a
    satisfactory response when separate READ passages support requested
    parts. Rebuild ONLY from exact topic-relevant READ passages, audit the
    resulting factual claims independently, and keep partial verified prose
    if the reviewer identifies specific removable claims.

    This runs only after existing correction/rebuild attempts fail. It does
    not touch frozen AI5 prompts, retrieval, chat ownership or legal QA04.
    """
    if performance.active() and not performance.has_time(55):
        cfg["explanatory_recovery"] = {
            "attempted": False, "generation_status": "SKIPPED_LATENCY_BUDGET",
        }
        return None
    plan = evidence_guidance.supported_part_packet(
        cfg["question"], sources,
        selection_followup=bool(cfg.get("ai6_selection_followup")))
    supported = [part for part in plan
                 if part["read_support_status"] == "READ_PASSAGE_FOUND"]
    if not supported:
        return None

    # Limit repeated source evidence; no title/URL/snippet is promoted to
    # verified fact. All selected passages originate from READ PUBLIC sources.
    selected = []
    source_ids = set()
    for part in supported[:8]:
        clean = []
        for item in part["read_passages_not_independent_verification"][:3]:
            sid = item["id"]
            excerpt = item["read_excerpt"]
            if sid and excerpt and len(clean) < 2:
                clean.append({"id": sid, "read_excerpt": excerpt[:1100]})
                source_ids.add(sid)
        if clean:
            selected.append({"requested_part": part["requested_part"],
                             "read_passages_not_verified": clean})
    if not selected:
        return None

    # The model cannot cite an unrelated passage just because the wider
    # public research returned that article. Restrict both input and audit
    # to exactly selected authorized source IDs.
    authorized = [
        s for s in sources if isinstance(s, dict)
        and s.get("id") in source_ids
        and evidence_guidance._eligible(s)
    ]
    if not authorized:
        return None

    request = {
        **context,
        "sources": _evidence_packet(cfg, authorized),
        "read_evidence_for_each_requested_part": selected,
        "unsupported_question_parts": [
            part["requested_part"] for part in plan
            if part["read_support_status"] != "READ_PASSAGE_FOUND"
        ],
        "answer_revision": (
            "FINAL EVIDENCE-FIRST EXPLANATION. Compose a substantive answer "
            "to the latest user question, not source quotes and not a list "
            "of verification disclaimers. Cover every supported requested "
            "part with clear headings when appropriate, at least a useful "
            "finding and its HOW/WHY explanation, and concrete documented "
            "examples when the passages support them. Use short factual "
            "sentences, each with its exact READ source citation ID. "
            "Explain what the cited evidence implies without presenting "
            "inference, opinions, recommendations, possible technology "
            "benefits or hypothetical ideas as deployed facts. Make "
            "recommendations explicitly prospective and tie them to "
            "documented challenges where possible. Distinguish factual "
            "claims, documented problems, reasoned implications, clearly "
            "proposed improvements and hypothetical illustrations. A "
            "recommendation is not evidence that an organization deployed "
            "a feature. Do not repeat or cite "
            "the prior failed draft. Never invent source IDs, names, "
            "legal rules, dates, numbers or operational capabilities. "
            "Where a part has NO READ evidence, give a specific, brief "
            "limitation for that part, not a blanket refusal. Respond "
            "in the exact required language. Return the frozen schema."
        ),
        "prior_failed_drafts_not_evidence": True,
        "source_based_information_roles_not_new_gates": (
            evidence_guidance.general_answer_contract(
                cfg["question"], True).get(
                    "information_roles_not_extra_verification_rules")),
        "selection_followup_recovery_instructions": (
            "For an explicit selection follow-up, first say whether evidence "
            "supports choosing a named previously discussed option. When a "
            "ranking is unsupported, say so specifically, then explain "
            "documented capabilities, strengths, weaknesses and practical "
            "uses. Do not substitute a generic source failure disclaimer for "
            "the supported comparisons. Ground each real-system capability "
            "in its own actual READ excerpt; do not infer automated detection "
            "from a reporting app. An earlier assistant answer is context, "
            "never a source. A negative decision is not proof of absent "
            "capabilities. Follow the original question language."
            if cfg.get("ai6_selection_followup") else None),
        "attempt_reason": "EXPLANATORY_SOURCE_CONSTRAINED_RECOVERY",
    }
    try:
        raw, generation = _generate_request(request, key, model, base)
    except Exception:
        # Existing mocks and provider adapters may raise on an additional
        # generation pass. Keep the previous safe failure behavior.
        cfg["explanatory_recovery"] = {
            "attempted": True, "generation_status": "UNAVAILABLE",
            "supported_parts": len(selected)}
        return None
    diagnostic = {"attempted": True, "generation_status": generation,
                  "supported_parts": len(selected)}
    if generation != "COMPLETE" or strongly_mismatched(raw, language):
        cfg["explanatory_recovery"] = diagnostic
        return None

    candidate = presentation.remove_adjacent_exact_duplicate_prose(
        frozen.sanitize(raw, authorized, cfg, web_status))
    report = _positive_audit(candidate, cfg, authorized, key, model, base)
    diagnostic["audit_status"] = report.get("status")
    if report.get("status") == "MODEL_REVIEW_NO_ISSUES":
        cfg["source_verification"] = {
            **report, "brain_profile": PROFILE,
            "explanatory_source_recovery": True,
            "independently_model_verified": True,
            "recovery_supported_parts": len(selected)}
        cfg["explanatory_recovery"] = diagnostic
        return candidate

    # Only precise, independently located rejection findings can remove a
    # claim. Never emit a pruned model draft unless the whole survivor is
    # independently reaudited; a reviewer outage cannot authorize release.
    pruned = None
    if report.get("status") == "UNSUPPORTED_CLAIMS":
        pruned = verification.prune_disputed_lines(candidate, report)
    elif report.get("status") == "UNCITED_SPECIFIC_CLAIMS":
        pruned = verification.prune_uncited_specific_claims(candidate)
    if pruned:
        survivor, removed = pruned
        survivor = presentation.repair_after_evidence_removal(
            survivor, original=candidate, language=language)
        if survivor:
            checked = _positive_audit(
                survivor, cfg, authorized, key, model, base)
            diagnostic["survivor_audit_status"] = checked.get("status")
            if checked.get("status") == "MODEL_REVIEW_NO_ISSUES":
                cfg["source_verification"] = {
                    **checked, "status": "PARTIAL_SOURCED_ANSWER",
                    "brain_profile": PROFILE,
                    "explanatory_source_recovery": True,
                    "independently_model_verified": True,
                    "removed_cited_sections": removed,
                    "recovery_supported_parts": len(selected)}
                cfg["explanatory_recovery"] = diagnostic
                return survivor
    cfg["explanatory_recovery"] = diagnostic
    return None


def synthesize(cfg, sources, web_status, scope, key, model, base, *, history=()):
    """Generate using AI5's frozen core, retaining AI6 source safety boundaries."""
    if not key:
        return None, "MODEL_NOT_CONFIGURED"
    language = preferred_language(cfg["question"])
    authorized_history = list(history)[-7:]
    # Focus the original generation on the strongest actual READ passages,
    # rather than asking the model to reason across every retrieved page
    # without a claim-to-source plan. No new or invented evidence is created.
    # Preserve the already-approved specialist primary-law paths byte-for-
    # byte in their synthesis input; the new guidance addresses GENERAL
    # source-grounded answering, not locked QA04/QA04B procedure behavior.
    specialist_law = bool(
        cfg.get("qa04_plenary_comparison")
        or qa04_full_process.wants_full_report_process(cfg["question"]))
    focused_evidence = (
        [] if specialist_law
        else evidence_guidance.focus(cfg["question"], sources))
    requested_parts = []
    context = {
        "user_request": cfg["question"], "today_indonesia": cfg["today"],
        "conversation_mode": cfg["mode"],
        "bawaslu_action_mode": (cfg["action_mode"]
                               if cfg["mode"] == "BAWASLU_ACTION"
                               else "NOT_SELECTED"),
        "office_when_action_requested": (scope
                                        if cfg["mode"] == "BAWASLU_ACTION"
                                        else {}),
        "source_mode": "WEB_ONLY", "public_search_status": web_status,
        "requested_dimensions": cfg.get("research_dimensions", []),
        "dimension_coverage": cfg.get("research_coverage", []),
        "comparative_coverage": cfg.get("comparative_coverage"),
        "requested_evidence_type": cfg.get("evidence_intent", "GENERAL"),
        "answer_revision": cfg.get("answer_revision"),
        "prior_conversation_not_independent_evidence": authorized_history,
        "sources": _evidence_packet(cfg, sources),
        "approval_required": True,
    }
    if not specialist_law:
        # The legacy AI6 reasoning path already carried this question-aware
        # presentation contract, but the active AI5_REPLICA_V1 path did not.
        # Reuse the existing AI6-only contract as EDITORIAL guidance, not
        # as a fact source, source-permission change or a second model pass.
        # Protected QA04/QA04B specialist input remains byte-for-byte intact.
        context["presentation_contract"] = presentation.build_contract(
            cfg["question"], history=authorized_history,
            dimensions=cfg.get("research_dimensions") or (),
            selection_antecedent=bool(cfg.get("ai6_selection_followup")))
        context["universal_answer_quality_guidance"] = (
            evidence_guidance.general_answer_contract(
                cfg["question"], bool(sources)))
        requested_parts = evidence_guidance.requested_part_evidence(
            cfg["question"], sources,
            selection_followup=bool(cfg.get("ai6_selection_followup")))
        if requested_parts:
            context["read_evidence_for_requested_parts_not_verification"] = (
                requested_parts)
            context["explicit_requested_parts_to_answer"] = [
                part["requested_part"] for part in requested_parts]
            context["answer_coverage_instructions"] = (
                "Address EACH requested part with its own meaningful "
                "finding, mechanism or explanation and relevant citations. "
                "For longer multi-part research, provide several useful "
                "source-backed points for EACH part; do not collapse the "
                "entire answer into a short overview or source quotations. "
                "Clearly distinguish observed operational facts, assessed "
                "limitations and recommendations. If one part lacks "
                "readable supporting evidence, disclose only that gap "
                "and answer every other supported part substantively.")
        if cfg.get("ai6_selection_followup"):
            context["followup_reference_for_discourse_not_source_evidence"] = (
                cfg.get("followup_reference_not_evidence"))
            context["followup_selection_quality_obligations"] = (
                followup_quality.requested_obligations(cfg["question"]))
            # Every candidate evidence row below MUST come from the actual
            # authorized PUBLIC READ excerpts. A prior heading is only a
            # possible option name, not source support or an external query.
            context["followup_named_candidate_read_evidence_not_audit"] = (
                followup_quality.candidate_read_evidence(
                    cfg.get("followup_referent_names") or (), sources))
            context["followup_selection_instructions"] = (
                "This is a decision-focused follow-up, NOT a new generic "
                "overview. Identify the previously discussed options from "
                "the owner-authorized prior answer, then select and justify "
                "a supported option or explain precisely why no comparison "
                "can be verified. Describe requested strengths, weaknesses, "
                "and practical applications. Do not claim an existing "
                "reporting tool is a social-media detection engine unless "
                "independent READ sources actually confirm that function. "
                "The previous answer is context ONLY, not evidence. "
                "For each previously mentioned tool, consult the attached "
                "named READ source passage when available; do not turn a "
                "prior answer heading, unsupported comparison, or source "
                "metadata into a factual capability. If no documented tool "
                "is a social-media detector, make that distinction clearly "
                "rather than making up a deployed detector.")
        if focused_evidence:
            context["read_passage_focus_not_independent_evidence"] = focused_evidence
            context["source_grounded_answer_plan"] = (
                evidence_guidance.answer_plan(
                    cfg["question"], focused_evidence))
    # If a verified dual-plenary source pair exists, provide its article
    # identifiers as research organization hints, never as a substitute for
    # the READ passages. AI5's original system prompt remains unmodified.
    if (cfg.get("qa04_plenary_comparison")
            and plenary_recovery.verified_pair(sources)):
        context["requested_research_focus"] = {
            "compare": ["initial review/plenary before registration",
                        "substantive kajian/plenary following examination"],
            "cite_eligible_sources_only": True,
        }
    full_pair = qa04_full_process.verified_full_sources(sources)
    if (full_pair and
            qa04_full_process.wants_full_report_process(cfg["question"])):
        context["requested_research_focus"] = {
            "legal_procedure": (
                "Explain submission, initial assessment Pasal 15, first pleno "
                "Pasal 16, registration Pasal 17, post-registration handling "
                "period Pasal 26 (7 days; 14 for additional evidence), "
                "clarification Pasal 27-30, substantive kajian/pleno "
                "Pasal 36-37, and type-specific decisions Pasal 43-49. "
                "Cite the relevant verified enacted article source for EACH "
                "part and give a verifiable case example. Never infer a "
                "second independent seven-day deadline for the pleno. "
                "When a READ primary-law passage contains Pasal 1 angka 42 "
                "defining Hari, explain that the statutory deadlines are "
                "working days and cite that passage. "
                "When a real official case is READ, preserve its cited "
                "entry category and documented outcome, not an invented "
                "hypothetical case."
            ),
            "citation_ids": list(full_pair.keys()),
            "report_vs_finding": qa04_full_process.case_entry_hint(sources),
        }
    raw, status = _generate_request(context, key, model, base)
    if status != "COMPLETE":
        return None, status
    if strongly_mismatched(raw, language):
        corrected = {
            **context,
            "answer_revision": "Translate the proposed answer entirely into "
                               + language + "; preserve only source-backed facts.",
            "previous_draft_not_evidence": raw,
        }
        translated, revised_status = _generate_request(
            corrected, key, model, base)
        if revised_status != "COMPLETE" or strongly_mismatched(translated, language):
            return None, "MODEL_LANGUAGE_MISMATCH"
        raw = translated

    answer = presentation.remove_adjacent_exact_duplicate_prose(
        frozen.sanitize(raw, sources, cfg, web_status))
    pair = bool(cfg.get("qa04_plenary_comparison")
                and plenary_recovery.verified_pair(sources))
    if pair and presentation.plenary_comparison_missing_parts(answer):
        recovered = _verified_plenary_recovery(
            cfg, sources, language, "AI5 synthesis omitted a verified plenary stage",
            key, model, base)
        if recovered is not None:
            return recovered, "COMPLETE"

    # Preserve AI5's answer structure. Do not let availability of the extra
    # AI6 verifier decide whether an already validated primary-law excerpt
    # can be explained. Do not call an unaudited generated claim verified.
    if not cfg.get("source_support_audit_required") or not sources:
        cfg["source_verification"] = {
            "status": "NOT_RUN", "brain_profile": PROFILE}
        return answer, "COMPLETE"

    verdict = _positive_audit(answer, cfg, sources, key, model, base)
    # A reviewer index is meaningful ONLY against the draft it reviewed.
    audited_draft = answer
    # Preserve the original, independently reviewed claim indexes. A later
    # revision can fail differently (for example, remove all citations);
    # replacing the initial report must not erase the opportunity to retain
    # the original's supported cited portions after another full audit.
    initial_verdict = verdict
    cfg["source_verification"] = {**verdict, "brain_profile": PROFILE}
    if verdict.get("status") == "MODEL_REVIEW_NO_ISSUES":
        return _ai5_completeness_parity(
            answer, cfg, context, sources, web_status,
            key, model, base, language), "COMPLETE"
    if pair and verdict.get("status") in (
            "AUDIT_UNAVAILABLE", "NO_CITED_CLAIMS",
            "INCOMPLETE_PLENARY_COMPARISON", "INVALID_CITATION_REFERENCE",
            "INCOMPLETE_CASE_OUTCOME", "AUDIT_LIMIT_EXCEEDED"):
        recovered = _verified_plenary_recovery(
            cfg, sources, language, verdict.get("status"),
            key, model, base)
        if recovered is not None:
            return recovered, "COMPLETE"

    # AI5-style one-time source-grounded revision. Corrections never promote
    # an unread page, a prior assistant answer or a guessed legal provision.
    correction = {
        **context,
        "answer_revision": (
            "Revise only the claims the independent source check did not "
            "support. Use the provided READ passages; cite only eligible IDs. "
            "Do not invent laws, dates or case outcomes. Answer the original "
            "question completely, in its language. Keep verified reasoning, "
            "important examples and source references; remove unsupported "
            "claims, not whole explanatory sections. Rebuild each factual "
            "sentence from one specific eligible READ passage, using its exact "
            "citation ID at the end. Use short atomic claims rather than "
            "combining unrelated numbers, dates, agencies and interpretations "
            "under one citation. Prefer a few substantive, well-evidenced "
            "findings and practical explanations over mentioning every source "
            "or repeating caveats. Explain what the evidence shows and does "
            "not show; clearly label proposals versus proven operations. "
            "If this is a follow-up, answer the new aspect of the already "
            "established topic without inventing new context. Never fill "
            "an evidence gap with uncited factual sentences. Return the schema."),
        "previous_draft_not_independent_evidence": answer,
        "source_support_audit": verdict,
        "missing_qa04_sections": verdict.get("missing_parts", []),
        "required_complete_qa04": (
            "If verified primary procedure groups are present, retain "
            "correct Pasal 15-17 intake, add Pasal 26-30 handling, "
            "Pasal 36-37 case findings, and separate Pasal 43-49 outcomes "
            "with direct citations. If a READ official case is present, "
            "preserve its verified registration kind (Temuan or Laporan) "
            "and the outcome it actually documents. Explain 'Hari' as "
            "working days only when the actual Pasal 1 definition was "
            "READ and is in the cited legal passage. Avoid unsupported "
            "limitations."
            if full_pair else ""),
    }
    # AI6-only per-facet repair guidance. Do not change the protected
    # QA04/QA04B synthesis context or frozen AI5 system/schema.
    if not specialist_law:
        correction["source_grounded_repair_plan_not_verification"] = (
            evidence_guidance.source_grounded_repair_plan(
                cfg["question"], sources, verdict,
                parts=context.get(
                    "read_evidence_for_requested_parts_not_verification")))
    revised, revised_status = _generate_request(
        correction, key, model, base)
    if revised_status == "COMPLETE" and not strongly_mismatched(revised, language):
        updated = presentation.remove_adjacent_exact_duplicate_prose(
            frozen.sanitize(revised, sources, cfg, web_status))
        verified = _positive_audit(updated, cfg, sources, key, model, base)
        if verified.get("status") == "MODEL_REVIEW_NO_ISSUES":
            cfg["source_verification"] = {
                **verified, "brain_profile": PROFILE,
                "correction_attempted": True}
            return _ai5_completeness_parity(
                updated, cfg, context, sources, web_status,
                key, model, base, language), "COMPLETE"
        verdict = verified
        audited_draft = updated

    if pair:
        recovered = _verified_plenary_recovery(
            cfg, sources, language, verdict.get("status", "NO_AUDIT_PASS"),
            key, model, base)
        if recovered is not None:
            return recovered, "COMPLETE"

    # Full QA04 primary-law coverage has been independently extracted, so a
    # model's omitted sections must not turn an otherwise answerable process
    # question into a generic "sources unavailable" response. This final
    # account is constructed ONLY from four validated READ legal groups;
    # separate model verification is recorded accurately when available.
    if (full_pair and
            qa04_full_process.wants_full_report_process(cfg["question"])):
        grounded_full = qa04_full_process.source_bounded_full_answer(
            sources, language, cfg["question"])
        if grounded_full:
            assessment = (
                {"status": "AUDIT_UNAVAILABLE"}
                if verdict.get("status") == "AUDIT_UNAVAILABLE"
                else verification.review(
                    grounded_full, sources, cfg["question"], key, model, base))
            if (assessment.get("status") == "MODEL_REVIEW_NO_ISSUES"
                    and not qa04_full_process.missing_coverage(
                        grounded_full, sources, cfg["question"])):
                cfg["source_verification"] = {
                    **assessment, "brain_profile": PROFILE,
                    "source_bound_primary_recovery": True,
                    "primary_evidence_coverage": "ALL_FOUR_GROUPS",
                    "correction_attempted": True}
                return grounded_full, "COMPLETE"
            if assessment.get("status") == "AUDIT_UNAVAILABLE":
                cfg["source_verification"] = {
                    "status": "SOURCE_BOUNDED_PRIMARY_UNAUDITED",
                    "reason": verdict.get("status", "AUDIT_UNAVAILABLE"),
                    "brain_profile": PROFILE,
                    "primary_evidence_coverage": "ALL_FOUR_GROUPS",
                    "independently_model_verified": False,
                    "correction_attempted": True}
                return grounded_full, "COMPLETE"

    # If precise unsupported claims are found, a partial response may still
    # be useful, but only after another independent review of all surviving
    # cited claims. An audit outage is never represented as a positive pass.
    if verdict.get("status") == "UNSUPPORTED_CLAIMS":
        trimmed = verification.prune_disputed_lines(audited_draft, verdict)
        if trimmed:
            partial, removed = trimmed
            partial = presentation.repair_after_evidence_removal(
                partial, original=audited_draft, language=language)
            if partial:
                final = _positive_audit(
                    partial, cfg, sources, key, model, base)
                if final.get("status") == "MODEL_REVIEW_NO_ISSUES":
                    cfg["source_verification"] = {
                        **final, "status": "PARTIAL_SOURCED_ANSWER",
                        "brain_profile": PROFILE,
                        "removed_cited_sections": removed}
                    return _ai5_completeness_parity(
                        partial, cfg, context, sources, web_status,
                        key, model, base, language), "COMPLETE"

    # If the revision lost all citations, or its audit failed, do not lose
    # the earlier draft's independently located disputed lines. Remove only
    # those exact lines, then independently re-audit ALL surviving citations.
    # An unlocated/invalid reviewer issue cannot authorise this recovery.
    if initial_verdict.get("status") == "UNSUPPORTED_CLAIMS":
        salvaged = verification.prune_disputed_lines(answer, initial_verdict)
        if salvaged:
            survivor, removed = salvaged
            survivor = presentation.repair_after_evidence_removal(
                survivor, original=answer, language=language)
            if survivor:
                checked = _positive_audit(
                    survivor, cfg, sources, key, model, base)
                if checked.get("status") == "MODEL_REVIEW_NO_ISSUES":
                    cfg["source_verification"] = {
                        **checked, "status": "PARTIAL_SOURCED_ANSWER",
                        "brain_profile": PROFILE,
                        "removed_cited_sections": removed,
                        "recovered_from_initial_audited_draft": True,
                        "correction_attempted": True}
                    return _ai5_completeness_parity(
                        survivor, cfg, context, sources, web_status,
                        key, model, base, language), "COMPLETE"

    # A precise uncited detail can invalidate an otherwise cited explanation.
    # Strip ONLY the exact uncited line, then independently review the entire
    # survivor. Never call pruned, unaudited model prose source-verified.
    # Keep protected QA04/QA04B specialist recovery unmodified.
    if not specialist_law:
        considered = set()
        for candidate, report, origin in (
                (audited_draft, verdict, "latest"),
                (answer, initial_verdict, "original")):
            if report.get("status") != "UNCITED_SPECIFIC_CLAIMS":
                continue
            if id(candidate) in considered:
                continue
            considered.add(id(candidate))
            pruned = verification.prune_uncited_specific_claims(candidate)
            if not pruned:
                continue
            survivor, removed = pruned
            survivor = presentation.repair_after_evidence_removal(
                survivor, original=candidate, language=language)
            if not survivor:
                continue
            checked = _positive_audit(survivor, cfg, sources, key, model, base)
            if checked.get("status") != "MODEL_REVIEW_NO_ISSUES":
                continue
            cfg["source_verification"] = {
                **checked, "status": "PARTIAL_SOURCED_ANSWER",
                "brain_profile": PROFILE,
                "original_audit_failure": report.get("status"),
                "removed_uncited_specific_lines": removed,
                "recovered_from_draft": origin,
                "independently_model_verified": True}
            return _ai5_completeness_parity(
                survivor, cfg, context, sources, web_status,
                key, model, base, language), "COMPLETE"

    # The general READ focus is a ranking hint, NOT the only evidence
    # signal. Cross-language sources may support multiple requested parts
    # even when literal focused-passage ranking returns no result.
    # Previously this skipped both explanatory recovery paths and fell
    # straight to verbatim quotations. Require two distinct READ-supported
    # facets to activate the additional path, not source titles or links.
    read_facets = [
        part["requested_part"] for part in requested_parts
        if part.get("evidence_status") == "READ_PASSAGE_FOUND"
        and part.get("candidate_passages_not_verified_claims")
    ]
    has_recovery_evidence = bool(focused_evidence) or len(read_facets) >= 2
    cfg["general_recovery_evidence"] = {
        "focused_read_passages": len(focused_evidence),
        "requested_read_facets": len(read_facets),
        "multi_part_read_recovery": bool(
            not focused_evidence and len(read_facets) >= 2),
    }

    # An overloaded draft can fail the citation audit even when many READ
    # passages are available. The first correction sometimes preserves its
    # unsupported draft assumptions. For research with several INDEPENDENT
    # topical sources, perform one evidence-first REBUILD (not a rewrite).
    # Do not run this when the first audit was unavailable: a model outage
    # cannot be turned into evidence. Preserve exact QA04 protected paths.
    if (has_recovery_evidence
            and initial_verdict.get("status") != "AUDIT_UNAVAILABLE"
            and verdict.get("status") != "AUDIT_UNAVAILABLE"
            and not pair and not (
                full_pair and qa04_full_process.wants_full_report_process(
                    cfg["question"]))):
        rebuilt_context = {
            **context,
            "source_grounded_repair_plan_not_verification": (
                evidence_guidance.source_grounded_repair_plan(
                    cfg["question"], sources, verdict,
                    parts=context.get(
                        "read_evidence_for_requested_parts_not_verification"))),
            "answer_revision": (
                "REBUILD the answer directly from independently READ public "
                "passages, not from either previous draft. Start with a "
                "substantive direct answer, then explain important mechanisms, "
                "actual examples and practical implications requested by the "
                "user. Avoid a list of quotations or generic caution notes. "
                "Include only facts justified by the EXACT relevant READ "
                "passage and end each factual sentence with its source ID. "
                "Split long multi-fact claims into atomic cited sentences. "
                "Distinguish real events, reported allegations, recommendations "
                "and hypothetical suggestions. Do not invent statistics, "
                "outcomes, dates, legal rules or technology deployments. "
                "Never cite a URL, title or another model draft as evidence. "
                "Use the per-request READ evidence map to cover the "
                "supported question parts and explicitly disclose missing "
                "parts; do not treat general or historic evidence as "
                "proof of current or permanent operations. Use the "
                "source-grounded plan and focus passages. Answer in the "
                "original question language. Return the required schema."
            ),
            "prior_failed_drafts_not_evidence": True,
            "previous_audit_status_only": verdict.get("status"),
            "attempt_reason": "EVIDENCE_FIRST_CLAIM_SUPPORT_RECOVERY",
        }
        rebuilt, rebuilt_status = _generate_request(
            rebuilt_context, key, model, base)
        if (rebuilt_status == "COMPLETE" and
                not strongly_mismatched(rebuilt, language)):
            candidate = presentation.remove_adjacent_exact_duplicate_prose(
                frozen.sanitize(rebuilt, sources, cfg, web_status))
            rebuilt_report = _positive_audit(
                candidate, cfg, sources, key, model, base)
            if rebuilt_report.get("status") == "MODEL_REVIEW_NO_ISSUES":
                cfg["source_verification"] = {
                    **rebuilt_report, "brain_profile": PROFILE,
                    "evidence_first_rebuild": True,
                    "correction_attempted": True,
                    "independently_model_verified": True}
                return _ai5_completeness_parity(
                    candidate, cfg, context, sources, web_status,
                    key, model, base, language), "COMPLETE"
            # Even this constrained attempt cannot bypass the review. If
            # issues have exact indexes, salvage the supported lines, then
            # independently re-audit the entire survivor as a new answer.
            if rebuilt_report.get("status") == "UNSUPPORTED_CLAIMS":
                pruned = verification.prune_disputed_lines(
                    candidate, rebuilt_report)
                if pruned:
                    survivor, removed = pruned
                    survivor = presentation.repair_after_evidence_removal(
                        survivor, original=candidate, language=language)
                    if survivor:
                        survivor_audit = _positive_audit(
                            survivor, cfg, sources, key, model, base)
                        if survivor_audit.get("status") == (
                                "MODEL_REVIEW_NO_ISSUES"):
                            cfg["source_verification"] = {
                                **survivor_audit,
                                "status": "PARTIAL_SOURCED_ANSWER",
                                "brain_profile": PROFILE,
                                "evidence_first_rebuild": True,
                                "removed_cited_sections": removed,
                                "independently_model_verified": True}
                            return _ai5_completeness_parity(
                                survivor, cfg, context, sources, web_status,
                                key, model, base, language), "COMPLETE"
            # Store ONLY bounded status metadata, not drafts or page text.
            cfg["evidence_rebuild_diagnostics"] = {
                "attempted": True,
                "generation_status": rebuilt_status,
                "audit_status": rebuilt_report.get("status"),
                "read_focus_count": len(focused_evidence),
            }
        else:
            cfg["evidence_rebuild_diagnostics"] = {
                "attempted": True,
                "generation_status": rebuilt_status,
                "audit_status": "NOT_RUN",
                "read_focus_count": len(focused_evidence),
            }

    # Final attempt for genuine multi-part READ evidence: keep explanatory
    # prose instead of sending users a few unrelated page quotations.
    # Every factual statement must pass the SAME independent source audit.
    if (not specialist_law and has_recovery_evidence
            and verdict.get("status") != "AUDIT_UNAVAILABLE"
            and initial_verdict.get("status") != "AUDIT_UNAVAILABLE"):
        explanatory = _recover_explanatory_answer(
            cfg, sources, context, web_status, language,
            key, model, base)
        if explanatory is not None:
            return _ai5_completeness_parity(
                explanatory, cfg, context, sources, web_status,
                key, model, base, language), "COMPLETE"

    # Preserve bounded reasons for failed evidence attempts. Previously the
    # last-resort status overwrote the initial and post-rewrite audit results,
    # making the recurring live failure impossible to diagnose from /chat.
    # Never expose raw drafts, passages, provider messages, or secrets.
    safe_failure_diagnostics = {}
    if not specialist_law:
        observed_parts = context.get(
            "read_evidence_for_requested_parts_not_verification") or []
        safe_failure_diagnostics = {
            "initial_audit_status": initial_verdict.get("status"),
            "initial_audit_issue_count": len(
                initial_verdict.get("issues") or []),
            "post_correction_audit_status": verdict.get("status"),
            "post_correction_audit_issue_count": len(
                verdict.get("issues") or []),
            "requested_part_evidence_count": sum(
                x.get("evidence_status") == "READ_PASSAGE_FOUND"
                for x in observed_parts if isinstance(x, dict)),
            "requested_part_missing_evidence_count": sum(
                x.get("evidence_status") == "NO_MATCHING_READ_PASSAGE"
                for x in observed_parts if isinstance(x, dict)),
            "evidence_rebuild_attempted": bool(
                (cfg.get("evidence_rebuild_diagnostics") or {}).get(
                    "attempted")),
        }

    # Restrict factual claims when no verified/read source can substantiate
    # the proposed draft. Prefer existing READ official-source explanations
    # to blanket "cannot verify" boilerplate.
    grounded = (legal.read_source_outline(cfg["question"], sources, language)
                or procedure.read_source_process(
                    cfg["question"], sources, language))
    # Before releasing any last-resort official summary, check that it
    # actually addresses the CURRENT request. A SOURCE-BOUNDED statement
    # is not necessarily a relevant answer. This review is independent
    # from the earlier claim-to-passage audit and is only read-only AI5.
    if grounded:
        fallback_scope = {"status": "NOT_RUN", "missing_requests": []}
        if cfg.get("ai6_ai5_scope_review") and not specialist_law:
            from app.ai5 import engine as ai5_engine
            fallback_scope = ai5_engine.review_scope(
                cfg, grounded, key, model, base)
        if fallback_scope.get("status") != "GAPS_FOUND":
            cfg["source_verification"] = {
                "status": "SOURCE_BOUNDED_OFFICIAL",
                "reason": verdict.get("status", "UNVERIFIED"),
                "brain_profile": PROFILE,
                "recovery_scope_review": fallback_scope.get("status"),
                "independently_model_verified": False,
                **safe_failure_diagnostics}
            return grounded, "COMPLETE"
        cfg["recovery_scope_rejection"] = {
            "status": "GAPS_FOUND",
            "missing_count": len(fallback_scope.get("missing_requests") or []),
        }
        retained = recovery.retain_scope_supported(grounded, fallback_scope)
        if retained:
            cfg["source_verification"] = {
                "status": "SOURCE_BOUNDED_PARTIAL_UNAUDITED",
                "reason": verdict.get("status", "UNVERIFIED"),
                "brain_profile": PROFILE,
                "recovery_scope_review": "GAPS_FOUND",
                "remaining_scope_count": len(
                    fallback_scope.get("missing_requests") or []),
                "independently_model_verified": False,
                **safe_failure_diagnostics}
            return retained, "COMPLETE"
    # Generic public questions (technology, science, policy and their
    # follow-ups) previously had NO usable last-resort path: after the
    # model audit failed, only legal/procedure-specific recovery was tried
    # and even 15-16 READ pages led to the same empty warning. When there
    # is genuine topical READ evidence, quote short verbatim snippets
    # instead of inventing a paraphrase or claiming an unaudited fact.
    quoted = recovery.bounded_read_excerpts(
        cfg["question"], sources, language)
    if quoted:
        quote_scope = {"status": "NOT_RUN", "missing_requests": []}
        if cfg.get("ai6_ai5_scope_review") and not specialist_law:
            from app.ai5 import engine as ai5_engine
            quote_scope = ai5_engine.review_scope(
                cfg, quoted, key, model, base)
        if quote_scope.get("status") == "GAPS_FOUND":
            retained = recovery.retain_scope_supported(quoted, quote_scope)
            if retained:
                cfg["source_verification"] = {
                    "status": "SOURCE_BOUNDED_PARTIAL_UNAUDITED",
                    "reason": verdict.get("status", "UNVERIFIED"),
                    "brain_profile": PROFILE,
                    "recovery_scope_review": "GAPS_FOUND",
                    "remaining_scope_count": len(
                        quote_scope.get("missing_requests") or []),
                    "independently_model_verified": False,
                    **safe_failure_diagnostics}
                return retained, "COMPLETE"
            cfg["source_verification"] = {
                "status": "RECOVERY_SCOPE_MISMATCH",
                "reason": verdict.get("status", "NO_AUDIT_PASS"),
                "brain_profile": PROFILE,
                "recovery_scope_review": quote_scope.get("status"),
                "independently_model_verified": False,
                **safe_failure_diagnostics,
            }
            return recovery.limited_answer(
                cfg["question"], language, "unverified_sources"), "COMPLETE"
        cfg["source_verification"] = {
            "status": "DIRECT_READ_EXCERPTS_UNAUDITED",
            "recovery_scope_review": quote_scope.get("status"),
            "reason": verdict.get("status", "NO_AUDIT_PASS"),
            "brain_profile": PROFILE,
            "independently_model_verified": False,
            "source_bound_read_excerpts": True,
            "correction_attempted": True,
            "initial_audit_status": initial_verdict.get("status"),
            "post_correction_audit_status": verdict.get("status"),
            "rebuild_diagnostics": cfg.get(
                "evidence_rebuild_diagnostics", {"attempted": False}),
            **safe_failure_diagnostics}
        return quoted, "COMPLETE"
    cfg["source_verification"] = {
        "status": "EVIDENCE_LIMITED",
        "reason": verdict.get("status", "NO_VERIFIED_SUPPORT"),
        "brain_profile": PROFILE,
        "initial_audit_status": initial_verdict.get("status"),
        "post_correction_audit_status": verdict.get("status"),
        "rebuild_diagnostics": cfg.get(
            "evidence_rebuild_diagnostics", {"attempted": False}),
        **safe_failure_diagnostics}
    return recovery.limited_answer(
        cfg["question"], language, "unverified_sources"), "COMPLETE"
