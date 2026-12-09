"""Synthetic regression for Layer 1 execution. No provider call."""
import json
import unittest

from app.assessment_contextual_phase1_20261207 import CONTEXT_CONTRACT
from app.assessment_layer1_20261209 import (
    SYSTEM_PROMPT, build_messages, normalise, run_layer1,
)
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import CONTRACT, NAMED, SCREEN_QUESTIONS

SOURCE = "Kegiatan kampanye pemilu di Jakarta diduga membagikan uang."


def answer(state="NO", quote=None):
    return {"state": state, "quote": quote,
            "reason_en": "Synthetic fixture.", "reason_id": "Contoh fiktif."}


def packet(relevance=None, screening=None):
    return {"contract": CONTEXT_CONTRACT,
            "assessment": {"contract": CONTRACT,
                           "relevance": relevance or {k: answer() for k in ER + BR},
                           "named_screening": screening or
                           {k: {q: answer() for q in SCREEN_QUESTIONS} for k in NAMED},
                           "others": {k: answer() for k in
                                      ("specific_conduct", "in_scope", "not_covered")}},
            "context": {"locations": [], "activities": [], "incident_date": None,
                        "event_anchor": None, "summary_en": "Synthetic post.",
                        "summary_id": "Pos sintetis.", "clues": []}}


def sender(payload):
    return lambda messages: {"choices": [{"message": {"content": payload}}],
                             "usage": {"prompt_tokens": 10, "completion_tokens": 5}}


class PromptTests(unittest.TestCase):
    def test_messages_carry_criteria_violations_and_post(self):
        messages = build_messages(SOURCE)
        self.assertEqual(messages[0]["content"], SYSTEM_PROMPT)
        user = messages[1]["content"]
        for token in ("ER01", "BR06", "V01", "V99", CONTEXT_CONTRACT, SOURCE):
            self.assertIn(token, user)

    def test_empty_post_rejected(self):
        with self.assertRaises(ValueError):
            build_messages("   ")


class Layer1Tests(unittest.TestCase):
    def test_all_negative_is_irrelevant(self):
        out = run_layer1(SOURCE, sender(json.dumps(packet())))
        self.assertTrue(out["ok"])
        self.assertEqual(out["layer"]["relevance"]["relevance"], "IRRELEVANT")
        self.assertEqual(out["layer"]["screening"]["V08"], "NOT_APPLICABLE")
        self.assertEqual(out["layer"]["candidates"], [])
        self.assertEqual(out["usage"]["input_tokens"], 10)

    def test_supported_relevance_yes(self):
        relevance = {k: answer() for k in ER + BR}
        relevance["ER01"] = answer("YES", "Kegiatan kampanye pemilu")
        out = run_layer1(SOURCE, sender(json.dumps(packet(relevance=relevance))))
        self.assertTrue(out["ok"])
        self.assertEqual(out["layer"]["relevance"]["relevance"], "RELEVANT")
        self.assertIn("ELECTORAL_OPERATIONS", out["layer"]["relevance"]["categories"])

    def test_possible_violation_surfaces(self):
        screening = {k: {q: answer() for q in SCREEN_QUESTIONS} for k in NAMED}
        screening["V08"] = {"VS01": answer("YES", "membagikan uang"),
                            "VS02": answer("YES", "Kegiatan kampanye pemilu"),
                            "VS03": answer("YES", "membagikan uang"),
                            "VS04": answer("NO")}
        out = run_layer1(SOURCE, sender(json.dumps(packet(screening=screening))))
        self.assertTrue(out["ok"])
        self.assertEqual(out["layer"]["screening"]["V08"], "POSSIBLE")

    def test_provider_failure_is_technical(self):
        def boom(messages):
            raise RuntimeError("provider down")
        out = run_layer1(SOURCE, boom)
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "RuntimeError")
        self.assertIsNone(out["layer"])

    def test_unquoted_yes_is_rejected(self):
        relevance = {k: answer() for k in ER + BR}
        relevance["ER01"] = answer("YES", "teks yang tidak ada di sumber")
        out = run_layer1(SOURCE, sender(json.dumps(packet(relevance=relevance))))
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "ValueError")

    def test_invalid_json_is_technical(self):
        out = run_layer1(SOURCE, sender("not json"))
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "JSONDecodeError")


class RepairTests(unittest.TestCase):
    def test_contract_rejection_is_repaired_once(self):
        bad_relevance = {k: answer() for k in ER + BR}
        bad_relevance["ER01"] = answer("YES", "teks yang tidak ada di sumber")
        relevance = {k: answer() for k in ER + BR}
        relevance["ER01"] = answer("YES", "Kegiatan kampanye pemilu")
        replies = [json.dumps(packet(relevance=bad_relevance)),
                   json.dumps(packet(relevance=relevance))]
        calls = []

        def send(messages):
            calls.append(messages)
            return {"choices": [{"message": {"content": replies[len(calls) - 1]}}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5}}

        out = run_layer1(SOURCE, send)
        self.assertTrue(out["ok"])
        self.assertEqual(out["attempts"], 2)
        self.assertEqual(len(calls), 2)
        self.assertIn("CORRECTION", calls[1][1]["content"])
        self.assertEqual(calls[0][0]["content"], SYSTEM_PROMPT)
        self.assertEqual(out["usage"]["input_tokens"], 20)

    def test_rejected_twice_stays_a_technical_failure(self):
        relevance = {k: answer() for k in ER + BR}
        relevance["ER01"] = answer("YES", "teks yang tidak ada di sumber")
        calls = []

        def send(messages):
            calls.append(messages)
            return {"choices": [{"message": {"content": json.dumps(packet(relevance=relevance))}}]}

        out = run_layer1(SOURCE, send)
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "ValueError")
        self.assertEqual(len(calls), 2)

    def test_provider_failure_is_not_retried(self):
        calls = []

        def boom(messages):
            calls.append(messages)
            raise RuntimeError("provider down")

        out = run_layer1(SOURCE, boom)
        self.assertFalse(out["ok"])
        self.assertEqual(len(calls), 1)

    def test_invalid_json_is_technical(self):
        out = run_layer1(SOURCE, sender("not json"))
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "JSONDecodeError")


class NormaliseTests(unittest.TestCase):
    def test_location_mapped_from_incident_geography(self):
        layer = normalise({"assessment": {"relevance": {"relevance": "RELEVANT"}, "screening": {"V08": "POSSIBLE"}},
                           "context": {"incident_geography": {"province_code": "31",
                                                              "regency_city_code": "3171"}}})
        self.assertEqual(layer["location"], {"province_code": "31", "regency_code": "3171"})

    def test_missing_geography_is_null(self):
        layer = normalise({"assessment": {"relevance": {"relevance": "RELEVANT"}, "screening": {}},
                           "context": {"incident_geography": None}})
        self.assertIsNone(layer["location"])


if __name__ == "__main__":
    unittest.main()
