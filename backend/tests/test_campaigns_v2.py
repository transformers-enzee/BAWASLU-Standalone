"""Architecture v2 Campaigns: permission, data integrity, lifecycle and cost gates."""
import json
import os
os.environ['DATABASE_URL']='sqlite:///:memory:'
import pytest
from app.db import Base, engine, SessionLocal
from app.models import (User, AccessGrant, MonitoringCampaign, CampaignRun,
                        SocialListeningRun, SocialListeningResult, CampaignEvidence)
from app.auth import hash_password
from app.access import default_permissions, profile
from app.socialcrawl import social_listening_action
# The dashboard reads officer corrections. Register the separately declared
# ORM model before building the isolated schema, as application startup does.
from app.officer_sentiment import OfficerSentimentCorrection
from sqlalchemy import inspect

def setup_function():
    assert engine.url.get_backend_name() == 'sqlite' and engine.url.database == ':memory:', 'Tests require isolated in-memory SQLite'
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    assert inspect(engine).has_table(OfficerSentimentCorrection.__tablename__)

def actor(db, name, role, scope='Nationwide', province='',city=''):
    user=User(email=name+'@campaign-qa.local',full_name=name,password_hash=hash_password('test'))
    db.add(user);db.flush()
    db.add(AccessGrant(user_id=user.id,access_role=role,geographic_scope=scope,
       province=province,regency_city=city,
       permissions_json=json.dumps(default_permissions(role)),status='Active'))
    db.commit()
    return profile(db,user)

def payload(**kwargs):
    result={'name':'Election 2029','description':'Monitoring candidate narratives',
            'primary_keywords':['Gibran','GIBRAN','pemilu'],
            'secondary_keywords':['Wapres'],'excluded_keywords':['music'],
            'platforms':['tiktok','youtube'],'language':'id',
            'interval_minutes':180,'date_from':'2026-10-01','date_to':'2026-10-22'}
    result.update(kwargs)
    return result

def action(db,p,verb,data=None,id=None):
    return social_listening_action(db,p,verb,data or {},id)

def test_create_is_draft_and_does_not_spend_credits_or_make_crawl_runs():
    db=SessionLocal();p=actor(db,'admin','National Administrator')
    result=action(db,p,'createCampaign',payload())
    c=result['campaign']
    assert c['status']=='DRAFT'
    assert c['primary_keywords']==['Gibran','pemilu']
    assert c['platforms']==['tiktok','youtube']
    assert c['interval_minutes']==180 and c['next_run_at'] is None
    assert db.query(MonitoringCampaign).count()==1
    assert db.query(SocialListeningRun).count()==0
    assert db.query(CampaignRun).count()==0
    assert db.query(SocialListeningResult).count()==0
    assert db.query(CampaignEvidence).count()==0
    assert action(db,p,'getCampaign',{},c['id'])['campaign']['name']=='Election 2029'
    lst=action(db,p,'listCampaigns')
    assert lst['total']==1
    assert lst['automatic_paid_crawling_enabled'] is False
    db.close()

def test_update_and_pause_are_persistent_and_activation_is_blocked():
    db=SessionLocal();p=actor(db,'admin','National Administrator')
    c=action(db,p,'createCampaign',payload())['campaign']
    updated=action(db,p,'updateCampaign',{'secondary_keywords':['campaign'],'status':'PAUSED'},c['id'])['campaign']
    assert updated['status']=='PAUSED' and updated['secondary_keywords']==['campaign']
    assert action(db,p,'getCampaign',{},c['id'])['campaign']['status']=='PAUSED'
    with pytest.raises(ValueError,match='activation'):
        action(db,p,'updateCampaign',{'status':'ACTIVE'},c['id'])
    db.refresh(db.get(MonitoringCampaign,int(c['id'])))
    assert db.get(MonitoringCampaign,int(c['id'])).status=='PAUSED'
    assert db.query(CampaignRun).count()==0
    db.close()

