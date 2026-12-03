import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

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


if __name__ == "__main__":
    unittest.main()
