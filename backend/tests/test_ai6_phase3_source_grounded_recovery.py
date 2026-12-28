"""Phase 3: evidence-specific answer repair, completeness, and source fallback.

Model-free; no live provider, Render, Supabase or Docker. These tests do NOT
claim live answer quality acceptance or relax citation verification.
"""
import copy

import pytest

from app.ai6 import ai5_replica, evidence_guidance, recovery, verification


Q_EN = ("Does this election agency have supervisory offices abroad? "
        "Which countries and cities have them, what are their duties, "
        "and are these offices permanent or temporary?")
Q_ID = ("Apakah kantor pengawas pemilu di luar negeri bersifat tetap "
        "atau sementara, dan di mana lokasinya?")
Q_MY = ("Adakah pejabat penyeliaan pilihan raya di luar negara "
        "bersifat tetap atau sementara, dan di mana lokasinya?")


def row(sid, text, status="READ", kind="PUBLIC_OFFICIAL"):
    return {
        "id": sid, "type": kind, "read_status": status,
        "url": "https://example.org/evidence/" + sid,
        "title": "Synthetic public page; not independent evidence",
        "excerpt": text,
    }


OFFICE = row(
    "WEB-OFFICE", "Overseas election supervisory offices coordinate "
    "administrative work in foreign jurisdictions. These supervisory "
    "offices also handle communications during election monitoring.")
CITY = row(
    "WEB-CITY", "Overseas election monitoring teams have recorded their "
    "activities in several named cities and foreign countries. "
    "Each published geographic record describes its reporting location.")
DUTIES = row(
    "WEB-DUTIES", "Overseas election supervisors are responsible for "
    "monitoring voting activities and documenting reports. "
    "Their responsibilities are described by election officials.")
TEMP = row(
    "WEB-TEMP", "Overseas election monitoring teams were appointed "
    "temporarily for a particular election period. "
    "The appointment was time-limited rather than permanent.")


@pytest.mark.parametrize("question", [Q_EN, Q_ID, Q_MY])
def test_status_duration_is_an_independent_requested_part(question):
    parts = evidence_guidance.requested_part_evidence(
        question, [OFFICE, CITY, DUTIES, TEMP])
    found = {part["requested_part"]: part for part in parts}
    assert "operational_status" in found
    assert found["operational_status"]["evidence_status"] == "READ_PASSAGE_FOUND"
    assert any(p["id"] == "WEB-TEMP" for p in found[
        "operational_status"]["candidate_passages_not_verified_claims"])


def test_temporal_status_not_inferred_from_office_presence():
    parts = evidence_guidance.requested_part_evidence(Q_EN, [OFFICE, CITY])
    by_name = {p["requested_part"]: p for p in parts}
    assert by_name["institutional_presence"]["evidence_status"] == (
        "READ_PASSAGE_FOUND")
    assert by_name["operational_status"]["evidence_status"] == (
        "NO_MATCHING_READ_PASSAGE")
    plan = evidence_guidance.source_grounded_repair_plan(
        Q_EN, [OFFICE, CITY], {"status": "UNSUPPORTED_CLAIMS"})
    assert "operational_status" in plan[
        "requested_parts_without_matching_read_evidence"]
    assert plan["status"] == "REPAIR_GUIDANCE_NOT_CLAIM_VERIFICATION"


def test_repair_plan_is_topic_neutral_and_does_not_promote_unread_sources():
    q = ("Are coastal research stations temporary, and what are the "
         "limitations of their monitoring methods?")
    present = row("WEB-COAST", "The coastal research station was "
                  "established temporarily for the seasonal monitoring "
                  "program. The scientific station collected water records.")
    private = row("WEB-PRIVATE", "Researchers report monitoring "
                  "limitations in publicly accessible coastal regions. "
                  "The research study described the technical issues.",
                  kind="PRIVATE")
    unread = row("WEB-UNREAD", "The limitations of coastal monitoring "
                 "include missing measurements during storms. "
                 "Observations are difficult in poor weather.",
                 status="SNIPPET_ONLY")
    plan = evidence_guidance.source_grounded_repair_plan(
        q, [present, private, unread], {
            "status": "UNSUPPORTED_CLAIMS",
            "issues": [{"line_index": 0, "reason": "Unsupported detail."}]})
    supported = plan["requested_parts_with_candidate_read_evidence"]
    source_ids = {
        sid for part in supported
        for sid in part["candidate_read_source_ids_not_verified"]}
    assert source_ids <= {"WEB-COAST"}
    assert "WEB-PRIVATE" not in str(plan)
    assert "WEB-UNREAD" not in str(plan)
    assert plan["audit_issues_to_correct_not_evidence"] == [
        {"line_index": 0, "reason": "Unsupported detail."}]
    assert any("historical dates" in rule for rule in plan["rules"])


