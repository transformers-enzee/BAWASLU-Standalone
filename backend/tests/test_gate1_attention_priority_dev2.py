import unittest
from types import SimpleNamespace

from app.inbox_gate1_attention_v1882 import attention_reasons


def source(text="Saved source text", url="https://example.test/post", source_id=101):
    return SimpleNamespace(id=source_id, text_content=text, canonical_url=url)


def assessment(relevance="RELEVANT", signals="[]", topics='["Electoral Operations"]'):
    return SimpleNamespace(
        id=7,
        model_version="TEST_MODEL",
        relevance_label=relevance,
        topic_labels_json=topics,
        potential_issue_signals_json=signals,
    )


def label(action="CHECK_RELEVANT_EVIDENCE", relevance="RELEVANT", confidence=0.9):
    return {"action": action, "relevance": relevance, "relevance_confidence": confidence}


def state(status="NEEDS_REVIEW"):
    return {"information_review_status": status, "information_review_stale": status == "REVALIDATION_REQUIRED"}


class AttentionPriorityTests(unittest.TestCase):
    def codes(self, *args, **kwargs):
        return {item["code"] for item in attention_reasons(*args, **kwargs)}

    def test_unassessed_remains_attention(self):
        result = self.codes(label("VERIFY_UNASSESSED", "UNASSESSED", None),
                            state(), source(), None, 21)
        self.assertIn("UNASSESSED", result)

    def test_uncertain_remains_attention(self):
        result = self.codes(label("REVIEW_UNCERTAIN", "UNCERTAIN", 0.8),
                            state(), source(), assessment("UNCERTAIN"), 21)
        self.assertIn("UNCERTAIN", result)

    def test_current_not_relevant_resolves_ai_triage(self):
        result = self.codes(label("SPOT_CHECK_EXCLUDED", "IRRELEVANT", 0.95),
                            state(), source(source_id=100), assessment("IRRELEVANT"), 21,
                            {"election_relevance": "NOT_RELEVANT"},
                            officer_decision_current=True)
        self.assertNotIn("LOW_CONFIDENCE_EXCLUSION", result)
        self.assertNotIn("EXCLUDED_QUALITY_SAMPLE", result)

    def test_current_relevant_non_violation_resolves_ai_triage(self):
        result = self.codes(label("CHECK_RELEVANT_EVIDENCE", "RELEVANT", 0.95),
                            state(), source(), assessment(), 21,
                            {"election_relevance": "RELEVANT",
                             "violation_assessment": "NON_VIOLATION"},
                            officer_decision_current=True)
        self.assertEqual(result, set())

    def test_final_not_relevant_decision_keeps_bounded_qa_sample(self):
        from app.inbox_gate1_attention_v1882 import _sampled_exclusion
        sampled_id = next(source_id for source_id in range(1, 1000)
                          if _sampled_exclusion(21, source_id))
        result = self.codes(label("SPOT_CHECK_EXCLUDED", "IRRELEVANT", 0.95),
                            state(), source(source_id=sampled_id),
                            assessment("IRRELEVANT"), 21,
                            {"election_relevance": "NOT_RELEVANT"},
                            officer_decision_current=True)
        self.assertIn("EXCLUDED_QUALITY_SAMPLE", result)

    def test_current_potential_violation_remains_priority(self):
        result = self.codes(label(), state("OFFICER_VERIFIED"), source(), assessment(), 21,
                            {"election_relevance": "RELEVANT",
                             "violation_assessment": "POTENTIAL_VIOLATION"},
                            officer_decision_current=True)
        self.assertIn("POTENTIAL_VIOLATION_OPERATIONAL", result)

    def test_uncertain_officer_decision_remains_pending(self):
        result = self.codes(label(), state(), source(), assessment(), 21,
                            {"election_relevance": "UNCERTAIN"},
                            officer_decision_current=True)
        self.assertIn("OFFICER_DECISION_PENDING", result)

    def test_stale_officer_decision_remains_attention(self):
        result = self.codes(label(), state(), source(), assessment(), 21,
                            {"election_relevance": "RELEVANT",
                             "violation_assessment": "NON_VIOLATION"},
                            officer_decision_current=False)
        self.assertIn("OFFICER_DECISION_STALE", result)

    def test_held_status_is_independent_attention_reason(self):
        result = self.codes(label(), state("HELD"), source(), assessment(), 21,
                            {"election_relevance": "NOT_RELEVANT"},
                            officer_decision_current=True)
        self.assertIn("HELD_FOR_VERIFICATION", result)

    def test_revalidation_status_is_independent_attention_reason(self):
        result = self.codes(label(), state("REVALIDATION_REQUIRED"), source(), assessment(), 21,
                            {"election_relevance": "NOT_RELEVANT"},
                            officer_decision_current=True)
        self.assertIn("REVALIDATION_REQUIRED", result)

    def test_missing_both_source_text_and_link_remains_attention(self):
        result = self.codes(label(), state(), source("", ""), assessment(), 21)
        self.assertIn("MISSING_PRIMARY_EVIDENCE", result)

    def test_low_confidence_relevant_remains_attention(self):
        result = self.codes(label(confidence=0.4), state(), source(), assessment(), 21)
        self.assertIn("LOW_RELEVANCE_CONFIDENCE", result)


if __name__ == "__main__":
    unittest.main()
