"""Authorized Watchlist relevance inspection over saved representative captures.
No provider calls, automatic publication, correction writes or source deletion.
"""
import os,json
from collections import Counter
from sqlalchemy import text,bindparam
from .access import has
from .watchlist_independent import authorized_candidate
from .watchlist_review_v13 import ready,ASSESSMENT
from .assessment_lifecycle_v13 import AssessmentStore
from .candidate_assessment_runner_v13 import prepare_independent_watchlist_assessment,current_watchlist_handoff
from .project_relevance_inspection_v13 import inspection_label,LABELS

MODEL_ENV='BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL'
READ_ENV='BAWASLU_DEV1_WATCHLIST_ASSESSMENT_READ_ENABLED'

class WatchlistRelevanceInspection:
    def __init__(self,db,actor,w,selected,relation):
        self.db,self.actor,self.w=db,actor,w
        self.selected,self.relation=selected,relation
        if selected not in ('ALL',*LABELS):raise ValueError('Invalid candidate relevance filter')
        self.model=os.getenv(MODEL_ENV,'').strip()
        self.available=bool(relation in ('OWN_POST','THIRD_PARTY_MENTION') and self.model and
            has(actor,'review_ai_suggestions') and db.get_bind().dialect.name=='postgresql' and
            ready(db,READ_ENV,[ASSESSMENT]))
        if selected!='ALL' and not self.available:raise PermissionError('Current AI relevance inspection unavailable')
        self.counts=Counter({k:0 for k in LABELS});self.labels={}
    def inspect_groups(self,groups):
        if not self.available:return groups
        scope=f"watchlist:{self.w.id}:actor:{self.actor['id']}"
        store=AssessmentStore(self.db.get_bind())
        query=text('SELECT DISTINCT source_id FROM dev1_v13_assessment_runs WHERE scope_id=:scope AND source_id IN :ids').bindparams(bindparam('ids',expanding=True))
        matched=[]
        for offset in range(0,len(groups),200):
            batch=groups[offset:offset+200]
            ids=list(dict.fromkeys(str(g['representative']) for g in batch))
            present=set(self.db.execute(query,{'scope':scope,'ids':ids}).scalars())
            for g in batch:
                sid=str(g['representative']);state='NOT_ASSESSED';assessment=None
                if sid in present:
                    try:
                        status=prepare_independent_watchlist_assessment(self.db,self.actor,store,watchlist_id=self.w.id,result_id=sid,model=self.model)
                        state=status['state']
                        if status.get('reuse_available'):
                            row=store.latest(scope,sid)
                            if row and row['state']=='COMPLETE' and row['run_id']==status['previous_run_id'] and row['revision']==status['revision']:
                                assessment=json.loads(row['result_json'])['shadow']['assessment']
                            else:state='RECONCILIATION_REQUIRED'
                    except (PermissionError,ValueError,TypeError,KeyError,AttributeError):
                        state='INSPECTION_REQUIRED'
                label=inspection_label(state,assessment,dimension='candidate')
                self.labels[sid]={'label':label,'state':state}
                self.counts[label]+=1
                if self.selected=='ALL' or self.selected==label:matched.append(g)
        return matched
    def payload(self):
        return {'available':self.available,'selected':self.selected,'counts':dict(self.counts) if self.available else None,
                'basis':'CURRENT_SAME_ACTOR_CANDIDATE_ADVISORY','scope':'SELECTED_RELATION_AND_DATE_BEFORE_RELEVANCE',
                'representative_capture_only':True,'officer_override_applied':False,
                'retain_evidence':True,'paid_provider_called':False,'publication_authorized':False}

def saved_reason(db,actor,wid,data):
    from .candidate_evidence_v13 import load_independent_watchlist_evidence
    from .project_assessment_v13 import identifier
    w=authorized_candidate(db,actor,wid)
    if not has(actor,'review_ai_suggestions'):raise PermissionError('Assessment permission required')
    if not isinstance(data,dict):raise ValueError('Select saved evidence')
    relation=data.get('relation')
    if relation not in ('OWN_POST','THIRD_PARTY_MENTION'):raise ValueError('Select candidate feed')
    sid=identifier(data.get('result_id'))
    model=os.getenv(MODEL_ENV,'').strip()
    if not model or db.get_bind().dialect.name!='postgresql' or not ready(db,READ_ENV,[ASSESSMENT]):
        return {'available':False,'paid_provider_called':False,'publication_authorized':False}
    e,_,_=load_independent_watchlist_evidence(db,actor,w.id,sid)
    if e.monitoring_context.get('capture_relation')!=relation:raise PermissionError('Candidate feed changed')
    result=current_watchlist_handoff(db,actor,AssessmentStore(db.get_bind()),watchlist_id=w.id,result_id=sid,model=model)
    a=result.get('assessment') if result.get('available') else None
    return {'available':bool(a),'result_id':str(sid),'watchlist_id':str(w.id),'relation':relation,
            'relevance_dimensions':a.get('relevance_dimensions') if a else None,
            'paid_provider_called':False,'publication_authorized':False}
