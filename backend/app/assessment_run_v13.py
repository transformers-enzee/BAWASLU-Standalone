"""Bounded, local evaluation runner. No automatic provider, network or DB setup.

The operator supplies an approved corpus, a stateless provider adapter and an
explicit request budget. Expected labels never enter the assessment prompt.
"""
import hashlib
import copy
from .assessment_dimensions_v13 import validate_dataset,evaluate_dimensions
from .assessment_error_analysis_v13 import analyze_benchmark_errors
from .intelligence_assessment_v13 import Evidence,PROMPT_VERSION
from .candidate_identity_v13 import CandidateResolver
from .relevance_v13 import normalize_scope
from .assessment_v13_pilot import run_shadow

def run_benchmark(cases,sources,*,model,send,max_requests,split='refine',sample_percent=100):
    validate_dataset(cases)
    if not isinstance(model,str) or not model.strip():raise ValueError('Model required')
    if split not in ('refine','holdout'):raise ValueError('Invalid split')
    if type(max_requests) is not int or max_requests<1:raise ValueError('Explicit positive request budget required')
    if type(sample_percent) is not int or not 0<=sample_percent<=100:raise ValueError('Invalid sample percentage')
    selected=[c for c in cases if c['split']==split]
    if not selected:raise ValueError('No cases for split')
    # Reserve the maximum possible work before sending anything; no partially
    # evaluated data set may be reported as complete due to an exhausted budget.
    if max_requests<2*len(selected):raise ValueError('Budget must cover two calls per case')
    prepared=[]
    for c in selected:
        cid=c['case_id']
        s=sources[cid]
        text=s['text'];source_id=s['source_id'];provenance=s['provenance']
        if not isinstance(text,str) or not text.strip() or len(text)>5000:
            raise ValueError('Expected nonempty authorized excerpt of at most 5000 characters')
        if hashlib.sha256(text.encode()).hexdigest()!=c['source_digest']:
            raise ValueError('Source digest mismatch')
        if not isinstance(source_id,str) or not source_id or provenance not in (
                'BOOLEAN_SEARCH','KEYWORD_SEARCH','CANDIDATE_TRACKING','BOTH'):
            raise ValueError('Invalid source identity or provenance')
        scope=normalize_scope(s['monitoring_context'])
        if scope is None:raise ValueError('Monitoring context required')
        resolver=CandidateResolver(s.get('registry',[]))
        prepared.append((cid,Evidence(source_id,text,provenance,monitoring_context=scope),resolver,
                         s.get('channel'),s.get('election_context')))
    remaining=max_requests;attempted=0;outputs={};receipts={};routed_outputs={};routed_counts={}
    def reserve():
        nonlocal remaining,attempted
        if remaining<=0:return False
        remaining-=1;attempted+=1
        return True
    for cid,evidence,resolver,channel,context in prepared:
        # Retain responses only in memory for the paired routing replay. Never
        # send a second provider request merely to compare verifier policies.
        recorded=[]
        def capture(m,messages):
            try:
                raw=send(m,messages)
                recorded.append((copy.deepcopy(messages),copy.deepcopy(raw),False))
                return raw
            except Exception:
                recorded.append((copy.deepcopy(messages),None,True))
                raise
        shadow=run_shadow(evidence,model=model,reserve=reserve,send=capture,request_capacity=2,
                          candidate_resolver=resolver,channel=channel,election_context=context,
                          sample_percent=sample_percent)
        outputs[cid]=shadow['assessment']
        receipts[cid]=shadow['requests']
        if sample_percent==100:
            cursor=0
            def replay(m,messages):
                nonlocal cursor
                if cursor>=len(recorded):raise RuntimeError('Recorded response unavailable')
                original,raw,failed=recorded[cursor];cursor+=1
                if original!=messages or failed:raise RuntimeError('Recorded response unavailable')
                return copy.deepcopy(raw)
            routed=run_shadow(evidence,model=model,reserve=lambda:True,send=replay,request_capacity=2,
                              candidate_resolver=resolver,channel=channel,election_context=context,sample_percent=4)
            routed_outputs[cid]=routed['assessment']
            routed_counts[cid]=routed['attempted_requests']
    report=evaluate_dimensions(cases,outputs,split)
    report.update(model=model,prompt_version=PROMPT_VERSION,attempted_requests=attempted,
                  requested_budget=max_requests,verification_sample_percent=sample_percent,
                  provider_error_cases=sum(a['verification_status']=='ERROR' for a in outputs.values()))
    if sample_percent==100:
        routed_report=evaluate_dimensions(cases,routed_outputs,split)
        report['paired_routing_replay']={'method':'SAME_RECORDED_RESPONSES_NO_EXTRA_PROVIDER_CALLS',
            'sample_percent':4,'simulated_requests':sum(routed_counts.values()),
            'observed_full_verification_requests':attempted,
            'simulated_requests_avoided':max(0,attempted-sum(routed_counts.values())),
            'provider_error_cases':sum(a['verification_status']=='ERROR' for a in routed_outputs.values()),
            'metrics':routed_report,'production_accuracy_measured':False}
    report['error_analysis']=analyze_benchmark_errors(cases,outputs,split=split,
        routed_outputs=routed_outputs if sample_percent==100 else None)
    return {'report':report,'predictions':outputs,'request_receipts':receipts}
