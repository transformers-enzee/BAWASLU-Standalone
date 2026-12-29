"""Phase 4.6 evidence-first selection follow-up protection.

QA fixture intentionally mirrors real headings and multi-facet requests while
using fictional products. No external services, frozen-brain edits, AI5 changes,
DANIA changes, Docker publishing or staging deployment are required.
"""
import pytest
from app.ai6 import followup_quality, evidence_guidance, ai5_replica, verification

QUESTION = (
    "Based on the technologies you mentioned, which one would be most "
    "effective for monitoring election violations on social media, and why? "
    "Explain its strengths, weaknesses, and practical applications."
)
PRIOR_HEADINGS = (
    "### FieldWatch: incident supervision\n\n"
    "FieldWatch receives field observations. [[WEB-T-A]]\n\n"
    "### CitizenReport: public reporting\n\n"
    "CitizenReport allows users to submit complaints. [[WEB-T-B]]\n\n"
    "### CaseDesk: dispute handling\n\n"
    "CaseDesk handles case files. [[WEB-T-C]]\n\n"
    "### Unified Data Hub and the integration dashboard\n\n"
    "This is an integration dashboard. [[WEB-T-D]]\n\n"
    "### How systems work\n\nThey are separate applications."
)


def source(sid, excerpt, *, source_type="PUBLIC_OFFICIAL", read="READ"):
    return {
        "id": sid,
        "type": source_type,
        "read_status": read,
        "title": "Titles are not evidence of system capability",
        "url": "https://example.org/" + sid,
        "excerpt": excerpt,
    }


def sources():
    return [
        source(
            "WEB-T-A", "FieldWatch records observations from polling teams "
            "during elections. The system supports supervision reporting "
            "rather than automated classification of online posts."),
        source(
            "WEB-T-B", "The CitizenReport public application receives "
            "reports from citizens, records report details, and passes "
            "them to staff for manual checking and verification."),
        source(
            "WEB-T-C", "CaseDesk is an application that records dispute "
            "submissions and the progress of a formal dispute case."),
        source(
            "WEB-T-D", "The Unified Data Hub dashboard collects data from "
            "several official applications for viewing and reporting "
            "without independently detecting violations."),
    ]


