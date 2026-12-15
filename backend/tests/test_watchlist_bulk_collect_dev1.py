"""Offline, zero-credit cross-platform Candidate Listening batch regression."""
import json
import os
from unittest.mock import patch

os.environ['DATABASE_URL']='sqlite:///:memory:'
import pytest
from app.db import Base,engine,SessionLocal
from app.models import (User,AccessGrant,WatchlistItem,SourceAccount,
    WatchlistAccountSync,SocialListeningRun,SocialListeningResult,
    WatchlistAccountEvidence)
from app.auth import hash_password
from app.access import profile,default_permissions
from app.registry import registry_action
from app.watchlist_auto import SUPPORTED,identity,sync_account
from app.watchlist_bulk_collect import run_approved_bulk

PROFILES=[
    ('instagram','qa_insta','https://instagram.com/qa_insta'),
    ('tiktok','qa_tt','https://tiktok.com/@qa_tt'),
    ('youtube','qa_yt','https://youtube.com/@qa_yt'),
    ('facebook','qa_fb','https://facebook.com/qa_fb'),
    ('x','qa_x','https://x.com/qa_x'),
    ('threads','qa_threads','https://threads.net/@qa_threads'),
    ('reddit','qa_reddit','https://reddit.com/user/qa_reddit'),
]


def setup_function():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def make_db():
    db=SessionLocal()
    user=User(email='bulk-collection@qa.local',full_name='Bulk QA',
        password_hash=hash_password('example'))
    db.add(user);db.flush()
    db.add(AccessGrant(user_id=user.id,access_role='National Administrator',
        geographic_scope='Nationwide',permissions_json=json.dumps(
        default_permissions('National Administrator')),status='Active'))
    candidate=WatchlistItem(name='Public candidate',type='Candidate',status='Active')
    db.add(candidate);db.flush()
    accounts={}
    for platform,handle,url in PROFILES:
        a=SourceAccount(watchlist_id=candidate.id,platform=platform,handle='@'+handle,url=url)
        db.add(a);db.flush()
        db.add(WatchlistAccountSync(account_id=a.id,state='PENDING'))
        accounts[platform]=a
    news=SourceAccount(watchlist_id=candidate.id,platform='news',
        handle='@news',url='https://example.org/news')
    db.add(news);db.flush()
    db.add(WatchlistAccountSync(account_id=news.id,state='PENDING'))
    db.commit()
    return db,profile(db,user),candidate,accounts,news


def setup_environment(monkeypatch):
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','40')
    monkeypatch.setenv('BAWASLU_WATCHLIST_AUTO_FETCH_ENABLED','false')


def test_bulk_preview_all_supported_social_media_excludes_online_news_and_is_free(monkeypatch):
    setup_environment(monkeypatch)
    db,actor,watch,accounts,news=make_db()
    assert {name for name,_,_ in PROFILES}==SUPPORTED
    assert all(identity(accounts[name])==(name,handle)
               for name,handle,_ in PROFILES)
    plan=registry_action(db,actor,'watchlistBulkFetchPreview',{},str(watch.id))
    assert plan['status']=='READY'
    assert plan['eligible_count']==7
    assert plan['max_credits_estimate']==14
    assert {x['platform'] for x in plan['eligible']}==SUPPORTED
    assert {str(x['account_id']) for x in plan['skipped']}=={str(news.id)}
    assert plan['paid_provider_called'] is False
    assert db.query(SocialListeningRun).count()==0
    with pytest.raises(ValueError,match='Explicit confirmation'):
        registry_action(db,actor,'watchlistBulkFetchStart',{'preview_token':plan['preview_token']},str(watch.id))
    with pytest.raises(ValueError,match='Review bulk collection'):
        registry_action(db,actor,'watchlistBulkFetchStart',{'confirmed':True,'preview_token':'wrong'},str(watch.id))
    assert db.query(SocialListeningRun).count()==0
    db.close()


def test_bulk_start_is_one_confirmation_and_sequential_independent_dispatch(monkeypatch):
    setup_environment(monkeypatch)
    db,actor,watch,accounts,news=make_db()
    token=registry_action(db,actor,'watchlistBulkFetchPreview',{},str(watch.id))['preview_token']
    plan=registry_action(db,actor,'watchlistBulkFetchStart',
        {'confirmed':True,'preview_token':token},str(watch.id))
    assert plan['status']=='QUEUED'
    assert len(plan['dispatches'])==7
    assert plan['queued_count']==7
    assert all(x['dispatch_context']['actor_id']==str(actor['id']) for x in plan['dispatches'])
    assert not any(x['account_id']==str(news.id) for x in plan['dispatches'])
    assert plan['paid_provider_called'] is False
    calls=[]
    with patch('app.watchlist_auto.sync_account',side_effect=lambda account_id,*args,**kwargs:
        calls.append((account_id,kwargs['dispatch_context']['account_id'])) or {'status':'COMPLETED'}):
        run_approved_bulk(plan['dispatches'])
    assert [str(x[0]) for x in calls]==plan['queued_account_ids']
    assert all(str(x[0])==x[1] for x in calls)
    assert db.query(SocialListeningRun).count()==0
    db.close()


