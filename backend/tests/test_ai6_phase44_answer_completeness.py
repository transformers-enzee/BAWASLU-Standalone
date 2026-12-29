"""AI6 Phase 4.4: comprehensive answers with mandatory citation audit.

Offline synthetic tests. No model/network calls, AI5/DANIA edits or deployment.
"""
from unittest.mock import Mock

import pytest

from app.ai6 import ai5_replica, evidence_guidance, recovery, research, verification


MULTI = ("What technologies does the election oversight agency use, "
         "how do they work, what are their limitations, "
         "and how could they be improved?")
OTHER = ("Which monitoring software does a laboratory use, how does it work, "
         "and what are its main limitations and recommended improvements?")


def page(sid, excerpt, *, kind="PUBLIC_OFFICIAL", status="READ"):
    return {"id": sid, "type": kind, "read_status": status,
            "url": "https://example.org/observations/" + sid,
            "title": "Untrusted metadata: not evidence",
            "excerpt": excerpt}


USAGE = page("WEB-USE", (
    "The election oversight agency uses digital reporting systems for "
    "supervision and to collect monitoring forms from field officers. "
    "The application records observation reports for review by personnel. "
    "The system stores submitted reports for later investigation."
))
LIMITS = page("WEB-LIMITS", (
    "The reported monitoring platform faces limited network connectivity "
    "and difficulties checking the reliability of collected reports. "
    "Auditors identified data quality challenges during election monitoring."
))
BETTER = page("WEB-BETTER", (
    "The agency recommends improvements to digital monitoring platforms "
    "by strengthening validation and offline submission capabilities. "
    "The recommendation proposes staff training and audit logs for users."
))


def test_question_planning_recognizes_all_four_independent_requests():
    names = [x["requested_part"] for x in
             evidence_guidance.requested_part_evidence(
                 MULTI, [USAGE, LIMITS, BETTER])]
    assert {"technologies_used", "mechanisms",
            "limitations", "improvements"}.issubset(names)
    packet = evidence_guidance.supported_part_packet(
        MULTI, [USAGE, LIMITS, BETTER])
    assert len(packet) >= 4
    for part in packet:
        for record in part["read_passages_not_independent_verification"]:
            source = next(s for s in [USAGE, LIMITS, BETTER]
                          if s["id"] == record["id"])
            assert record["read_excerpt"] in source["excerpt"]


@pytest.mark.parametrize("question,required", [
    (OTHER, {"technologies_used", "mechanisms",
             "limitations", "improvements"}),
    ("Apakah teknologi digunakan dan bagaimana ia berfungsi, "
     "apakah kelemahannya serta cadangan penambahbaikan?",
     {"technologies_used", "mechanisms", "improvements"}),
    ("Jelaskan teknologi yang digunakan, kendala yang dihadapi "
     "dan rekomendasi peningkatan sistem.",
     {"technologies_used", "limitations", "improvements"}),
    ("What were the results and findings of the survey?",
     {"outcomes"}),
])
def test_question_parts_generalize_across_subjects_and_languages(
        question, required):
    parts = {x["requested_part"] for x in
             evidence_guidance.requested_part_evidence(question, [])}
    assert required.issubset(parts)


def test_general_retrieval_targets_unanswered_facets_and_keeps_read_only():
    provider = Mock(return_value={
        "status": "READ_SOURCES_AVAILABLE",
        "sources": [USAGE], "attempts": []})
    filler = Mock(return_value={
        "sources": [LIMITS, BETTER, page("WEB-UNREAD",
                 "An unverified preview about technology and systems. "*3,
                 status="SNIPPET_ONLY")],
        "attempts": []})
    result = research.collect_public(
        MULTI, as_of="2026-12-29",
        key="offline", model="synthetic", base="https://example.invalid",
        provider=provider, gap_filler=filler,
        public_guard=lambda text: True)
    assert result["ai6_gap_research"] == "ATTEMPTED"
    assert set(x["id"] for x in result["sources"]) == {
        "WEB-USE", "WEB-LIMITS", "WEB-BETTER"}
    searches = " ".join(filler.call_args.args[1])
    assert "limitations" in searches or "improvements" in searches
    assert "WEB-UNREAD" not in str(result["sources"])


