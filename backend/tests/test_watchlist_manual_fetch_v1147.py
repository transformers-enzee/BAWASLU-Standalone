"""No-cost profile collection tests: manual consent, campaign evidence, authorship."""
import json
import os
os.environ['DATABASE_URL']='sqlite:///:memory:'
from app.db import Base,engine,SessionLocal
from app.auth import hash_password
from app.access import profile,default_permissions
from app.registry import registry_action
from app.watchlist_auto import sync_account
from app.models import (User,AccessGrant,WatchlistItem,SourceAccount,
    MonitoringCampaign,SocialListeningRun,SocialListeningResult,
    WatchlistAccountEvidence,CampaignEvidence,WatchlistAccountSync)

def setup_function():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

def setup(db):
    user=User(email='watchlist-manual@qa.local',full_name='Manual Watchlist QA',
        password_hash=hash_password('test'))
    db.add(user);db.flush()
    db.add(AccessGrant(user_id=user.id,access_role='National Administrator',
        geographic_scope='Nationwide',permissions_json=json.dumps(
        default_permissions('National Administrator')),status='Active'))
    watch=WatchlistItem(name='Gibran Rakabuming Raka',type='Candidate',status='Active')
    campaign=MonitoringCampaign(name='Gibran QA Campaign',created_by=str(user.id))
    db.add_all([watch,campaign]);db.flush()
    account=SourceAccount(watchlist_id=watch.id,platform='instagram',
        url='https://www.instagram.com/gibran_rakabuming',
        handle='@gibran_rakabuming')
    db.add(account);db.commit()
    db.add(WatchlistAccountSync(account_id=account.id,state='PENDING'))
    db.commit()
    return profile(db,user),watch,campaign,account

def envelope(author='gibran_rakabuming'):
    return {'success':True,'data':{'results':[{
        'status':'ok',
        'data':{'author':{'username':'gibran_rakabuming'}},
        'posts':{'status':'ok','pagination':{'has_more':False},'items':[{'post':{
            'id':'instagram-501',
            'url':'https://www.instagram.com/p/qa01/',
            'author':{'username':author,'display_name':'Publisher'},
            'content':{'text':'A public source post'},
            'published_at':'2026-10-30T00:00:00Z'
        }}]}
    }]},'credits_used':2,'credits_remaining':80,'request_id':'mock-request'}

def test_manual_fetch_blocks_when_budget_unconfigured(monkeypatch):
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.delenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET',raising=False)
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    result=registry_action(db,actor,'requestAccountFetch',{
        'account_id':str(account.id),'campaign_id':str(campaign.id)},str(watch.id))
    assert result['status']=='BLOCKED'
    assert result['paid_provider_called'] is False
    assert db.query(SocialListeningRun).count()==0
    db.close()

def test_manual_first_fetch_saves_own_post_in_campaign(monkeypatch):
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','2')
    monkeypatch.setenv('BAWASLU_WATCHLIST_AUTO_FETCH_ENABLED','false')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    import pytest
    with pytest.raises(ValueError,match='Explicit credit confirmation'):
        registry_action(db,actor,'requestAccountFetch',{
            'account_id':str(account.id),'campaign_id':str(campaign.id)},str(watch.id))
    requested=registry_action(db,actor,'requestAccountFetch',{
        'account_id':str(account.id),'campaign_id':str(campaign.id),'confirmed':True},str(watch.id))
    assert requested['status']=='QUEUED'
    calls=[]
    result=sync_account(account.id,
        client=lambda payload:(calls.append(payload) or envelope()),
        campaign_id=campaign.id,manual=True,dispatch_context=requested['dispatch_context'])
    assert result['status']=='COMPLETED',result
    assert len(calls)==1 and calls[0]['include']=='posts'
    assert len(db.query(SocialListeningResult).all())==1
    assert db.query(CampaignEvidence).count()==1
    assert db.query(WatchlistAccountEvidence).count()==1
    feed=registry_action(db,actor,'watchlistCapturedFeed',{
        'campaign_id':str(campaign.id)},str(watch.id))
    assert feed['own_posts']==1 and feed['mentions_by_others']==0
    assert feed['posts'][0]['author_name']=='Publisher'
    assert feed['posts'][0]['relation']=='OWN_POST'
    from app.watchlist_auto import status_for
    db.expire_all()
    receipt=status_for(db,watch.id,actor=actor)['accounts'][0]['latest_collection']
    assert receipt['status']=='COMPLETED'
    assert receipt['new_posts']==1 and receipt['credits_used']==2
    assert receipt['returned_items']==1 and receipt['skipped_attribution']==0
    assert 'next_cursor' not in receipt and 'request_payload' not in receipt
    db.close()

