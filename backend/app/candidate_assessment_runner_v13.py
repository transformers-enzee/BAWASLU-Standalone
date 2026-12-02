"""Explicit candidate-only pilot integration; never invoked by scheduler or API."""
from .assessment_v13_pilot import pilot_selected,run_shadow
from .candidate_evidence_v13 import load_candidate_only_evidence
from .intelligence_assessment_v13 import PROMPT_VERSION
from .assessment_lifecycle_v13 import input_key

def run_authorized_candidate_pilot(db,actor,store,env,*,campaign_id,result_id,revision,
                                   model,send,previous_run_id=None):
    """Require existing authorized source, exact pilot target, and separate store.

    No live caller is registered. The store must be independently verified and
    provisioned; environment flags alone are not proof of database isolation.
    The existing campaign quota reservation is invoked per provider attempt.
    """
    if not pilot_selected(env,campaign_id,result_id,result_id,False,None):
        raise PermissionError('Explicit isolated pilot scope required')
    if actor.get('permissions',{}).get('review_ai_suggestions') is not True:
        raise PermissionError('Assessment permission required')
    evidence,resolver,channel=load_candidate_only_evidence(db,actor,campaign_id,result_id)
    # Only exact campaign creator context is accepted by the loader.
    scope=f"campaign:{int(campaign_id)}:actor:{actor['id']}"
    key=input_key(evidence,model,PROMPT_VERSION,resolver.rows,channel)
    row,claimed=store.claim(scope,evidence.source_id,revision,key,previous_run_id)
    if not claimed:
        return {'run_id':row['run_id'],'state':row['state'],'revision':row['revision'],
                'attempted_requests':0,'reused':row['state']=='COMPLETE','replayed':False}
    from .auto_relevance import reserve_automatic_ai_request
    # The read-only source snapshot must not leave a pending transaction open
    # across the provider call. Quota reservation maintains its own commits.
    shadow=run_shadow(evidence,model=model,
        reserve=lambda:reserve_automatic_ai_request(db,int(campaign_id)),
        send=send,request_capacity=2,candidate_resolver=resolver,channel=channel)
    shadow['source_text_scope']='CANDIDATE_CHANNEL_EXCERPT'
    done=store.finish(scope,evidence.source_id,revision,row['run_id'],shadow)
    return {'run_id':done['run_id'],'state':done['state'],'revision':done['revision'],
            'attempted_requests':shadow['attempted_requests'],'reused':False,'replayed':False}


def run_independent_watchlist_fixture(db,actor,store,*,watchlist_id,result_id,revision,
                                      model,send,previous_run_id=None):
    """Offline D1.2 integration contract; not a production dispatch route.

    Both source and assessment stores must be distinct in-memory SQLite engines.
    The injected fixture responder is used by offline tests only. Production
    execution requires independently approved storage and quota reservation.
    """
    from .candidate_evidence_v13 import load_independent_watchlist_evidence
    from .assessment_lifecycle_v13 import AssessmentStore
    source_engine=db.get_bind()
    if not isinstance(store,AssessmentStore):
        raise PermissionError('Explicit isolated fixture assessment store required')
    engines=(source_engine,store.engine)
    if source_engine is store.engine or any(
        engine.dialect.name!='sqlite' or engine.url.database!=':memory:' for engine in engines):
        raise PermissionError('Distinct in-memory fixture databases required')
    if not callable(send) or not model:raise ValueError('Fixture model and responder required')
    evidence,resolver,channel=load_independent_watchlist_evidence(db,actor,watchlist_id,result_id)
    scope=f"watchlist:{int(watchlist_id)}:actor:{actor['id']}"
    key=input_key(evidence,model,PROMPT_VERSION,resolver.rows,channel)
    row,claimed=store.claim(scope,evidence.source_id,revision,key,previous_run_id)
    if not claimed:
        return {'run_id':row['run_id'],'state':row['state'],'revision':row['revision'],
                'attempted_requests':0,'reused':row['state']=='COMPLETE',
                'replayed':False,'publication_authorized':False}
    # The offline fixture has a maximum of two injected responses: one primary
    # and one independent verifier. Never call the legacy campaign quota/queue.
    shadow=run_shadow(evidence,model=model,reserve=lambda:True,
        send=send,request_capacity=2,candidate_resolver=resolver,channel=channel)
    shadow['source_text_scope']='INDEPENDENT_WATCHLIST_EXCERPT'
    done=store.finish(scope,evidence.source_id,revision,row['run_id'],shadow)
    return {'run_id':done['run_id'],'state':done['state'],'revision':done['revision'],
            'attempted_requests':shadow['attempted_requests'],'reused':False,'replayed':False,
            'publication_authorized':False}
