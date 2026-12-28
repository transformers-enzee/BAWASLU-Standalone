"""AI6 active AI5-replica presentation guidance: offline and topic-neutral QA.

Tests only the actual synthesis context and isolation boundaries; they
cannot certify the substantive quality of a live model answer.
"""
import copy

import pytest

from app.ai6 import ai5_replica


def cfg(question, **extra):
    return {
        "question": question,
        "today": "2026-12-28",
        "mode": "GENERAL_RESEARCH",
        "action_mode": "OPERATIONAL",
        "source_mode": "WEB_ONLY",
        "research_dimensions": [],
        "recent": False,
        **extra,
    }


def capture(monkeypatch, question, *, history=(), extra=None):
    posted = []

    def offline_generate(context, *_args):
        posted.append(copy.deepcopy(context))
        return None, "MODEL_TIMEOUT"

    monkeypatch.setattr(ai5_replica, "_generate_request", offline_generate)
    result, status = ai5_replica.synthesize(
        cfg(question, **(extra or {})), [], "NOT_NEEDED", {},
        "offline-key", "offline-model", "https://mock.invalid",
        history=history)
    assert result is None and status == "MODEL_TIMEOUT"
    assert len(posted) == 1  # No extra generation call merely for styling.
    return posted[0]


@pytest.mark.parametrize("question,kind,depth", [
    ("Does the agency operate abroad, and where are its regional offices?",
     "general_explanation", "balanced"),
    ("What is the legal basis for election supervisory jurisdiction?",
     "legal", "substantial"),
    ("Explain the process of detecting and preventing election violations.",
     "operational_explanation", "balanced"),
    ("Compare election monitoring in Indonesia and Malaysia.",
     "comparative", "substantial"),
    ("Explain the effects of coastal flooding briefly.",
     "general_explanation", "concise_but_complete"),
])
def test_active_replica_receives_question_adaptive_depth(
        monkeypatch, question, kind, depth):
    context = capture(monkeypatch, question)
    contract = context["presentation_contract"]
    assert contract["kind"] == kind
    assert contract["depth"] == depth
    assert contract["instructions"]
    assert context["universal_answer_quality_guidance"][
        "status"] == "ANSWER_QUALITY_GUIDANCE_NOT_SOURCE_EVIDENCE"
    assert context["source_mode"] == "WEB_ONLY"
    assert context["approval_required"] is True


def test_authorized_followup_adapts_depth_without_treating_history_as_evidence(
        monkeypatch):
    context = capture(
        monkeypatch, "Please explain further why those findings matter.",
        history=[{"question": "What did the survey find?",
                  "answer": "Earlier assistant summary, not public evidence."}])
    contract = context["presentation_contract"]
    assert contract["is_followup"] is True
    assert contract["depth"] == "expanded_followup"
    assert context["sources"] == []
    assert context["prior_conversation_not_independent_evidence"]


def test_general_answer_keeps_temporal_guard_and_meaningful_guidance(
        monkeypatch):
    context = capture(
        monkeypatch, "What were the historical offices and are they still active?")
    guidance = context["universal_answer_quality_guidance"]
    assert [x.split(":")[0] for x in guidance[
        "explanation_standard"]["pattern"]] == [
            "FINDING", "SUPPORT", "EXPLANATION", "SIGNIFICANCE"]
    assert any("historical appointments" in entry for entry in
               guidance["time_and_certainty"])
    assert guidance["available_evidence"] == "NO_READ_PUBLIC_EVIDENCE"


def test_specialist_qa04b_prompt_input_not_changed(monkeypatch):
    context = capture(
        monkeypatch,
        "Compare the initial and later plenary for a Pemilu violation report.",
        extra={"qa04_plenary_comparison": True})
    assert "presentation_contract" not in context
    assert "universal_answer_quality_guidance" not in context
    assert "source_grounded_answer_plan" not in context
    assert "read_evidence_for_requested_parts_not_verification" not in context
