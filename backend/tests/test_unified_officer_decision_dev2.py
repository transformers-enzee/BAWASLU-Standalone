import unittest

from app.inbox_human_decisions import validate_officer_decision


class UnifiedOfficerDecisionValidationTests(unittest.TestCase):
    def payload(self, **overrides):
        value = {
            "election_relevance": "RELEVANT",
            "violation_assessment": "NON_VIOLATION",
            "relevance_rationale": "",
            "violation_rationale": "",
        }
        value.update(overrides)
        return value

    def test_relevant_requires_violation_decision(self):
        with self.assertRaisesRegex(ValueError, "required"):
            validate_officer_decision(self.payload(violation_assessment=None))

    def test_not_relevant_must_not_have_violation_decision(self):
        with self.assertRaisesRegex(ValueError, "must be empty"):
            validate_officer_decision(self.payload(
                election_relevance="NOT_RELEVANT",
                violation_assessment="NON_VIOLATION",
                relevance_rationale="Outside the election oversight scope."
            ))

    def test_not_relevant_requires_rationale(self):
        with self.assertRaisesRegex(ValueError, "rationale"):
            validate_officer_decision(self.payload(
                election_relevance="NOT_RELEVANT",
                violation_assessment=None,
                relevance_rationale="short"
            ))

    def test_uncertain_relevance_remains_pending(self):
        result = validate_officer_decision(self.payload(
            election_relevance="UNCERTAIN",
            violation_assessment=None,
            relevance_rationale="The source does not provide enough election context."
        ))
        self.assertEqual(result["election_relevance"], "UNCERTAIN")
        self.assertIsNone(result["violation_assessment"])

    def test_insufficient_relevance_remains_pending(self):
        result = validate_officer_decision(self.payload(
            election_relevance="INSUFFICIENT_INFORMATION",
            violation_assessment=None,
            relevance_rationale="The source evidence is incomplete for relevance assessment."
        ))
        self.assertIsNone(result["violation_assessment"])

    def test_relevant_non_violation_is_valid_without_extra_rationale(self):
        result = validate_officer_decision(self.payload())
        self.assertEqual(result["violation_assessment"], "NON_VIOLATION")

    def test_potential_violation_requires_rationale(self):
        with self.assertRaisesRegex(ValueError, "Potential Violation"):
            validate_officer_decision(self.payload(
                violation_assessment="POTENTIAL_VIOLATION",
                violation_rationale="short"
            ))

    def test_potential_violation_with_rationale_is_valid(self):
        result = validate_officer_decision(self.payload(
            violation_assessment="POTENTIAL_VIOLATION",
            violation_rationale="Evidence indicates a potential incident requiring examination."
        ))
        self.assertEqual(result["violation_assessment"], "POTENTIAL_VIOLATION")

    def test_insufficient_violation_requires_explanation(self):
        with self.assertRaisesRegex(ValueError, "insufficient"):
            validate_officer_decision(self.payload(
                violation_assessment="INSUFFICIENT_INFORMATION",
                violation_rationale="short"
            ))

    def test_invalid_relevance_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Invalid election relevance"):
            validate_officer_decision(self.payload(election_relevance="MAYBE"))


if __name__ == "__main__":
    unittest.main()