def test_single_topic_request_does_not_trigger_extra_public_search():
    question = "Explain how the reporting platform works."
    assert evidence_guidance.unresolved_public_facets(
        question, [USAGE]) == []
    filler = Mock()
    out = research.collect_public(
        question, as_of="2026-12-29", key="offline", model="fake",
        base="https://example.invalid", provider=lambda *args: {
            "sources": [USAGE], "status": "READ_SOURCES_AVAILABLE"},
        gap_filler=filler, public_guard=lambda text: True)
    assert out["ai6_gap_research"] == "NOT_NEEDED"
    filler.assert_not_called()


def test_recovery_generates_substantive_audited_prose_not_quote_dump(
        monkeypatch):
    captured = []
    body = (
        "## Used systems\n"
        "The agency uses a reporting system to collect field observation "
        "forms, enabling review by staff. [[WEB-USE]]\n\n"
        "## Limitations\n"
        "Reported network connectivity and data quality challenges "
        "can constrain monitoring. [[WEB-LIMITS]]\n\n"
        "## Recommendations\n"
        "The published proposal recommends offline submissions, "
        "validation and staff training. [[WEB-BETTER]]")
    def generate(context, *_):
        captured.append(context)
        return {"title": "Documented systems and improvements",
                "body": body, "draft": "",
                "table": {"title": "", "columns": [], "rows": []},
                "open_questions": [],
                "source_ids": ["WEB-USE", "WEB-LIMITS", "WEB-BETTER"]}, "COMPLETE"
    monkeypatch.setattr(ai5_replica, "_generate_request", generate)
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "MODEL_REVIEW_NO_ISSUES", "issues": []})
    cfg = {"question": MULTI, "recent": False,
           "source_verification": {"status": "UNSUPPORTED_CLAIMS"}}
    result = ai5_replica._recover_explanatory_answer(
        cfg, [USAGE, LIMITS, BETTER],
        {"user_request": MULTI}, "READ_SOURCES_AVAILABLE",
        "English", "fake-key", "fake-model", "https://model.invalid")
    assert result["body"] == body
    assert "full research draft did not pass" not in str(result).lower()
    assert cfg["source_verification"]["status"] == "MODEL_REVIEW_NO_ISSUES"
    assert cfg["source_verification"]["explanatory_source_recovery"] is True
    assert captured and captured[0]["attempt_reason"] == (
        "EXPLANATORY_SOURCE_CONSTRAINED_RECOVERY")
    assert all(s["eligible"] for s in captured[0]["sources"])


def test_failed_independent_review_never_promotes_draft(monkeypatch):
    bad = {"title": "Unverified", "body": (
        "Every case is automatically resolved. [[WEB-USE]]"),
        "draft": "", "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [], "source_ids": ["WEB-USE"]}
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda *args: (bad, "COMPLETE"))
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "AUDIT_UNAVAILABLE", "issues": []})
    cfg = {"question": MULTI, "recent": False}
    assert ai5_replica._recover_explanatory_answer(
        cfg, [USAGE], {"user_request": MULTI},
        "READ_SOURCES_AVAILABLE", "English", "fake-key", "fake-model",
        "https://model.invalid") is None
    assert cfg["explanatory_recovery"]["audit_status"] == "AUDIT_UNAVAILABLE"


def test_recovery_rejects_unread_unrelated_or_private_sources(monkeypatch):
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda *a: pytest.fail("No model call for unusable source"))
    cfg = {"question": MULTI}
    unusable = page("WEB-PRIVATE", USAGE["excerpt"], kind="PRIVATE")
    unread = page("WEB-UNREAD", USAGE["excerpt"], status="SNIPPET_ONLY")
    unrelated = page(
        "WEB-UNRELATED", "The local museum offers art classes for adults. "
        "Visitors can purchase tickets and meet its curatorial staff.")
    assert ai5_replica._recover_explanatory_answer(
        cfg, [unusable, unread, unrelated], {}, "READ_SOURCES_AVAILABLE",
        "English", "key", "model", "base") is None


def test_fallback_no_longer_exposes_research_draft_verifier_jargon():
    quote = recovery.bounded_read_excerpts(MULTI, [USAGE, LIMITS], "English")
    assert quote is not None
    assert "The full research draft did not pass" not in quote["body"]
    assert "Partial answer" in quote["body"]
