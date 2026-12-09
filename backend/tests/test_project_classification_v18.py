"""Offline classification contract tests; no DB or provider requests."""
import unittest
from app.project_classification_v18 import classification_bucket


class ProjectClassificationV18Tests(unittest.TestCase):
    def test_three_categories_require_both_definitive_dimensions(self):
        state = 'COMPATIBLE_SAVED_ASSESSMENT'
        self.assertEqual(classification_bucket(state, {'electoral': 'RELEVANT', 'bawaslu': 'IRRELEVANT'}), 'electoral')
        self.assertEqual(classification_bucket(state, {'electoral': 'IRRELEVANT', 'bawaslu': 'RELEVANT'}), 'bawaslu')
        self.assertEqual(classification_bucket(state, {'electoral': 'RELEVANT', 'bawaslu': 'RELEVANT'}), 'both')
        self.assertEqual(classification_bucket(state, {'electoral': 'IRRELEVANT', 'bawaslu': 'IRRELEVANT'}), 'not_relevant')

    def test_unassessed_unknown_and_stale_are_not_classified(self):
        self.assertEqual(classification_bucket('NOT_ASSESSED', {}), 'unassessed')
        self.assertEqual(classification_bucket('INPUT_CHANGED', {'electoral': 'RELEVANT', 'bawaslu': 'RELEVANT'}), 'needs_review')
        self.assertEqual(classification_bucket('RECONCILIATION_REQUIRED', {'electoral': 'RELEVANT', 'bawaslu': 'IRRELEVANT'}), 'needs_review')
        self.assertEqual(classification_bucket('QUALITY_REVIEW_REQUIRED', {'electoral': 'RELEVANT', 'bawaslu': 'IRRELEVANT'}), 'needs_review')
        self.assertEqual(classification_bucket('COMPATIBLE_SAVED_ASSESSMENT', {'electoral': 'RELEVANT'}), 'unresolved')
        self.assertEqual(classification_bucket('COMPATIBLE_SAVED_ASSESSMENT', {'electoral': 'RELEVANT', 'bawaslu': 'UNDETERMINED'}), 'unresolved')
        self.assertEqual(classification_bucket('COMPATIBLE_SAVED_ASSESSMENT', None), 'unresolved')
