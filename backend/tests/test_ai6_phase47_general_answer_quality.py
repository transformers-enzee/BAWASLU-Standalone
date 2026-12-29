"""AI6 Phase 4.7: independent multi-part answer quality without audit bypass.

Offline tests use fictional institution/applications and injected model/reviewer
adapters. No provider calls, AI5/DANIA writes, GHCR publish or Render deploy.
"""
from app.ai6 import ai5_replica, evidence_guidance, verification


QUESTION = (
    "What technologies does the regional oversight agency use, how do "
    "they work, what are their limitations, and how could they be improved? "
    "Provide detailed explanations, practical examples, and reliable sources."
)


def public_source(sid, excerpt, *, kind="PUBLIC_OFFICIAL", read="READ"):
    return {
        "id": sid, "type": kind, "read_status": read,
        "url": "https://example.org/research/" + sid,
        "title": "Untrusted source metadata is not proof",
        "excerpt": excerpt,
    }


SOURCES = [
    public_source("WEB-USE",
        "The local oversight agency uses a digital reporting system. "
        "Staff enter field observation reports online. The application "
        "stores supervision records and permits review by officers."),
    public_source("WEB-LIMIT",
        "The published evaluation identified limitations involving poor "
        "network connectivity, challenges verifying submitted reports and "
        "inconsistent data quality in field records."),
    public_source("WEB-PLAN",
        "The agency documented proposals to improve monitoring by training "
        "field staff, strengthening report validation and supporting "
        "offline record capture followed by synchronization."),
]


def answer(body):
    return {
        "title": "Explained monitoring",
        "body": body, "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [],
        "source_ids": ["WEB-USE", "WEB-LIMIT", "WEB-PLAN"],
    }


def cfg(question=QUESTION):
    return {
        "question": question,
        "today": "2026-12-29",
        "mode": "GENERAL_ASSISTANT",
        "action_mode": "NOT_SELECTED",
        "recent": False,
        "research_dimensions": [],
        "research_coverage": [],
        "source_support_audit_required": True,
        "ai6_ai5_scope_review": False,
        "ai6_selection_followup": False,
        "qa04_plenary_comparison": False,
    }


def test_information_roles_distinguish_facts_inference_proposals_examples():
    contract = evidence_guidance.general_answer_contract(QUESTION, True)
    roles = contract["information_roles_not_extra_verification_rules"]
    assert set(roles) == {
        "documented_facts", "technical_explanation",
        "analysis_and_inference", "recommendations",
        "hypothetical_examples", "specific_evidence_gaps",
    }
    assert "READ" in roles["documented_facts"]
    assert "PROPOSED" in roles["recommendations"]
    assert "hypothetical" in roles["hypothetical_examples"]
    assert contract["status"] == "ANSWER_QUALITY_GUIDANCE_NOT_SOURCE_EVIDENCE"
    assert len(contract["requirements"]) == 5  # frozen contract untouched


