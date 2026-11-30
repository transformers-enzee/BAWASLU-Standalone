"""Explicit candidate-only evidence adapter. Read-only; no queue, provider or writes."""

def load_candidate_only_evidence(db,actor,campaign_id,result_id):
    from .access import allowed,has
    from .models import MonitoringCampaign,CampaignEvidence,SocialListeningResult
    from .socialcrawl import _result_in_scope
    from .candidate_registry import resolver_for_pilot
    from .intelligence_assessment_v13 import Evidence
    if not has(actor,'view_intelligence'):raise PermissionError('Not permitted')
    campaign=db.get(MonitoringCampaign,int(campaign_id))
    if not campaign or not allowed(actor,campaign):raise PermissionError('Campaign unavailable')
    link=db.query(CampaignEvidence).filter_by(campaign_id=campaign.id,
         result_id=int(result_id),match_method='WATCHLIST_ACCOUNT').one_or_none()
    item=db.get(SocialListeningResult,int(result_id)) if link else None
    if not item or not _result_in_scope(db,actor,item):raise PermissionError('Evidence unavailable')
    # Existing resolver snapshots are scoped to the active campaign creator.
    # Do not pass another principal's snapshot through this adapter.
    if str(actor.get('id'))!=str(campaign.created_by):raise PermissionError('Campaign creator required')
    resolver,channel=resolver_for_pilot(db,campaign,item)
    if not channel or len(resolver._channel(channel))!=1:raise ValueError('Unresolved candidate account evidence')
    if not (item.text_content or '').strip():raise ValueError('Source text unavailable')
    return Evidence(str(item.id),item.text_content[:5000],'CANDIDATE_TRACKING'),resolver,channel
