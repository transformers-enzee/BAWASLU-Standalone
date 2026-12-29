"""AI6 Phase 4.5: selection follow-up coverage and owner-safe continuity.

Topic-neutral offline fixtures. No network, staging, AI5/DANIA mutation or
deployment. The original source audit is still required to replace an answer.
"""
import copy

import pytest

from app.ai5 import engine
from app.ai6 import (
    ai5_replica, context, followup_quality, presentation, verification,
)


Q = ("Based on the technologies you mentioned, which one would be most "
     "effective for monitoring election violations on social media, and why? "
     "Explain its strengths, weaknesses, and practical applications.")
ROOT = ("What technologies does the electoral oversight organization use, "
        "how do they work, what are their limitations, and how could "
        "they be improved?")


def public_source(sid, text=None, *, kind="PUBLIC_OFFICIAL", read="READ"):
    return {
        "id": sid, "type": kind, "read_status": read,
        "title": "Metadata must not prove claims",
        "url": "https://example.org/independent/" + sid,
        "excerpt": (text or "This official public report documents citizen "
                    "reporting applications and their documented limitations. "
                    "Human review remains necessary for digital submissions.")
    }


def prior():
    return {
        "question": ROOT,
        "sources": [
            public_source("WEB-UNCITED-00"),
            public_source("WEB-OPTION-01"),
            public_source("WEB-OPTION-02"),
            public_source("WEB-OPTION-03"),
            public_source("WEB-UNCITED-04"),
            public_source("WEB-UNCITED-05"),
            public_source("WEB-UNCITED-06"),
            public_source("WEB-UNCITED-07"),
            public_source("WEB-UNCITED-08"),
            public_source("WEB-UNCITED-09"),
        ],
        "answer": {
            "body": (
                "## Technologies used\n\n"
                "- **FieldWatch — Field Reporting System.** "
                "Reports oversight findings. [[WEB-OPTION-01]]\n"
                "- **PublicReport.** Citizen complaints and feedback. "
                "[[WEB-OPTION-02]]\n"
                "- **CaseFlow.** Manages documented election disputes. "
                "[[WEB-OPTION-03]]\n\n"
                "## Limitations\n"
                "The systems have different purposes and rely on "
                "human review. [[WEB-OPTION-01]]"
            ),
            "source_ids": ["WEB-OPTION-01", "WEB-OPTION-02",
                           "WEB-OPTION-03"],
        },
    }


