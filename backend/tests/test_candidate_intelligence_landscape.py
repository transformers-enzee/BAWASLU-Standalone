"""Offline contract tests for the cross-candidate landscape report."""
import json
from types import SimpleNamespace
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base
from app.models import WatchlistItem
from app import candidate_intelligence_landscape as landscape


def candidate(candidate_id,name,province=''):
    return SimpleNamespace(id=candidate_id,name=name,province=province,
        related_election='Presidential Election',type='Candidate',status='Active')


def source(source_id,key,extra=None):
    return {'id':str(source_id),'source_key':key,
        'date':datetime.now(timezone.utc).date().isoformat(),
        'text':extra or 'Public information about election procedures',
        'platform':'facebook','url':'https://example.org/'+str(source_id),
        'relation':'THIRD_PARTY_MENTION','engagement_total':10}


def test_landscape_deduplicates_the_same_saved_post_across_candidates(monkeypatch):
    a,b=candidate(1,'Registered One'),candidate(2,'Registered Two')
    def fake_posts(db,profile,candidate_id,days):
        if candidate_id==1:return ([source(101,'canonical-shared'),source(102,'unique')],2)
        return ([source(101,'canonical-shared')],1)
    monkeypatch.setattr(landscape,'_post_data',fake_posts)
    posts,counts=landscape._sources(None,{},[a,b],30)
    assert len(posts)==2
    assert counts=={'1':2,'2':1}
    assert [x['name'] for x in posts[0]['candidates']] == ['Registered One','Registered Two']
    assert landscape._fingerprint({'period_days':30},posts) != landscape._fingerprint(
        {'period_days':7},posts)


def test_ai_schema_and_bilingual_prototype_sections_are_source_grounded(monkeypatch):
    posts=[source(101,'one'),source(102,'two')]
    candidates=[candidate(1,'Registered One'),candidate(2,'Registered Two')]
    monkeypatch.setattr(landscape,'_chunk',lambda items,name:(
        [{'en':'Public questions are discussed.','id':'Pertanyaan publik dibahas.',
          'evidence_ids':['101','102']}],'qa-model'))
    def fake_synthesis(obs,names,days,count):
        assert names==['Registered One','Registered Two'] and count==2
        fields={
          'headline':'Public information is the leading discussion',
          'summary':'Posts discuss election procedures',
          'supervision_focus':'Verify the latest official source',
          'needs_to_know':'What is the official procedure?'
        }
        result={}
        for name,value in fields.items():
            result[name+'_en']=value;result[name+'_id']='ID '+value
        result['briefing_evidence_ids']=['101','not-real']
        result['priorities']=[]
        for i in range(6):
            item={'evidence_ids':['102','not-real']}
            for key in ('title','finding','action','outcome','information_gaps','responsible_unit'):
                item[key+'_en']='Explanation '+key
                item[key+'_id']='Penjelasan '+key
            item['supporting_steps_en']=['Check the original source']
            item['supporting_steps_id']=['Periksa sumber asli']
            result['priorities'].append(item)
        result['limitations_en']='Saved posts only.'
        result['limitations_id']='Hanya unggahan tersimpan.'
        return result,'qa-model'
    monkeypatch.setattr(landscape,'_model_synthesis',fake_synthesis)
    report,model=landscape._make_landscape(
        posts,candidates,{'period_days':30,'jurisdiction':'all','tier':'all',
                          'candidate_ids':[1,2]})
    assert model=='qa-model'
    assert report['analyzed_saved_posts']==2
    assert report['headline_en'] and report['headline_id']
    assert report['briefing_evidence_ids']==['101']
    assert len(report['priorities'])==5
    assert report['priorities'][0]['evidence_ids']==['102']
    assert set(report['_evidence_index'])=={'101','102'}
    assert report['legal_assessment_performed'] is False
    assert '_evidence_index' not in landscape._public_report(report)


def test_blank_report_rejected_and_does_not_substitute_fiction(monkeypatch):
    with pytest.raises(ValueError,match='No saved Candidate Listening posts'):
        landscape._make_landscape([],[],{'period_days':7})


def test_missing_schema_returns_safe_read_only_status(monkeypatch):
    engine=create_engine('sqlite://')
    Base.metadata.create_all(engine,tables=[WatchlistItem.__table__])
    monkeypatch.setattr(landscape,'has',lambda *_:True)
    monkeypatch.setattr(landscape,'_scope',lambda *args,**kwargs:(
        [candidate(1,'Registered One')],{'period_days':30},'test-scope'))
    try:
        with Session(engine) as db:
            result=landscape.action(db,{'id':'test','status':'Active',
                'permissions':{'view_intelligence':True}},
                'candidateIntelligenceLandscapeStatus',{'period_days':30})
            assert result['status']=='storage_unavailable'
            assert not result['paid_provider_called']
    finally:
        engine.dispose()


