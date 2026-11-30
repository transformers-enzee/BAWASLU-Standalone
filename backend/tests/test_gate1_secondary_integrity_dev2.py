import unittest

from app.gate1_secondary_integrity import independent_reviewer, validated_secondary_state

SENSITIVE = {"candidate_names", "incident_jurisdiction", "potential_issue_categories"}


def row(actor, field, stale=False):
    return {"actor_id": actor, "fields": [{"field": field}], "stale": stale}


class SecondaryIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.history = [row("B", "officer_notes"), row("A", "candidate_names")]

    def test_latest_maker_denied(self):
        self.assertFalse(independent_reviewer(self.history, SENSITIVE, "B"))

    def test_earlier_sensitive_maker_denied(self):
        self.assertFalse(independent_reviewer(self.history, SENSITIVE, "A"))

    def test_independent_officer_allowed(self):
        self.assertTrue(independent_reviewer(self.history, SENSITIVE, "C"))

    def test_older_routine_maker_allowed(self):
        self.assertTrue(independent_reviewer(self.history + [row("C", "officer_notes")], SENSITIVE, "C"))

    def test_stale_older_row_not_a_maker(self):
        self.assertTrue(independent_reviewer(self.history + [row("C", "incident_jurisdiction", True)], SENSITIVE, "C"))

    def test_stale_latest_denied(self):
        self.assertFalse(independent_reviewer([row("B", "officer_notes", True)], SENSITIVE, "C"))

    def test_missing_maker_denied(self):
        self.assertFalse(independent_reviewer(self.history + [row(None, "potential_issue_categories")], SENSITIVE, "C"))

    def test_empty_history_denied(self):
        self.assertFalse(independent_reviewer([], SENSITIVE, "C"))

    def test_empty_reviewer_denied(self):
        self.assertFalse(independent_reviewer(self.history, SENSITIVE, None))

    def test_numeric_actor_normalized(self):
        self.assertFalse(independent_reviewer([row(42, "candidate_names")], SENSITIVE, "42"))

    def test_legacy_self_approval_invalidated(self):
        old = {"status": "APPROVED", "reviewer_id": "A", "reason": "legacy"}
        self.assertEqual(validated_secondary_state(old, self.history, SENSITIVE)["status"], "PENDING")
        self.assertEqual(old["status"], "APPROVED")

    def test_conflicted_rejection_invalidated(self):
        self.assertEqual(validated_secondary_state({"status": "REJECTED", "reviewer_id": "B"}, self.history, SENSITIVE)["status"], "PENDING")

    def test_valid_approval_preserved(self):
        old = {"status": "APPROVED", "reviewer_id": "C", "reason": "independent"}
        self.assertEqual(validated_secondary_state(old, self.history, SENSITIVE), old)

    def test_pending_preserved(self):
        old = {"status": "PENDING", "reviewer_id": None}
        self.assertEqual(validated_secondary_state(old, self.history, SENSITIVE), old)


if __name__ == "__main__":
    unittest.main()
