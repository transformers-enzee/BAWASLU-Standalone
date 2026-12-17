"""Candidate Intelligence overview violation badges use only verified officer records.

These statuses are descriptive labels, not legal determinations.
"""
from app.candidate_intelligence_review import _status_from_review


def test_unreviewed_posts_do_not_become_verified_nonviolations():
    assert _status_from_review({}, {11, 12}) == "NO_VIOLATION_RECORDED"
    assert _status_from_review({11: {'NON_VIOLATION'}}, {11, 12}) == "NO_VIOLATION_RECORDED"


def test_current_officer_review_statuses_have_prototype_priority():
    ids={11, 12}
    assert _status_from_review({
        11: {'NON_VIOLATION'}, 12: {'NON_VIOLATION'}
    }, ids) == "NO_VIOLATION_IDENTIFIED"
    assert _status_from_review({
        11: {'NON_VIOLATION'}, 12: {'POTENTIAL_VIOLATION'}
    }, ids) == "POTENTIAL_VIOLATION"
    assert _status_from_review({
        11: {'NON_VIOLATION'}, 12: {'INSUFFICIENT_INFORMATION'}
    }, ids) == "REQUIRES_VERIFICATION"
    assert _status_from_review({
        11: {'POTENTIAL_VIOLATION', 'NON_VIOLATION'}
    }, ids) == "POTENTIAL_VIOLATION"
