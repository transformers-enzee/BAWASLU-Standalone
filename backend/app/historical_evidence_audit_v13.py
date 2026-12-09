"""Offline historical evidence reconciliation proposals; never mutates storage.

Caller must supply an already-authorized export with explicit immutable original
collection scope per record. No DB connection, provider, AI, or merge operations.
Output includes local source IDs only, no text, URLs, handles or scope names.
"""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from .collection_identity_v13 import source_keys

MAX_ROWS=50000

def _scope(row):
    # Explicit original collection scope, not incident geography or actor scope.
    value=row.get('original_scope')
    if not isinstance(value,dict) or set(value)!= {'province','regency_city'}:
        return None
    if any(not isinstance(value[k],str) for k in ('province','regency_city')):
        return None
    p=value['province'].strip().casefold()
    r=value['regency_city'].strip().casefold()
    if r and not p:return None
    return p,r

def _keys(row):
    return set(source_keys(row.get('provider'),row.get('platform'),row.get('content_type'),
                           row.get('provider_result_id'),row.get('canonical_url')))

def _snapshot(row):
    # Exact stored text and metadata only; no fuzzy text or unknown-field equivalence.
    text=row.get('text_content')
    author=row.get('observed_handle')
    published=row.get('published_at')
    if not all(isinstance(x,str) and x.strip() for x in (text,author,published)):
        return None
    return hashlib.sha256(text.encode()).hexdigest(),author.strip().lstrip('@').casefold(),published.strip()

def audit_sources(rows):
    if not isinstance(rows,list) or len(rows)>MAX_ROWS:
        raise ValueError('Supply a bounded authorized export of up to 50000 rows')
    indexed={};keys_by_id={};buckets=defaultdict(list);unscoped=0;unidentified=0
    parents={}
    def root(i):
        while parents[i]!=i:
            parents[i]=parents[parents[i]]
            i=parents[i]
        return i
    def join(a,b):
        a,b=root(a),root(b)
        if a!=b:parents[max(a,b)]=min(a,b)
    for row in rows:
        if not isinstance(row,dict) or type(row.get('id')) is not int or row['id']<1 or row['id'] in indexed:
            raise ValueError('Every export record requires a unique positive integer source ID')
        rid=row['id'];indexed[rid]=row;parents[rid]=rid
        scope=_scope(row)
        if scope is None:unscoped+=1;continue
        keys=_keys(row)
        if not keys:unidentified+=1;continue
        keys_by_id[rid]=keys
        for key in keys:
            scoped=(scope,key)
            if buckets[scoped]:join(rid,buckets[scoped][0])
            buckets[scoped].append(rid)
    groups=defaultdict(list)
    for rid in keys_by_id:groups[root(rid)].append(rid)
    proposals=[]
    for ids in sorted((sorted(g) for g in groups.values() if len(g)>1),key=lambda g:g[0]):
        common=set.intersection(*(keys_by_id[i] for i in ids))
        snapshots=[_snapshot(indexed[i]) for i in ids]
        # Divergent IDs within the same provider/platform/kind are not automatically
        # equivalent even when a permalink is shared.
        provider_ids=defaultdict(set)
        urls=set()
        for i in ids:
            for key in keys_by_id[i]:
                if key[0]=='id':provider_ids[key[1:-1]].add(key[-1])
                elif key[0]=='url':urls.add(key)
        contradicts=any(len(v)>1 for v in provider_ids.values()) or len(urls)>1
        if not common or contradicts:status='IDENTITY_CONFLICT_REVIEW'
        elif any(s is None for s in snapshots) or len(set(snapshots))!=1:status='CONTENT_OR_METADATA_REVIEW'
        else:status='EXACT_SNAPSHOT_RECONCILIATION_PROPOSAL'
        proposals.append({'source_ids':ids,'status':status,
                          'suggested_canonical_id':ids[0] if status=='EXACT_SNAPSHOT_RECONCILIATION_PROPOSAL' else None,
                          'automatic_merge':False,'assessment_reuse_authorized':False})
    return {'records_examined':len(rows),'missing_original_scope':unscoped,
            'no_exact_identity_key':unidentified,'duplicate_groups':len(proposals),
            'records_in_groups':sum(len(p['source_ids']) for p in proposals),
            'groups':proposals,'complete_corpus_audited':False,
            'storage_mutated':False,'paid_provider_called':False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('authorized_export',type=Path)
    p.add_argument('report',type=Path)
    args=p.parse_args()
    report=audit_sources(json.loads(args.authorized_export.read_text(encoding='utf-8')))
    # Refuse to overwrite an existing report.
    with args.report.open('x',encoding='utf-8') as f:
        json.dump(report,f,indent=2)
if __name__=='__main__':main()