def cfg(question=Q_EN):
    return {
        "question": question, "today": "2026-12-28",
        "mode": "GENERAL_RESEARCH", "action_mode": "OPERATIONAL",
        "source_mode": "WEB_ONLY", "research_dimensions": [],
        "recent": False, "source_support_audit_required": True,
        "ai6_ai5_scope_review": False,
    }


def answer(text):
    return {
        "title": "Observed results", "body": text, "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [], "source_ids": ["WEB-TEMP"],
    }


def test_unsupported_draft_correction_receives_read_part_repair_plan(
        monkeypatch):
    drafts = [
        answer("The office is permanently staffed in every country. "
               "[[WEB-TEMP]]"),
        answer("The official source reports an overseas monitoring team "
               "appointed temporarily for an election period. [[WEB-TEMP]]"),
    ]
    contexts = []

    def generate(context, *_args):
        contexts.append(copy.deepcopy(context))
        return drafts.pop(0), "COMPLETE"

    monkeypatch.setattr(ai5_replica, "_generate_request", generate)
    monkeypatch.setattr(
        verification, "review",
        lambda value, *_args: {
            "status": ("UNSUPPORTED_CLAIMS"
                       if "permanently staffed" in value["body"]
                       else "MODEL_REVIEW_NO_ISSUES"),
            "issues": ([{"line_index": 0,
                        "statement": "Permanently staffed.",
                        "reason": "Not supported by READ passage."}]
                       if "permanently staffed" in value["body"] else []),
        })
    result, status = ai5_replica.synthesize(
        cfg(), [TEMP], "READ_SOURCES_AVAILABLE", {}, "key", "model", "base")
    assert status == "COMPLETE"
    assert len(contexts) == 2
    assert "temporarily" in result["body"]
    assert "permanently staffed" not in result["body"]
    repair = contexts[1]["source_grounded_repair_plan_not_verification"]
    assert repair["status"] == "REPAIR_GUIDANCE_NOT_CLAIM_VERIFICATION"
    assert repair["audit_issues_to_correct_not_evidence"][0][
        "line_index"] == 0
    assert "operational_status" in {
        row["requested_part"]
        for row in repair["requested_parts_with_candidate_read_evidence"]}
    assert cfg is not None


def test_evidence_first_rebuild_receives_same_scope_safety(monkeypatch):
    bad = answer("The office is permanently staffed in every country. "
                 "[[WEB-TEMP]]")
    good = answer("The official record describes a temporary overseas "
                  "monitoring team for the election period. [[WEB-TEMP]]")
    drafts = [bad, bad, good]
    contexts = []

    def generate(context, *_args):
        contexts.append(copy.deepcopy(context))
        return drafts.pop(0), "COMPLETE"

    monkeypatch.setattr(ai5_replica, "_generate_request", generate)
    monkeypatch.setattr(
        verification, "review", lambda candidate, *_args: {
            "status": ("UNSUPPORTED_CLAIMS"
                       if "permanently staffed" in candidate["body"]
                       else "MODEL_REVIEW_NO_ISSUES"),
            "issues": ([{"line_index": 0, "statement": "Permanent.",
                        "reason": "Unsupported temporal assertion."}]
                       if "permanently staffed" in candidate["body"] else []),
        })
    result, status = ai5_replica.synthesize(
        cfg(), [TEMP], "READ_SOURCES_AVAILABLE", {}, "key", "model", "base")
    assert status == "COMPLETE"
    assert "temporary" in result["body"]
    assert len(contexts) == 3
    assert contexts[2]["prior_failed_drafts_not_evidence"] is True
    assert contexts[2][
        "source_grounded_repair_plan_not_verification"]["status"] == (
            "REPAIR_GUIDANCE_NOT_CLAIM_VERIFICATION")


def test_last_resort_stays_explicitly_unaudited_and_shows_missing_parts():
    result = recovery.bounded_read_excerpts(
        Q_EN, [OFFICE, CITY], "English")
    assert result is not None
    assert "Partial answer" in result["body"]
    assert result["human_review_required"] is True
    assert "operational_status" in str(result["open_questions"])
    assert set(result["source_ids"]) <= {"WEB-OFFICE", "WEB-CITY"}
    for line in result["body"].splitlines():
        if line.startswith("“"):
            sid = line.rsplit("[[", 1)[-1].split("]]")[0]
            matched = {x["id"]: x for x in [OFFICE, CITY]}[sid]
            assert line.split("”", 1)[0][1:] in matched["excerpt"]


def test_last_resort_prefers_facets_without_inventing_facts():
    result = recovery.bounded_read_excerpts(
        Q_EN, [OFFICE, CITY, DUTIES, TEMP], "English", max_sources=4)
    assert result is not None
    assert "WEB-TEMP" in result["source_ids"]
    assert "WEB-CITY" in result["source_ids"]
    assert len(result["source_ids"]) <= 4
    assert result["human_review_required"] is True
    assert result["actions_executed"] is False
