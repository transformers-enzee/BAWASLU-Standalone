import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app import social_listening_relevance_research as research
from app.models import CampaignEvidence, MonitoringCampaign, SocialListeningResult


def packet(answers):
    return {"choices": [{"finish_reason": "stop",
             "message": {"content": json.dumps({"criteria": answers})}}],
             "usage": {"prompt_tokens": 100, "completion_tokens": 120}}


def labels(**overrides):
    return {**{k: "NO" for k in research.CHECKS}, **overrides}


def fixture():
    db = Mock()
    project = SimpleNamespace(id=10, created_by="7", status="ACTIVE")
    post = SimpleNamespace(id=24, run_id=3, text_content="Pemilu dan BAWASLU menyampaikan informasi pemilu.")
    db.get.side_effect = lambda cls, key: (
        project if cls is MonitoringCampaign and key == 10 else
        post if cls is SocialListeningResult and key == 24 else None
    )
    db.query.return_value.filter_by.return_value.first.return_value = SimpleNamespace(match_method="KEYWORD")
    principal = {"id": "7", "role": "National Analyst", "status": "Active",
                 "geographic_scope": "Nationwide",
                 "permissions": {"view_intelligence": True, "review_ai_suggestions": True,
                                 "add_intelligence": True}}
    return db, principal


class SocialListeningResearchTests(unittest.TestCase):
    def test_four_way_labels_and_uncertain(self):
        for flags, expected in (
            ({}, "NEITHER"),
            ({"ER01": "YES"}, "ELECTORAL"),
            ({"BR01": "YES"}, "BAWASLU"),
            ({"ER01": "YES", "BR01": "YES"}, "BOTH"),
            ({"ER01": "YES", "BR01": "UNDETERMINED"}, "UNCERTAIN"),
        ):
            with self.subTest(expected=expected):
                self.assertEqual(research.parse_response(packet(labels(**flags)))["label"], expected)

    def test_schema_contains_only_relevance(self):
        request = research.build_request("Pemilu dan informasi publik", "gpt-4o-mini")
        schema = request["response_format"]["json_schema"]["schema"]
        self.assertEqual(set(schema["properties"]), {"criteria"})
        self.assertEqual(set(schema["properties"]["criteria"]["properties"]), set(research.CHECKS))
        self.assertNotIn("candidate_id", json.dumps(request))
        self.assertNotIn("violation_type", json.dumps(request))
        self.assertNotIn("suspected_person", json.dumps(request))

    def test_preview_reads_captured_post_without_provider_or_writes(self):
        db, principal = fixture()
        with patch.object(research, "_result_in_scope", return_value=True), patch.object(research, "_send") as send:
            out = research.assess_captured_post(
                db, principal, "campaignRelevanceResearchPreview", {"result_id": 24}, 10
            )
        self.assertEqual(out["criteria_count"], 12)
        self.assertEqual(out["actual_provider_requests"], 0)
        self.assertFalse(out["automatic_inbox_routing"])
        self.assertFalse(out["saved"])
        send.assert_not_called()
        db.commit.assert_not_called()
        db.add.assert_not_called()
        db.query.assert_called_once_with(CampaignEvidence)

    def test_paid_run_uses_exact_preview_and_one_request(self):
        db, principal = fixture()
        send = Mock(return_value=packet(labels(ER02="YES")))
        with patch.object(research, "_result_in_scope", return_value=True), \
             patch.dict("os.environ", {"OPENAI_API_KEY": "test-key",
                   research.ENABLED: "true", research.MODEL_ENV: "gpt-4o-mini"}):
            preview = research.assess_captured_post(
                db, principal, "campaignRelevanceResearchPreview", {"result_id": 24}, 10)
            out = research.assess_captured_post(
                db, principal, "campaignRelevanceResearchRun",
                {"result_id": 24, "confirm_ai_cost": True,
                 "request_fingerprint": preview["request_fingerprint"]}, 10, sender=send)
        self.assertEqual(out["result"]["label"], "ELECTORAL")
        self.assertEqual(out["actual_provider_requests"], 1)
        send.assert_called_once()
        db.commit.assert_not_called()
        db.add.assert_not_called()

    def test_bad_permission_denied_before_ai(self):
        db, principal = fixture()
        principal["permissions"]["review_ai_suggestions"] = False
        with patch.object(research, "_send") as sender:
            with self.assertRaises(PermissionError):
                research.assess_captured_post(
                    db, principal, "campaignRelevanceResearchPreview", {"result_id": 24}, 10)
            sender.assert_not_called()

    def test_wrong_campaign_membership_denied(self):
        db, principal = fixture()
        db.query.return_value.filter_by.return_value.first.return_value = None
        with self.assertRaises(PermissionError):
            research.assess_captured_post(
                db, principal, "campaignRelevanceResearchPreview", {"result_id": 24}, 10)

    def test_outside_scope_denied(self):
        db, principal = fixture()
        with patch.object(research, "_result_in_scope", return_value=False):
            with self.assertRaises(PermissionError):
                research.assess_captured_post(
                    db, principal, "campaignRelevanceResearchPreview", {"result_id": 24}, 10)

    def test_explicit_paid_confirmation_and_enablement(self):
        db, principal = fixture()
        with patch.object(research, "_result_in_scope", return_value=True), \
             patch.dict("os.environ", {"OPENAI_API_KEY": "test-key", research.ENABLED: "false"}):
            preview = research.assess_captured_post(
                db, principal, "campaignRelevanceResearchPreview", {"result_id": 24}, 10)
            for payload in (
                {"result_id": 24},
                {"result_id": 24, "confirm_ai_cost": True},
                {"result_id": 24, "confirm_ai_cost": True, "request_fingerprint": "incorrect"},
            ):
                with self.assertRaises(ValueError):
                    research.assess_captured_post(
                        db, principal, "campaignRelevanceResearchRun", payload, 10)
            with self.assertRaises(PermissionError):
                research.assess_captured_post(
                    db, principal, "campaignRelevanceResearchRun",
                    {"result_id": 24, "confirm_ai_cost": True,
                     "request_fingerprint": preview["request_fingerprint"]}, 10)

    def test_overlong_source_not_silently_truncated(self):
        db, principal = fixture()
        post = SimpleNamespace(id=24, run_id=3, text_content="a" * 8001)
        project = SimpleNamespace(id=10, created_by="7", status="ACTIVE")
        db.get.side_effect = lambda cls, key: (
            project if cls is MonitoringCampaign else post if cls is SocialListeningResult else None)
        with patch.object(research, "_result_in_scope", return_value=True):
            with self.assertRaises(ValueError):
                research.assess_captured_post(
                    db, principal, "campaignRelevanceResearchPreview", {"result_id": 24}, 10)

    def test_incomplete_duplicate_and_invalid_model_outputs(self):
        good = labels()
        for raw in (
            {"choices": [{"finish_reason": "length", "message": {"content": "{}"}}]},
            {"choices": [{"finish_reason": "stop", "message": {"refusal": "declined"}}]},
            {"choices": [{"finish_reason": "stop",
                          "message": {"content": '{"criteria":{},"criteria":{}}'}}]},
            packet({**good, "extra": "YES"}),
            packet({**good, "BR05": "RISK"}),
        ):
            with self.assertRaises(ValueError):
                research.parse_response(raw)
