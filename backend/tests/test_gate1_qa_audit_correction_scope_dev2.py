import unittest
from types import SimpleNamespace

from app.inbox_gate_real_qa_v1867 import qa_audit_correction_allowed


class QaAuditCorrectionScopeTests(unittest.TestCase):
    def setUp(self):
        self.campaign = SimpleNamespace(id=9, name="Politik Uang", status="DRAFT")

    def test_unpromoted_real_source_allowed_even_if_shared(self):
        source = SimpleNamespace(id=2108, promoted_intelligence_id=None)
        self.assertTrue(qa_audit_correction_allowed(self.campaign, source))

    def test_promoted_source_remains_read_only(self):
        source = SimpleNamespace(id=2108, promoted_intelligence_id=55)
        self.assertFalse(qa_audit_correction_allowed(self.campaign, source))

    def test_non_qa_campaign_not_eligible(self):
        campaign = SimpleNamespace(id=10, name="Other campaign", status="ACTIVE")
        source = SimpleNamespace(id=2108, promoted_intelligence_id=None)
        self.assertFalse(qa_audit_correction_allowed(campaign, source))

    def test_missing_source_not_eligible(self):
        self.assertFalse(qa_audit_correction_allowed(self.campaign, None))


if __name__ == "__main__":
    unittest.main()
