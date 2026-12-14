import unittest
from app.historical_evidence_audit_v13 import audit_sources

class HistoricalEvidenceAuditTests(unittest.TestCase):
    def row(self,id,**kw):
        return dict(id=id,provider='SOCIALCRAWL',platform='instagram',content_type='post',
                    provider_result_id='a',canonical_url='https://example.org/p/a',
                    text_content='Same stored post',observed_handle='@example',
                    published_at='2026-11-01T12:00:00Z',original_scope={'province':'Jawa Barat','regency_city':''}) | kw
    def test_exact_duplicate_is_proposal_only(self):
        result=audit_sources([self.row(4),self.row(2,provider='SOCIALCRAWL_PRISM',provider_result_id='b')])
        self.assertEqual(result['duplicate_groups'],1)
        group=result['groups'][0]
        self.assertEqual(group['status'],'EXACT_SNAPSHOT_RECONCILIATION_PROPOSAL')
        self.assertEqual(group['suggested_canonical_id'],2)
        self.assertFalse(group['automatic_merge'])
        self.assertFalse(group['assessment_reuse_authorized'])
        self.assertFalse(result['storage_mutated'])
        self.assertNotIn('Same stored post',str(result))
        self.assertNotIn('example.org',str(result))
    def test_scope_and_parent_comment_separation(self):
        result=audit_sources([self.row(1),self.row(2,original_scope={'province':'Jawa Timur','regency_city':''}),
                              self.row(3,content_type='comment'),self.row(4,original_scope=None)])
        self.assertEqual(result['duplicate_groups'],0)
        self.assertEqual(result['missing_original_scope'],1)
    def test_transitive_and_same_provider_conflicts(self):
        result=audit_sources([self.row(1),self.row(2,canonical_url='https://example.org/p/b'),
                              self.row(3,canonical_url='https://example.org/p/b',provider_result_id='b')])
        self.assertEqual(result['groups'][0]['status'],'IDENTITY_CONFLICT_REVIEW')
        self.assertIsNone(result['groups'][0]['suggested_canonical_id'])
        result=audit_sources([self.row(1),self.row(2,provider_result_id='b')])
        self.assertEqual(result['groups'][0]['status'],'IDENTITY_CONFLICT_REVIEW')
    def test_different_content_or_missing_metadata_never_propose_canonical(self):
        for changes in ({'text_content':'Different post'},{'observed_handle':''},{'published_at':'2026-11-02'}):
            result=audit_sources([self.row(1),self.row(2,**changes)])
            self.assertEqual(result['groups'][0]['status'],'CONTENT_OR_METADATA_REVIEW')
            self.assertIsNone(result['groups'][0]['suggested_canonical_id'])
    def test_duplicate_export_ids_invalid(self):
        with self.assertRaises(ValueError):audit_sources([self.row(1),self.row(1)])
