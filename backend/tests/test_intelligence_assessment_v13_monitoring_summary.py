import unittest
from sqlalchemy import create_engine,text
from sqlalchemy.orm import Session
from app.project_assessment_queue_v13 import project_monitoring_counts

class ProjectMonitoringSummaryTests(unittest.TestCase):
    def test_total_and_scope_are_not_pending_page(self):
        engine=create_engine('sqlite://')
        with engine.begin() as c:
            c.execute(text('CREATE TABLE campaign_evidence(campaign_id INTEGER,result_id INTEGER,match_method TEXT)'))
            c.execute(text('CREATE TABLE ai_assessment_jobs(id INTEGER,campaign_id INTEGER,result_id INTEGER,state TEXT)'))
            c.execute(text('CREATE TABLE dev1_v13_assessment_runs(scope_id TEXT,source_id TEXT,revision INTEGER,state TEXT)'))
            c.execute(text("INSERT INTO campaign_evidence VALUES (17,1,'PRISM_DISCOVER'),(17,2,'PRISM_DISCOVER'),(17,3,'PRISM_DISCOVER'),(17,4,'WATCHLIST_ACCOUNT'),(18,5,'PRISM_DISCOVER')"))
            c.execute(text("INSERT INTO ai_assessment_jobs VALUES (1,17,1,'PENDING'),(2,18,2,'PENDING')"))
            c.execute(text("INSERT INTO dev1_v13_assessment_runs VALUES ('project-v13:17:actor:1','1',1,'COMPLETE'),('project-v13:17:actor:1','1',2,'CLAIMED'),('project-v13:17:actor:1','2',1,'COMPLETE'),('project-v13:17:actor:2','3',1,'COMPLETE')"))
        with Session(engine) as db:
            self.assertEqual(project_monitoring_counts(db,17,'project-v13:17:actor:1'),{'total':3,'queued':1,'legacy_processing':0,'no_queue_or_receipt':1,'saved_central_receipts':1,'central_review_required':1})

if __name__=='__main__':unittest.main()
