"""AI6 meaning-first answer guidance: isolated, model-free acceptance checks.

These validate the synthesis instructions only; they are not proof that an
external model produced a sufficiently complete or source-supported answer.
"""
import pytest
from app.ai6 import evidence_guidance


@pytest.mark.parametrize("question", [
    "Does an election authority have overseas offices? Where and what do they do?",
    "Why do satellite readings matter for coastal flood warnings?",
    "Jelaskan peranan pengawas dan bukti hukumnya.",
    "Terangkan kelebihan dan kekangan pemantauan.",
])
def test_answer_guidance_requires_meaning_not_longer_lists(question):
    result = evidence_guidance.general_answer_contract(question, True)
    assert result["latest_question"] == question
    assert len(result["requirements"]) == 5
    requirements = " ".join(result["requirements"]).lower()
    for phrase in ("what", "how", "read evidence", "why it matters",
                   "requested part", "exact eligible read", "forced length"):
        assert phrase in requirements


def test_explanation_pattern_requires_claim_support_and_user_significance():
    result = evidence_guidance.general_answer_contract(
        "What were the findings and why do they matter?", True)
    steps = result["explanation_standard"]["pattern"]
    assert len(steps) == 4
    assert [step.split(":")[0] for step in steps] == [
        "FINDING", "SUPPORT", "EXPLANATION", "SIGNIFICANCE"]
    assert result["explanation_standard"]["not_a_fixed_template"] is True
    assert "do not add empty sections" in (
        result["explanation_standard"]["simple_question_rule"])


def test_temporal_status_never_conflates_historical_and_current_presence():
    result = evidence_guidance.general_answer_contract(
        "Where are overseas supervisors currently operating?", True)
    guidance = " ".join(result["time_and_certainty"]).lower()
    for phrase in ("source was published", "event happened",
                   "historical appointments", "currently governing",
                   "what it does not"):
        assert phrase in guidance


def test_missing_sources_are_not_represented_as_verified_or_invented():
    empty = evidence_guidance.general_answer_contract(
        "What happened, and can you give examples?", False)
    supported = evidence_guidance.general_answer_contract(
        "What happened, and can you give examples?", True)
    assert empty["available_evidence"] == "NO_READ_PUBLIC_EVIDENCE"
    assert supported["available_evidence"] == "READ_PUBLIC_EVIDENCE"
    text = " ".join(empty["requirements"] + empty["time_and_certainty"]).lower()
    assert "disclose the exact gap" in text
    assert "do not invent an update" in text
    assert "hypothetical examples" in text
