"""Deployment-configured Chat Completions adapter for approved assessments.
No network on import. No automatic retry, redirect, or client-supplied URL.
"""
import os
from urllib.parse import urlsplit

def usage_summary(raw):
    if not isinstance(raw,dict):raw={}
    def number(*keys):
        for key in keys:
            value=raw.get(key)
            if type(value) is int and 0<=value<=100000000:return value
        return None
    i=number('prompt_tokens','input_tokens')
    o=number('completion_tokens','output_tokens')
    return {'input_tokens':i,'output_tokens':o,'usage_reported':i is not None and o is not None,
            'cost_usd':None,'cost_status':'NOT_REPORTED_BY_PROVIDER'}

def configured_sender(model_env='BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL'):
    if model_env not in ('BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL','BAWASLU_DEV1_PROJECT_ASSESSMENT_MODEL'):
        raise ValueError('Unsupported assessment model configuration')
    import httpx
    from .intelligence_assessment_v13 import PROMPT_A,PROMPT_B,assessment_response_schema
    key=os.getenv('OPENAI_API_KEY','').strip()
    model=os.getenv(model_env,'').strip()
    base=os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1').strip().rstrip('/')
    u=urlsplit(base)
    if not key or not model or u.scheme!='https' or not u.hostname or u.username or u.password or u.query or u.fragment:
        raise ValueError('Valid deployment-configured AI provider required')
    # Use strict structured outputs on the known official OpenAI endpoint and
    # model family; compatible gateways retain JSON mode plus explicit prompt shape.
    fmt={'type':'json_schema','json_schema':{'name':'watchlist_assessment','strict':True,'schema':assessment_response_schema()}} if u.hostname=='api.openai.com' and model in ('gpt-4o-mini','gpt-4o-mini-2024-07-18') else {'type':'json_object'}
    def send(model_name,messages):
        if model_name!=model or os.getenv(model_env,'').strip()!=model:
            raise PermissionError('Configured assessment model changed')
        if not isinstance(messages,list) or len(messages)!=2 or messages[0].get('role')!='system' or messages[0].get('content') not in (PROMPT_A,PROMPT_B) or messages[1].get('role')!='user':
            raise ValueError('Invalid assessment prompt contract')
        with httpx.Client(timeout=httpx.Timeout(65.0,connect=8.0),follow_redirects=False,transport=httpx.HTTPTransport(retries=0)) as client:
            response=client.post(base+'/chat/completions',headers={'Authorization':'Bearer '+key},
                json={'model':model,'temperature':0,'max_tokens':2000,'response_format':fmt,'messages':messages})
            response.raise_for_status()
            raw=response.json()
        if not isinstance(raw,dict):raise ValueError('Invalid assessment response')
        return raw
    return send
