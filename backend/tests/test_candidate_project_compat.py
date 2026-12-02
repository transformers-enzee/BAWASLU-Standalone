"""Transitional compatibility tests; no provider calls or shared DB."""
import unittest
from unittest.mock import patch
from sqlalchemy import create_engine,text
from sqlalchemy.orm import Session
from app.db import Base
from app.models import MonitoringCampaign,WatchlistItem
from app.candidate_project_compat import linked_ids,reject_linked_campaign,reject_linked_candidate_edit
from app.campaigns import campaign_action
from app.prism_discover import action as discover
from app.registry import registry_action

class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine('sqlite:///:memory:')
        Base.metadata.create_all(self.engine)
        self.db=Session(self.engine)
        self.p={'id':'1','name':'Fixture','role':'National Administrator','status':'Active','geographic_scope':'Nationwide','permissions':{'view_intelligence':True,'administration':True,'manage_watchlist':True,'add_intelligence':True}}
        self.w=WatchlistItem(name='Fixture Candidate',type='Candidate',status='Active')
        self.c=MonitoringCampaign(name='Protected fixture',created_by='1',status='DRAFT',primary_keywords_json='["fixture"]')
        self.g=MonitoringCampaign(name='General fixture',created_by='1',status='DRAFT',primary_keywords_json='["fixture"]')
        self.db.add_all([self.w,self.c,self.g]);self.db.commit()
    def tearDown(self):
        self.db.close();self.engine.dispose()
    def provision(self):
        self.db.execute(text('CREATE TABLE dev1_candidate_projects(campaign_id INTEGER PRIMARY KEY,watchlist_id INTEGER NOT NULL,retired_at TEXT)'))
        self.db.execute(text('INSERT INTO dev1_candidate_projects(campaign_id,watchlist_id) VALUES (:c,:w)'),{'c':self.c.id,'w':self.w.id})
        self.db.commit()
    def test_pre_migration_ordinary_projects_unchanged(self):
        self.assertEqual(linked_ids(self.db),set())
        reject_linked_campaign(self.db,self.c.id)
        reject_linked_candidate_edit(self.db,self.w.id)
        result=campaign_action(self.db,self.p,'listCampaigns',{})
        self.assertEqual(result['total'],2)
    def test_linked_plan_hidden_and_paid_and_edit_paths_blocked(self):
        self.provision()
        cid=str(self.c.id)
        with patch('app.prism_discover.call') as provider:
            for verb in ('campaignDiscoverPreview','campaignDiscoverStart','campaignDiscoverReuse','campaignDiscoverRecover','campaignDiscoverQuarantine'):
                with self.subTest(verb=verb),self.assertRaisesRegex(ValueError,'compatible Watchlist'):
                    discover(self.db,self.p,verb,{},cid)
                self.db.rollback()
            for verb in ('campaignManualPreflight','campaignManualRun','deleteCampaign','updateCampaign'):
                with self.subTest(verb=verb),self.assertRaisesRegex(ValueError,'compatible Watchlist'):
                    campaign_action(self.db,self.p,verb,{},cid)
                self.db.rollback()
            provider.assert_not_called()
        self.assertEqual(campaign_action(self.db,self.p,'listCampaigns',{})['total'],1)
        reject_linked_campaign(self.db,self.g.id)
        with self.assertRaisesRegex(ValueError,'compatible Watchlist'):
            registry_action(self.db,self.p,'updateWatchlist',{'name':'Changed'},str(self.w.id))
        self.db.rollback()
        self.assertEqual(self.w.name,'Fixture Candidate')
    def test_retired_plan_remains_protected_but_candidate_edit_unblocked(self):
        self.provision()
        self.db.execute(text("UPDATE dev1_candidate_projects SET retired_at='fixture'"))
        self.db.commit()
        with self.assertRaises(ValueError):reject_linked_campaign(self.db,self.c.id)
        reject_linked_candidate_edit(self.db,self.w.id)

if __name__=='__main__':unittest.main()
