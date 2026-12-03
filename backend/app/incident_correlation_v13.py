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
    # Different database captures may represent versions of the same public
    # source. A shared exact source key must never become an incident link.
    lkeys={tuple(k) for k in left.get('capture_identity_keys',[]) if isinstance(k,(list,tuple))}
    rkeys={tuple(k) for k in right.get('capture_identity_keys',[]) if isinstance(k,(list,tuple))}
    if lkeys & rkeys:
        result['status']='DUPLICATE_CONTENT_PROPOSAL'
        result['reasons']=['SAME_CAPTURED_SOURCE_IDENTITY']
        return result
    if left.get('source_digest') and left['source_digest']==right.get('source_digest'):
        result['status']='DUPLICATE_CONTENT_PROPOSAL';result['reasons']=['IDENTICAL_SOURCE_EXCERPT'];return result
    if any(x.get('screening')!='POTENTIAL_VIOLATION' or x.get('verification_status')!='COMPLETE' for x in (left,right)):
        result['reasons']=['TWO_CURRENT_VERIFIED_POTENTIAL_VIOLATIONS_REQUIRED'];return result
    a=left.get('incident_context') or {};b=right.get('incident_context') or {}
    la=a.get('incident_location_proposal') or {};lb=b.get('incident_location_proposal') or {}
    if a.get('location_disagreement') or b.get('location_disagreement'):
        result['reasons']=['LOCATION_DISAGREEMENT'];return result
    if not la.get('regency_city_code') or la['regency_city_code']!=lb.get('regency_city_code'):
        result['reasons']=['MATCHING_REGENCY_CITY_REQUIRED'];return result
    da=parse_date((a.get('incident_date_proposal') or {}).get('value'))
    db=parse_date((b.get('incident_date_proposal') or {}).get('value'))
    if not da or da!=db:
        result['reasons']=['MATCHING_EXPLICIT_INCIDENT_DATE_REQUIRED'];return result
    ta=norm(((left.get('fields') or {}).get('violation_type') or {}).get('value'))
    tb=norm(((right.get('fields') or {}).get('violation_type') or {}).get('value'))
    anchor_a=norm((a.get('event_anchor_proposal') or {}).get('value'))
    anchor_b=norm((b.get('event_anchor_proposal') or {}).get('value'))
    if not ta or ta!=tb:
        result['reasons']=['MATCHING_PROPOSED_VIOLATION_TYPE_REQUIRED'];return result
    if len(anchor_a)<12 or anchor_a!=anchor_b:
        result['reasons']=['MATCHING_SPECIFIC_EVENT_ANCHOR_REQUIRED'];return result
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
        rows.append((p,{**a,'scope_id':scope,'capture_identity_keys':p.get('capture_identity_keys',[])}))
    links=[];activities={};pair_outcomes={};non_link_reasons={}
    for (p,a),(q,b) in combinations(rows,2):
        link=propose_link(a,b)
        status=link['status']
        pair_outcomes[status]=pair_outcomes.get(status,0)+1
        if status=='INSUFFICIENT_EVIDENCE':
            for reason in link['reasons']:
                non_link_reasons[reason]=non_link_reasons.get(reason,0)+1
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
            'pair_count':len(rows)*(len(rows)-1)//2,'links':links,'pair_outcomes':pair_outcomes,
            'non_link_reasons':non_link_reasons,'activity_observations':list(activities.values()),
            'automatic_merge':False,'publication_authorized':False,'paid_provider_called':False,
            'eligible_for_reviewed_statistics':False}


