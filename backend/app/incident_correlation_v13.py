"""Conservative pairwise incident-link proposals. Authorized snapshots only."""
from .incident_context_v13 import norm, parse_date

CONTRACT='BAWASLU_INCIDENT_LINK_V1'

def propose_link(left,right):
    """No DB mutation; do not group solely by candidate, province, or keyword.

    Inputs are authorized, same-scope, versioned V1.3 assessment projections.
    A shared source digest is a duplicate-content cue, not independent corroboration.
    """
    result={'contract':CONTRACT,'status':'INSUFFICIENT_EVIDENCE','reasons':[],
            'source_ids':[left.get('source_id'),right.get('source_id')],
            'automatic_merge':False,'publication_authorized':False}
    if not left.get('scope_id') or left['scope_id']!=right.get('scope_id'):
        result['status']='SCOPE_MISMATCH';return result
    if not all(isinstance(x.get('source_id'),str) and x['source_id'] for x in (left,right)):
        return result
    if left['source_id']==right['source_id']:
        result['status']='SAME_SOURCE';return result
    if left.get('source_digest') and left['source_digest']==right.get('source_digest'):
        result['status']='DUPLICATE_CONTENT_PROPOSAL';result['reasons']=['IDENTICAL_SOURCE_EXCERPT'];return result
    if any(x.get('screening')!='POTENTIAL_VIOLATION' or x.get('verification_status')!='COMPLETE' for x in (left,right)):
        return result
    a=left.get('incident_context') or {};b=right.get('incident_context') or {}
    la=a.get('incident_location_proposal') or {};lb=b.get('incident_location_proposal') or {}
    if a.get('location_disagreement') or b.get('location_disagreement'):return result
    if not la.get('regency_city_code') or la['regency_city_code']!=lb.get('regency_city_code'):return result
    da=parse_date((a.get('incident_date_proposal') or {}).get('value'))
    db=parse_date((b.get('incident_date_proposal') or {}).get('value'))
    if not da or da!=db:return result
    ta=norm(((left.get('fields') or {}).get('violation_type') or {}).get('value'))
    tb=norm(((right.get('fields') or {}).get('violation_type') or {}).get('value'))
    anchor_a=norm((a.get('event_anchor_proposal') or {}).get('value'))
    anchor_b=norm((b.get('event_anchor_proposal') or {}).get('value'))
    if not ta or ta!=tb or len(anchor_a)<12 or anchor_a!=anchor_b:return result
    result['status']='POSSIBLE_SAME_INCIDENT'
    result['reasons']=['SAME_REGENCY_CITY','SAME_EXPLICIT_INCIDENT_DATE',
                       'SAME_PROPOSED_VIOLATION_TYPE','SAME_SOURCE_REPORTED_EVENT_ANCHOR']
    return result


def preview_current_links(projections):
    """Pairwise, bounded, read-only proposals from exact-current authorized snapshots.
    Never treat transitive links, copied text, or multiple captures as independent proof.
    """
    from itertools import combinations
    if not isinstance(projections,list) or not 1<=len(projections)<=20:
        raise ValueError('Select 1–20 current assessment projections')
    ids=set();scope=None;rows=[]
    for p in projections:
        if not isinstance(p,dict) or p.get('contract')!='BAWASLU_DEV1_ADVISORY_PROJECTION_V1' or p.get('available') is not True or p.get('publication_authorized') is not False:
            raise ValueError('Current authorized advisory projection required')
        current_scope=p.get('scope_id')
        if not current_scope or (scope is not None and current_scope!=scope):raise PermissionError('Assessment scope mismatch')
        scope=current_scope
        a=p.get('assessment')
        if not isinstance(a,dict) or not isinstance(a.get('source_id'),str) or not a['source_id'] or a['source_id'] in ids:
            raise ValueError('Distinct assessed source IDs required')
        if not isinstance(p.get('run_id'),str) or not p['run_id'] or type(p.get('revision')) is not int or p['revision']<1:
            raise ValueError('Versioned assessment required')
        ids.add(a['source_id'])
        rows.append((p,{**a,'scope_id':scope}))
    links=[];activities={}
    for (p,a),(q,b) in combinations(rows,2):
        link=propose_link(a,b)
        if link['status'] in ('POSSIBLE_SAME_INCIDENT','DUPLICATE_CONTENT_PROPOSAL'):
            links.append({**link,'assessment_run_ids':[p['run_id'],q['run_id']],
                          'assessment_revisions':[p['revision'],q['revision']],
                          'independent_corroboration_established':False})
    for p,a in rows:
        if a.get('verification_status') not in ('COMPLETE','NOT_SELECTED'):continue
        context=a.get('incident_context') or {}
        # An incident's location/date must not be silently assigned to a
        # separate candidate activity. Return individual source observations.
        for activity in context.get('activities',[]):
            if not isinstance(activity,dict) or activity.get('status')!='AI_AGREEMENT_UNVERIFIED' or not activity.get('candidate_id'):continue
            key=(activity['candidate_id'],str(activity.get('activity_type') or ''),norm(activity.get('activity_quote')))
            if not key[1] or not key[2]:continue
            group=activities.setdefault(key,{'candidate_id':key[0],'activity_type':key[1],
                'status':'SIMILAR_REPORTED_ACTIVITY_REVIEW','observations':[],
                'same_event_confirmed':False,'independent_corroboration_established':False})
            if any(x['source_id']==a['source_id'] for x in group['observations']):continue
            group['observations'].append({'source_id':a['source_id'],'run_id':p['run_id'],'revision':p['revision'],
                'activity_quote':activity.get('activity_quote'),'source_quote':activity.get('quote')})
    return {'contract':'BAWASLU_DEV1_CORRELATION_PREVIEW_V1','source_count':len(rows),
            'pair_count':len(rows)*(len(rows)-1)//2,'links':links,'activity_observations':list(activities.values()),
            'automatic_merge':False,'publication_authorized':False,'paid_provider_called':False,
            'eligible_for_reviewed_statistics':False}


