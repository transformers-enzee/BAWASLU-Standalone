"""Prepare a review worksheet from an authorized local source export.
No model calls, database connection or automatic gold labels.
Caller supplies reviewed incident grouping and explicitly selected source IDs.
Never commit source exports or worksheets to the repository.
"""
import hashlib
import json
import argparse
from pathlib import Path

def prepare_review(sources,*,holdout_percent=30,seed='bawaslu-v13'):
    if type(holdout_percent) is not int or not 1<=holdout_percent<=99:
        raise ValueError('Holdout percentage must be 1 to 99')
    if not isinstance(seed,str) or not seed.strip():raise ValueError('Split seed required')
    ids=set();digests={};rows=[]
    for row in sources:
        sid=row['source_id'];group=row['group_id'];body=row['text']
        if not all(isinstance(v,str) and v.strip() for v in (sid,group,body)) or sid in ids:
            raise ValueError('Unique source ID, reviewed incident group and text required')
        if len(body)>5000:raise ValueError('Provide the exact assessed excerpt (max 5000 characters)')
        ids.add(sid)
        digest=hashlib.sha256(body.encode()).hexdigest()
        if digest in digests:
            if digests[digest]!=group:raise ValueError('Identical excerpts have conflicting incident groups')
            continue
        digests[digest]=group
        bucket=int(hashlib.sha256((seed+'\0'+group).encode()).hexdigest()[:16],16)%100
        rows.append({'case_id':sid,'group_id':group,'source_digest':digest,
                     'split':'holdout' if bucket<holdout_percent else 'refine',
                     'label_status':'PENDING_HUMAN_REVIEW',
                     'expected':{'relevance':None,'candidate_ids':None,
                         'province_code':None,'regency_city_code':None,'screening':None},
                     'review_notes':'','reviewer_reference':None})
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('sources',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--holdout-percent',type=int,default=30)
    p.add_argument('--seed',default='bawaslu-v13')
    a=p.parse_args()
    rows=prepare_review(json.loads(a.sources.read_text(encoding='utf-8')),holdout_percent=a.holdout_percent,seed=a.seed)
    with a.output.open('x',encoding='utf-8') as f:json.dump(rows,f,ensure_ascii=False,indent=2)
    print(json.dumps({'cases':len(rows),'refine':sum(r['split']=='refine' for r in rows),
                     'holdout':sum(r['split']=='holdout' for r in rows),'human_validated':0}))

if __name__=='__main__':main()
