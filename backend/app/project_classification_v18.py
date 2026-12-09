"""Read-only classification of currently compatible two-layer project evidence."""
from collections import Counter
from types import SimpleNamespace

from sqlalchemy import func

from .access import allowed, has
from .models import CampaignEvidence, MonitoringCampaign, SocialListeningResult
from .project_assessment_v13 import identifier
from .project_relevance_inspection_v13 import ProjectRelevanceInspection
from .socialcrawl import _result_in_scope

BUCKETS = ('electoral', 'bawaslu', 'both', 'not_relevant', 'unresolved', 'unassessed', 'needs_review')


def classification_bucket(state, dimensions):
    """Require both definitive dimensions for every categorical conclusion."""
    if state == 'NOT_ASSESSED':
        return 'unassessed'
    if state != 'COMPATIBLE_SAVED_ASSESSMENT':
        return 'needs_review'
    dimensions = dimensions if isinstance(dimensions, dict) else {}
    electoral = dimensions.get('electoral')
    bawaslu = dimensions.get('bawaslu')
    if electoral == 'RELEVANT' and bawaslu == 'RELEVANT':
        return 'both'
    if electoral == 'RELEVANT' and bawaslu == 'IRRELEVANT':
        return 'electoral'
    if electoral == 'IRRELEVANT' and bawaslu == 'RELEVANT':
        return 'bawaslu'
    if electoral == 'IRRELEVANT' and bawaslu == 'IRRELEVANT':
        return 'not_relevant'
    return 'unresolved'


def project_classification_summary(db, actor, campaign_id, data):
    """Match campaignDashboard's date, keyword, scope and ordinary evidence links."""
    from .campaigns import _iso_date
    from .dashboard_filters_v18 import parse_filters,matches_source,has_filters

    cid = identifier(campaign_id)
    project = db.get(MonitoringCampaign, cid)
    if not project or project.status in ('DELETED', 'ARCHIVED') or not allowed(actor, project) or not has(actor, 'view_intelligence'):
        raise PermissionError('Campaign not available')
    if not isinstance(data, dict):
        raise ValueError('Invalid classification filters')
    from_day = _iso_date(data.get('date_from'), 'Date from')
    to_day = _iso_date(data.get('date_to'), 'Date to')
    if from_day and to_day and from_day > to_day:
        raise ValueError('Date from cannot be after date to')
    keyword = str(data.get('keyword') or '').strip()[:120].casefold()
    selected_filters=parse_filters(data)

    inspection = ProjectRelevanceInspection(db, actor, project, 'ALL')
    if not inspection.available:
        return {'available': False, 'campaign_id': str(cid),
                'reason': 'CURRENT_DUAL_PROJECT_ASSESSMENTS_NOT_ACCESSIBLE',
                'paid_provider_called': False, 'publication_authorized': False}

    query = (db.query(CampaignEvidence.result_id, SocialListeningResult.run_id,
        SocialListeningResult.platform,SocialListeningResult.author_name,
        SocialListeningResult.observed_handle,SocialListeningResult.text_content,
        SocialListeningResult.geography_json,SocialListeningResult.engagement_json)
        .join(SocialListeningResult, CampaignEvidence.result_id == SocialListeningResult.id)
        .filter(CampaignEvidence.campaign_id == cid,
                CampaignEvidence.match_method != 'WATCHLIST_ACCOUNT'))
    if from_day:
        query = query.filter(func.substr(SocialListeningResult.published_at, 1, 10) >= from_day)
    if to_day:
        query = query.filter(func.substr(SocialListeningResult.published_at, 1, 10) <= to_day)
    if keyword:
        escaped = keyword.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        query = query.filter(SocialListeningResult.text_content.ilike('%' + escaped + '%', escape='\\'))

    counts = Counter({key: 0 for key in BUCKETS})
    total = 0
    pending = []
    from .sentiment_processing import latest_saved_sentiments
    tones=latest_saved_sentiments(db,cid) if selected_filters['sentiments'] else {}

    def consume_batch():
        nonlocal total
        if not pending:
            return
        inspection.inspect_batch(pending)
        for sid in pending:
            state = inspection.labels[str(sid)]
            bucket=classification_bucket(state['state'],state.get('dimensions'))
            if selected_filters['classifications'] and bucket not in selected_filters['classifications']:
                continue
            counts[bucket] += 1
            total += 1
        inspection.labels.clear()
        pending.clear()

    # Read bounded source IDs only. The existing inspector validates current
    # source text, creator scope, project search, registry, model and receipt.
    for result_id,run_id,platform,author,handle,text,geography,engagement in query.order_by(CampaignEvidence.id.desc()).yield_per(250):
        if not _result_in_scope(db, actor, SimpleNamespace(run_id=run_id)):
            continue
        if has_filters({k:v for k,v in selected_filters.items() if k!='classifications'}) and not matches_source(
            selected_filters,platform=platform,author=author,handle=handle,text=text,
            geography=geography,sentiment=tones.get(result_id,'Pending assessment'),engagement=engagement):
            continue
        pending.append(int(result_id))
        if len(pending) >= 200:
            consume_batch()
    consume_batch()

    classified = sum(counts[key] for key in ('electoral', 'bawaslu', 'both'))
    return {'available': True, 'campaign_id': str(cid), 'total': total,
            'counts': dict(counts), 'classified_count': classified,
            'basis': 'CURRENT_SAME_ACTOR_TWO_LAYER_PROJECT_RELEVANCE',
            'classification_complete': classified + counts['not_relevant'] == total,
            'date_from': from_day, 'date_to': to_day, 'keyword': keyword,'dashboard_filters_applied':bool(from_day or to_day or keyword or has_filters(selected_filters)),
            'legacy_topic_labels_used': False, 'paid_provider_called': False,
            'publication_authorized': False, 'automated_decision': False}
