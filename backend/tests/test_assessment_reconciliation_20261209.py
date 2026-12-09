"""Synthetic regression for deterministic reconciliation and routing."""
import unittest

from app.assessment_reconciliation_20261209 import (
    HR_MISMATCH, HR_MISSING, HR_VIOLATION, reconcile, route,
)


def layer(relevance="RELEVANT", screening=None, candidates=None, location=None, critical=None):
    return {"relevance": {"relevance": relevance},
            "screening": screening or {"V08": "NO_INDICATION"},
            "candidates": candidates or [],
            "location": location,
            "critical_missing": critical or []}


class ReconciliationTests(unittest.TestCase):
    def test_agreement_when_layers_match(self):
        result = reconcile(layer(), layer())
        self.assertEqual(result["agreement"], "AGREE")
        self.assertEqual(result["mismatches"], [])

    def test_relevance_disagreement_is_material(self):
        result = reconcile(layer("RELEVANT"), layer("IRRELEVANT"))
        self.assertEqual(result["agreement"], "MATERIAL")
        self.assertIn("relevance", result["mismatches"])

    def test_violation_disagreement_is_material(self):
        result = reconcile(layer(screening={"V08": "POSSIBLE"}), layer(screening={"V08": "NO_INDICATION"}))
        self.assertEqual(result["agreement"], "MATERIAL")
        self.assertIn("violations", result["mismatches"])

    def test_candidate_and_location_differences_are_minor(self):
        result = reconcile(layer(candidates=["C01"], location={"province_code": "11"}),
                           layer(candidates=["C02"], location={"province_code": "12"}))
        self.assertEqual(result["agreement"], "MINOR")
        self.assertEqual(sorted(result["mismatches"]), ["candidates", "location"])

    def test_unresolved_context_difference_is_minor(self):
        result = reconcile(layer(screening={"V08": "NEEDS_CONTEXT"}), layer(screening={"V08": "NO_INDICATION"}))
        self.assertEqual(result["agreement"], "MINOR")

    def test_invalid_screening_state_rejected(self):
        with self.assertRaises(ValueError):
            reconcile(layer(screening={"V08": "MAYBE"}), layer())

    def test_missing_layer_field_rejected(self):
        with self.assertRaises(ValueError):
            route({"relevance": {"relevance": "RELEVANT"}}, layer())


class RoutingTests(unittest.TestCase):
    def test_clear_when_relevant_and_agreed(self):
        result = route(layer(), layer())
        self.assertEqual(result["target"], "AUTO_CLEAR")
        self.assertEqual(result["reason_codes"], [])

    def test_plausible_violation_goes_to_inbox(self):
        result = route(layer(screening={"V08": "POSSIBLE"}), layer(screening={"V08": "POSSIBLE"}))
        self.assertEqual(result["target"], "INTEL_INBOX")
        self.assertEqual(result["reason_codes"], [HR_VIOLATION])

    def test_single_layer_violation_is_human_review(self):
        result = route(layer(screening={"V08": "POSSIBLE"}), layer(screening={"V08": "NO_INDICATION"}))
        self.assertEqual(result["target"], "HUMAN_REVIEW")
        self.assertEqual(result["reason_codes"], [HR_MISMATCH])

    def test_relevance_disagreement_is_human_review(self):
        result = route(layer("RELEVANT"), layer("IRRELEVANT"))
        self.assertEqual(result["target"], "HUMAN_REVIEW")
        self.assertEqual(result["reason_codes"], [HR_MISMATCH])

    def test_both_irrelevant_is_discarded(self):
        result = route(layer("IRRELEVANT"), layer("IRRELEVANT"))
        self.assertEqual(result["target"], "DISCARD")
        self.assertEqual(result["reason_codes"], [])

    def test_undetermined_relevance_needs_review(self):
        result = route(layer("UNDETERMINED"), layer("UNDETERMINED"))
        self.assertEqual(result["target"], "HUMAN_REVIEW")
        self.assertEqual(result["reason_codes"], [HR_MISSING])

    def test_unresolved_context_needs_review(self):
        result = route(layer(screening={"V08": "NEEDS_CONTEXT"}), layer(screening={"V08": "NEEDS_CONTEXT"}))
        self.assertEqual(result["target"], "HUMAN_REVIEW")
        self.assertEqual(result["reason_codes"], [HR_MISSING])

    def test_critical_missing_needs_review(self):
        result = route(layer(critical=["incident_date"]), layer(critical=["incident_date"]))
        self.assertEqual(result["target"], "HUMAN_REVIEW")
        self.assertEqual(result["reason_codes"], [HR_MISSING])

    def test_minor_candidate_difference_still_clears(self):
        result = route(layer(candidates=["C01"]), layer(candidates=["C02"]))
        self.assertEqual(result["target"], "AUTO_CLEAR")
        self.assertEqual(result["agreement"], "MINOR")

    def test_technical_failure_never_clears(self):
        result = route(layer(), layer(), technical_failure=True)
        self.assertEqual(result["target"], "RETRY")
        self.assertEqual(result["reason_codes"], [])

    def test_technical_failure_flag_must_be_boolean(self):
        with self.assertRaises(ValueError):
            route(layer(), layer(), technical_failure="yes")


if __name__ == "__main__":
    unittest.main()