def test_mismatched_author_never_saved_as_candidate_post(monkeypatch):
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','2')
    monkeypatch.setenv('BAWASLU_WATCHLIST_AUTO_FETCH_ENABLED','false')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    result=sync_account(account.id,client=lambda _:envelope('ntvnews.id'),
        campaign_id=campaign.id,manual=True)
    assert result['status']=='PARTIAL',result
    assert db.query(WatchlistAccountEvidence).count()==0
    assert db.query(CampaignEvidence).count()==0
    assert db.query(SocialListeningResult).count()==0
    db.close()

def test_account_id_is_scoped_to_candidate(monkeypatch):
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','2')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    other=WatchlistItem(name='Another candidate',type='Candidate',status='Active')
    db.add(other);db.commit()
    try:
        registry_action(db,actor,'requestAccountFetch',{
            'account_id':str(account.id),'campaign_id':str(campaign.id)},str(other.id))
    except ValueError as e:
        assert 'does not belong' in str(e)
    else:assert False,'Cross-candidate account fetch must be denied'
    db.close()

def test_one_time_bootstrap_only_pending_account_and_campaign(monkeypatch):
    from datetime import datetime
    from app import watchlist_auto
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','7')
    monkeypatch.setenv('BAWASLU_WATCHLIST_AUTO_FETCH_ENABLED','false')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    calls=[]
    monkeypatch.setattr(watchlist_auto,'sync_account',
        lambda account_id,**kwargs:(calls.append((account_id,kwargs)) or
            {'status':'COMPLETED','new_posts':2,'credits_used':2}))
    first=watchlist_auto.initial_collection_once(str(account.id),str(campaign.id))
    assert first['status']=='COMPLETED'
    assert calls==[(account.id,{'campaign_id':campaign.id,'manual':True})]
    state=db.get(WatchlistAccountSync,account.id)
    state.state='WAITING';state.last_checked_at=datetime.utcnow()
    db.commit()
    assert watchlist_auto.initial_collection_once(str(account.id),str(campaign.id))['status']=='SKIPPED'
    assert len(calls)==1
    db.close()

def test_one_time_bootstrap_never_bypasses_budget_or_missing_provider(monkeypatch):
    from app import watchlist_auto
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    monkeypatch.delenv('SOCIALCRAWL_API_KEY',raising=False)
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','7')
    assert watchlist_auto.initial_collection_once(account.id,campaign.id)['status']=='BLOCKED'
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','0')
    assert watchlist_auto.initial_collection_once(account.id,campaign.id)['status']=='BLOCKED'
    assert db.query(SocialListeningRun).count()==0
    db.close()


def test_profile_url_inference_fails_closed():
    from types import SimpleNamespace
    from app.watchlist_auto import identity
    for url in ('https://notinstagram.com/candidate',
                'https://instagram.com/p/post-id',
                'https://instagram.com/candidate/reels',
                'https://instagram.com/explore'):
        assert identity(SimpleNamespace(platform='instagram',url=url,handle=''))==('instagram','')
    assert identity(SimpleNamespace(platform='instagram',
        url='https://www.instagram.com/Candidate/',handle=''))==('instagram','candidate')
    assert identity(SimpleNamespace(platform='tiktok',
        url='https://www.tiktok.com/candidate',handle=''))==('tiktok','')
    assert identity(SimpleNamespace(platform='x',url='',handle='@bad/handle'))==('x','')


