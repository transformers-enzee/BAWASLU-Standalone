"""AI6 per-request evidence planning and response-completeness safeguards.

All passages are synthetic offline fixtures. No live model, browser, private
conversation, internet, AI5/DANIA code changes or publishing.
"""
import copy

import pytest

from app.ai5 import engine
from app.ai6 import ai5_replica, evidence_guidance, verification


def source(sid, passage, *, kind="PUBLIC_OFFICIAL", status="READ",
           duplicate=None):
    # READ-source eligibility requires >=75 characters of actual passage
    # text. A short synthetic sentence is repeated for test fixtures rather
    # than changing the production evidence admission policy.
    passage = passage if len(passage) >= 75 else passage + " " + passage
    return {"id": sid, "type": kind, "read_status": status,
            "title": "Not evidence: title metadata",
            "url": "https://example.org/read/" + sid,
            "excerpt": passage, "duplicate_of": duplicate}


Q = ("Does the election authority have supervisory offices outside "
     "the country? Which countries and cities have them, and what "
     "are their responsibilities?")
PAGES = [
    source("WEB-DOMESTIC", "The election agency supervises local elections "
           "and performs institutional duties throughout its jurisdiction."),
    source("WEB-OFFICE", "Overseas election supervision offices organize "
           "field monitoring and coordinate personnel in foreign countries."),
    source("WEB-CITY", "Overseas election offices in foreign cities record "
           "observation results and maintain reports to the head office."),
    source("WEB-DUTIES", "International election supervision teams are "
           "responsible for monitoring local voting and reporting findings."),
]


def test_multi_part_evidence_has_independent_relevant_read_passages():
    plan = evidence_guidance.requested_part_evidence(Q, PAGES)
    facets = {r["requested_part"]: r for r in plan}
    assert {"locations", "institutional_presence", "responsibilities"} <= set(facets)
    for name in ("locations", "institutional_presence", "responsibilities"):
        part = facets[name]
        assert part["evidence_status"] == "READ_PASSAGE_FOUND"
        assert part["candidate_passages_not_verified_claims"]
        for row in part["candidate_passages_not_verified_claims"]:
            src = next(s for s in PAGES if s["id"] == row["id"])
            assert row["read_excerpt"] in src["excerpt"]
            assert row["source_role"] == "READ_PASSAGE_NOT_VERIFIED_FACT"
            assert row["id"] != "WEB-DOMESTIC"


def test_missing_requested_part_does_not_invent_source_or_fact():
    only_office = [PAGES[1]]
    plan = evidence_guidance.requested_part_evidence(Q, only_office)
    parts = {r["requested_part"]: r for r in plan}
    assert parts["institutional_presence"]["evidence_status"] == "READ_PASSAGE_FOUND"
    assert parts["locations"]["evidence_status"] == "READ_PASSAGE_FOUND"
    assert parts["responsibilities"]["evidence_status"] == "NO_MATCHING_READ_PASSAGE"
    assert parts["responsibilities"]["candidate_passages_not_verified_claims"] == []


@pytest.mark.parametrize("question,passage,expected_facet", [
    ("Sebutkan negara dan kota kantor pengawas di luar negeri.",
     "Kantor di luar negeri bertugas di beberapa negara dan kota.",
     "locations"),
    ("Apakah tugas pejabat luar negara?",
     "Pejabat di luar negara bertugas membuat laporan rasmi.",
     "responsibilities"),
    ("How does coastal monitoring work?",
     "The monitoring process collects measurements from sensors.",
     "mechanisms"),
    ("What are the limitations of satellite monitoring?",
     "Cloud interference limits optical satellite monitoring measurements in coastal locations.",
     "limitations"),
    ("Which documented cases have outcomes?",
     "The reported cases have recorded findings and results.",
     "outcomes"),
])
def test_requested_parts_are_topic_neutral_and_multilingual(
        question, passage, expected_facet):
    plan = evidence_guidance.requested_part_evidence(
        question, [source("WEB-GENERIC", passage)])
    faceted = {p["requested_part"]: p for p in plan}
    assert expected_facet in faceted
    assert faceted[expected_facet]["evidence_status"] == "READ_PASSAGE_FOUND"