def answer(body):
    return {"title": "Evidence-based options", "body": body,
            "draft": "", "source_ids": ["WEB-T-B"],
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": []}


def test_real_live_markdown_headings_resolve_specific_technology_names():
    past = {"answer": {"body": PRIOR_HEADINGS}}
    names = followup_quality.referent_names(past)
    assert names == ["FieldWatch", "CitizenReport", "CaseDesk",
                     "Unified Data Hub"]
    assert "How systems work" not in names
    assert followup_quality.reference_context(past)[
        "previously_listed_candidate_labels_for_comparison_not_proof"] == names


def test_original_bold_bullets_and_nonselection_prompts_are_unchanged():
    past = {"answer": {"body":
        "- **FieldWatch — field supervision.** [[WEB-T-A]]\n"
        "- **CitizenReport.** [[WEB-T-B]]\n"
        "## Limitations\n"
        "The platforms are different."}}
    assert followup_quality.referent_names(past) == [
        "FieldWatch", "CitizenReport"]
    assert not followup_quality.decision_request(
        "Explain field reporting systems, their limitations, and improvements.")


def test_candidate_sources_are_actual_eligible_read_passages_not_prior_claims():
    past = {"answer": {"body": PRIOR_HEADINGS}}
    rows = sources() + [
        source("WEB-PRIVATE", "CitizenReport is a secret tool managed by "
               "private records in a secure internal organization.",
               source_type="SAVED_INTERNAL"),
        source("WEB-UNREAD", "CitizenReport monitors all online accounts "
               "automatically and instantly without staff or evidence.",
               read="SEARCH_RESULT_SNIPPET"),
        source("WEB-TITLE", "There is no system-specific detail in this "
               "READ passage, only a general statement about oversight."),
    ]
    out = followup_quality.candidate_read_evidence(
        followup_quality.referent_names(past), rows)
    assert [x["candidate_label_from_previous_answer_not_proof"]
            for x in out] == [
        "FieldWatch", "CitizenReport", "CaseDesk", "Unified Data Hub"]
    for row in out:
        assert row["read_support_status"] == "NAMED_IN_READ_PASSAGE"
        assert row["read_passages"]
        assert all(item["id"] not in ("WEB-PRIVATE", "WEB-UNREAD",
                                      "WEB-TITLE")
                   for item in row["read_passages"])
    citizen = next(x for x in out if x[
        "candidate_label_from_previous_answer_not_proof"] == "CitizenReport")
    assert citizen["read_passages"][0]["id"] == "WEB-T-B"
    assert "secret tool" not in str(out)
    assert "all online accounts" not in str(out)


def test_absent_candidate_is_not_fabricated_from_heading_or_title():
    out = followup_quality.candidate_read_evidence(
        ["SomeImaginedTool"], sources() + [
            source("WEB-NOMATCH", "Published material focuses on "
                   "the general oversight process, not on this named tool."),
        ])
    assert out == [{
        "candidate_label_from_previous_answer_not_proof": "SomeImaginedTool",
        "read_passages": [],
        "read_support_status": "NO_NAMED_READ_PASSAGE"
    }]


def test_selection_recovery_has_four_separate_supported_read_dimensions():
    plan = evidence_guidance.requested_part_evidence(
        QUESTION, sources(), selection_followup=True)
    found = {x["requested_part"]: x for x in plan}
    assert {"option_capabilities", "strengths", "weaknesses",
            "practical_applications"}.issubset(found)
    assert all(found[k]["evidence_status"] == "READ_PASSAGE_FOUND"
               for k in ("option_capabilities", "strengths",
                         "weaknesses", "practical_applications"))
    for item in found.values():
        for passage in item["candidate_passages_not_verified_claims"]:
            assert passage["id"] in {s["id"] for s in sources()}
            assert passage["read_excerpt"]
    # Existing first-turn and non-selection coverage must not change.
    ordinary = evidence_guidance.requested_part_evidence(QUESTION, sources())
    assert not any(x["requested_part"] == "option_capabilities" for x in ordinary)
    assert not any(x["requested_part"] == "strengths" for x in ordinary)
    assert not any(x["requested_part"] == "practical_applications" for x in ordinary)


def test_selection_final_explanation_is_generated_then_independently_audited(
        monkeypatch):
    cfg = {
        "question": QUESTION, "recent": False,
        "qa04_plenary_comparison": False,
        "ai6_selection_followup": True,
        "followup_referent_names": ["FieldWatch", "CitizenReport", "CaseDesk"],
        "source_verification": {},
    }
    generated = answer(
        "No single best technology can be established from the available "
        "reports because these systems serve different purposes. "
        "The **CitizenReport** app receives reports for manual verification. "
        "[[WEB-T-B]]\n\n"
        "**Strengths:** CitizenReport enables public submissions. [[WEB-T-B]]\n"
        "**Weaknesses:** no source in this research establishes that it "
        "automatically detects social-media violations.\n"
        "**Practical applications:** CitizenReport can be used to receive "
        "a tip and send it to reviewers. [[WEB-T-B]]"
    )
    calls = []
    def generate(context, *args):
        calls.append(("generate", context))
        return generated, "COMPLETE"
    def audit(candidate, evidence, question, *args):
        calls.append(("audit", [x["id"] for x in evidence]))
        assert question == QUESTION
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
    monkeypatch.setattr(ai5_replica, "_generate_request", generate)
    monkeypatch.setattr(verification, "review", audit)
    recovered = ai5_replica._recover_explanatory_answer(
        cfg, sources(), {"user_request": QUESTION}, "READ_SOURCES_AVAILABLE",
        "English", "key", "model", "base")
    assert recovered and "CitizenReport" in recovered["body"]
    assert [x[0] for x in calls] == ["generate", "audit"]
    request = calls[0][1]
    assert "selection_followup_recovery_instructions" in request
    parts = {x["requested_part"] for x in
             request["read_evidence_for_each_requested_part"]}
    assert {"option_capabilities", "strengths", "weaknesses",
            "practical_applications"}.issubset(parts)
    assert cfg["source_verification"]["independently_model_verified"] is True


def test_independent_audit_rejection_never_releases_generated_unsupported_text(
        monkeypatch):
    cfg = {"question": QUESTION, "recent": False,
           "qa04_plenary_comparison": False,
           "ai6_selection_followup": True, "source_verification": {}}
    fabricated = answer("CitizenReport automatically convicts thousands "
                        "of users without review. [[WEB-T-B]]")
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda *args: (fabricated, "COMPLETE"))
    monkeypatch.setattr(verification, "review",
                        lambda *args: {"status": "UNSUPPORTED_CLAIMS",
                                       "issues": []})
    assert ai5_replica._recover_explanatory_answer(
        cfg, sources(), {"user_request": QUESTION},
        "READ_SOURCES_AVAILABLE", "English",
        "key", "model", "base") is None
    assert cfg["explanatory_recovery"]["audit_status"] == "UNSUPPORTED_CLAIMS"


def test_specialist_and_first_turn_selection_packets_remain_opt_in():
    query = "Explain the supervision process and relevant legal duties."
    assert evidence_guidance.requested_part_evidence(
        query, sources(), selection_followup=False) == (
        evidence_guidance.requested_part_evidence(query, sources()))
    assert followup_quality.candidate_read_evidence(
        [], sources()) == []
