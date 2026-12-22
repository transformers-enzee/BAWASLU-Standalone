"""Synthetic regression for framework relevance and violation records. No provider call."""
import json
import os
import unittest
from unittest.mock import patch

from app.assessment_contextual_phase1_20261207 import CONTEXT_CONTRACT
from app.assessment_layer1_20261209 import run_layer1
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import CONTRACT, NAMED, SCREEN_QUESTIONS
from app.assessment_scope_20261209 import (
    RELEVANCE_ENV, VIOLATION_ENV, capabilities, counts_as_potential_violation,
    phase1_record, relevance_record, violation_record,
)

SOURCE = "Kegiatan kampanye pemilu di Jakarta diduga membagikan uang."
QUOTE = "membagikan uang"
ON = {RELEVANCE_ENV: "1", VIOLATION_ENV: "1"}
OFF = {RELEVANCE_ENV: "0", VIOLATION_ENV: "0"}


def answer(state="NO", quote=None):
    return {"state": state, "quote": quote,
            "reason_en": "Synthetic fixture.", "reason_id": "Contoh fiktif."}


def assessment(*, criteria=None, label="IRRELEVANT", possible=(), context=(),
               screening=None, evidence=None):
    states = {k: "NO" for k in ER + BR}
    states.update(criteria or {})
    return {"contract": CONTRACT,
            "relevance": {"er": "NO", "br": "NO", "relevance": label,
                          "categories": [], "pending": [], "criteria": states},
            "screening": screening or {},
            "possible_types": list(possible),
            "context_review_types": list(context),
            "screening_evidence": evidence or {}}


def packet(screening=None):
    return {"contract": CONTEXT_CONTRACT,
            "assessment": {"contract": CONTRACT,
                           "relevance": {k: answer() for k in ER + BR},
                           "named_screening": screening or
                           {k: {q: answer() for q in SCREEN_QUESTIONS} for k in NAMED},
                           "others": {k: answer() for k in
                                      ("specific_conduct", "in_scope", "not_covered")}},
            "context": {"locations": [], "activities": [], "incident_date": None,
                        "event_anchor": None, "summary_en": "Synthetic post.",
                        "summary_id": "Pos sintetis.", "clues": []}}


def money_politics_packet():
    screening = {k: {q: answer() for q in SCREEN_QUESTIONS} for k in NAMED}
    screening["V08"] = {"VS01": answer("YES", QUOTE), "VS02": answer("YES", QUOTE),
                        "VS03": answer("YES", QUOTE), "VS04": answer("NO")}
    return packet(screening)


def sender(payload):
    return lambda messages: {"choices": [{"message": {"content": payload}}],
                             "usage": {"prompt_tokens": 10, "completion_tokens": 5}}


class RelevanceTests(unittest.TestCase):
    def test_capabilities_follow_deployment_switches(self):
        with patch.dict(os.environ, OFF):
            self.assertEqual(capabilities(), {"relevance": False, "potential_violation": False})
        with patch.dict(os.environ, ON):
            self.assertEqual(capabilities(), {"relevance": True, "potential_violation": True})

    def test_one_supported_criterion_supports_electoral_only(self):
        with patch.dict(os.environ, ON):
            record = relevance_record(assessment(criteria={"ER02": "YES"}, label="RELEVANT"))
        self.assertEqual(record["status"], "SUPPORTED")
        self.assertEqual(record["label"], "RELEVANT")
        self.assertEqual(record["electoral"]["status"], "SUPPORTED")
        self.assertEqual([c["code"] for c in record["electoral"]["criteria"]], ["ER02"])
        self.assertEqual(record["bawaslu"]["status"], "NOT_SUPPORTED")
        self.assertEqual(record["criteria"]["BR01"], "NOT_SUPPORTED")

    def test_unresolved_criterion_is_not_a_negative(self):
        with patch.dict(os.environ, ON):
            record = relevance_record(assessment(criteria={"BR04": "UNDETERMINED"},
                                                label="UNDETERMINED"))
        self.assertEqual(record["status"], "UNRESOLVED")
        self.assertEqual(record["bawaslu"]["status"], "UNRESOLVED")
        self.assertEqual(record["electoral"]["status"], "NOT_SUPPORTED")

    def test_disabled_relevance_is_not_assessed(self):
        with patch.dict(os.environ, {RELEVANCE_ENV: "0"}):
            record = relevance_record(assessment(criteria={"ER02": "YES"}, label="RELEVANT"))
        self.assertEqual(record["status"], "NOT_ASSESSED")
        self.assertEqual(record["electoral"]["status"], "NOT_ASSESSED")
        self.assertEqual(record["reason"], "CAPABILITY_DISABLED")


