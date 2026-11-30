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
