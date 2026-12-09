"""Synthetic regression for the two-layer pipeline. No provider call."""
import json
import unittest

from app.assessment_contextual_phase1_20261207 import CONTEXT_CONTRACT
from app.assessment_dual_layer_20261209 import run_dual_layer, shadow_record
from app.assessment_layer2_20261209 import SYSTEM_PROMPT as LAYER2_PROMPT
from app.assessment_layer2_20261209 import build_layer2_messages
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import CONTRACT, NAMED, SCREEN_QUESTIONS

SOURCE = ("Tim relawan paslon membagikan amplop berisi uang kepada warga dengan syarat "
          "memilih paslon tersebut.")
QUOTE = "membagikan amplop berisi uang"


def answer(state="NO", quote=None):
    return {"state": state, "quote": quote,
            "reason_en": "Synthetic fixture.", "reason_id": "Contoh fiktif."}


def packet(flag_money=False, relevant=False):
    relevance = {k: answer() for k in ER + BR}
    if relevant:
        relevance["ER02"] = answer("YES", "Tim relawan paslon")
    screening = {k: {q: answer() for q in SCREEN_QUESTIONS} for k in NAMED}
    if flag_money:
        screening["V08"] = {"VS01": answer("YES", QUOTE), "VS02": answer("YES", QUOTE),
                            "VS03": answer("YES", QUOTE), "VS04": answer("NO")}
    return json.dumps({"contract": CONTEXT_CONTRACT,
                       "assessment": {"contract": CONTRACT, "relevance": relevance,
                                      "named_screening": screening,
                                      "others": {k: answer() for k in
                                                 ("specific_conduct", "in_scope", "not_covered")}},
                       "context": {"locations": [], "activities": [], "incident_date": None,
                                   "event_anchor": None, "summary_en": "Synthetic post.",
                                   "summary_id": "Pos sintetis.", "clues": []}})


def sender(payload):
    return lambda messages: {"choices": [{"message": {"content": payload}}],
                             "usage": {"prompt_tokens": 10, "completion_tokens": 5}}


def broken(messages):
    raise ValueError("Provider rejected request: 401")


class Layer2Tests(unittest.TestCase):
    def test_layer2_uses_its_own_system_prompt(self):
        messages = build_layer2_messages(SOURCE)
        self.assertEqual(messages[0]["content"], LAYER2_PROMPT)
        self.assertIn("SCREENING QUESTION MEANINGS", messages[1]["content"].upper())


class DualLayerTests(unittest.TestCase):
    def test_agreeing_violation_routes_to_inbox(self):
        out = run_dual_layer(SOURCE, sender(packet(flag_money=True, relevant=True)))
        self.assertTrue(out["ok"])
        self.assertEqual(out["routing"]["agreement"], "AGREE")
        self.assertEqual(out["routing"]["target"], "INTEL_INBOX")
        self.assertIn("V08", out["routing"]["plausible"])

    def test_disagreement_routes_to_human_review(self):
        out = run_dual_layer(SOURCE, sender(packet(flag_money=True, relevant=True)),
                             sender(packet(flag_money=False, relevant=True)))
        self.assertEqual(out["routing"]["agreement"], "MATERIAL")
        self.assertEqual(out["routing"]["target"], "HUMAN_REVIEW")
        self.assertIn("HR01", out["routing"]["reason_codes"])

    def test_cleared_cue_never_reaches_discard(self):
        out = run_dual_layer(SOURCE, sender(packet(relevant=True)))
        self.assertEqual(out["layer1"]["layer"]["cue_escalated"], ["V08"])
        self.assertNotEqual(out["routing"]["target"], "DISCARD")
        self.assertIn("HR03", out["routing"]["reason_codes"])

    def test_layer_failure_is_retry_never_clear(self):
        out = run_dual_layer(SOURCE, broken)
        self.assertFalse(out["ok"])
        self.assertEqual(out["routing"]["target"], "RETRY")

    def test_second_layer_failure_is_retry(self):
        out = run_dual_layer(SOURCE, sender(packet()), broken)
        self.assertFalse(out["ok"])
        self.assertEqual(out["routing"]["target"], "RETRY")

    def test_usage_sums_both_layers(self):
        out = run_dual_layer(SOURCE, sender(packet()))
        self.assertEqual(out["usage"]["input_tokens"], 20)
        self.assertEqual(out["usage"]["output_tokens"], 10)


class ShadowRecordTests(unittest.TestCase):
    def test_records_routing_and_both_layers(self):
        flagged = sender(packet(flag_money=True, relevant=True))
        record = shadow_record(SOURCE, flagged, flagged)
        self.assertTrue(record["ok"])
        self.assertEqual(record["routing"]["target"], "INTEL_INBOX")
        self.assertEqual(record["layer1"]["screening"]["V08"], "POSSIBLE")
        self.assertEqual(record["layer2"]["screening"]["V08"], "POSSIBLE")
        self.assertEqual(record["usage"]["input_tokens"], 20)

    def test_provider_failure_never_raises(self):
        record = shadow_record(SOURCE, broken, broken)
        self.assertFalse(record["ok"])
        self.assertEqual(record["routing"]["target"], "RETRY")




if __name__ == "__main__":
    unittest.main()