class ViolationTests(unittest.TestCase):
    def test_possible_type_keeps_quote_and_is_never_counted(self):
        with patch.dict(os.environ, ON):
            record = violation_record(assessment(
                possible=("V08",), screening={"V08": "POSSIBLE"},
                evidence={"V08": QUOTE}))
        self.assertEqual(record["status"], "POSSIBLE")
        self.assertEqual(record["possible"][0]["label"], "Money Politics")
        self.assertEqual(record["possible"][0]["quote"], QUOTE)
        self.assertEqual(record["legal_status"], "NOT_ASSESSED")
        self.assertEqual(record["command_centre"], "NOT_COUNTED")
        self.assertEqual(record["catalog"]["status"], "DRAFT_NOT_APPROVED")
        self.assertFalse(counts_as_potential_violation(record))
        self.assertTrue(counts_as_potential_violation(record, "FLAG_CONFIRMED"))
        self.assertFalse(counts_as_potential_violation(record, "FLAG_DISMISSED"))

    def test_context_review_and_no_indication(self):
        with patch.dict(os.environ, ON):
            context = violation_record(assessment(
                context=("V08",), screening={"V08": "NEEDS_CONTEXT"}))
            clear = violation_record(assessment(screening={"V08": "NO_INDICATION"}))
        self.assertEqual(context["status"], "CONTEXT_REVIEW")
        self.assertEqual(clear["status"], "NO_INDICATION")
        self.assertEqual(clear["not_indicated"], ["V08"])

    def test_disabled_violation_is_not_assessed(self):
        with patch.dict(os.environ, {VIOLATION_ENV: "0"}):
            record = violation_record(assessment(
                possible=("V08",), screening={"V08": "POSSIBLE"}))
        self.assertEqual(record["status"], "NOT_ASSESSED")
        self.assertEqual(record["possible"], [])
        self.assertEqual(record["reason"], "CAPABILITY_DISABLED")


class Phase1RecordTests(unittest.TestCase):
    def test_record_wraps_registry_metadata_without_publication(self):
        with patch.dict(os.environ, ON):
            record = phase1_record({"assessment": assessment(screening={"V08": "NO_INDICATION"})})
        self.assertEqual(record["contract"], CONTRACT)
        self.assertEqual(record["registry"]["status"], "DRAFT_NOT_APPROVED")
        self.assertFalse(record["publication_allowed"])
        self.assertEqual(record["legal_status"], "NOT_ASSESSED")

    def test_layer1_normalise_carries_the_framework_record(self):
        with patch.dict(os.environ, ON):
            out = run_layer1(SOURCE, sender(json.dumps(money_politics_packet())))
        self.assertTrue(out["ok"])
        scope = out["layer"]["scope"]
        self.assertEqual(scope["violation"]["status"], "POSSIBLE")
        self.assertEqual(scope["violation"]["possible"][0]["code"], "V08")
        self.assertEqual(scope["violation"]["possible"][0]["quote"], QUOTE)
        self.assertEqual(scope["relevance"]["status"], "NOT_SUPPORTED")


if __name__ == "__main__":
    unittest.main()
