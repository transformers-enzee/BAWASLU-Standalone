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

def normalize_relevance(raw,text):
    value=raw.get('relevance') if isinstance(raw,Mapping) else None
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