@pytest.mark.parametrize('change',[
    {'name':''}, {'primary_keywords':[]},
    {'primary_keywords':['money'],'excluded_keywords':['MONEY']},
    {'platforms':[]}, {'platforms':['invalid']},
    {'interval_minutes':59}, {'interval_minutes':True},
    {'date_from':'2026-10-24','date_to':'2026-10-01'},
    {'date_from':'not-a-date'}, {'language':'xx'},
    {'secondary_keywords':'one,two'}, {'primary_keywords':['k']*121}
])
def test_invalid_campaign_payloads_rejected(change):
    db=SessionLocal();p=actor(db,'admin','National Administrator')
    with pytest.raises(ValueError):
        action(db,p,'createCampaign',payload(**change))
    assert db.query(MonitoringCampaign).count()==0
    db.close()

def test_provincial_campaign_scope_and_visibility():
    db=SessionLocal()
    bali=actor(db,'bali','Provincial Analyst','Province','Bali')
    java=actor(db,'java','Provincial Analyst','Province','Jawa Barat')
    national=actor(db,'national','National Administrator')
    created=action(db,bali,'createCampaign',payload())['campaign']
    assert created['province']=='Bali'
    assert action(db,bali,'listCampaigns')['total']==1
    assert action(db,java,'listCampaigns')['total']==0
    assert action(db,national,'listCampaigns')['total']==1
    with pytest.raises(ValueError,match='not available'):
        action(db,java,'getCampaign',{},created['id'])
    with pytest.raises(PermissionError):
        action(db,bali,'createCampaign',payload(province='Jawa Barat'))
    # Conceal the existence of out-of-scope records, rather than revealing authorization details.
    with pytest.raises(ValueError,match='not available'):
        action(db,java,'updateCampaign',{'name':'attack'},created['id'])
    db.close()

def test_owner_or_administrator_can_edit_but_other_analyst_cannot():
    db=SessionLocal()
    one=actor(db,'one','Provincial Analyst','Province','Bali')
    two=actor(db,'two','Provincial Analyst','Province','Bali')
    admin=actor(db,'admin','National Administrator')
    campaign=action(db,one,'createCampaign',payload())['campaign']
    with pytest.raises(PermissionError,match='owner'):
        action(db,two,'updateCampaign',{'name':'Changed'},campaign['id'])
    result=action(db,admin,'updateCampaign',{'name':'Reviewed campaign'},campaign['id'])
    assert result['campaign']['name']=='Reviewed campaign'
    db.close()

def test_viewer_cannot_create_campaign():
    db=SessionLocal();p=actor(db,'viewer','National Leadership')
    with pytest.raises(PermissionError):
        action(db,p,'createCampaign',payload())
    assert action(db,p,'listCampaigns')['total']==0
    db.close()


def test_campaign_credit_preview_is_read_only_and_scoped():
    db=SessionLocal();p=actor(db,'admin','National Administrator')
    result=action(db,p,'campaignCostPreview',payload(platforms=['tiktok','linkedin','online_news']))
    assert result['estimated_credits']==14  # 2 keywords * (TikTok 1 + LinkedIn 5 + news 1)
    all_sources=action(db,p,'campaignCostPreview',payload(platforms=['search_everywhere']))
    assert all_sources['estimated_credits']==20
    assert all_sources['paid_run_enabled'] is False
    assert all_sources['retrieval_mode']=='SEARCH_EVERYWHERE_PREVIEW'
    assert result['paid_run_enabled'] is False
    assert result['approval_required'] is True
    assert db.query(MonitoringCampaign).count()==0
    assert db.query(SocialListeningRun).count()==0
    assert db.query(SocialListeningResult).count()==0
    regional=actor(db,'regional','Provincial Analyst','Province','Bali')
    with pytest.raises(PermissionError):
        action(db,regional,'campaignCostPreview',payload(province='Jawa Barat'))
    db.close()

def test_campaign_keyword_preview_is_no_charge_and_scope_enforced():
    db=SessionLocal();owner=actor(db,'admin','National Administrator')
    campaign=action(db,owner,'createCampaign',payload(primary_keywords=['bawaslu','pemilu'],secondary_keywords=['Gibran'],excluded_keywords=['concert']))['campaign']
    one=action(db,owner,'campaignKeywordPreview',{'text':'Pemilu election news'},campaign['id'])
    assert one['screening']['matched'] is True
    assert one['screening']['main_keywords']==['pemilu']
    assert one['screening']['secondary_keywords']==[]
    two=action(db,owner,'campaignKeywordPreview',{'text':'Bawaslu Gibran concert'},campaign['id'])
    assert two['screening']['matched'] is False
    assert two['screening']['excluded_keywords']==['concert']
    assert one['paid_provider_called'] is False
    assert db.query(SocialListeningRun).count()==0
    assert db.query(CampaignRun).count()==0
    db.close()

