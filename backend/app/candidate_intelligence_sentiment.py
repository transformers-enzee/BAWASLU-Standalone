"""Classified sentiment shares for the authorized, deduplicated Candidate Listening feed.

This module never runs inference. It reads previously saved campaign assessment
sentiment or officer corrections only when the officer can access the linked
campaign AND the underlying candidate source group already passed Watchlist
scope checks. Relevance labels are deliberately not a pre-filter.
"""
from collections import defaultdict
from types import SimpleNamespace

VALID = {'POSITIVE', 'NEUTRAL', 'NEGATIVE'}


def _chunks(items, size=200):
    values = list(items)
    for i in range(0, len(values), size):
        yield values[i:i + size]


def _effective_labels(db, user_profile, source_ids):
    from .access import allowed
    from .models import CampaignEvidence, EvidenceAssessment, MonitoringCampaign
    from .officer_sentiment import latest_corrections
    from .sentiment_processing import sentiment_is_assessed

    if not source_ids:
        return {}
    # Mere Watchlist account links are not proof of permission to access
    # private campaign assessment results.
    links = set()
    for ids in _chunks(sorted(source_ids)):
        rows = (db.query(CampaignEvidence.campaign_id, CampaignEvidence.result_id)
                .filter(CampaignEvidence.result_id.in_(ids),
                        CampaignEvidence.match_method != 'WATCHLIST_ACCOUNT')
                .all())
        links.update((cid, rid) for cid, rid in rows)
    campaigns = {cid: db.get(MonitoringCampaign, cid) for cid, _ in links}
    authorized = {(cid, rid) for cid, rid in links
                  if campaigns.get(cid) and allowed(user_profile, campaigns[cid])}
    if not authorized:
        return {}

    campaign_ids = {cid for cid, _ in authorized}
    assessments = {}
    for ids in _chunks(sorted({rid for _, rid in authorized})):
        rows = (db.query(EvidenceAssessment.campaign_id, EvidenceAssessment.result_id,
                         EvidenceAssessment.sentiment, EvidenceAssessment.sentiment_model)
                .filter(EvidenceAssessment.campaign_id.in_(campaign_ids),
                        EvidenceAssessment.result_id.in_(ids))
                .order_by(EvidenceAssessment.assessment_version.desc(),
                          EvidenceAssessment.id.desc()).all())
        for cid, rid, label, model in rows:
            key = (cid, rid)
            if key in authorized and key not in assessments:
                if sentiment_is_assessed(SimpleNamespace(sentiment=label,
                                                         sentiment_model=model)):
                    raw = str(label or '').upper().strip()
                    if raw in VALID:
                        assessments[key] = raw
                    else:
                        assessments[key] = None

    corrections = {}
    for pairs in _chunks(sorted(authorized)):
        corrections.update(latest_corrections(db, pairs))

    by_source = defaultdict(set)
    for cid, rid in authorized:
        corrected = corrections.get((cid, rid))
        raw = (str(corrected.sentiment or '').upper().strip()
               if corrected else assessments.get((cid, rid)))
        if raw in VALID:
            by_source[rid].add(raw)
    # Conflicting permitted classifications cannot be displayed as a
    # seemingly certain sentiment.
    return {rid: next(iter(tones)) for rid, tones in by_source.items()
            if len(tones) == 1}


def sentiment_for_groups(db, user_profile, groups):
    """Return tone by source key; otherwise None (not assessed or conflict)."""
    if not groups:
        return {}
    ids = {rid for group in groups
           for rid in [group['representative'], *(group.get('variants') or [])]
           if rid is not None}
    labels = _effective_labels(db, user_profile, ids)
    result = {}
    for group in groups:
        source_tones = {labels[rid] for rid in
                        [group['representative'], *(group.get('variants') or [])]
                        if rid in labels}
        result[group['key']] = next(iter(source_tones)) if len(source_tones) == 1 else None
    return result
