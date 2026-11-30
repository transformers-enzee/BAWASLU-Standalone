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
        return {'run_id':row['run_id'],'state':row['state'],'replayed':False}
    from .auto_relevance import reserve_automatic_ai_request
    # The read-only source snapshot must not leave a pending transaction open
    # across the provider call. Quota reservation maintains its own commits.
    shadow=run_shadow(evidence,model=model,
        reserve=lambda:reserve_automatic_ai_request(db,int(campaign_id)),
        send=send,request_capacity=2,candidate_resolver=resolver,channel=channel)
    shadow['source_text_scope']='CANDIDATE_CHANNEL_EXCERPT'
    done=store.finish(scope,evidence.source_id,revision,row['run_id'],shadow)
    return {'run_id':done['run_id'],'state':done['state'],'replayed':False}
