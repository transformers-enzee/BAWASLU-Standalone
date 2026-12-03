"""Read-only paired relevance evaluation; no provider or persistence access."""
from collections import Counter

DIMENSIONS=('project','candidate','electoral','bawaslu')
LABELS={'RELEVANT','IRRELEVANT','UNDETERMINED','NOT_APPLICABLE'}

def ratio(n,d):return n/d if d else None

def _label(value):
    return value if isinstance(value,str) and value in LABELS else 'UNDETERMINED'

def paired_relevance(cases,outputs):
    """Only explicit gold dimensions are scored, never infer labels from predictions.
    Missing verifier counts as abstention; report paired denominators separately.
    A positive recovered to uncertain is retention, not a correct positive.
    """
    result={}
    for dim in ('monitoring',*DIMENSIONS):
        counters={stage:Counter() for stage in ('primary','verifier','combined')}
        recovery=Counter();errors=[]
        for case in cases:
            gold=case['expected'].get('relevance') if dim=='monitoring' else (case['expected'].get('relevance_dimensions') or {}).get(dim)
            if gold not in ('RELEVANT','IRRELEVANT'):continue
            a=outputs[case['case_id']]
            if dim=='monitoring':
                values=((a.get('primary') or {}).get('relevance') or {},
                        (a.get('verifier') or {}).get('relevance') or {},a.get('relevance') or {})
            else:
                d=(a.get('relevance_dimensions') or {}).get(dim) or {}
                values=(d.get('primary') or {},d.get('verifier') or {},d)
            p,v,f=map(lambda x:_label(x.get('label')),values)
            if a.get('verification_status')!='COMPLETE':v='UNDETERMINED'
            for stage,label in zip(counters,(p,v,f)):
                count=counters[stage];count['gold_cases']+=1
                count['gold_positive']+=gold=='RELEVANT'
                if label=='RELEVANT':count['tp' if gold=='RELEVANT' else 'fp']+=1
                elif label=='IRRELEVANT':count['fn' if gold=='RELEVANT' else 'tn']+=1
                else:count['abstained_positive' if gold=='RELEVANT' else 'abstained_negative']+=1
            if gold=='RELEVANT' and p=='IRRELEVANT':
                recovery['primary_false_exclusions']+=1
                recovery['verifier_positive_recovery']+=v=='RELEVANT'
                recovery['combined_positive_recovery']+=f=='RELEVANT'
                recovery['combined_retained_uncertain']+=f=='UNDETERMINED'
            if gold=='RELEVANT' and f=='IRRELEVANT':
                errors.append({'case_id':case['case_id'],'type':'FALSE_EXCLUSION','dimension':dim})
            recovery['paired_verified_cases']+=a.get('verification_status')=='COMPLETE'
        def report(n):
            d={k:n[k] for k in ('gold_cases','gold_positive','tp','fp','tn','fn','abstained_positive','abstained_negative')}
            return {**d,'precision':ratio(n['tp'],n['tp']+n['fp']),
                    'recall_including_abstentions':ratio(n['tp'],n['gold_positive']),
                    'false_exclusion_rate':ratio(n['fn'],n['gold_positive']),
                    'decision_coverage':ratio(n['tp']+n['fp']+n['tn']+n['fn'],n['gold_cases'])}
        result[dim]={'stages':{k:report(v) for k,v in counters.items()},'recovery':dict(recovery),
                     'verifier_positive_recovery_rate':ratio(recovery['verifier_positive_recovery'],recovery['primary_false_exclusions']),
                     'critical_errors':errors}
    return result
