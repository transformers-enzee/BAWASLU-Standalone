"""Pure Dev1/Dev2 relevance correction interface, not a storage or write API."""
LABELS={'RELEVANT','IRRELEVANT','UNDETERMINED'}
def effective_relevance(ai_label,override=None,*,potential_violation=False):
    """A validated persistent Dev2 correction may overlay the AI decision.
    Scope, authorization, optimistic revision and immutable event persistence
    are requirements on the caller, not implied by this pure projection.
    """
    if ai_label not in LABELS:raise ValueError('Invalid AI relevance')
    if override is not None and override not in ('RELEVANT','IRRELEVANT'):raise ValueError('Invalid officer relevance override')
    return {'ai_label':ai_label,'effective_label':override if override is not None else ai_label,
            'origin':'OFFICER_OVERRIDE' if override is not None else 'AI',
            'retain_evidence':True,'mandatory_violation_review':potential_violation is True,
            'publication_authorized':False,'legal_violation_confirmed':False}


def correction_event(*,scope_kind,scope_id,source_id,actor_id,ai_run_id,current_revision,expected_revision,action,reason,previous_override=None):
    """Build a proposed immutable event after caller has authenticated/authorized
    scope, locked its correction stream, and verified the current AI receipt.
    Caller persists event atomically under a unique scoped revision constraint.
    AI run is provenance, not part of the persistent override stream key.
    """
    if scope_kind not in ('PROJECT','WATCHLIST_OWN','WATCHLIST_RELATED'):raise ValueError('Invalid correction context')
    ids=[]
    for v in (scope_id,source_id,actor_id):
        if isinstance(v,bool) or not isinstance(v,(str,int)) or not str(v).isascii() or not str(v).isdigit() or not 1<=int(v)<=2147483647:raise ValueError('Invalid scoped identity')
        ids.append(str(int(v)))
    if type(current_revision) is not int or current_revision<0 or type(expected_revision) is not int or current_revision!=expected_revision:raise ValueError('Correction changed; reload before saving')
    if not isinstance(ai_run_id,str) or not ai_run_id or len(ai_run_id)>128:raise ValueError('Current assessment receipt required')
    if previous_override not in (None,'RELEVANT','IRRELEVANT'):raise ValueError('Invalid prior override')
    if action not in ('MARK_RELEVANT','MARK_IRRELEVANT','RESTORE_AI'):raise ValueError('Invalid correction action')
    if not isinstance(reason,str) or not 10<=len(reason.strip())<=1500:raise ValueError('Provide a correction reason of 10–1500 characters')
    if action=='RESTORE_AI' and previous_override is None:raise ValueError('No active override to restore')
    return {'contract':'BAWASLU_RELEVANCE_CORRECTION_V1','scope_kind':scope_kind,'scope_id':ids[0],
            'source_id':ids[1],'actor_id':ids[2],'ai_run_id':ai_run_id,'revision':current_revision+1,
            'previous_override':previous_override,'override':{'MARK_RELEVANT':'RELEVANT','MARK_IRRELEVANT':'IRRELEVANT','RESTORE_AI':None}[action],
            'action':action,'reason':reason.strip(),'retain_evidence':True,'publication_authorized':False}
