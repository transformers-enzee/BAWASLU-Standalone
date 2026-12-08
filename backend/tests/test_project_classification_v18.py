"""Pure dual-dimension classification tests; no database or provider calls."""
from app.project_classification_v18 import classification_bucket


def test_supported_final_categories():
    state = 'COMPATIBLE_SAVED_ASSESSMENT'
    assert classification_bucket(state, {'electoral': 'RELEVANT', 'bawaslu': 'IRRELEVANT'}) == 'electoral'
    assert classification_bucket(state, {'electoral': 'IRRELEVANT', 'bawaslu': 'RELEVANT'}) == 'bawaslu'
    assert classification_bucket(state, {'electoral': 'RELEVANT', 'bawaslu': 'RELEVANT'}) == 'both'
    assert classification_bucket(state, {'electoral': 'IRRELEVANT', 'bawaslu': 'IRRELEVANT'}) == 'not_relevant'


def test_unknown_pending_and_stale_are_never_forced_into_a_category():
    assert classification_bucket('NOT_ASSESSED', {}) == 'unassessed'
    assert classification_bucket('INPUT_CHANGED', {'electoral': 'RELEVANT', 'bawaslu': 'RELEVANT'}) == 'needs_review'
    assert classification_bucket('QUALITY_REVIEW_REQUIRED', {'electoral': 'RELEVANT', 'bawaslu': 'IRRELEVANT'}) == 'needs_review'
    assert classification_bucket('COMPATIBLE_SAVED_ASSESSMENT', {'electoral': 'RELEVANT'}) == 'unresolved'
    assert classification_bucket('COMPATIBLE_SAVED_ASSESSMENT', {'electoral': 'RELEVANT', 'bawaslu': 'UNDETERMINED'}) == 'unresolved'
    assert classification_bucket('COMPATIBLE_SAVED_ASSESSMENT', None) == 'unresolved'
