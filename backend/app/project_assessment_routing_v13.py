"""Explicit project assessment transition hold. No automatic cutover.

All updated legacy relevance workers must honor this deployment configuration.
An environment flag cannot establish that older or external writers are idle.
"""
import json
import os

HOLD_ENV='BAWASLU_DEV1_PROJECT_ASSESSMENT_LEGACY_HOLD_IDS'
COORDINATION_ENV='BAWASLU_DEV1_PROJECT_ASSESSMENT_COORDINATED'
MANUAL_MODE_ENV='BAWASLU_DEV1_MANUAL_ASSESSMENT_MODE'

def manual_assessment_mode(env=None):
    env=os.environ if env is None else env
    return env.get(MANUAL_MODE_ENV,'').strip().lower() in ('1','true','yes')

def held_projects(env=None):
    env=os.environ if env is None else env
    raw=env.get(HOLD_ENV,'').strip()
    if not raw:return set()
    try:values=json.loads(raw)
    except (TypeError,ValueError):raise ValueError('Invalid project assessment hold configuration') from None
    if not isinstance(values,list) or any(type(x) is not int or not 1<=x<=2147483647 for x in values) or len(set(values))!=len(values):
        raise ValueError('Invalid project assessment hold configuration')
    return set(values)

def legacy_relevance_held(campaign_id,env=None):
    # A malformed explicit configuration blocks dispatch rather than silently
    # allowing legacy workers to spend against an unknown transition scope.
    if manual_assessment_mode(env):return True
    try:return int(campaign_id) in held_projects(env)
    except (TypeError,ValueError):return True

def require_project_transition(campaign_id,env=None):
    env=os.environ if env is None else env
    if env.get(COORDINATION_ENV)!='true' or int(campaign_id) not in held_projects(env):
        raise PermissionError('Coordinated project transition and legacy relevance hold required')

def legacy_dispatch_blocked():
    return {'attempted':0,'provider_blocked':True,'reason':'PROJECT_ASSESSMENT_TRANSITION_HOLD'}