def test_full_returned_page_is_persisted_without_keyword_matching(monkeypatch):
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','2')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    response=envelope()
    items=response['data']['results'][0]['posts']['items']
    original=items[0]['post']
    items[:]=[{'post':{**original,'id':f'feed-{i}',
        'url':f'https://www.instagram.com/p/qa-{i}/'}} for i in range(25)]
    result=sync_account(account.id,client=lambda _:response,campaign_id=campaign.id,manual=True)
    assert result['status']=='COMPLETED',result
    assert result['new_posts']==25
    assert db.query(WatchlistAccountEvidence).count()==25
    assert db.query(CampaignEvidence).count()==25
    assert db.get(WatchlistAccountSync,account.id).last_post_id=='feed-0'
    db.close()


def test_malformed_feed_is_error_not_empty_success(monkeypatch):
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','2')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    response=envelope()
    response['data']['results'][0]['posts']={'status':'ok','items':{}}
    result=sync_account(account.id,client=lambda _:response,campaign_id=campaign.id,manual=True)
    assert result['status']=='ERROR',result
    assert db.query(WatchlistAccountEvidence).count()==0
    db.expire_all()
    assert db.get(WatchlistAccountSync,account.id).state=='OUTCOME_UNCERTAIN'
    assert sync_account(account.id,client=lambda _: (_ for _ in ()).throw(AssertionError('must not replay')),manual=True)['status']=='SKIPPED'
    db.close()


def test_scheduler_recovers_stale_claim_but_not_live_claim(monkeypatch):
    from datetime import datetime,timedelta
    from app import watchlist_auto
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    state=db.get(WatchlistAccountSync,account.id)
    state.state='RUNNING';state.started_at=datetime.utcnow()-timedelta(minutes=12)
    live=SourceAccount(watchlist_id=watch.id,platform='instagram',
        url='https://instagram.com/other_qa',handle='@other_qa')
    db.add(live);db.flush()
    db.add(WatchlistAccountSync(account_id=live.id,state='RUNNING',started_at=datetime.utcnow()))
    db.commit()
    calls=[]
    monkeypatch.setattr(watchlist_auto,'sync_account',lambda account_id: calls.append(account_id))
    watchlist_auto.run_due_cycle()
    assert calls==[account.id]
    db.close()


def test_partial_walk_retains_checkpoint(monkeypatch):
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','2')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    state=db.get(WatchlistAccountSync,account.id)
    state.last_post_id='previous-post';db.commit()
    response=envelope()
    response['data']['results'][0]['posts']['pagination']={'has_more':True,'next_cursor':'opaque'}
    result=sync_account(account.id,client=lambda _:response,campaign_id=campaign.id,manual=True)
    assert result['coverage_status']=='PARTIAL'
    assert result['checkpoint_advanced'] is False
    assert db.get(WatchlistAccountSync,account.id).last_post_id=='previous-post'
    assert db.query(WatchlistAccountEvidence).count()==1
    db.close()

def test_collection_scope_mismatch_never_calls_provider(monkeypatch):
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','2')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    campaign.province='Jawa Barat';db.commit()
    result=sync_account(account.id,client=lambda _: (_ for _ in ()).throw(AssertionError('provider called')),
                        campaign_id=campaign.id,manual=True)
    assert result['status']=='BLOCKED'
    assert db.query(SocialListeningRun).count()==0
    db.close()


def test_documented_instagram_continuation_uses_saved_cursor(monkeypatch):
    from app.watchlist_auto import continuation_for
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','10')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    response=envelope()
    post=response['data']['results'][0]['posts']
    post.pop('pagination');post.update(endpoint='/v1/instagram/profile/posts',has_more=True,next_cursor='sc.fixture')
    first=sync_account(account.id,client=lambda _:response,manual=True)
    assert first['status']=='PARTIAL',first
    db.expire_all()
    state=db.get(WatchlistAccountSync,account.id)
    plan=continuation_for(db,account,state)
    assert plan and plan['params']['cursor']=='sc.fixture'
    try:registry_action(db,actor,'requestAccountFetch',{'account_id':str(account.id),'recovery_run_id':str(plan['run_id'])},str(watch.id))
    except ValueError:pass
    else:assert False,'Explicit consent required'
    requested=registry_action(db,actor,'requestAccountFetch',{'account_id':str(account.id),'recovery_run_id':str(plan['run_id']),'confirmed':True},str(watch.id))
    assert requested['status']=='QUEUED'
    row=post['items'][0]['post']
    calls=[]
    def next_page(params):
        calls.append(params)
        return {'success':True,'endpoint':'/v1/instagram/profile/posts','credits_used':1,'credits_remaining':7,'request_id':'fixture-page2','data':{'items':[{'post':{**row,'id':'older-id','url':'https://instagram.com/p/older-fixture/'}}]},'pagination':{'has_more':False,'stopped_at':'end'}}
    second=sync_account(account.id,client=next_page,manual=True,recovery_run_id=plan['run_id'])
    assert second['status']=='COMPLETED',second
    assert calls==[{'handle':'gibran_rakabuming','cursor':'sc.fixture'}]
    db.expire_all()
    assert db.get(WatchlistAccountSync,account.id).last_post_id=='instagram-501'
    assert db.query(WatchlistAccountEvidence).count()==2
    assert sync_account(account.id,client=next_page,manual=True,recovery_run_id=plan['run_id'])['status']=='SKIPPED'
    assert len(calls)==1
    db.close()


