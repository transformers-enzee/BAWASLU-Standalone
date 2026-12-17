"""Officer-only Candidate Intelligence violation-status projection.

A neutral default is NOT a statement that the candidate or their posts have
been cleared. Red is used exclusively for CURRENT officer-classified
POTENTIAL_VIOLATION decisions on authorized saved sources. No AI screening,
legal finding, candidate scoring, or ordinary-person profiling occurs here.
"""
from .access import allowed
from .inbox_gate_integrity import (
    GATE1_AUDIT_SUBJECT, audit_payload, officer_decision_is_current,
)
from .models import (
    AuditEvent, CampaignEvidence, MonitoringCampaign, SocialListeningResult,
)

DECISION_ACTION = "GATE1_UNIFIED_OFFICER_DECISION"


def _chunks(items, size=200):
    values=list(items)
    for offset in range(0,len(values),size):
        yield values[offset:offset+size]


def _status_from_review(decisions, source_ids):
    if any('POTENTIAL_VIOLATION' in values for values in decisions.values()):
        return "POTENTIAL_VIOLATION"
    if any('INSUFFICIENT_INFORMATION' in values or len(values)>1
           for values in decisions.values()):
        return "REQUIRES_VERIFICATION"
    if source_ids and all(decisions.get(rid)=={'NON_VIOLATION'}
                          for rid in source_ids):
        return "NO_VIOLATION_IDENTIFIED"
    return "NO_VIOLATION_RECORDED"


def reviewed_status_for_groups(db, profile, groups):
    """Aggregate latest, currently valid human review for candidate-visible posts."""
    if not groups:
        return "NO_VIOLATION_RECORDED"
    source_ids={rid for g in groups for rid in
                [g['representative'], *(g.get('variants') or [])] if rid is not None}
    links=set()
    for ids in _chunks(sorted(source_ids)):
        for cid,rid in (db.query(CampaignEvidence.campaign_id,CampaignEvidence.result_id)
                .filter(CampaignEvidence.result_id.in_(ids),
                        CampaignEvidence.match_method != 'WATCHLIST_ACCOUNT').all()):
            links.add((cid,rid))
    campaigns={cid:db.get(MonitoringCampaign,cid) for cid,_ in links}
    scoped={(cid,rid) for cid,rid in links
            if campaigns.get(cid) is not None and allowed(profile,campaigns[cid])}
    if not scoped:
        return "NO_VIOLATION_RECORDED"
    keys=[str(cid)+':'+str(rid) for cid,rid in sorted(scoped)]
    events={}
    for batch in _chunks(keys):
        for event in (db.query(AuditEvent)
                      .filter(AuditEvent.subject_type==GATE1_AUDIT_SUBJECT,
                              AuditEvent.action==DECISION_ACTION,
                              AuditEvent.subject_id.in_(batch))
                      .order_by(AuditEvent.id.desc()).all()):
            events.setdefault(event.subject_id,event)
    if not events:
        return "NO_VIOLATION_RECORDED"
    sources={}
    for ids in _chunks(sorted({rid for _,rid in scoped})):
        for item in db.query(SocialListeningResult).filter(
                SocialListeningResult.id.in_(ids)).all():
            sources[item.id]=item
    decisions={}
    for cid,rid in scoped:
        event=events.get(str(cid)+':'+str(rid))
        source=sources.get(rid)
        if not event or not source:
            continue
        payload=audit_payload(event)
        if not officer_decision_is_current(payload,source):
            continue
        decision=(payload.get('decision') or {}).get('violation_assessment')
        if decision in ('NON_VIOLATION','POTENTIAL_VIOLATION','INSUFFICIENT_INFORMATION'):
            decisions.setdefault(rid,set()).add(decision)
    # Only explicitly reviewed sources can be labelled No Violation Identified.
    return _status_from_review(decisions, source_ids)


def source_review_states(db, profile, source_ids):
    """Current authorized officer-review markers for evidence drawer rows.

    Absence of a review is 'not_recorded', not a violation finding, and
    relevance/AI flags do not count as officer review.
    """
    ids={int(x) for x in source_ids if str(x).isdigit()}
    statuses={rid:'not_recorded' for rid in ids}
    if not ids:return statuses
    links=set()
    for batch in _chunks(sorted(ids)):
        links.update((cid,rid) for cid,rid in
                     db.query(CampaignEvidence.campaign_id,CampaignEvidence.result_id)
                     .filter(CampaignEvidence.result_id.in_(batch),
                             CampaignEvidence.match_method!='WATCHLIST_ACCOUNT').all())
    campaigns={cid:db.get(MonitoringCampaign,cid) for cid,_ in links}
    authorized={(cid,rid) for cid,rid in links if campaigns.get(cid) and
                allowed(profile,campaigns[cid])}
    if not authorized:return statuses
    keys={str(cid)+':'+str(rid) for cid,rid in authorized}
    events={}
    for batch in _chunks(sorted(keys)):
        for event in db.query(AuditEvent).filter(
                AuditEvent.subject_type==GATE1_AUDIT_SUBJECT,
                AuditEvent.action==DECISION_ACTION,
                AuditEvent.subject_id.in_(batch)
            ).order_by(AuditEvent.id.desc()).all():
            events.setdefault(event.subject_id,event)
    if not events:return statuses
    sources={}
    for batch in _chunks(sorted({rid for _,rid in authorized})):
        sources.update({x.id:x for x in db.query(SocialListeningResult)
                        .filter(SocialListeningResult.id.in_(batch)).all()})
    for cid,rid in authorized:
        event=events.get(str(cid)+':'+str(rid))
        if not event or rid not in sources:continue
        payload=audit_payload(event)
        if officer_decision_is_current(payload,sources[rid]):
            statuses[rid]='reviewed'
    return statuses
