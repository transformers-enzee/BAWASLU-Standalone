"""Read-amplification regressions: Candidate Intelligence + Inbox.

No paid provider, migration, or external service calls.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
from time import sleep
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base
from app.models import WatchlistItem
from app import candidate_metrics_read_cache as cache
from app import watchlist_independent as watchlist
from app.campaigns import _batch_inbox_thumbnails


def _profile(actor):
    return {'id':actor,'status':'Active','geographic_scope':'Nationwide',
            'permissions':{'view_intelligence':True}}


def test_candidate_batch_reuses_scope_authorized_cached_results(monkeypatch):
    cache.invalidate()
    engine=create_engine('sqlite://')
    Base.metadata.create_all(engine,tables=[WatchlistItem.__table__])
    count=[]
    def source(db,p,id,data):
        count.append((p['id'],id))
        assert data['metrics_only'] is True
        assert data['include_intelligence_metrics'] is True
        assert data['sort']=='latest'
        return {'intelligence_metrics':{
            'contract':'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
            'daily':[{'date':'2026-12-16','mentions':2,'engagement':3}]
        }}
    monkeypatch.setattr(watchlist,'profile_feed',source)
    try:
        with Session(engine) as db:
            db.add_all([WatchlistItem(id=11,name='A',type='Candidate',status='Active'),
                        WatchlistItem(id=12,name='B',type='Candidate',status='Active')])
            db.commit()
            request={'candidate_ids':[11,12]}
            first=watchlist.candidate_intelligence_metrics_batch(db,_profile('one'),request)
            second=watchlist.candidate_intelligence_metrics_batch(db,_profile('one'),request)
            assert first==second
            assert len(count)==2  # one source scan per candidate, rather than per page view
            assert first['metrics']['11']['daily'][0]['mentions']==2
            assert 'posts' not in str(first)
            watchlist.candidate_intelligence_metrics_batch(db,_profile('two'),request)
            assert len(count)==4   # no cross-officer cache sharing
            watchlist.candidate_intelligence_metrics_batch(
                db,_profile('one'),{**request,'force_refresh':True})
            assert len(count)==6   # explicit refresh can bypass cache
    finally:
        cache.invalidate()
        engine.dispose()


def test_candidate_batch_reauthorizes_every_cached_request(monkeypatch):
    cache.invalidate()
    engine=create_engine('sqlite://')
    Base.metadata.create_all(engine,tables=[WatchlistItem.__table__])
    calls=[]
    monkeypatch.setattr(watchlist,'profile_feed',lambda *args,**kwargs:(
        calls.append(1) or {'intelligence_metrics':{
            'contract':'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1','daily':[]}}))
    from app import access
    original=access.allowed
    try:
        with Session(engine) as db:
            db.add(WatchlistItem(id=10,name='A',type='Candidate',status='Active'))
            db.commit()
            watchlist.candidate_intelligence_metrics_batch(db,_profile('one'),{'candidate_ids':[10]})
            monkeypatch.setattr(access,'allowed',lambda *_:False)
            with pytest.raises(PermissionError):
                watchlist.candidate_intelligence_metrics_batch(db,_profile('one'),{'candidate_ids':[10]})
            assert len(calls)==1
    finally:
        monkeypatch.setattr(access,'allowed',original)
        cache.invalidate()
        engine.dispose()


def test_singleflight_cache_and_no_error_caching():
    cache.invalidate()
    calls=[0]; guard=Lock(); barrier=Barrier(4)
    def load():
        with guard:calls[0]+=1
        sleep(0.08)
        return {'value':[123]}
    def work():
        barrier.wait(timeout=4)
        return cache.read({'id':1},{'ids':[10]},load)
    with ThreadPoolExecutor(max_workers=4) as pool:
        values=list(pool.map(lambda _:work(),range(4)))
    assert values==[{'value':[123]}]*4
    assert calls==[1]
    values[0]['value'].append(456)
    assert cache.read({'id':1},{'ids':[10]},load)=={'value':[123]}
    cache.invalidate()
    attempts=[0]
    def fail():
        attempts[0]+=1
        if attempts[0]==1:raise RuntimeError('db failed')
        return {'ok':True}
    with pytest.raises(RuntimeError):
        cache.read({'id':2},{'ids':[5]},fail)
    assert cache.read({'id':2},{'ids':[5]},fail)=={'ok':True}
    assert attempts==[2]
    cache.invalidate()


def test_inbox_thumbnails_use_one_narrow_batch_instead_of_n_per_post():
    db=MagicMock()
    db.query.return_value.filter.return_value.all.return_value=[
        (1,'{"thumbnail_url":"https://example.org/one.jpg"}'),
        (2,'{"thumbnail_url":"https://example.org/two.jpg"}'),
        (3,'{}'),
    ]
    rows=[{'id':'1','thumbnail_url':''},{'id':'2','thumbnail_url':''},
          {'id':'3','thumbnail_url':''}]
    _batch_inbox_thumbnails(db,rows)
    assert db.query.call_count==1
    assert [x['thumbnail_url'] for x in rows]==[
        'https://example.org/one.jpg','https://example.org/two.jpg','']
    db.reset_mock()
    _batch_inbox_thumbnails(db,[])
    db.query.assert_not_called()