def test_continuation_does_not_erase_earlier_attribution_gap(monkeypatch):
    from app.watchlist_auto import continuation_for
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','10')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    response=envelope('wrong_author')
    post=response['data']['results'][0]['posts'];post.pop('pagination')
    post.update(endpoint='/v1/instagram/profile/posts',has_more=True,next_cursor='sc.gap')
    assert sync_account(account.id,client=lambda _:response,manual=True)['status']=='PARTIAL'
    db.expire_all();state=db.get(WatchlistAccountSync,account.id)
    plan=continuation_for(db,account,state);assert plan['attribution_gap'] is True
    next_row=envelope()['data']['results'][0]['posts']['items'][0]
    outcome=sync_account(account.id,client=lambda _: {'success':True,'endpoint':'/v1/instagram/profile/posts','credits_used':1,'data':{'items':[next_row]},'pagination':{'has_more':False,'stopped_at':'end'}},manual=True,recovery_run_id=plan['run_id'])
    assert outcome['coverage_status']=='UNKNOWN',outcome
    assert not outcome['checkpoint_advanced']
    db.expire_all();assert db.get(WatchlistAccountSync,account.id).state=='RECOVERY_REQUIRED'
    db.close()


def test_queued_manual_account_request_rejects_changed_identity_and_revoked_access(monkeypatch):
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','10')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    args={'account_id':str(account.id),'confirmed':True}
    request=registry_action(db,actor,'requestAccountFetch',args,str(watch.id))
    assert request['status']=='QUEUED'
    context=request['dispatch_context']
    account.url='https://instagram.com/replacement';account.handle='replacement';db.commit()
    def forbidden(_):raise AssertionError('Provider must not be called')
    assert sync_account(account.id,client=forbidden,manual=True,dispatch_context=context)['status']=='SKIPPED'
    request=registry_action(db,actor,'requestAccountFetch',args,str(watch.id))
    grant=db.query(AccessGrant).filter_by(user_id=int(actor['id'])).one()
    grant.status='Inactive';db.commit()
    assert sync_account(account.id,client=forbidden,manual=True,dispatch_context=request['dispatch_context'])['status']=='SKIPPED'
    assert db.query(SocialListeningRun).count()==0
    db.close()


def test_verified_profile_id_with_missing_handle_and_conflicts(monkeypatch):
    from app.watchlist_author_v13 import profile_identity,post_attribution
    pid=profile_identity({'username':'example','id':'123'},'example')
    assert pid=='123'
    assert post_attribution({'author':{'id':'123'}},'example',pid)==(True,'EXACT_PROVIDER_AUTHOR_ID')
    assert post_attribution({'author':{'id':'456','username':'example'}},'example',pid)==(False,'AUTHOR_ID_CONFLICT')
    assert post_attribution({'author':{'id':'123','username':'other'}},'example',pid)==(False,'AUTHOR_HANDLE_CONFLICT')
    assert post_attribution({'author':{'username':'example','handle':'other'}},'example',pid)==(False,'AUTHOR_HANDLE_CONFLICT')
    assert post_attribution({'author':{'display_name':'Example'}},'example',pid)==(False,'AUTHOR_IDENTITY_MISSING')
    assert post_attribution({'author':{'id':'456'}},'example',pid,True)==(False,'AUTHOR_ID_CONFLICT')
    assert post_attribution({'author':{'id':'123'}},'example','',True)==(False,'AUTHOR_IDENTITY_MISSING')