def test_no_generic_focus_still_recovers_when_read_sources_cover_multi_parts(
        monkeypatch):
    # Simulate exactly the failure previously hidden by snippet-level ranking:
    # multiple independently READ facets exist, but focus() found no result.
    monkeypatch.setattr(evidence_guidance, "focus", lambda *a, **kw: [])
    monkeypatch.setattr(
        ai5_replica.frozen, "sanitize", lambda raw, *_: raw)
    monkeypatch.setattr(
        ai5_replica, "_ai5_completeness_parity",
        lambda answer, *_args: answer)
    calls = []
    useful = answer(
        "## Documented systems\n"
        "The local agency uses a digital field reporting system. "
        "Officers submit records for later review. [[WEB-USE]]\n\n"
        "## Documented limitations\n"
        "The evaluation reports connectivity and data-quality challenges. "
        "[[WEB-LIMIT]]\n\n"
        "## Proposed improvements\n"
        "A practical proposal is to support offline recording and stronger "
        "validation; this is an improvement suggestion, not proof of "
        "a deployed feature. [[WEB-PLAN]]\n\n"
        "## Hypothetical illustration\n"
        "For example, a remote officer could save a draft locally and "
        "send it when connectivity returns. This is a proposed scenario.")
    original = answer(
        "The agency automatically detects every alleged violation. "
        "[[WEB-USE]]")
    def generate(request, *_):
        calls.append(("generation", request))
        return (useful if len(calls) >= 4 else original), "COMPLETE"
    audits = []
    def check(candidate, config, selected, *_):
        audits.append((candidate["body"], [s["id"] for s in selected]))
        return ({"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
                if candidate is useful or "Hypothetical illustration" in candidate["body"]
                else {"status": "UNSUPPORTED_CLAIMS", "issues": []})
    monkeypatch.setattr(ai5_replica, "_generate_request", generate)
    monkeypatch.setattr(ai5_replica, "_positive_audit", check)
    out, state = ai5_replica.synthesize(
        cfg(), SOURCES, "READ_SOURCES_AVAILABLE", {},
        "key", "model", "base")
    assert state == "COMPLETE"
    assert "Hypothetical illustration" in out["body"]
    assert "Proposed improvements" in out["body"]
    assert "automatic" not in out["body"].lower()
    assert len(calls) == 4
    assert len(audits) == 4
    context = calls[-1][1]
    assert context["attempt_reason"] == "EXPLANATORY_SOURCE_CONSTRAINED_RECOVERY"
    assert set(x["requested_part"] for x in
               context["read_evidence_for_each_requested_part"]) >= {
                   "technologies_used", "limitations", "improvements"}
    assert context["source_based_information_roles_not_new_gates"]
    assert all(x["eligible"] for x in context["sources"])


def test_two_supported_parts_do_not_approve_unverified_generated_prose(
        monkeypatch):
    monkeypatch.setattr(evidence_guidance, "focus", lambda *a, **kw: [])
    monkeypatch.setattr(ai5_replica.frozen, "sanitize",
                        lambda raw, *_: raw)
    initial = answer("The system automatically convicts operators. "
                     "[[WEB-USE]]")
    calls = []
    def generate(context, *_):
        calls.append(context)
        return initial, "COMPLETE"
    monkeypatch.setattr(ai5_replica, "_generate_request", generate)
    monkeypatch.setattr(ai5_replica, "_positive_audit",
                        lambda *args: {
                            "status": "UNSUPPORTED_CLAIMS", "issues": []})
    monkeypatch.setattr(ai5_replica.legal, "read_source_outline",
                        lambda *a: None)
    monkeypatch.setattr(ai5_replica.procedure, "read_source_process",
                        lambda *a: None)
    monkeypatch.setattr(ai5_replica.recovery, "bounded_read_excerpts",
                        lambda *a: None)
    config = cfg()
    out, state = ai5_replica.synthesize(
        config, SOURCES, "READ_SOURCES_AVAILABLE", {},
        "key", "model", "base")
    assert state == "COMPLETE"
    assert "automatically convicts" not in out["body"]
    assert config["general_recovery_evidence"]["multi_part_read_recovery"]
    assert config["explanatory_recovery"]["audit_status"] == "UNSUPPORTED_CLAIMS"
    assert config["source_verification"]["status"] == "EVIDENCE_LIMITED"


def test_single_part_without_focus_does_not_enable_extra_recovery(
        monkeypatch):
    monkeypatch.setattr(evidence_guidance, "focus", lambda *a, **kw: [])
    monkeypatch.setattr(evidence_guidance, "requested_part_evidence",
                        lambda *a, **kw: [{
                            "requested_part": "technologies_used",
                            "evidence_status": "READ_PASSAGE_FOUND",
                            "candidate_passages_not_verified_claims": [{
                                "id": "WEB-USE", "read_excerpt": "valid"}],
                        }])
    monkeypatch.setattr(ai5_replica.frozen, "sanitize",
                        lambda raw, *_: raw)
    calls = []
    def gen(ctx, *_):
        calls.append(ctx)
        return answer("Unsupported operational claim. [[WEB-USE]]"), "COMPLETE"
    monkeypatch.setattr(ai5_replica, "_generate_request", gen)
    monkeypatch.setattr(ai5_replica, "_positive_audit",
                        lambda *a: {"status": "UNSUPPORTED_CLAIMS", "issues": []})
    monkeypatch.setattr(ai5_replica.legal, "read_source_outline", lambda *a: None)
    monkeypatch.setattr(ai5_replica.procedure, "read_source_process", lambda *a: None)
    monkeypatch.setattr(ai5_replica.recovery, "bounded_read_excerpts", lambda *a: None)
    c = cfg()
    out, status = ai5_replica.synthesize(c, SOURCES, "READ_SOURCES_AVAILABLE",
                                          {}, "key", "model", "base")
    assert status == "COMPLETE"
    assert c["general_recovery_evidence"]["multi_part_read_recovery"] is False
    assert "explanatory_recovery" not in c
    assert len(calls) == 2  # existing initial + correction only


def test_qualitative_recommendations_are_not_unverified_factual_deployments():
    candidate = answer(
        "The agency records field observations. [[WEB-USE]]\n"
        "**Analysis:** variable connectivity could make delayed submissions "
        "a practical concern.\n"
        "**Proposed improvement:** the agency could evaluate offline "
        "capture and synchronization.\n"
        "**Hypothetical example:** an officer could draft a report in "
        "a remote location and submit it once connected.")
    assert verification.specific_uncited_claims(candidate) == []


def test_inaccessible_sources_cannot_create_recovery_facets():
    rows = [
        public_source("WEB-PRIVATE", SOURCES[0]["excerpt"],
                      kind="PRIVATE"),
        public_source("WEB-UNREAD", SOURCES[1]["excerpt"],
                      read="SEARCH_SNIPPET"),
    ]
    facets = evidence_guidance.requested_part_evidence(QUESTION, rows)
    assert not any(row["evidence_status"] == "READ_PASSAGE_FOUND"
                   for row in facets)