def test_campaign_evidence_read_only_no_charge():
    db=SessionLocal();p=actor(db,'admin','National Administrator')
    c=action(db,p,'createCampaign',payload())['campaign']
    result=action(db,p,'campaignEvidence',{},c['id'])
    assert result['evidence']==[] and result['paid_provider_called'] is False
    assert db.query(SocialListeningRun).count()==0
    db.close()


def test_campaign_dashboard_word_cloud_without_secondary_keywords():
    db=SessionLocal(); p=actor(db,'wordcloudadmin','National Administrator')
    campaign=action(db,p,'createCampaign',payload(primary_keywords=['bawaslu','pemilu'],secondary_keywords=[]))['campaign']
    result=action(db,p,'campaignDashboard',{},campaign['id'])
    assert result['word_cloud']==[]
    assert result['secondary_word_counts']=={}
    assert result['paid_provider_called'] is False
    db.close()


def test_demographics_coverage_is_zero_when_provider_metadata_missing():
    db=SessionLocal(); p=actor(db,'demographicqa','National Administrator')
    campaign=action(db,p,'createCampaign',payload(primary_keywords=['bawaslu'],secondary_keywords=[]))['campaign']
    dashboard=action(db,p,'campaignDashboard',{},campaign['id'])
    assert dashboard['demographics_coverage']=={'records':0,'language_available':0,'country_available':0,'age_available':0,'gender_available':0}
    assert dashboard['source_languages']=={}
    db.close()


def test_thumbnail_recovery_no_existing_evidence_does_not_call_provider():
    db=SessionLocal(); p=actor(db,'thumbnailrecover','National Administrator')
    campaign=action(db,p,'createCampaign',payload())['campaign']
    result=action(db,p,'campaignThumbnailRecovery',{},campaign['id'])
    assert result['checked']==0 and result['recovered']==0
    assert result['paid_provider_called'] is False
    db.close()

def test_search_everywhere_campaign_preview_is_safe_for_schedule_and_manual():
    db=SessionLocal();p=actor(db,'everywhere_admin','National Administrator')
    campaign=action(db,p,'createCampaign',payload(platforms=['search_everywhere']))['campaign']
    cost=action(db,p,'campaignCostPreview',payload(platforms=['search_everywhere']))
    assert cost['estimated_credits']==20
    preview=action(db,p,'campaignManualPreflight',{},campaign['id'])
    assert preview['estimated_credits']==20 and preview['can_run'] is False
    schedule=action(db,p,'campaignSchedulePreview',{},campaign['id'])
    assert schedule['schedule']['estimated_credits_per_run']==20
    with pytest.raises(ValueError,match='explicit Search Everywhere query'):
        action(db,p,'campaignManualRun',{'confirm_cost':True,'confirmed_credits':20},campaign['id'])
    approved=action(db,p,'campaignManualPreflight',{'everywhere_query':'bawaslu pemilu'},campaign['id'])
    assert approved['estimated_credits']==20 and approved['can_run'] is True
    with pytest.raises(ValueError,match='Explicit credit confirmation'):
        action(db,p,'campaignManualRun',{'everywhere_query':'bawaslu pemilu'},campaign['id'])
    with pytest.raises(ValueError,match='Search query changed'):
        action(db,p,'campaignManualRun',{'everywhere_query':'bawaslu pemilu','confirmed_query':'different','confirm_cost':True,'confirmed_credits':20},campaign['id'])
    assert db.query(SocialListeningRun).count()==0
    db.close()

def test_search_everywhere_does_not_send_internal_platform_as_provider_source():
    from app.socialcrawl import _provider_params
    params=_provider_params({'query':'iphone','platforms':['search_everywhere']})
    assert params['query']=='iphone'
    assert 'sources' not in params
    assert 'search_everywhere' not in str(params)