def test_account_collection_accepts_exact_author_id_without_username(monkeypatch):
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','10')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    response=envelope()
    first=response['data']['results'][0]
    first['data']['author']['id']='fixture-author-123'
    first['posts']['items'][0]['post']['author']={'id':'fixture-author-123'}
    result=sync_account(account.id,client=lambda _:response,manual=True)
    assert result['status']=='COMPLETED' and result['new_posts']==1
    from app.watchlist_auto import status_for
    receipt=status_for(db,watch.id,actor=actor)['accounts'][0]['latest_collection']
    assert receipt['skipped_attribution']==0 and receipt['attribution_reasons']=={}
    assert 'verified_profile_id' not in receipt
    db.close()

def test_collection_receipt_distinguishes_rejected_author_conflict(monkeypatch):
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','10')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    response=envelope('wrong_author')
    result=sync_account(account.id,client=lambda _:response,manual=True)
    assert result['status']=='PARTIAL' and result['new_posts']==0
    from app.watchlist_auto import status_for
    receipt=status_for(db,watch.id,actor=actor)['accounts'][0]['latest_collection']
    assert receipt['attribution_reasons']=={'AUTHOR_HANDLE_CONFLICT':1}
    assert receipt['author_field_diagnostics']['AUTHOR_USERNAME:DIFFERENT']==1
    assert 'wrong_author' not in json.dumps(receipt['author_field_diagnostics'])
    assert receipt['returned_items']==1 and receipt['skipped_attribution']==1
    db.close()


def test_dev1_worker_registration_uses_actual_fastapi_startup_contract():
    from fastapi import FastAPI
    from app.dev1_startup import register_approved_account_worker,start_approved_account_worker
    app=FastAPI()
    register_approved_account_worker(app)
    assert start_approved_account_worker in app.router.on_startup


def test_optional_author_id_is_diagnostic_and_conflicts_block():
    from app.watchlist_author_v13 import post_attribution,author_observations
    item={'author':{'username':'other','id':'123'},'ext':{'author_id':'123'}}
    assert post_attribution(item,'example','123')==(False,'AUTHOR_HANDLE_CONFLICT')
    assert author_observations(item,'example','123')['POST_EXT_AUTHOR_ID']=='MATCH'
    assert post_attribution({'author':{'username':'example','id':'123'},'ext':{'author_id':'456'}},'example','123')==(False,'AUTHOR_ID_FIELDS_CONFLICT')
    assert post_attribution({'ext':{'author_id':'123'}},'example','123',True)==(False,'AUTHOR_IDENTITY_MISSING')
    assert post_attribution({'author':{'id':'123'},'ext':{'author_id':'123'}},'example','123')==(True,'EXACT_PROVIDER_AUTHOR_ID')


def test_account_collection_never_relabels_explicit_other_platform(monkeypatch):
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','10')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    response=envelope()
    first=response['data']['results'][0]
    first['posts']['items'][0]['post']['platform']='facebook'
    result=sync_account(account.id,client=lambda _:response,manual=True)
    assert result['status']=='PARTIAL' and result['new_posts']==0
    from app.watchlist_auto import status_for
    receipt=status_for(db,watch.id,actor=actor)['accounts'][0]['latest_collection']
    assert receipt['attribution_reasons']=={'SOURCE_PLATFORM_CONFLICT':1}
    assert db.query(WatchlistAccountEvidence).count()==0
    db.close()


