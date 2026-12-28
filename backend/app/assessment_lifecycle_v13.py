"""Versioned V1.3 shadow integration. No scheduler, publication or automatic DDL.

The caller must authenticate and authorize access to scope_id before calling the
internal repository. Use a separate, explicitly provisioned development store.
Never expose raw records directly to a browser or call from a public API.
"""
from datetime import datetime, timezone
import hashlib
import json
import uuid
from sqlalchemy import text
from .incident_correlation_v13 import propose_link

CONTRACT='BAWASLU_V13_HANDOFF_V1'

def now():
    return datetime.now(timezone.utc).isoformat()

def canonical_json(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def input_key(evidence,model,prompt_version,registry_snapshot,channel):
    payload={'source_id':evidence.source_id,'source_digest':hashlib.sha256(evidence.text.encode()).hexdigest(),
             'provenance':evidence.provenance,'monitoring_context':evidence.monitoring_context,'model':model,'prompt_version':prompt_version,
             'registry':registry_snapshot,'channel':channel}
    return hashlib.sha256(canonical_json(payload).encode()).hexdigest()

def review_handoff(assessment):
    """Advisory queue classification, not authorization to publish or dispatch."""
    reasons=set(assessment.get('review_reasons') or [])
    screening=assessment.get('screening')
    candidate=assessment.get('candidate_identity') or {}
    incident=assessment.get('incident_context') or {}
    error=assessment.get('verification_status')=='ERROR'
    if error:
        lane='ENHANCED';priority='HIGH';reasons.add('ASSESSMENT_PROVIDER_OR_QUOTA_ERROR')
    elif screening=='POTENTIAL_VIOLATION':
        reasons.add('POTENTIAL_VIOLATION')
        if ('HIGH_RISK' in reasons or 'ASSESSOR_DISAGREEMENT' in reasons or
                candidate.get('requires_identity_review') or incident.get('location_disagreement')):
            lane='ENHANCED';priority='HIGH'
        else:lane='STANDARD';priority='NORMAL'
    elif screening=='UNDETERMINED' or reasons or candidate.get('attribution_disagreement'):
        lane='STANDARD';priority='NORMAL'
        if candidate.get('attribution_disagreement'):reasons.add('CANDIDATE_ATTRIBUTION_DISAGREEMENT')
        if screening=='UNDETERMINED':reasons.add('UNRESOLVED_SCREENING')
    elif screening in ('NO_POTENTIAL_VIOLATION_IDENTIFIED','NOT_APPLICABLE'):
        lane='NO_MANDATORY_REVIEW';priority='NONE'
    else:
        lane='ENHANCED';priority='HIGH';reasons.add('UNKNOWN_SCREENING_STATE')
    return {'contract':CONTRACT,'review_lane':lane,'review_priority':priority,
            'review_reasons':sorted(reasons),'review_required':lane!='NO_MANDATORY_REVIEW',
            'status':'HELD' if error else 'ADVISORY_ONLY','publication_authorized':False,
            'eligible_for_reviewed_statistics':False,'automatic_dispatch':False,
            'human_decision_owned_by':'DEVELOPER_2_GOVERNANCE'}

class AssessmentStore:
    """SQLAlchemy Core storage, with unique claims and immutable completed revisions.

    The engine must point at an approved isolated store with the proposed tables
    provisioned separately. A claimed row is never automatically replayed.
    """
    def __init__(self,engine):
        self.engine=engine

    def _row(self,c,scope,source,revision):
        return c.execute(text('SELECT * FROM dev1_v13_assessment_runs WHERE scope_id=:s AND source_id=:e AND revision=:v'),
                         {'s':scope,'e':source,'v':revision}).mappings().first()

    def _latest(self,c,scope,source):
        return c.execute(text('SELECT * FROM dev1_v13_assessment_runs WHERE scope_id=:s AND source_id=:e ORDER BY revision DESC LIMIT 1'),
                         {'s':scope,'e':source}).mappings().first()

    def get(self,scope,source,revision):
        with self.engine.connect() as c:
            row=self._row(c,scope,source,revision)
            return dict(row) if row else None

    def latest(self,scope,source):
        """Internal read only; caller must authorize the precise source and scope."""
        with self.engine.connect() as c:
            row=self._latest(c,scope,source)
            return dict(row) if row else None

    def recent_source_ids(self,scope,limit=20):
        """Internal bounded inventory of distinct historical sources in one scope."""
        if not isinstance(scope,str) or not scope or type(limit) is not int or not 1<=limit<=20:
            raise ValueError('Invalid assessment inventory scope or limit')
        with self.engine.connect() as c:
            return list(c.execute(text("""SELECT source_id FROM dev1_v13_assessment_runs
                WHERE scope_id=:s GROUP BY source_id
                ORDER BY MAX(created_at) DESC, source_id LIMIT :n"""),{'s':scope,'n':limit}).scalars())

    def claim(self,scope,source,revision,key,previous_run_id=None):
        if not isinstance(scope,str) or not scope or not isinstance(source,str) or not source:
            raise ValueError('Scope and source required')
        if type(revision) is not int or revision<1 or not isinstance(key,str) or len(key)!=64:
            raise ValueError('Invalid version or input key')
        with self.engine.begin() as c:
            existing=self._row(c,scope,source,revision)
            if existing:
                if existing['input_key']!=key:raise ValueError('Revision input changed; explicit new revision required')
                return dict(existing),False
            last=self._latest(c,scope,source)
            if last:
                # An identical concurrent claim may be inserted between our
                # initial revision lookup and this latest-run lookup.
                if last['revision']==revision:
                    if last['input_key']!=key:
                        raise ValueError('Revision input changed; explicit new revision required')
                    return dict(last),False
                if last['state']!='COMPLETE' or revision!=last['revision']+1 or previous_run_id!=last['run_id']:
                    raise ValueError('New revision must reference latest complete run; held/claimed runs require manual reconciliation')
                # Identical authorized input has already been assessed. Reuse the
                # current immutable result instead of reserving another paid call.
                # A new version number alone is not a reason to reprocess evidence.
                if last['input_key']==key:return dict(last),False
            elif revision!=1 or previous_run_id is not None:
                raise ValueError('First revision must be 1')
            run_id=uuid.uuid4().hex
            changed=c.execute(text("""INSERT INTO dev1_v13_assessment_runs
                (run_id,scope_id,source_id,revision,previous_run_id,input_key,state,created_at)
                VALUES (:r,:s,:e,:v,:p,:k,'CLAIMED',:t)
                ON CONFLICT (scope_id,source_id,revision) DO NOTHING"""),
                {'r':run_id,'s':scope,'e':source,'v':revision,'p':previous_run_id,'k':key,'t':now()}).rowcount
            row=self._row(c,scope,source,revision)
            if not row or row['input_key']!=key:raise ValueError('Concurrent revision input conflict')
            return dict(row),changed==1 and row['run_id']==run_id

    def reserve_stage(self,scope,source,revision,run_id,key,stage,manual_limits=None):
        """Durable pre-send receipt for one primary and one verifier attempt.
        A reserved attempt is never refunded or automatically retried.
        PostgreSQL row locking is required for dispatch reservations.
        """
        if self.engine.dialect.name!='postgresql':return False
        if stage not in ('PRIMARY','VERIFIER'):return False
        with self.engine.begin() as c:
            if manual_limits is not None:
                from .manual_assessment_batch_v13 import LOCK_ID,available_requests
                c.execute(text('SELECT pg_advisory_xact_lock(:key)'),{'key':LOCK_ID})
                remaining=available_requests(c,manual_limits)
                if remaining is not None and remaining<1:return False
            row=c.execute(text("""SELECT * FROM dev1_v13_assessment_runs
                 WHERE scope_id=:s AND source_id=:e AND revision=:v
                 AND run_id=:r AND input_key=:k AND state='CLAIMED' FOR UPDATE"""),
                 {'s':scope,'e':source,'v':revision,'r':run_id,'k':key}).mappings().first()
            if not row:return False
            try:receipt=json.loads(row['result_json']) if row['result_json'] else {'reserved_stages':[]}
            except (ValueError,TypeError):return False
            if not isinstance(receipt,dict) or set(receipt)!={'reserved_stages'}:return False
            stages=receipt['reserved_stages']
            if not isinstance(stages,list) or [x.get('stage') if isinstance(x,dict) else None for x in stages] != ([] if stage=='PRIMARY' else ['PRIMARY']):return False
            if stage=='VERIFIER' and stages[0].get('outcome')!='RESPONSE_RECEIVED':return False
            stages.append({'stage':stage,'reserved_at':now(),'outcome':'UNCONFIRMED',**({'manual_development':True} if manual_limits is not None else {})})
            c.execute(text("UPDATE dev1_v13_assessment_runs SET result_json=:j WHERE run_id=:r"),
                {'j':canonical_json(receipt),'r':run_id})
            return True

    def record_stage_outcome(self,scope,source,revision,run_id,key,stage,outcome,usage):
        """Persist response receipt immediately, including known usage on failure."""
        if self.engine.dialect.name!='postgresql' or outcome not in ('RESPONSE_RECEIVED','RESPONSE_ERROR'):return False
        from .assessment_provider_v13 import usage_summary
        with self.engine.begin() as c:
            row=c.execute(text("""SELECT result_json FROM dev1_v13_assessment_runs
                WHERE scope_id=:s AND source_id=:e AND revision=:v AND run_id=:r
                AND input_key=:k AND state='CLAIMED' FOR UPDATE"""),
                {'s':scope,'e':source,'v':revision,'r':run_id,'k':key}).mappings().first()
            if not row or not row['result_json']:return False
            receipt=json.loads(row['result_json'])
            matches=[x for x in receipt.get('reserved_stages',[]) if x.get('stage')==stage]
            if len(matches)!=1 or matches[0].get('outcome')!='UNCONFIRMED':return False
            matches[0].update(outcome=outcome,received_at=now(),usage=usage_summary(usage))
            c.execute(text("UPDATE dev1_v13_assessment_runs SET result_json=:j WHERE run_id=:r"),
                {'j':canonical_json(receipt),'r':run_id})
            return True

    def finish(self,scope,source,revision,run_id,shadow):
        assessment=shadow.get('assessment') or {}
        if assessment.get('source_id')!=source or assessment.get('publication_authorized') is not False:
            raise ValueError('Invalid assessment source or publication flag')
        handoff=review_handoff(assessment)
        state='HELD' if handoff['status']=='HELD' else 'COMPLETE'
        result={'shadow':shadow,'handoff':handoff}
        with self.engine.begin() as c:
            # Preserve committed pre-dispatch receipts even after completion.
            lock=' FOR UPDATE' if self.engine.dialect.name=='postgresql' else ''
            claimed=c.execute(text("SELECT result_json FROM dev1_v13_assessment_runs WHERE scope_id=:s AND source_id=:e AND revision=:v AND run_id=:r AND state='CLAIMED'"+lock),
                {'s':scope,'e':source,'v':revision,'r':run_id}).mappings().first()
            if not claimed:raise ValueError('Assessment claim unavailable or already completed')
            if claimed['result_json']:
                prior=json.loads(claimed['result_json'])
                result['reserved_stages']=prior['reserved_stages']
                if any(x.get('outcome')!='RESPONSE_RECEIVED' for x in result['reserved_stages']):
                    state='HELD';handoff.update(status='HELD',review_required=True,review_lane='ENHANCED',review_priority='HIGH')
                    handoff['review_reasons']=sorted(set(handoff['review_reasons'])|{'ASSESSMENT_RECEIPT_UNCONFIRMED'})
            n=c.execute(text("""UPDATE dev1_v13_assessment_runs
                  SET state=:state,result_json=:j,completed_at=:t
                  WHERE scope_id=:s AND source_id=:e AND revision=:v AND run_id=:r AND state='CLAIMED'"""),
                        {'state':state,'j':canonical_json(result),'t':now(),'s':scope,'e':source,'v':revision,'r':run_id}).rowcount
            if n!=1:raise ValueError('Assessment claim unavailable or already completed')
            return dict(self._row(c,scope,source,revision))

    def link_latest(self,scope,left_source,right_source):
        if left_source==right_source:return {'status':'SAME_SOURCE','automatic_merge':False}
        with self.engine.begin() as c:
            rows=[self._latest(c,scope,s) for s in (left_source,right_source)]
            if any(not r or r['state']!='COMPLETE' for r in rows):
                return {'status':'ASSESSMENT_UNAVAILABLE','automatic_merge':False}
            rows.sort(key=lambda r:r['run_id'])
            def projection(row):
                value=json.loads(row['result_json'])['shadow']['assessment']
                return {**value,'scope_id':scope}
            result=propose_link(*[projection(r) for r in rows])
            result['assessment_run_ids']=[r['run_id'] for r in rows]
            if result['status'] in ('POSSIBLE_SAME_INCIDENT','DUPLICATE_CONTENT_PROPOSAL'):
                c.execute(text("""INSERT INTO dev1_v13_incident_edges
                     (scope_id,left_run_id,right_run_id,proposal_json,created_at)
                     VALUES (:s,:l,:r,:j,:t) ON CONFLICT (scope_id,left_run_id,right_run_id) DO NOTHING"""),
                    {'s':scope,'l':rows[0]['run_id'],'r':rows[1]['run_id'],'j':canonical_json(result),'t':now()})
            return result

    def current_edge_proposals(self,scope):
        """Exclude edges whose source assessments have since been superseded."""
        with self.engine.connect() as c:
            rows=c.execute(text("""SELECT e.proposal_json FROM dev1_v13_incident_edges e
                 JOIN dev1_v13_assessment_runs a ON a.run_id=e.left_run_id AND a.scope_id=e.scope_id
                 JOIN dev1_v13_assessment_runs b ON b.run_id=e.right_run_id AND b.scope_id=e.scope_id
                 WHERE e.scope_id=:s AND a.state='COMPLETE' AND b.state='COMPLETE'
                 AND NOT EXISTS (SELECT 1 FROM dev1_v13_assessment_runs x WHERE x.scope_id=a.scope_id
                     AND x.source_id=a.source_id AND x.revision>a.revision)
                 AND NOT EXISTS (SELECT 1 FROM dev1_v13_assessment_runs x WHERE x.scope_id=b.scope_id
                     AND x.source_id=b.source_id AND x.revision>b.revision)
                 ORDER BY e.left_run_id,e.right_run_id"""),{'s':scope}).scalars().all()
            return [json.loads(r) for r in rows]
