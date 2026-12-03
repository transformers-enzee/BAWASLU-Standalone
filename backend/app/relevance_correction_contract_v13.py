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