def test_terminal_attribution_gap_allows_only_explicit_fresh_check(monkeypatch):
    from datetime import datetime,timedelta
    from app.watchlist_auto import restart_for,status_for
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','20')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    state=db.get(WatchlistAccountSync,account.id)
    state.last_post_id='retained-checkpoint';db.commit()
    response=envelope('wrong_author')
    post=response['data']['results'][0]['posts']
    post['pagination']={'has_more':False,'stopped_at':'known_id'}
    first=sync_account(account.id,client=lambda _:response,manual=True)
    assert first['status']=='PARTIAL' and first['new_posts']==0
    db.expire_all();state=db.get(WatchlistAccountSync,account.id)
    state.last_checked_at=datetime.utcnow()-timedelta(minutes=20);db.commit()
    plan=restart_for(db,account,state);assert plan
    old_id=plan['run_id'];old=db.get(SocialListeningRun,old_id);old_meta=old.query_json
    assert status_for(db,watch.id,actor=actor)['accounts'][0]['restart_run_id']==str(old_id)
    base={'account_id':str(account.id),'recovery_run_id':str(old_id),'confirmed':True}
    try:registry_action(db,actor,'requestAccountFetch',base,str(watch.id))
    except ValueError:pass
    else:assert False,'Fresh check requires explicit approval'
    queued=registry_action(db,actor,'requestAccountFetch',{**base,'restart_after_review':True},str(watch.id))
    assert queued['status']=='QUEUED' and queued['max_credits_estimate']==2
    calls=[]
    def fresh(payload):
        calls.append(payload)
        good=envelope();good['data']['results'][0]['posts']['pagination']={'has_more':False,'stopped_at':'known_id'}
        return good
    outcome=sync_account(account.id,client=fresh,manual=True,recovery_run_id=old_id,dispatch_context=queued['dispatch_context'])
    assert outcome['status']=='COMPLETED' and outcome['new_posts']==1
    assert calls[0]['items'][0]['stop_at_id']=='retained-checkpoint'
    db.expire_all();assert db.get(SocialListeningRun,old_id).query_json==old_meta
    assert db.get(SocialListeningRun,old_id).status=='PARTIAL'
    assert db.query(WatchlistAccountEvidence).count()==1
    assert sync_account(account.id,client=fresh,manual=True,recovery_run_id=old_id,dispatch_context=queued['dispatch_context'])['status']=='SKIPPED'
    assert len(calls)==1
    db.close()


def test_collection_receipt_retains_exact_dispatched_request(monkeypatch):
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','10')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    calls=[]
    def provider(payload):
        calls.append(payload)
        return envelope('wrong_author')
    assert sync_account(account.id,client=provider,manual=True)['status']=='PARTIAL'
    db.expire_all()
    run=db.query(SocialListeningRun).order_by(SocialListeningRun.id.desc()).first()
    saved=json.loads(run.query_json)
    assert saved['request_payload']==calls[0]
    assert saved['watchlist_collection_progress']['attribution_gap'] is True
    assert 'offline-test-only' not in run.query_json
    db.close()


def test_native_instagram_diagnostic_reports_author_conflicts_without_raw_identity():
    from app.watchlist_instagram_probe import summarize,ENDPOINT
    env={'success':True,'endpoint':ENDPOINT,'request_id':'fixture-native',
         'credits_used':1,'data':{'items':[
             {'post':{'author':{'username':'example','id':'123'}}},
             {'post':{'author':{'username':'other_fixture_author'},'ext':{'author_id':'456'}}},
             {'post':{'platform':'facebook','author':{'username':'example'}}}
         ]},'pagination':{'has_more':True,'next_cursor':'secret-fixture-cursor'}}
    result=summarize(env,'example','123')
    assert result['returned_items']==3 and result['author_identity_matches']==1
    assert result['reasons']=={'EXACT_AUTHOR_HANDLE':1,'AUTHOR_HANDLE_CONFLICT':1,'SOURCE_PLATFORM_CONFLICT':1}
    assert result['rejected_author_fields']['POST_EXT_AUTHOR_ID:DIFFERENT']==1
    assert result['cursor_present'] is True
    output=json.dumps(result)
    assert 'other_fixture_author' not in output and 'secret-fixture-cursor' not in output


