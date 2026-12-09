import itertools
import unittest

from app.civic_topic_annotation_20261208 import CivicTopics, compare_annotations


class CivicTopicAnnotationTests(unittest.TestCase):
    def test_four_resolved_subjects(self):
        for e, b, expected in (
            ("YES", "NO", "ELECTORAL"),
            ("NO", "YES", "BAWASLU"),
            ("YES", "YES", "BOTH"),
            ("NO", "NO", "NEITHER"),
        ):
            with self.subTest(e=e, b=b):
                labels = CivicTopics(e, b)
                self.assertEqual(labels.subject, expected)
                self.assertEqual(compare_annotations(labels, labels)["subject"], expected)

    def test_unknown_is_not_negative(self):
        states = ("YES", "NO", "UNDETERMINED")
        for pair in itertools.product(states, repeat=2):
            if "UNDETERMINED" in pair:
                self.assertEqual(CivicTopics(*pair).subject, "UNDETERMINED")

    def test_disagreement_does_not_resolve_to_positive_or_negative(self):
        result = compare_annotations(CivicTopics("YES", "NO"), CivicTopics("NO", "NO"))
        self.assertEqual(result["subject"], "UNDETERMINED")
        self.assertEqual(result["electoral_information"], "UNDETERMINED")
        self.assertEqual(result["bawaslu_information"], "NO")
        self.assertEqual(result["disagreements"], ("electoral_information",))

    def test_two_axes_independent(self):
        result = compare_annotations(CivicTopics("YES", "NO"), CivicTopics("YES", "YES"))
        self.assertEqual(result["electoral_information"], "YES")
        self.assertEqual(result["bawaslu_information"], "UNDETERMINED")
        self.assertEqual(result["subject"], "UNDETERMINED")

    def test_malformed_annotation_rejected(self):
        for bad in (None, True, [], "yes", "NOT_ASSESSED"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                CivicTopics(bad, "NO")
        with self.assertRaises(ValueError):
            compare_annotations({}, CivicTopics("YES", "NO"))

    def test_result_has_no_operational_fields(self):
        result = compare_annotations(CivicTopics("YES", "YES"), CivicTopics("YES", "YES"))
        self.assertEqual(set(result), {"subject", "electoral_information",
                                      "bawaslu_information", "disagreements"})


if __name__ == "__main__":
    unittest.main()
