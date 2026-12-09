"""Offline fixture evaluation; not a measurement of production model accuracy."""
def evaluate_cases(cases):
    """Unknown predictions are counted separately and never reported as true negatives."""
    counts={'tp':0,'fp':0,'tn':0,'fn':0,'abstained_positive':0,'abstained_negative':0}
    ids=set()
    for case in cases:
        cid=case['case_id'];expected=case['expected'];actual=case['actual']
        if not isinstance(cid,str) or not cid or cid in ids or type(expected) is not bool:
            raise ValueError('Unique fixture ID and Boolean expected label required')
        ids.add(cid)
        if actual=='POTENTIAL_VIOLATION':counts['tp' if expected else 'fp']+=1
        elif actual=='NO_POTENTIAL_VIOLATION_IDENTIFIED':counts['fn' if expected else 'tn']+=1
        else:counts['abstained_positive' if expected else 'abstained_negative']+=1
    def ratio(a,b):return a/b if b else None
    return {**counts,'fixture_count':len(ids),
        'precision':ratio(counts['tp'],counts['tp']+counts['fp']),
        'recall_including_abstentions':ratio(counts['tp'],counts['tp']+counts['fn']+counts['abstained_positive']),
        'decision_coverage':ratio(sum(counts[k] for k in ('tp','fp','tn','fn')),len(ids)),
        'production_accuracy_measured':False}