def test_default_campaign_uses_seven_sources_all_languages_and_open_ended_dates():
    from app.socialcrawl import DEFAULT_CAMPAIGN_PLATFORMS
    db=SessionLocal();p=actor(db,'sevenSources','National Administrator')
    campaign=action(db,p,'createCampaign',{'name':'BAWASLU seven sources',
        'primary_keywords':['Gibran'],'date_from':'2026-10-01'})['campaign']
    assert campaign['platforms']==DEFAULT_CAMPAIGN_PLATFORMS
    assert len(campaign['platforms'])==7
    assert campaign['language']=='' and campaign['date_to']==''
    assert campaign['province']=='' and campaign['regency_city']==''
    assert db.query(SocialListeningRun).count()==0
    db.close()

def test_edit_switches_to_defaults_without_erasing_regional_security_scope():
    from app.socialcrawl import DEFAULT_CAMPAIGN_PLATFORMS
    db=SessionLocal();p=actor(db,'regionalSevenSources','Provincial Analyst','Province','Bali')
    prior=action(db,p,'createCampaign',payload())['campaign']
    assert prior['province']=='Bali'
    changed=action(db,p,'updateCampaign',{'platforms':DEFAULT_CAMPAIGN_PLATFORMS,
        'language':'','date_to':''},prior['id'])['campaign']
    assert changed['platforms']==DEFAULT_CAMPAIGN_PLATFORMS
    assert changed['province']=='Bali'
    assert changed['language']=='' and changed['date_to']==''
    assert changed['date_from']==prior['date_from']
    assert db.query(SocialListeningRun).count()==0
    db.close()


def test_resume_paused_project_is_configuration_only():
    db=SessionLocal();p=actor(db,'resume','National Administrator')
    c=action(db,p,'createCampaign',payload())['campaign']
    action(db,p,'updateCampaign',{'status':'PAUSED'},c['id'])
    resumed=action(db,p,'updateCampaign',{'status':'DRAFT'},c['id'])['campaign']
    assert resumed['status']=='DRAFT' and resumed['next_run_at'] is None
    assert db.query(SocialListeningRun).count()==0
    assert db.query(CampaignRun).count()==0
    db.close()


def test_legacy_collection_claim_blocks_prism_start_and_project_edits():
    from app import legacy_collection_guard as guard,prism_discover
    db=SessionLocal();p=actor(db,'legacyGuard','National Administrator')
    c=action(db,p,'createCampaign',payload())['campaign']
    row=prism_discover.locked_campaign(db,int(c['id']))
    snapshot=prism_discover.search_snapshot(row)
    rid=guard.begin(db,row,p,snapshot,prism_discover.snapshot_signature(snapshot),2)
    with pytest.raises(ValueError,match='already active'):
        action(db,p,'updateCampaign',{'description':'changed'},c['id'])
    db.rollback()
    with pytest.raises(ValueError,match='already active'):
        prism_discover.ensure_no_active_collection(db,row.id)
    assert guard.view(db,row)['status']=='RUNNING'
    guard.finish(db,rid,'COMPLETED',0)
    assert guard.view(db,row)['status']=='COMPLETED'
    assert action(db,p,'updateCampaign',{'description':'changed'},c['id'])['campaign']['description']=='changed'
    db.close()


def test_legacy_stale_quarantine_fences_worker_without_provider_retry():
    from datetime import datetime,timedelta
    from app import legacy_collection_guard as guard,prism_discover
    db=SessionLocal();p=actor(db,'legacyStale','National Administrator')
    c=action(db,p,'createCampaign',payload())['campaign']
    row=prism_discover.locked_campaign(db,int(c['id']))
    snapshot=prism_discover.search_snapshot(row)
    rid=guard.begin(db,row,p,snapshot,prism_discover.snapshot_signature(snapshot),2)
    run=db.get(SocialListeningRun,rid);meta=json.loads(run.query_json)
    meta['heartbeat_at']=(datetime.utcnow()-timedelta(hours=2)).isoformat()
    run.query_json=json.dumps(meta);db.commit()
    result=action(db,p,'campaignLegacyCollectionQuarantine',{'run_id':rid,'confirm_uncertain':True},c['id'])
    assert result['quarantined'] and not result['paid_provider_called']
    assert result['legacy_batch']['uncertain']
    with pytest.raises(ValueError,match='no longer active'):guard.checkpoint(db,rid,submitting=True)
    db.rollback();db.close()