def registered_account_report(assessment,candidate_id):
    """Saved account activity fields, not a claim of personal participation.

    This read-side projection deliberately does not manufacture a person mention
    or an agreed activity. Only use the exact-current, format-valid routine
    account assessment with one matching registered-channel identity.
    """
    if (assessment.get('assessment_profile')!='REGISTERED_ACCOUNT_ACTIVITY'
        or assessment.get('verification_status')!='NOT_SELECTED'
        or assessment.get('output_quality')!='FORMAT_VALID'
        or assessment.get('screening') not in ('NOT_APPLICABLE','NO_POTENTIAL_VIOLATION_IDENTIFIED')
        or assessment.get('requires_human_review') is not False
        or assessment.get('differences') or assessment.get('review_reasons')):return None
    selection=assessment.get('verification_selection') or {}
    if selection.get('mandatory') is not False or selection.get('quality_sample') is not False:return None
    identity=assessment.get('candidate_identity') or {}
    if (identity.get('status')!='MATCHED' or identity.get('canonical_candidate_ids')!=[candidate_id]
        or identity.get('attribution_disagreement') is not False
        or identity.get('requires_identity_review') is not False):return None
    candidates=identity.get('candidates') or []
    if len(candidates)!=1 or candidates[0].get('candidate_id')!=candidate_id:return None
    candidate=candidates[0]
    if not any(x.get('type')=='REGISTERED_CHANNEL' and x.get('status')=='ACCOUNT_LINK_ONLY_NOT_PERSONAL_AUTHORSHIP'
               for x in candidate.get('relationships',[]) if isinstance(x,dict)):return None
    if not any(x.get('method')=='REGISTERED_ACCOUNT_EVIDENCE_LINK' and x.get('source')=='CHANNEL'
               for x in candidate.get('references',[]) if isinstance(x,dict)):return None
    fields=assessment.get('fields') or {}
    kind=fields.get('activity_type');summary=fields.get('activity_summary')
    if not isinstance(kind,dict) or not isinstance(summary,dict):return None
    typ=kind.get('value');quote=kind.get('quote');description=summary.get('value')
    if typ not in ('CAMPAIGN_EVENT','COMMUNITY_ENGAGEMENT','PUBLIC_APPEARANCE','PUBLIC_STATEMENT','OFFICIAL_DUTY','MEETING','OTHER'):return None
    if not isinstance(quote,str) or not quote.strip() or summary.get('quote')!=quote:return None
    if not isinstance(description,str) or not description.strip():return None
    return {'candidate_id':candidate_id,'activity_type':typ,'activity_quote':quote,
            'quote':quote,'summary':description,'status':'SINGLE_ASSESSOR_UNVERIFIED'}


def activity_publication_timeline(projections,*,candidate_id):
    """A timeline of reported activities ordered by source publication, not event time.

    Inputs must already be exact-current, same-scope authorized projections.
    Agreed observations and clearly labelled single-assessor account reports
    remain separate. Location must be an ACTIVITY cue attached to the identical
    source quote by the applicable assessor(s); never use publisher location.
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
        activities=list(context.get('activities',[]))
        report=registered_account_report(a,candidate_id)
        if report:activities.append(report)
        for activity in activities:
            if not isinstance(activity,dict) or activity.get('candidate_id')!=candidate_id:continue
            single=activity is report
            if not single and (a.get('verification_status')!='COMPLETE' or activity.get('status')!='AI_AGREEMENT_UNVERIFIED'):
                unresolved+=1;continue
            quote=activity.get('quote');detail=activity.get('activity_quote')
            if not isinstance(quote,str) or not isinstance(detail,str) or not detail.strip() or detail not in quote:
                unresolved+=1;continue
            places={}
            expected_status='SINGLE_ASSESSOR_UNVERIFIED' if single else 'AI_AGREEMENT_UNVERIFIED'
            expected_assessors={'PRIMARY'} if single else {'PRIMARY','VERIFIER'}
            for loc in context.get('locations',[]):
                if not isinstance(loc,dict) or loc.get('role')!='ACTIVITY' or loc.get('status')!=expected_status or loc.get('resolution')!='MATCHED':continue
                traces=loc.get('source_quotes') or []
                if {x.get('assessor') for x in traces if isinstance(x,dict) and x.get('quote')==quote}!=expected_assessors:continue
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
                'location_context_status':('SAME_QUOTE_SINGLE_ASSESSOR' if single else 'SAME_QUOTE_AI_AGREEMENT') if location else 'UNRESOLVED',
                'status':expected_status,'independent_corroboration_established':False,
                'attribution_basis':'REGISTERED_ACCOUNT_REPORT' if single else 'EXPLICIT_ACTIVITY_REFERENCE',
                'personal_participation_verified':False,'activity_summary':activity.get('summary') if single else None})
    entries.sort(key=lambda x:(x['publication_date'] or '',x['source_id'],x['activity_quote']),reverse=True)
    return {'contract':'BAWASLU_CANDIDATE_PUBLICATION_TIMELINE_V1',
        'candidate_id':candidate_id,'entries':entries,'ordering':'SOURCE_PUBLICATION_DATE_DESC',
        'undated_observations':undated,'unresolved_candidate_observations':unresolved,
        'event_chronology_confirmed':False,'complete_activity_coverage':False,
        'selected_capture_count':len(projections),'publication_authorized':False,
        'eligible_for_reviewed_statistics':False,'paid_provider_called':False}