def test_repeated_full_author_conflicts_hold_paid_recovery(monkeypatch):
    from datetime import datetime,timedelta
    from app.watchlist_auto import restart_for,continuation_for,status_for
    monkeypatch.setenv('SOCIALCRAWL_API_KEY','offline-test-only')
    monkeypatch.setenv('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET','20')
    db=SessionLocal();actor,watch,campaign,account=setup(db)
    state=db.get(WatchlistAccountSync,account.id)
    state.last_post_id='retained-checkpoint';db.commit()
    initial=envelope('other')
    initial['data']['results'][0]['posts']['pagination']={'has_more':False,'stopped_at':'known_id'}
    assert sync_account(account.id,client=lambda _:initial,manual=True)['status']=='PARTIAL'
    db.expire_all();state=db.get(WatchlistAccountSync,account.id)
    state.last_checked_at=datetime.utcnow()-timedelta(minutes=20);db.commit()
    plan=restart_for(db,account,state);assert plan
    args={'account_id':str(account.id),'recovery_run_id':str(plan['run_id']),'confirmed':True,'restart_after_review':True}
    request=registry_action(db,actor,'requestAccountFetch',args,str(watch.id))
    assert request['status']=='QUEUED'
    again=envelope('other')
    post=again['data']['results'][0]['posts']
    post.pop('pagination')
    post.update(endpoint='/v1/instagram/profile/posts',has_more=True,next_cursor='sc.provider-conflict')
    result=sync_account(account.id,client=lambda _:again,manual=True,recovery_run_id=plan['run_id'],dispatch_context=request['dispatch_context'])
    assert result['status']=='PARTIAL' and result['new_posts']==0
    db.expire_all()
    state=db.get(WatchlistAccountSync,account.id)
    receipt=status_for(db,watch.id,actor=actor)['accounts'][0]
    assert receipt['provider_attribution_hold']['code']=='REPEATED_PROVIDER_AUTHOR_CONFLICT'
    assert receipt['continuation_run_id'] is None and receipt['restart_run_id'] is None
    assert state.last_post_id=='retained-checkpoint'
    assert continuation_for(db,account,state) is None and restart_for(db,account,state) is None
    last=receipt['latest_collection']['run_id']
    blocked=registry_action(db,actor,'requestAccountFetch',{'account_id':str(account.id),'recovery_run_id':last,'confirmed':True},str(watch.id))
    assert blocked['status']=='BLOCKED' and blocked['paid_provider_called'] is False
    def forbidden(_):raise AssertionError('Repeated conflict must not spend credits')
    assert sync_account(account.id,client=forbidden,manual=True,recovery_run_id=last)['status']=='SKIPPED'
    assert db.query(SocialListeningRun).count()==2
    assert db.query(WatchlistAccountEvidence).count()==0
    assert 'sc.provider-conflict' not in json.dumps(receipt)
    db.close()


