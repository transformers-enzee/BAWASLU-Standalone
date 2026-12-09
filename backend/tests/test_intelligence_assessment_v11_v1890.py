"""V1.1 compatibility and review-routing regression tests (offline)."""
import json
from types import SimpleNamespace

from app.intelligence_assessment_v11 import project_assessment, OPERATIONS, REPUTATION
from app.inbox_gate1_attention_v1882 import attention_reasons

SOURCE = "Warga melaporkan dugaan politik uang pada kampanye dan mengkritik BAWASLU."
SIGNAL = {"category_id": 5, "signal_type": "REPORTED_INCIDENT",
          "evidence_quote": "Warga melaporkan dugaan politik uang pada kampanye",
          "time_context": "UNKNOWN"}


def assessment(topics=None, signals=None, label="RELEVANT", model="fixture"):
    return SimpleNamespace(topic_labels_json=json.dumps(topics if topics is not None else []),
                           potential_issue_signals_json=json.dumps(signals if signals is not None else []),
                           relevance_label=label, assessment_version=1, model_version=model)


def test_dual_categories_and_review_requirement():
    out = project_assessment(assessment(["Campaign Rules", "BAWASLU Reputation"], [SIGNAL]), SOURCE)
    assert out["categories"] == [OPERATIONS, REPUTATION]
    assert out["violation_screening"] == "POTENTIAL_VIOLATION"
    assert out["requires_human_review"] is True
    assert out["legal_violation_confirmed"] is False
    assert out["publication_authorized"] is False


def test_nonviolation_and_reputation_are_not_automatic_violations():
    for topic, category, screening in (
        ("Voter Registration", OPERATIONS, "NO_POTENTIAL_VIOLATION_IDENTIFIED"),
        ("BAWASLU Reputation", REPUTATION, "NOT_APPLICABLE"),
    ):
        out = project_assessment(assessment([topic]), SOURCE)
        assert out["categories"] == [category]
        assert out["violation_screening"] == screening
        assert out["requires_human_review"] is False


def test_unsupported_quote_is_not_a_clean_negative():
    out = project_assessment(assessment(["Campaign Rules"], [
        {**SIGNAL, "evidence_quote": "Invented claim not present in source"}
    ]), SOURCE)
    assert out["violation_screening"] == "UNDETERMINED"
    assert out["requires_human_review"]
    assert not out["potential_violation_signals"]


def test_signal_relevance_conflict_and_missing_saved_data():
    out = project_assessment(assessment([], [SIGNAL], "IRRELEVANT"), SOURCE)
    assert out["requires_human_review"]
    assert "SIGNAL_RELEVANCE_CONFLICT" in out["review_reasons"]
    broken = assessment(["Campaign Rules"])
    broken.potential_issue_signals_json = "{invalid"
    out = project_assessment(broken, SOURCE)
    assert out["violation_screening"] == "UNDETERMINED"
    assert "SCREENING_DATA_UNAVAILABLE" in out["review_reasons"]


def test_unassessed_and_legacy_pending_are_not_clean():
    assert project_assessment(None, SOURCE)["violation_screening"] == "UNDETERMINED"
    out = project_assessment(assessment(["Campaign Rules"], model="PRISM_PENDING_OPENAI"), SOURCE)
    assert out["classification_status"] == "UNDETERMINED"
    assert out["violation_screening"] == "UNDETERMINED"


def test_all_flagged_potential_violations_enter_attention_even_high_confidence():
    source = SimpleNamespace(id=1, text_content=SOURCE, canonical_url="https://example.invalid/post")
    label = {"relevance": "RELEVANT", "relevance_confidence": "0.99",
             "action": "CHECK_RELEVANT_EVIDENCE"}
    saved = assessment(["Campaign Rules"], [SIGNAL])
    reasons = attention_reasons(label, {"information_review_status": "NEEDS_REVIEW"},
                                source, saved, 9)
    assert "POTENTIAL_VIOLATION_REVIEW_REQUIRED" in {r["code"] for r in reasons}
    assert not attention_reasons(label, {"information_review_status": "OFFICER_VERIFIED"},
                                 source, saved, 9)
    reasons = attention_reasons(label, {"information_review_status": "REVALIDATION_REQUIRED"},
                                source, saved, 9)
    assert "POTENTIAL_VIOLATION_REVIEW_REQUIRED" in {r["code"] for r in reasons}
