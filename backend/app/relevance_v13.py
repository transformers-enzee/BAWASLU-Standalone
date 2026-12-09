"""Contextual relevance proposals; no source deletion or publication decisions."""
from collections.abc import Mapping

LABELS={'RELEVANT','IRRELEVANT','UNDETERMINED'}

def normalize_scope(scope):
    if scope is None:return None
    if not isinstance(scope,Mapping):raise ValueError('Invalid relevance context')
    kind=scope.get('kind')
    if kind not in ('PROJECT','WATCHLIST'):raise ValueError('Invalid relevance scope')
    name=scope.get('name')
    if not isinstance(name,str) or not name.strip():raise ValueError('Monitoring subject required')
    out={'kind':kind,'name':name.strip()[:255]}
    if kind=='PROJECT':
        cid=scope.get('tracked_candidate_id')
        if isinstance(cid,str) and cid.startswith('candidate:') and cid[10:].isdigit():out['tracked_candidate_id']=cid
    if kind=='WATCHLIST' and scope.get('capture_relation') in ('OWN_POST','THIRD_PARTY_MENTION'):
        out['capture_relation']=scope['capture_relation']
        cid=scope.get('tracked_candidate_id')
        if isinstance(cid,str) and cid.startswith('candidate:') and cid[10:].isdigit():out['tracked_candidate_id']=cid
    for k in ('objective','boolean_query'):
        value=scope.get(k,'')
        if not isinstance(value,str):raise ValueError('Invalid monitoring context')
        out[k]=value[:2000]
    for k in ('main_keywords','secondary_keywords','excluded_keywords','aliases'):
        values=scope.get(k,[])
        if not isinstance(values,list) or any(not isinstance(v,str) for v in values):
            raise ValueError('Invalid monitoring terms')
        out[k]=[v[:200] for v in values[:31 if k=='aliases' else 30]]
    return out

def normalize_relevance(raw,text,field='relevance'):
    value=raw.get(field) if isinstance(raw,Mapping) else None
    if not isinstance(value,Mapping):
        return {'label':'UNDETERMINED','quote':None,'reason':'MISSING_RELEVANCE'}
    label=value.get('label');quote=value.get('quote')
    supported=isinstance(quote,str) and len(quote.strip())>=8 and quote in text
    if not isinstance(label,str) or label not in LABELS or not supported:
        return {'label':'UNDETERMINED','quote':None,'reason':'UNSUPPORTED_RELEVANCE'}
    reason=value.get('reason')
    return {'label':label,'quote':quote,'reason':reason[:300] if isinstance(reason,str) else ''}

def relevance_decision(primary,verifier,*,scope,screening,categories,registered_account=False,error=False):
    p=primary['label'];v=verifier['label'] if verifier is not None else None
    reasons=[]
    if scope is None:
        return {'label':'UNDETERMINED','scope_status':'NOT_SUPPLIED','retain_evidence':True,
                'review_required':False,'auto_discard':False,'reasons':['NO_MONITORING_CONTEXT']}
    if error or p=='UNDETERMINED' or v=='UNDETERMINED':
        reasons.append('RELEVANCE_UNCERTAIN')
    if v is not None and p!=v:reasons.append('RELEVANCE_DISAGREEMENT')
    # Scope relevance and electoral risk are distinct. Preserve alleged misconduct
    # and reputation evidence even when a particular project's topic is unrelated.
    if screening in ('POTENTIAL_VIOLATION','UNDETERMINED') or 'BAWASLU_REPUTATION' in categories:
        if p!='RELEVANT' or (v is not None and v!='RELEVANT'):
            reasons.append('ELECTORAL_SIGNAL_RETAINED')
    if registered_account and scope['kind']=='WATCHLIST':
        if p!='RELEVANT' or (v is not None and v!='RELEVANT'):
            reasons.append('REGISTERED_PROFILE_EVIDENCE_RETAINED')
    if p=='IRRELEVANT' and v is None:reasons.append('NEGATIVE_REQUIRES_VERIFICATION')
    label='UNDETERMINED' if reasons else p
    return {'label':label,'scope_status':'ASSESSED','retain_evidence':True,
            'review_required':bool(reasons),'auto_discard':False,'reasons':reasons}


def reconcile_dimension(primary,verifier,*,applicable=True,error=False):
    """Preserve each independently grounded judgment; no destructive action."""
    p=primary['label'];v=verifier['label'] if verifier is not None else None
    if not applicable:label='NOT_APPLICABLE'
    elif error or p=='UNDETERMINED' or v=='UNDETERMINED' or (v is not None and p!=v) or (p=='IRRELEVANT' and v is None):label='UNDETERMINED'
    else:label=p
    return {'label':label,'primary':primary,'verifier':verifier,
            'conclusive_negative':label=='IRRELEVANT' and p==v=='IRRELEVANT',
            'retain_evidence':True,'publication_authorized':False}

def relevance_dimensions(primary,verifier,*,scope,screening,categories,registered_account=False,error=False):
    """Independent dimensions; monitoring topic is not statutory jurisdiction.
    An observed registered channel proves monitoring linkage only.
    No model judgment or conjunction here authorizes publication.
    """
    candidate_applicable=bool(scope and scope.get('tracked_candidate_id'))
    out={}
    for name in ('project','candidate','electoral','bawaslu'):
        key='relevance' if name=='project' else name+'_relevance'
        applicable=(bool(scope and scope['kind']=='PROJECT') if name=='project' else candidate_applicable if name=='candidate' else True)
        # Watchlist's existing contextual relevance is independently preserved
        # in the legacy monitoring relevance projection; not a Project decision.
        out[name]=reconcile_dimension(primary[key],verifier[key] if verifier is not None else None,applicable=applicable,error=error)
    # Contradictory negatives cannot conceal a separately detected electoral or
    # institutional signal. Keep the original model judgments for inspection.
    for name,signal in [('electoral',screening=='POTENTIAL_VIOLATION' or 'ELECTORAL_OPERATIONS' in categories),
                        ('bawaslu','BAWASLU_REPUTATION' in categories)]:
        if signal and out[name]['label']!='RELEVANT':
            out[name].update(label='UNDETERMINED',conclusive_negative=False,signal_preserved=True)
    if registered_account:
        out['candidate']['registered_account_retention']=True
    material=screening in ('POTENTIAL_VIOLATION','UNDETERMINED') or bool(set(categories)&{'ELECTORAL_OPERATIONS','BAWASLU_REPUTATION'})
    exclusion=out['electoral']['conclusive_negative'] and out['bawaslu']['conclusive_negative'] and not material and not error
    out['routing']={'operational_exclusion_candidate':bool(exclusion),
                    'potential_violation_review_required':screening=='POTENTIAL_VIOLATION',
                    'retain_evidence':True,'publication_authorized':False,
                    'officer_override_contract_pending':True}
    return out
