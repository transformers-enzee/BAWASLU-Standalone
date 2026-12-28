"""Officer retains casework/review but cannot administer monitoring. Local only."""
import json
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db import Base
from app.models import User, AccessGrant, MonitoringCampaign
from app.access import profile, default_permissions, can_manage_social_listening, has
from app.socialcrawl import social_listening_action
from app.registry import registry_action
from app.campaigns import _editable
from app.prism_discover import campaign as prism_campaign

@pytest.fixture
def setup():
    engine=create_engine('sqlite:///:memory:')
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for uid,role in [(1,'National Administrator'),(2,'National Analyst')]:
            db.add(User(id=uid,email=f'qa-{uid}@example.test',full_name=f'QA {uid}',password_hash='unused'))
            db.add(AccessGrant(user_id=uid,access_role=role,geographic_scope='Nationwide',
                status='Active',permissions_json=json.dumps(default_permissions(role))))
        # Use an officer-owned project to prove the new permission, not
        # somebody else's ownership, is what blocks mutations.
        db.add(MonitoringCampaign(id=90,name='QA monitoring',created_by='2',
            primary_keywords_json='["test"]',status='DRAFT'))
        db.commit()
        yield db

def principal(db,uid):
    return profile(db,db.get(User,uid))

def restrict(db):
    perms=default_permissions('National Analyst')
    perms.update(manage_social_listening=False,manage_watchlist=False)
    return registry_action(db,principal(db,1),'setUser',{'access_role':'National Analyst',
        'geographic_scope':'Nationwide','status':'Active','permissions':perms},'2')

def test_explicit_permissions_are_persisted_and_do_not_revoke_review(setup):
    db=setup
    result=restrict(db)
    assert result['user']['permissions']['manage_social_listening'] is False
    p=principal(db,2)
    assert not can_manage_social_listening(p)
    assert not has(p,'manage_watchlist')
    assert has(p,'view_intelligence') and has(p,'add_intelligence')
    assert has(p,'human_validation') and has(p,'verify_evidence')
    assert not has(p,'administration') and not has(p,'manage_users')
    # Existing Human Review campaign edit/authorization logic is unchanged.
    assert _editable(p,db.get(MonitoringCampaign,90))
    assert social_listening_action(db,p,'getCampaign',{},'90')['campaign']['name']=='QA monitoring'
    assert social_listening_action(db,p,'listCampaigns',{})['total']==1
    with pytest.raises(PermissionError):
        registry_action(db,p,'createWatchlist',{'name':'Forbidden','type':'Candidate'})
    with pytest.raises(PermissionError):
        registry_action(db,p,'createIndependentWatchlist',{'name':'Forbidden','type':'Candidate'})

@pytest.mark.parametrize('action',[
    'createCampaign','updateCampaign','deleteCampaign','campaignCostPreview',
    'campaignManualPreflight','campaignManualRun','campaignDiscoverPreview',
    'campaignDiscoverStart','campaignDiscoverReuse','campaignDiscoverRecover',
    'campaignDiscoverQuarantine','campaignInsightGenerate','campaignAssessmentAllStart',
    'campaignCentralAssessmentStart','campaignSingleAssessmentStart',
    'search','saveRule','runRule','deleteRule','preflight',
])
def test_officer_cannot_manage_owned_monitoring_project(setup,action):
    db=setup
    restrict(db)
    before=db.get(MonitoringCampaign,90).status
    with pytest.raises(PermissionError,match='Manage Social Listening'):
        social_listening_action(db,principal(db,2),action,{},'90')
    assert db.get(MonitoringCampaign,90).status==before

def test_national_admin_and_legacy_grants_preserve_access(setup):
    db=setup
    a=principal(db,1)
    assert can_manage_social_listening(a)
    assert prism_campaign(db,a,'90',write=True).id==90
    g=db.query(AccessGrant).filter_by(user_id=2).one()
    old=default_permissions('National Analyst')
    old.pop('manage_social_listening')
    g.permissions_json=json.dumps(old)
    db.commit()
    assert can_manage_social_listening(principal(db,2))
    assert prism_campaign(db,principal(db,2),'90',write=True).id==90
    g.permissions_json='{}';db.commit()
    assert not can_manage_social_listening(principal(db,2))
    g.permissions_json='invalid';db.commit()
    assert not can_manage_social_listening(principal(db,2))