def test_legacy_child_receipt_linked_before_mock_provider_submission(monkeypatch):
    from app import legacy_collection_guard as guard,prism_discover,socialcrawl
    db=SessionLocal();p=actor(db,'legacyReceipt','National Administrator')
    c=action(db,p,'createCampaign',payload())['campaign']
    row=prism_discover.locked_campaign(db,int(c['id']))
    snapshot=prism_discover.search_snapshot(row)
    rid=guard.begin(db,row,p,snapshot,prism_discover.snapshot_signature(snapshot),1)
    monkeypatch.setenv('MEDIA_THUMBNAIL_CACHE_ENABLED','false')
    def fake(filters):
        child=db.query(SocialListeningRun).filter_by(provider='SOCIALCRAWL',status='RUNNING').one()
        assert json.loads(child.query_json)['legacy_batch_id']==rid
        assert db.query(CampaignRun).filter_by(campaign_id=row.id,social_listening_run_id=child.id).count()==1
        return {'success':True,'credits_used':1,'request_id':'mock-child','data':{'items':[]}}
    response=socialcrawl.execute_search(db,p,{'query':'pemilu','platforms':['tiktok']},provider_client=fake,legacy_batch_id=rid)
    guard.checkpoint(db,rid,child_id=int(response['run']['id']))
    guard.finish(db,rid,'COMPLETED')
    assert guard.view(db,row)['completed_searches']==1
    assert db.query(SocialListeningRun).filter_by(provider=guard.PROVIDER).one().credits_used==0
    assert db.query(SocialListeningRun).filter_by(provider='SOCIALCRAWL').one().credits_used==1
    db.close()


def test_dashboard_platform_filter_reconciles_all_metrics_and_sentiment():
    """YouTube filter must never retain all-platform headline or legacy chart data."""
    from app.models import EvidenceAssessment
    db=SessionLocal();p=actor(db,'filter_scope_admin','National Administrator')
    campaign=action(db,p,'createCampaign',payload(primary_keywords=['pemilu'],secondary_keywords=[]))['campaign']
    run=SocialListeningRun(query_json='{}',status='COMPLETED')
    db.add(run);db.flush()
    saved=[
        ('youtube','@source_a','Pemilu di YouTube','2026-12-05',{'likes':3,'comments':2,'views':44},'NEGATIVE'),
        ('tiktok','@source_b','Pemilu di TikTok','2026-12-05',{'likes':7,'comments':1,'views':33},'POSITIVE'),
        ('youtube','@source_c','Pemilu berita','2026-12-06',{'likes':4,'comments':1,'views':12},'NEUTRAL'),
    ]
    for index,(platform,author,body,date,engagement,tone) in enumerate(saved):
        row=SocialListeningResult(run_id=run.id,platform=platform,author_name=author,
            text_content=body,published_at=date,engagement_json=json.dumps(engagement),
            canonical_url='https://example.org/post/'+str(index),content_type='post')
        db.add(row);db.flush()
        db.add(CampaignEvidence(campaign_id=int(campaign['id']),result_id=row.id,
            match_method='KEYWORD',matched_fields_json='{}'))
        db.add(EvidenceAssessment(campaign_id=int(campaign['id']),result_id=row.id,
            assessment_version=1,relevance_label='RELEVANT',sentiment=tone,
            sentiment_model='offline-fixture'))
    db.commit()
    total=action(db,p,'campaignDashboard',{},campaign['id'])
    assert total['statistics']['messages']==3
    filtered=action(db,p,'campaignDashboard',{'platforms':['youtube']},campaign['id'])
    assert filtered['statistics']['messages']==2
    assert filtered['statistics']['accounts']==2
    assert filtered['statistics']['engagement']==10
    assert filtered['statistics']['views']==56
    assert filtered['platforms']=={'youtube':2}
    assert filtered['sentiment']['Negative']==1
    assert filtered['sentiment']['Neutral']==1
    assert filtered['sentiment']['Positive']==0
    assert filtered['applied_dashboard_scope']['platforms']==['youtube']
    assert all(not any('tiktok__' in key for key in day)
               for day in filtered['daily_platform_trend'])
    assert sum(day.get('youtube__posts',0) for day in filtered['daily_platform_trend'])==2
    # A filtered response cannot leak the previous unfiltered aggregate.
    assert sum(filtered['sentiment'].values())==filtered['statistics']['messages']
    db.close()
