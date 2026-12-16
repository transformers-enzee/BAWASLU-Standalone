"""Non-inferential Candidate Intelligence sentiment display contracts."""
from app import candidate_intelligence_sentiment as sentiment


def test_prototype_sentiment_share_deduplicates_saved_source_groups(monkeypatch):
    monkeypatch.setattr(sentiment, '_effective_labels', lambda db, actor, ids: {
        1: 'POSITIVE', 2: 'POSITIVE', 3: 'NEUTRAL',
        4: 'NEGATIVE', 5: 'NEGATIVE',
    })
    groups = [
        {'key': ('shared-public-url',), 'representative': 1, 'variants': [1, 2]},
        {'key': ('second-source',), 'representative': 3, 'variants': [3]},
        {'key': ('conflicted-source',), 'representative': 4, 'variants': [4, 5]},
        {'key': ('unclassified-source',), 'representative': 6, 'variants': [6]},
    ]
    tones = sentiment.sentiment_for_groups(None, None, groups)
    assert tones[('shared-public-url',)] == 'POSITIVE'
    assert tones[('second-source',)] == 'NEUTRAL'
    assert tones[('conflicted-source',)] is None
    assert tones[('unclassified-source',)] is None


def test_no_saved_sentiment_means_no_invented_classification(monkeypatch):
    monkeypatch.setattr(sentiment, '_effective_labels', lambda db, actor, ids: {})
    groups = [{'key': ('post',), 'representative': 9, 'variants': []}]
    assert sentiment.sentiment_for_groups(None, None, groups) == {('post',): None}