def test_routine_account_report_timeline_uses_saved_fields_without_inventing_participant():
    from copy import deepcopy
    from app.incident_correlation_v13 import activity_publication_timeline,preview_current_links
    quote='Menerima para tamu di Balai Kota.'
    a={'source_id':'793','source_digest':'fixture-digest','assessment_profile':'REGISTERED_ACCOUNT_ACTIVITY',
       'verification_status':'NOT_SELECTED','output_quality':'FORMAT_VALID','screening':'NOT_APPLICABLE',
       'requires_human_review':False,'differences':[],'review_reasons':[],
       'verification_selection':{'mandatory':False,'quality_sample':False},
       'candidate_identity':{'status':'MATCHED','canonical_candidate_ids':['candidate:6'],
          'attribution_disagreement':False,'requires_identity_review':False,
          'candidates':[{'candidate_id':'candidate:6',
             'relationships':[{'type':'REGISTERED_CHANNEL','status':'ACCOUNT_LINK_ONLY_NOT_PERSONAL_AUTHORSHIP'}],
             'references':[{'method':'REGISTERED_ACCOUNT_EVIDENCE_LINK','source':'CHANNEL'}]}]},
       'fields':{'activity_type':{'value':'OFFICIAL_DUTY','quote':quote},
                 'activity_summary':{'value':'The account reports receiving guests.','quote':quote}},
       'incident_context':{'activities':[],'locations':[{'role':'ACTIVITY','status':'SINGLE_ASSESSOR_UNVERIFIED',
          'resolution':'MATCHED','source_quotes':[{'assessor':'PRIMARY','quote':quote}],
          'options':[{'province_code':'31','regency_city_code':None,'province':'DKI Jakarta','regency_city':None}]}]}}
    p={'contract':'BAWASLU_DEV1_ADVISORY_PROJECTION_V1','available':True,'publication_authorized':False,
       'scope_id':'watchlist:6:actor:1','run_id':'fixture-run','revision':3,'published_at':'2026-10-30T12:47:00Z','assessment':a}
    out=activity_publication_timeline([p],candidate_id='candidate:6')
    assert len(out['entries'])==1
    entry=out['entries'][0]
    assert entry['status']=='SINGLE_ASSESSOR_UNVERIFIED' and entry['attribution_basis']=='REGISTERED_ACCOUNT_REPORT'
    assert entry['personal_participation_verified'] is False and entry['activity_date'] is None
    assert entry['source_quote']==quote and entry['publication_date']=='2026-10-30'
    assert entry['reported_location_context']['province']=='DKI Jakarta'
    assert entry['location_context_status']=='SAME_QUOTE_SINGLE_ASSESSOR'
    assert entry['activity_location_verified'] is False and out['paid_provider_called'] is False
    assert preview_current_links([p])['activity_observations']==[]
    assert preview_current_links([p])['links']==[]
    for key,value in [('screening','POTENTIAL_VIOLATION'),('assessment_profile','THIRD_PARTY_COMPREHENSIVE'),
                      ('requires_human_review',True),('verification_status','ERROR')]:
        bad=deepcopy(p);bad['assessment'][key]=value
        assert activity_publication_timeline([bad],candidate_id='candidate:6')['entries']==[]
    bad=deepcopy(p);bad['assessment']['candidate_identity']['candidates'][0]['references']=[]
    assert activity_publication_timeline([bad],candidate_id='candidate:6')['entries']==[]
    bad=deepcopy(p);bad['assessment']['fields']['activity_summary']['quote']='Different quote'
    assert activity_publication_timeline([bad],candidate_id='candidate:6')['entries']==[]
    for role in ('PUBLISHER','INCIDENT'):
        bad=deepcopy(p);bad['assessment']['incident_context']['locations'][0]['role']=role
        assert activity_publication_timeline([bad],candidate_id='candidate:6')['entries'][0]['reported_location_context'] is None
    bad=deepcopy(p);bad['assessment']['incident_context']['locations'][0]['source_quotes'][0]['quote']='Different quote'
    assert activity_publication_timeline([bad],candidate_id='candidate:6')['entries'][0]['reported_location_context'] is None


def test_assessment_inventory_recent_sources_are_distinct_and_scope_bound():
    from sqlalchemy import create_engine,text
    from app.assessment_lifecycle_v13 import AssessmentStore
    engine=create_engine('sqlite:///:memory:')
    with engine.begin() as conn:
        conn.execute(text('CREATE TABLE dev1_v13_assessment_runs (scope_id TEXT, source_id TEXT, created_at TEXT)'))
        for scope,source,date in [('watchlist:6:actor:1','793','2026-12-01'),('watchlist:6:actor:1','4053','2026-12-02'),
                                  ('watchlist:6:actor:1','793','2026-12-03'),('watchlist:6:actor:2','99','2026-12-04')]:
            conn.execute(text('INSERT INTO dev1_v13_assessment_runs VALUES (:s,:i,:d)'),{'s':scope,'i':source,'d':date})
    store=AssessmentStore(engine)
    assert store.recent_source_ids('watchlist:6:actor:1')==['793','4053']
    assert store.recent_source_ids('watchlist:6:actor:1',1)==['793']
    assert store.recent_source_ids('watchlist:6:actor:2')==['99']
    assert store.recent_source_ids('watchlist:7:actor:1')==[]
    engine.dispose()


def test_two_exact_pilot_grants_do_not_authorize_a_third_or_changed_revision():
    from app.candidate_assessment_runner_v13 import exact_assessment_approved
    first={'actor_id':'1','watchlist_id':'6','result_id':'793','revision':3,'input_key':'a'*64}
    second={**first,'result_id':'4053','input_key':'b'*64}
    assert exact_assessment_approved([first,second],first)
    assert exact_assessment_approved([first,second],second)
    assert not exact_assessment_approved([first,second],{**second,'revision':4})
    assert not exact_assessment_approved([first,first],first)
    assert not exact_assessment_approved([first,second,{**first,'result_id':'999'}],first)
