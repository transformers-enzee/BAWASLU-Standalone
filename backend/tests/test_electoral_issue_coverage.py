import unittest
from app.electoral_issue_coverage import expected_issue_topic_coverages, issue_topics


class ElectoralIssueCoverageTests(unittest.TestCase):
    def setUp(self):
        self.evidence = {
            "1:1": {"topics": ["Money politics", "Official neutrality", "Money politics"],
                    "correction_basis": "POLITIK_UANG"},
            "1:2": {"topics": ["Money politics"]},
            "1:3": {"topics": ["Official neutrality"], "correction_basis": "POLITIK_UANG"},
            "1:4": {"topics": ["Campaign rules"]},
            "2:1": {"topics": ["Money politics"]},
            "1:5": {"topics": [], "correction_basis": ""},
        }

    def test_existing_topics_and_officer_correction_basis(self):
        self.assertEqual(issue_topics(self.evidence["1:1"]),
                         {"Money politics", "Official neutrality", "POLITIK_UANG"})
        self.assertEqual(issue_topics(self.evidence["1:1"], "POLITIK_UANG"), {"POLITIK_UANG"})

    def test_full_authorized_population_and_deduplicated_totals(self):
        result, other = expected_issue_topic_coverages(self.evidence, [
            {"evidence_ids": ["1:1", "1:1", "1:5", "unknown:1"]},
            {"evidence_ids": ["1:4"]},
        ])
        self.assertEqual((result["records"], result["classified"], result["topicCount"]),
                         (2, 1, 3))
        self.assertEqual((result["expected"], result["total"], result["remaining"]),
                         (1, 4, 3))
        self.assertTrue(result["overlap"])
        self.assertEqual({r["key"]: (r["expected"], r["total"], r["remaining"])
                          for r in result["rows"]},
                         {"Money politics": (1, 3, 2), "Official neutrality": (1, 2, 1),
                          "POLITIK_UANG": (1, 2, 1)})
        self.assertEqual(other["rows"], [{"key": "Campaign rules", "records": 1,
                                           "expected": 1, "total": 1, "remaining": 0}])
        self.assertFalse(other["overlap"])

    def test_selected_topic_limits_breakdown(self):
        result, = expected_issue_topic_coverages(self.evidence, [
            {"evidence_ids": ["1:1", "1:3"]}
        ], "POLITIK_UANG")
        self.assertEqual(result["rows"], [{"key": "POLITIK_UANG", "records": 2,
                                            "expected": 2, "total": 2, "remaining": 0}])

    def test_missing_topics_and_uncited_topics_are_not_fabricated(self):
        result, = expected_issue_topic_coverages(self.evidence, [{"evidence_ids": ["1:5"]}])
        self.assertEqual(result["rows"], [])
        self.assertIsNone(result["total"])
        self.assertIsNone(result["remaining"])
        self.assertEqual(result["records"], 1)
        self.assertEqual(expected_issue_topic_coverages(self.evidence, []), [])