def test_ineligible_sources_never_promoted_to_evidence():
    for kind, status, dupe in [
        ("PRIVATE", "READ", None), ("PUBLIC_OFFICIAL", "SNIPPET_ONLY", None),
        ("PUBLIC_OFFICIAL", "READ", "WEB-ORIGINAL")]:
        invalid = source("WEB-BAD", PAGES[2]["excerpt"],
                         kind=kind, status=status, duplicate=dupe)
        items = evidence_guidance.requested_part_evidence(Q, [invalid])
        assert items
        assert all(x["evidence_status"] == "NO_MATCHING_READ_PASSAGE"
                   for x in items)


def test_actual_generation_gets_bounded_per_part_source_hints(monkeypatch):
    cfg = {"question": Q, "today": "2026-12-28", "mode": "GENERAL_RESEARCH",
           "action_mode": "OPERATIONAL", "source_mode": "WEB_ONLY",
           "recent": False, "source_support_audit_required": True}
    captured = []
    original = {"title": "Overview",
                "body": "Overseas teams maintain monitoring records. [[WEB-CITY]]",
                "draft": "", "table": {"title": "", "columns": [], "rows": []},
                "open_questions": [], "source_ids": ["WEB-CITY"]}
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda context, *args: (
                            captured.append(copy.deepcopy(context)) or original,
                            "COMPLETE"))
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "MODEL_REVIEW_NO_ISSUES", "issues": []})
    result, status = ai5_replica.synthesize(
        cfg, PAGES, "READ_SOURCES_AVAILABLE", {}, "key", "model", "base")
    assert status == "COMPLETE" and result["body"]
    assert len(captured) == 1
    hints = captured[0]["read_evidence_for_requested_parts_not_verification"]
    assert len(hints) <= 5
    assert {x["requested_part"] for x in hints} >= {"locations", "responsibilities"}
    for part in hints:
        assert len(part["candidate_passages_not_verified_claims"]) <= 2


def test_unknown_scope_review_is_not_recorded_as_coverage_pass(monkeypatch):
    from app.ai6 import ai5_replica
    q = "Explain the reported outcomes."
    cfg = {"question": q, "source_verification": {
        "status": "MODEL_REVIEW_NO_ISSUES"},
        "ai6_ai5_scope_review": True,
        "research_dimensions": []}
    answer = {"title": "Findings", "body": "The report has outcomes. [[WEB-CITY]]",
              "draft": "", "table": {"title": "", "columns": [], "rows": []},
              "open_questions": [], "source_ids": ["WEB-CITY"]}
    monkeypatch.setattr(engine, "review_scope", lambda *args: {
        "status": "UNAVAILABLE", "items": [], "missing_requests": []})
    monkeypatch.setattr(engine, "main_answer_evidence_gaps", lambda *args: [])
    monkeypatch.setattr(engine, "undiscussed_comparative_observations",
                        lambda *args: [])
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda *args: pytest.fail("No rewrite during review outage"))
    result = ai5_replica._ai5_completeness_parity(
        answer, cfg, {"user_request": q}, PAGES, "READ_SOURCES_AVAILABLE",
        "key", "model", "base", "English")
    assert result is answer
    assert cfg["source_verification"]["ai5_scope_review"] == "UNAVAILABLE"
    assert cfg["source_verification"]["ai5_scope_revision"] == (
        "COVERAGE_NOT_VERIFIED_RETAINED_AUDITED_DRAFT")


def test_specialist_legal_input_preserved(monkeypatch):
    q = "What is the difference between two report-handling plenary stages?"
    cfg = {"question": q, "today": "2026-12-28", "mode": "GENERAL_RESEARCH",
           "action_mode": "OPERATIONAL", "source_mode": "WEB_ONLY",
           "recent": False, "source_support_audit_required": False,
           "qa04_plenary_comparison": True}
    saved = []
    value = {"title": "Legal", "body": "This is a legal explanation.",
             "draft": "", "table": {"title": "", "columns": [], "rows": []},
             "open_questions": [], "source_ids": []}
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda ctx, *args: (saved.append(ctx) or value, "COMPLETE"))
    ai5_replica.synthesize(cfg, PAGES, "READ_SOURCES_AVAILABLE", {},
                           "key", "model", "base")
    assert saved
    assert "read_evidence_for_requested_parts_not_verification" not in saved[0]
