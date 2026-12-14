import unittest
from concurrent.futures import ThreadPoolExecutor
from app.watchlist_schedule_fixture_v13 import FixtureScheduleStore

class ScheduleFixtureTests(unittest.TestCase):
    def setUp(self):
        self.s=FixtureScheduleStore(40)
        self.addCleanup(self.s.close)
        self.actor={'id':'officer-1','status':'Active','permissions':{'manage_watchlist':True},'scope':'province-a'}
        self.now=1000000
        self.save()
    def save(self,candidate='candidate:1',expected_revision=0,**kw):
        return self.s.save_policy(candidate,'province-a',self.actor,expected_revision=expected_revision,
            **dict(own=60,related=120,lookback=7,aliases=['Pak Example','Example Person'],registered=['Pak Example','Example Person'],
                   enabled=True,now=self.now,**kw))
    def claim(self,**kw):
        args=dict(candidate='candidate:1',scope='province-a',actor=self.actor,revision=1,kind='RELATED',
                  target='Pak Example',registered=['Pak Example','Example Person'],active=True,authorized_credits=20,now=self.now)
        args.update(kw)
        return self.s.claim(**args)
    def test_concurrent_claim_single_reservation(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:self.claim(),range(2)))
        self.assertEqual(sorted(x['state'] for x in results),['CLAIMED','RECONCILIATION_REQUIRED'])
    def test_budget_across_candidates_and_unknown_outcomes(self):
        first=self.claim()
        self.assertEqual(self.s.start(first['claim_id'],self.actor,active=True,registered=['Pak Example']),'SUBMITTING')
        self.assertEqual(self.s.settle(first['claim_id'],outcome='HELD',actual=0,now=self.now),'HELD')
        self.save('candidate:2')
        second=self.claim(candidate='candidate:2')
        self.assertEqual(second['state'],'CLAIMED')
        self.save('candidate:3')
        self.assertEqual(self.claim(candidate='candidate:3')['state'],'BUDGET_PAUSED')
        self.assertEqual(self.claim(now=self.now+90000)['state'],'RECONCILIATION_REQUIRED')
        self.assertEqual(self.claim(candidate='candidate:3',now=self.now+90000)['state'],'BUDGET_PAUSED')
    def test_policy_revision_invalidates_unsubmitted_claim(self):
        row=self.claim()
        self.assertEqual(self.save(expected_revision=1),2)
        self.assertEqual(self.s.start(row['claim_id'],self.actor,active=True,registered=['Pak Example']),'REJECTED_NO_SPEND')
        with self.assertRaises(PermissionError):self.claim()
        with self.assertRaises(ValueError):self.save(expected_revision=1)
    def test_revoked_permission_and_removed_alias(self):
        with self.assertRaises(PermissionError):self.claim(actor={**self.actor,'status':'Inactive'})
        with self.assertRaises(ValueError):self.claim(target='Example',registered=['Pak Example'])
        row=self.claim()
        self.assertEqual(self.s.start(row['claim_id'],{**self.actor,'permissions':{}},active=True,registered=['Pak Example']),'REJECTED_NO_SPEND')
    def test_due_interval_and_reported_spend(self):
        row=self.claim()
        self.s.start(row['claim_id'],self.actor,active=True,registered=['Pak Example'])
        self.assertEqual(self.s.settle(row['claim_id'],outcome='COMPLETED',actual=18,now=self.now),'COMPLETED')
        self.assertEqual(self.claim(now=self.now+60)['state'],'NOT_DUE')
        self.assertEqual(self.claim(now=self.now+7200)['state'],'CLAIMED')
        with self.assertRaises(ValueError):self.s.settle(row['claim_id'],outcome='COMPLETED',actual=18,now=self.now)
    def test_insufficient_authorization_and_scope(self):
        with self.assertRaises(PermissionError):self.claim(authorized_credits=19)
        with self.assertRaises(PermissionError):self.claim(scope='province-b')
        with self.assertRaises(PermissionError):self.claim(active=False)
    def test_overrun_fenced(self):
        row=self.claim()
        self.s.start(row['claim_id'],self.actor,active=True,registered=['Pak Example'])
        self.assertEqual(self.s.settle(row['claim_id'],outcome='COMPLETED',actual=21,now=self.now),'HELD')
        self.assertEqual(self.claim(now=self.now+7200)['state'],'RECONCILIATION_REQUIRED')