def test_scope_or_handle_change_invalidates_previous_bulk_confirmation(monkeypatch):
    setup_environment(monkeypatch)
    db,actor,watch,accounts,news=make_db()
    token=registry_action(db,actor,'watchlistBulkFetchPreview',{},str(watch.id))['preview_token']
    accounts['tiktok'].handle='@different_handle';db.commit()
    with pytest.raises(ValueError,match='Review bulk collection'):
        registry_action(db,actor,'watchlistBulkFetchStart',
            {'confirmed':True,'preview_token':token},str(watch.id))
    db.close()


def test_unsupported_or_inflight_accounts_are_excluded(monkeypatch):
    setup_environment(monkeypatch)
    db,actor,watch,accounts,news=make_db()
    state=db.get(WatchlistAccountSync,accounts['facebook'].id)
    state.state='RUNNING';db.commit()
    plan=registry_action(db,actor,'watchlistBulkFetchPreview',{},str(watch.id))
    assert plan['eligible_count']==6
    skipped={row['account_id']:row for row in plan['skipped']}
    assert str(accounts['facebook'].id) in skipped
    assert str(news.id) in skipped
    db.close()


@pytest.mark.parametrize('platform,handle,url',PROFILES)
def test_each_social_platform_can_fetch_and_save_only_author_attributed_posts(monkeypatch,platform,handle,url):
    """Provider response is mocked, proving all seven adapters take the real
    idempotent worker path; real upstream availability still requires live QA.
    """
    setup_environment(monkeypatch)
    db,actor,watch,accounts,news=make_db()
    account=accounts[platform]
    item={'id':'test-'+platform+'-001','url':url.rstrip('/')+'/posts/qa-001',
          'author':{'username':handle},'content':{'text':'Public post from '+platform},
          'published_at':'2026-12-14T12:00:00Z','platform':platform}
    envelope={'success':True,'data':{'results':[{
        'status':'ok','data':{'author':{'username':handle}},
        'posts':{'status':'ok','pagination':{'has_more':False},'items':[{'post':item}]}
    }]},'credits_used':2,'request_id':'test-'+platform}
    result=sync_account(account.id,client=lambda request:envelope,manual=True)
    assert result['status']=='COMPLETED', (platform,result)
    db.expire_all()
    saved=db.query(WatchlistAccountEvidence).filter(
        WatchlistAccountEvidence.account_id==account.id).count()
    assert saved==1,(platform,result)
    row=db.query(SocialListeningResult).join(
        WatchlistAccountEvidence,WatchlistAccountEvidence.result_id==SocialListeningResult.id).filter(
        WatchlistAccountEvidence.account_id==account.id).one()
    assert row.platform==platform
    assert row.observed_handle=='@'+handle
    # Subsequent runs obey the 15-minute cooldown: no duplicate paid request.
    again=sync_account(account.id,client=lambda payload:pytest.fail('provider called twice'),manual=True)
    assert again['status']=='SKIPPED'
    db.close()

@pytest.mark.parametrize('platform,handle,url',PROFILES)
def test_native_page_recovery_plan_for_all_supported_platforms(platform,handle,url):
    """The same cursor recovery path works for every supported public-account lane.
    No paid calls are made. Reddit has cursor, but not stop_at_id on this endpoint.
    """
    from app.watchlist_coverage_v13 import FEED_ENDPOINTS,continuation_plan
    assert platform in FEED_ENDPOINTS
    request={'account_id':'11','platform':platform,'handle':handle,
             'province':'','regency_city':'','campaign_id':None,
             'watchlist_collection_progress':{
                 'coverage_status':'PARTIAL','next_cursor':'opaque-page-two',
                 'endpoint':FEED_ENDPOINTS[platform],'previous_checkpoint':'saved-post-id',
                 'newest_observed':'latest-seen-id'
             }}
    plan=continuation_plan(request,11,platform,handle,'','','saved-post-id',
                           profile_url=url)
    assert plan is not None
    assert plan['endpoint']==FEED_ENDPOINTS[platform]
    assert plan['params']['cursor']=='opaque-page-two'
    assert plan['params']['url']==url if platform=='facebook' else plan['params']['handle']==handle
    assert ('stop_at_id' in plan['params']) is (platform!='reddit')
    assert continuation_plan(request,11,platform,handle,'','','wrong-checkpoint',
                            profile_url=url) is None
