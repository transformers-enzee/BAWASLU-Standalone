import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock
from fastapi import HTTPException

from app.inbox_human_corrections import can_edit_gate1, operational_write_enabled


class OperationalGate1WriteTests(unittest.TestCase):
    def setUp(self):
        self.campaign = SimpleNamespace(id=21, name="Ordinary monitoring campaign", status="ACTIVE")
        self.officer = {
            "id": "officer-1",
            "status": "Active",
            "role": "Provincial Officer",
            "permissions": {
                "view_intelligence": True,
                "human_validation": True,
                "edit_intelligence": True,
            },
        }

    def test_operational_write_is_disabled_by_default(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(operational_write_enabled())
            self.assertFalse(can_edit_gate1(self.officer, self.campaign))

    def test_operational_write_requires_explicit_feature_flag(self):
        with patch.dict(os.environ, {"BAWASLU_INBOX_GATE1_OPERATIONAL_WRITE_ENABLED": "true"}, clear=True):
            self.assertTrue(operational_write_enabled())
            self.assertTrue(can_edit_gate1(self.officer, self.campaign))

    def test_human_validation_permission_is_required(self):
        officer = {**self.officer, "permissions": {**self.officer["permissions"], "human_validation": False}}
        with patch.dict(os.environ, {"BAWASLU_INBOX_GATE1_OPERATIONAL_WRITE_ENABLED": "true"}, clear=True):
            self.assertFalse(can_edit_gate1(officer, self.campaign))

    def test_edit_intelligence_permission_is_required(self):
        officer = {**self.officer, "permissions": {**self.officer["permissions"], "edit_intelligence": False}}
        with patch.dict(os.environ, {"BAWASLU_INBOX_GATE1_OPERATIONAL_WRITE_ENABLED": "true"}, clear=True):
            self.assertFalse(can_edit_gate1(officer, self.campaign))

    def test_inactive_officer_is_denied(self):
        officer = {**self.officer, "status": "Inactive"}
        with patch.dict(os.environ, {"BAWASLU_INBOX_GATE1_OPERATIONAL_WRITE_ENABLED": "true"}, clear=True):
            self.assertFalse(can_edit_gate1(officer, self.campaign))


class HumanReviewAuthorizationTests(unittest.TestCase):
    def test_all_existing_role_defaults_require_explicit_review_and_edit(self):
        from app.access import ROLE_DEFINITIONS, default_permissions
        campaign = SimpleNamespace(id=21)
        with patch.dict(os.environ, {"BAWASLU_INBOX_GATE1_OPERATIONAL_WRITE_ENABLED": "true"}, clear=True):
            for role in ROLE_DEFINITIONS:
                permissions = default_permissions(role)
                profile = {"status":"Active","permissions":permissions}
                self.assertEqual(can_edit_gate1(profile,campaign),
                                 permissions["human_validation"] and permissions["edit_intelligence"], role)

    def test_read_only_user_cannot_write_through_decision_endpoint(self):
        from app.inbox_human_decisions import save_officer_decision
        from app.inbox_human_corrections import _authorize
        db = Mock()
        profile = {"status":"Active","permissions":{"view_intelligence":True}}
        with patch("app.inbox_human_corrections._read_enabled"), \
             patch("app.inbox_human_corrections._grant", return_value=profile), \
             patch("app.inbox_human_corrections._campaign", return_value=SimpleNamespace(id=21)), \
             patch("app.inbox_human_corrections._source", return_value=SimpleNamespace(promoted_intelligence_id=None)), \
             patch.dict(os.environ, {"BAWASLU_INBOX_GATE1_OPERATIONAL_WRITE_ENABLED":"true"}, clear=True):
            with self.assertRaises(HTTPException) as error:
                save_officer_decision(21, 7, None, user=object(), db=db)
            self.assertEqual(error.exception.status_code,403)
            db.add.assert_not_called()
            db.commit.assert_not_called()
            self.assertEqual(_authorize(db,object(),21,7)[0],profile)

    def test_denied_scope_blocks_decision_and_audit_reads_before_query(self):
        from app.inbox_human_decisions import get_officer_decision, case_audit_events, save_officer_decision
        for code in (403,404,503):
            for endpoint in (get_officer_decision, case_audit_events, save_officer_decision):
                db=Mock()
                with patch("app.inbox_human_decisions._authorize",side_effect=HTTPException(code,"Denied")):
                    kwargs={"user":object(),"db":db}
                    if endpoint is save_officer_decision:
                        kwargs["body"]=None
                    elif endpoint is case_audit_events:
                        kwargs["page"]=1
                    with self.assertRaises(HTTPException) as error:
                        endpoint(21,7,**kwargs)
                    self.assertEqual(error.exception.status_code,code)
                    db.query.assert_not_called()
                    db.commit.assert_not_called()

    def test_campaign_and_source_scope_are_enforced_before_write(self):
        from app.inbox_human_corrections import _authorize
        db=Mock()
        for target in ("_campaign","_source"):
            with patch("app.inbox_human_corrections._read_enabled"), \
                 patch("app.inbox_human_corrections._grant",return_value={"status":"Active"}), \
                 patch("app.inbox_human_corrections._campaign",return_value=SimpleNamespace(id=21)) as campaign, \
                 patch("app.inbox_human_corrections._source",return_value=SimpleNamespace()) as source:
                (campaign if target=="_campaign" else source).side_effect=HTTPException(404,"Outside scope")
                with self.assertRaises(HTTPException) as error:
                    _authorize(db,object(),21,7,True)
                self.assertEqual(error.exception.status_code,404)
                db.commit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