def answer(body):
    return {"title": "Evaluation", "body": body, "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [], "source_ids": ["WEB-OPTION-02"]}


def config():
    return {"question": Q, "recent": False,
            "source_support_audit_required": True,
            "ai6_ai5_scope_review": True, "ai6_selection_followup": True,
            "followup_referent_names": ["FieldWatch", "PublicReport", "CaseFlow"],
            "source_verification": {"status": "MODEL_REVIEW_NO_ISSUES"},
            "qa04_plenary_comparison": False}


def test_decision_question_intent_multilingual_and_generalized():
    for question in [
        Q,
        "Which of those cloud security tools should we prioritize?",
        "What is the most suitable soil monitoring approach?",
        "Antara sistem ini, yang mana paling berkesan untuk pemantauan?",
        "Manakah pilihan terbaik bagi menganalisis data pertanian?",
    ]:
        assert followup_quality.decision_request(question), question
    assert not followup_quality.decision_request(ROOT)
    assert not followup_quality.decision_request(
        "Explain a crop monitoring system and its limitations.")


def test_selection_obligations_cover_each_independent_part():
    assert followup_quality.requested_obligations(Q) == [
        "select_or_explicitly_disclose_why_no_choice_is_supportable",
        "explain_the_basis_for_the_selection", "explain_strengths",
        "explain_weaknesses", "explain_practical_application",
    ]
    assert followup_quality.requested_obligations(ROOT) == []


def test_prior_answer_used_for_reference_not_fact_or_external_search():
    previous = prior()
    hint = followup_quality.reference_context(previous)
    assert hint["status"].endswith("NOT_EVIDENCE")
    assert hint["previously_listed_candidate_labels_for_comparison_not_proof"] == [
        "FieldWatch", "PublicReport", "CaseFlow"]
    assert "WEB-OPTION-01" in hint["previous_answer_excerpt_not_verified_as_source"]
    query, matched = context.research_query(Q, [previous])
    assert matched is previous
    assert query.startswith(Q)
    assert ROOT not in query
    assert "FieldWatch" not in query
    assert "PublicReport" not in query
    assert "Bawaslu election supervision in Indonesia" not in query


def test_quoted_prior_references_prioritized_without_promoting_unread_private():
    previous = prior()
    previous["sources"].append(public_source(
        "WEB-PRIVATE", kind="SAVED_INTERNAL"))
    previous["sources"].append(public_source(
        "WEB-SNIPPET", read="SNIPPET_ONLY"))
    ordered = followup_quality.prioritized_prior_sources(previous)
    assert [s["id"] for s in ordered["sources"][:3]] == [
        "WEB-OPTION-01", "WEB-OPTION-02", "WEB-OPTION-03"]
    assert "WEB-PRIVATE" not in str(ordered["sources"])
    assert "WEB-SNIPPET" not in str(ordered["sources"])
    assert previous["sources"][0]["id"] == "WEB-UNCITED-00"  # no mutation
    fresh = public_source("WEB-FRESH", "Independent public information.")
    combined = context.append_prior_public_sources(
        [fresh], ordered, max_old=8, remap_collisions=True)
    assert [s["id"] for s in combined[:4]] == [
        "WEB-FRESH", "WEB-OPTION-01", "WEB-OPTION-02", "WEB-OPTION-03"]


def test_partial_live_style_answer_is_detected_even_with_citations():
    partial = answer(
        "## Most effective technology for social-media monitoring\n"
        "The report noted many cases on video platforms. [[WEB-OPTION-02]]\n\n"
        "Human review remains central because digital content may "
        "spread quickly. [[WEB-OPTION-02]]")
    missing = followup_quality.missing_obligations(
        Q, partial, referents=followup_quality.referent_names(prior()))
    assert "select_or_explicitly_disclose_why_no_choice_is_supportable" in missing
    assert "explain_strengths" in missing
    assert "explain_weaknesses" in missing
    assert "explain_practical_application" in missing


def test_complete_explanation_satisfies_obligations_without_fixed_length():
    complete = answer(
        "**PublicReport** is the recommended option for receiving citizen "
        "reports rather than automated content detection, because it already "
        "provides a reporting pathway. [[WEB-OPTION-02]]\n"
        "**Strengths:** direct citizen participation and traceability. "
        "[[WEB-OPTION-02]]\n"
        "**Weaknesses:** it does not independently identify harmful content. "
        "[[WEB-OPTION-02]]\n"
        "**Practical applications:** a human review workflow can be used to "
        "receive online tips, check evidence, and refer reports to staff. "
        "[[WEB-OPTION-02]]")
    assert followup_quality.missing_obligations(
        Q, complete, referents=["FieldWatch", "PublicReport", "CaseFlow"]) == []


def test_no_verified_ranking_can_be_honestly_disclosed():
    caveat = answer(
        "No single best option can be verified from the reported evidence. "
        "This is because the available systems have different duties. "
        "**Strengths** and **weaknesses** must be compared per use case. "
        "For practical applications, the reporting workflow can be used "
        "to collect submitted evidence for human review. [[WEB-OPTION-02]]")
    assert followup_quality.missing_obligations(Q, caveat, referents=[]) == []


def test_presentation_only_deepens_explicit_prior_selection_followups():
    ordinary = presentation.build_contract(ROOT, history=())
    assert ordinary["kind"] != "selection_followup"
    assert ordinary["selection_followup"] is False
    selected = presentation.build_contract(
        Q, history=[{"question": ROOT}], selection_antecedent=True)
    assert selected["kind"] == "selection_followup"
    assert selected["depth"] == "substantial_followup"
    assert selected["is_followup"] is True
    assert len(selected["followup_obligations"]) == 5
    not_referential = presentation.build_contract(Q, history=())
    assert not_referential["selection_followup"] is False
    # A new independent question in an existing chat cannot steal context.
    unrelated = presentation.build_contract(
        Q, history=[{"question": "Explain unrelated astronomy."}])
    assert unrelated["selection_followup"] is False


def test_followup_completeness_revises_incomplete_but_cited_response(
        monkeypatch):
    first = answer(
        "Bawaslu reports violations on social platforms. "
        "[[WEB-OPTION-02]]")
    improved = answer(
        "I recommend **PublicReport** for citizen submissions because "
        "its documented role is receiving reports. [[WEB-OPTION-02]]\n"
        "**Strengths:** reporting access. [[WEB-OPTION-02]]\n"
        "**Weaknesses:** not an automatic detector. [[WEB-OPTION-02]]\n"
        "**Practical applications:** the review workflow can be used to "
        "submit and evaluate public tips. [[WEB-OPTION-02]]")
    received = []
    def generator(ctx, *args):
        received.append(copy.deepcopy(ctx))
        return improved, "COMPLETE"
    monkeypatch.setattr(ai5_replica, "_generate_request", generator)
    monkeypatch.setattr(engine, "review_scope", lambda *args: {
        "status": "COVERED", "missing_requests": []})
    monkeypatch.setattr(engine, "main_answer_evidence_gaps", lambda *a: [])
    monkeypatch.setattr(engine, "undiscussed_comparative_observations",
                        lambda *a: [])
    audits = []
    def audited(candidate, *args):
        audits.append(candidate["body"])
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
    monkeypatch.setattr(verification, "review", audited)
    cfg = config()
    result = ai5_replica._ai5_completeness_parity(
        first, cfg, {"user_request": Q},
        [public_source("WEB-OPTION-02")], "READ_SOURCES_AVAILABLE",
        "key", "model", "base", "English")
    assert result["body"] == improved["body"]
    assert audits == [improved["body"]]
    assert any("explain practical application" in x for x in received[0][
        "answer_revision"]["unanswered_parts_to_address_or_explicitly_disclose"])
    assert cfg["source_verification"]["ai5_scope_revision"] == (
        "SUPPORTED_AND_IMPROVED")


def test_unsupported_followup_revision_preserves_original_verified_claims(
        monkeypatch):
    initial = answer(
        "Public reports are reviewed by officers. [[WEB-OPTION-02]]")
    unsafe = answer(
        "PublicReport automatically convicts all social media users. "
        "[[WEB-OPTION-02]]")
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda *args: (unsafe, "COMPLETE"))
    monkeypatch.setattr(engine, "review_scope", lambda *args: {
        "status": "COVERED", "missing_requests": []})
    monkeypatch.setattr(engine, "main_answer_evidence_gaps", lambda *a: [])
    monkeypatch.setattr(engine, "undiscussed_comparative_observations",
                        lambda *a: [])
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "UNSUPPORTED_CLAIMS", "issues": []})
    cfg = config()
    value = ai5_replica._ai5_completeness_parity(
        initial, cfg, {}, [public_source("WEB-OPTION-02")],
        "READ_SOURCES_AVAILABLE", "key", "model", "base", "English")
    assert "automatically convicts" not in str(value)
    assert "Public reports are reviewed" in value["body"]
    assert cfg["source_verification"]["ai5_scope_revision"] == (
        "RETAINED_VERIFIED_ORIGINAL")
    assert value["open_questions"]


def test_nonselection_followups_keep_existing_answer_contract(monkeypatch):
    initial = answer("A public report was received. [[WEB-OPTION-02]]")
    monkeypatch.setattr(engine, "review_scope", lambda *args: {
        "status": "COVERED", "missing_requests": []})
    monkeypatch.setattr(engine, "main_answer_evidence_gaps", lambda *a: [])
    monkeypatch.setattr(engine, "undiscussed_comparative_observations",
                        lambda *a: [])
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda *a: pytest.fail("Unrequested rewrite"))
    cfg = config()
    cfg.update(question="What is the reporting process?",
               ai6_selection_followup=False)
    out = ai5_replica._ai5_completeness_parity(
        initial, cfg, {}, [public_source("WEB-OPTION-02")],
        "READ_SOURCES_AVAILABLE", "key", "model", "base", "English")
    assert out is initial


def test_unrelated_switch_and_secret_never_inherit_previous_context():
    switch = "Explain unrelated molecular biology experiments."
    q, source = context.research_query(switch, [prior()])
    assert source is None
    assert q == switch
    assert followup_quality.reference_context(None) is None
    assert followup_quality.prioritized_prior_sources(None) is None