def test_evidence_fetch_only_visits_cited_and_authorized_records(monkeypatch):
    from app import watchlist_independent
    a,b=candidate(1,'Registered One'),candidate(2,'Registered Two')
    calls=[]
    monkeypatch.setattr(landscape,'_sources',lambda *_:(
        (_ for _ in ()).throw(AssertionError('Never scan all saved posts for evidence'))))
    def fake_feed(db,profile,candidate_id,data):
        calls.append((str(candidate_id),list(data['evidence_result_ids'])))
        assert data['published_after'] and data['page_size']==50
        if str(candidate_id)=='1':
            return {'total':1,'posts':[{
                'id':'101','published_at':datetime.now(timezone.utc).date().isoformat(),
                'text':'Authorized evidence','platform':'facebook','url':'https://example.org/101',
                'relation':'THIRD_PARTY_MENTION'}]}
        return {'total':0,'posts':[]}
    monkeypatch.setattr(watchlist_independent,'profile_feed',fake_feed)
    report={'_evidence_index':{
        '101':{'candidates':[{'id':'1','name':'Registered One'}]},
        '103':{'candidates':[{'id':'2','name':'Registered Two'}]}}}
    rows=landscape._cited_authorized_evidence(
        None,{},[a,b],{'period_days':14},report,['101','103'])
    assert [row['id'] for row in rows]==['101']
    assert rows[0]['candidates']==[{'id':'1','name':'Registered One'}]
    assert calls==[('1',[101]),('2',[103])]


def test_evidence_does_not_return_stale_or_uncited_posts(monkeypatch):
    from app import watchlist_independent
    def fake_feed(db,profile,candidate_id,data):
        assert data['evidence_result_ids']==[500]
        return {'total':2,'posts':[
            {'id':'500','published_at':'2020-01-01','text':'Old','platform':'x'},
            {'id':'777','published_at':datetime.now(timezone.utc).date().isoformat(),
             'text':'Not cited','platform':'x'}]}
    monkeypatch.setattr(watchlist_independent,'profile_feed',fake_feed)
    rows=landscape._cited_authorized_evidence(None,{},[candidate(1,'Registered')],
        {'period_days':7},{'_evidence_index':{'500':{'candidates':[{'id':'1'}]}}},['500'])
    assert rows==[]


def test_expected_coverage_uses_only_current_authorized_cited_canonical_keys(monkeypatch):
    from app import watchlist_independent
    a,b=candidate(1,'One'),candidate(2,'Two')
    today=datetime.now(timezone.utc).date().isoformat()
    calls=[]
    def fake_feed(db,profile,candidate_id,data):
        calls.append((str(candidate_id),data['evidence_result_ids']))
        assert data['published_after'] and len(data['evidence_result_ids'])<=40
        return {'total':3,'posts':[
            {'id':'101','published_at':today,'text':'Saved evidence','platform':'x',
             'source_group_id':'a'*64},
            {'id':'102','published_at':'2020-01-01','text':'Expired','platform':'x',
             'source_group_id':'b'*64},
            {'id':'777','published_at':today,'text':'Uncited','platform':'x',
             'source_group_id':'c'*64}]}
    monkeypatch.setattr(watchlist_independent,'profile_feed',fake_feed)
    monkeypatch.setattr(landscape,'_sources',lambda *_:pytest.fail('Status must not scan all posts'))
    monkeypatch.setattr(landscape,'_call_model',lambda *_:pytest.fail('No paid AI call'))
    report={'priorities':[
        {'id':'priority-1','evidence_ids':['101','102','101']},
        {'id':'priority-2','evidence_ids':['101','103']},
        {'id':'priority-3','evidence_ids':['103']}],
        '_evidence_index':{
            '101':{'candidates':[{'id':'1'},{'id':'2'}]},
            '102':{'candidates':[{'id':'1'}]},
            '103':{'candidates':[{'id':'999'}]}}}
    scope={'period_days':7}
    assert landscape._coverage_evidence(None,{},[a,b],scope,report)=={
        'priority-1':['a'*64],'priority-2':['a'*64],'priority-3':[]}
    assert calls==[('1',[101,102]),('2',[101])]
    row=SimpleNamespace(result_json=json.dumps(report),
                        updated_at=datetime.now(timezone.utc),model='cached-model')
    response=landscape._payload(row,'MANUAL',db=None,profile={},candidates=[a,b],scope=scope)
    assert response['status']=='ready' and response['paid_provider_called'] is False
    assert response['coverage_evidence']['priority-1']==['a'*64]
    assert '_evidence_index' not in response['report']
    monkeypatch.setattr(landscape,'_cited_authorized_evidence',lambda *a,**kw: (_ for _ in ()).throw(PermissionError()))
    response=landscape._payload(row,'MANUAL',db=None,profile={},candidates=[a,b],scope=scope)
    assert response['status']=='ready' and response['coverage_evidence'] is None


def test_expected_coverage_reuses_authorized_generation_sources(monkeypatch):
    a=candidate(1,'One')
    report={'priorities':[{'id':'p','evidence_ids':['101','102','103','104']}]}
    posts=[
        {'id':'101','source_key':'a'*64,'candidates':[{'id':'1'}]},
        {'id':'102','source_key':'a'*64,'candidates':[{'id':'1'}]},
        {'id':'103','source_key':'b'*64,'candidates':[{'id':'2'}]},
        {'id':'104','source_key':'bad-key','candidates':[{'id':'1'}]},
        {'id':'105','source_key':'c'*64,'candidates':[{'id':'1'}]}]
    monkeypatch.setattr(landscape,'_cited_authorized_evidence',lambda *a,**kw:pytest.fail('Reuse generation sources'))
    assert landscape._coverage_evidence(None,{},[a],{'period_days':7},report,posts)=={'p':['a'*64]}