def activity_publication_timeline(projections,*,candidate_id):
    """A timeline of reported activities ordered by source publication, not event time.

    Inputs must already be exact-current, same-scope authorized projections.
    Location is only a contextual cue where both assessors linked an ACTIVITY
    location to the identical source quote. Never infer an activity location
    from an incident, publisher, another quote or a registered account.
    """
    from datetime import date
    if not isinstance(candidate_id,str) or not candidate_id.startswith('candidate:'):
        raise ValueError('Canonical candidate ID required')
    # Reuse scope, revision and distinct-source checks; no additional provider work.
    preview_current_links(projections)
    entries=[];undated=0;unresolved=0
    for p in projections:
        a=p['assessment']
        context=a.get('incident_context') or {}
        raw=p.get('published_at')
        try:day=date.fromisoformat(raw[:10]).isoformat() if isinstance(raw,str) else None
        except ValueError:day=None
        for activity in context.get('activities',[]):
            if not isinstance(activity,dict) or activity.get('candidate_id')!=candidate_id:continue
            if a.get('verification_status')!='COMPLETE' or activity.get('status')!='AI_AGREEMENT_UNVERIFIED':
                unresolved+=1;continue
            quote=activity.get('quote');detail=activity.get('activity_quote')
            if not isinstance(quote,str) or not isinstance(detail,str) or not detail.strip() or detail not in quote:
                unresolved+=1;continue
            places={}
            for loc in context.get('locations',[]):
                if not isinstance(loc,dict) or loc.get('role')!='ACTIVITY' or loc.get('status')!='AI_AGREEMENT_UNVERIFIED' or loc.get('resolution')!='MATCHED':continue
                traces=loc.get('source_quotes') or []
                if {x.get('assessor') for x in traces if isinstance(x,dict) and x.get('quote')==quote}!={'PRIMARY','VERIFIER'}:continue
                options=loc.get('options') or []
                if len(options)!=1 or not isinstance(options[0],dict):continue
                place=options[0]
                if not place.get('province_code'):continue
                places[(place['province_code'],place.get('regency_city_code'))]=place
            # Multiple competing places are not grounds for selecting one.
            location=next(iter(places.values())) if len(places)==1 else None
            undated+=day is None
            entries.append({'source_id':a['source_id'],'run_id':p['run_id'],'revision':p['revision'],
                'candidate_id':candidate_id,'activity_type':activity.get('activity_type'),
                'activity_quote':detail,'source_quote':quote,'publication_date':day,
                'activity_date':None,'activity_date_verified':False,
                'reported_location_context':location,'activity_location_verified':False,
                'location_context_status':'SAME_QUOTE_AI_AGREEMENT' if location else 'UNRESOLVED',
                'status':'AI_AGREEMENT_UNVERIFIED','independent_corroboration_established':False})
    entries.sort(key=lambda x:(x['publication_date'] or '',x['source_id'],x['activity_quote']),reverse=True)
    return {'contract':'BAWASLU_CANDIDATE_PUBLICATION_TIMELINE_V1',
        'candidate_id':candidate_id,'entries':entries,'ordering':'SOURCE_PUBLICATION_DATE_DESC',
        'undated_observations':undated,'unresolved_candidate_observations':unresolved,
        'event_chronology_confirmed':False,'complete_activity_coverage':False,
        'selected_capture_count':len(projections),'publication_authorized':False,
        'eligible_for_reviewed_statistics':False,'paid_provider_called':False}
