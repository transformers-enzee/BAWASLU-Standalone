import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from app.command_centre_reviewed import classify_pair, date_bounds, publication_day, unavailable_summary
from app.inbox_gate_integrity import source_integrity_digest
from fastapi import HTTPException


class ReviewedCommandCentreTests(unittest.TestCase):
    def setUp(self):
        self.campaign = SimpleNamespace(id=12, name="Ordinary campaign")
        self.source = SimpleNamespace(id=42, provider="SOCIALCRAWL", provider_result_id="ordinary", text_content="test")
        self.digest = source_integrity_digest(self.source)

    def decision(self, relevance="RELEVANT", violation="POTENTIAL_VIOLATION", **extra):
        payload = dict(decision=dict(election_relevance=relevance,violation_assessment=violation),
                       source_integrity_digest=self.digest,canonical_ai_assessment_preserved=True,qa_audit_only=False)
        payload.update(extra)
        return SimpleNamespace(id=1,changes_json=json.dumps(payload))

    def fields(self, **extra):
        payload = dict(source_integrity_digest=self.digest,qa_audit_only=False,snapshot={
            "incident_jurisdiction":json.dumps({"country":"Indonesia","province":"Jawa Barat"}),
            "candidate_names":json.dumps([{"name":"Example","role":"Reported party"}])})
        payload.update(extra)
        return SimpleNamespace(id=2,changes_json=json.dumps(payload))

    def test_gate_matrix(self):
        self.assertIsNone(classify_pair(self.campaign,self.source,None))
        for relevance in ("NOT_RELEVANT","UNCERTAIN","INSUFFICIENT_INFORMATION"):
            self.assertIsNone(classify_pair(self.campaign,self.source,self.decision(relevance)))
        self.assertIsNone(classify_pair(self.campaign,self.source,self.decision(violation="INSUFFICIENT_INFORMATION")))
        self.assertFalse(classify_pair(self.campaign,self.source,self.decision(violation="NON_VIOLATION"),self.fields())["operations"])
        self.assertFalse(classify_pair(self.campaign,self.source,self.decision())["operations"])
        result=classify_pair(self.campaign,self.source,self.decision(),self.fields())
        self.assertTrue(result["operations"])
        self.assertEqual(result["province"],"Jawa Barat")
        self.assertEqual(result["case_key"],"12:42")

    def test_stale_and_qa_excluded(self):
        self.assertIsNone(classify_pair(self.campaign,self.source,self.decision(source_integrity_digest="old"),self.fields()))
        self.assertIsNone(classify_pair(self.campaign,self.source,self.decision(qa_audit_only=True),self.fields()))
        self.assertFalse(classify_pair(self.campaign,self.source,self.decision(),self.fields(source_integrity_digest="old"))["operations"])
        self.source.provider_result_id="GATE1-QA-123"
        self.assertIsNone(classify_pair(self.campaign,self.source,self.decision(),self.fields()))

    def test_dates_and_incomplete_totals(self):
        self.assertEqual(str(publication_day("2026-12-07T01:00:00+08:00")),"2026-12-06")
        self.assertIsNone(publication_day("unknown"))
        with self.assertRaises(HTTPException):
            date_bounds("2026-12-07","2026-12-01")
        result=unavailable_summary("REVIEWED_PAIR_SCAN_LIMIT")
        self.assertFalse(result["complete"])
        self.assertIsNone(result["operations"])
        self.assertIsNone(result["reputation"])

    def test_permission_before_read(self):
        from app.inbox_human_decisions import command_centre_summary
        with patch("app.inbox_human_gate._read_enabled"), patch("app.inbox_human_decisions._grant",side_effect=HTTPException(403)), patch("app.command_centre_reviewed.reviewed_summary") as read:
            with self.assertRaises(HTTPException):
                command_centre_summary(user=object(),db=object())
            read.assert_not_called()

    def test_sentiment_precedence_and_unknown(self):
        from app.inbox_publication_gate import reputation_sentiment
        self.assertEqual(reputation_sentiment(SimpleNamespace(id=1,sentiment="NEGATIVE"),SimpleNamespace(id=2,sentiment="POSITIVE"))["label"],"POSITIVE")
        self.assertEqual(reputation_sentiment(None,None)["label"],"UNCLASSIFIED")
