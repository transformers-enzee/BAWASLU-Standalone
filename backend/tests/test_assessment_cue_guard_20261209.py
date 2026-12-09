"""Regression for the deterministic cue guard and provider configuration."""
import unittest
from unittest import mock

from app.ai_provider_config import DEFAULT_BASE_URL, DEFAULT_MODEL, base_url, model, seed
from app.assessment_cue_guard_20261209 import cue_matches, escalate


class CueGuardTests(unittest.TestCase):
    def test_money_politics_cue_is_detected(self):
        text = "Tim relawan membagikan amplop berisi uang Rp50 ribu dengan syarat memilih paslon."
        self.assertIn("V08", cue_matches(text))

    def test_unrelated_text_has_no_cue(self):
        self.assertEqual(cue_matches("Resep rendang padang asli dengan santan."), [])

    def test_cleared_state_is_raised_to_needs_context(self):
        states, raised = escalate({"V08": "NOT_APPLICABLE", "V01": "NO_INDICATION"},
                                  "amplop berisi uang dengan syarat memilih paslon")
        self.assertEqual(states["V08"], "NEEDS_CONTEXT")
        self.assertEqual(raised, ["V08"])

    def test_possible_state_is_never_lowered(self):
        states, raised = escalate({"V08": "POSSIBLE"}, "amplop berisi uang syarat memilih")
        self.assertEqual(states["V08"], "POSSIBLE")
        self.assertEqual(raised, [])

    def test_guard_never_invents_a_possible(self):
        states, _ = escalate({"V08": "NOT_APPLICABLE"}, "amplop berisi uang syarat memilih")
        self.assertNotEqual(states["V08"], "POSSIBLE")


class ProviderConfigTests(unittest.TestCase):
    def test_placeholder_base_url_falls_back(self):
        with mock.patch.dict("os.environ", {"OPENAI_BASE_URL": "placeholder12"}):
            self.assertEqual(base_url(), DEFAULT_BASE_URL)

    def test_real_base_url_is_used(self):
        with mock.patch.dict("os.environ", {"OPENAI_BASE_URL": "https://api.openai.com/v1/"}):
            self.assertEqual(base_url(), "https://api.openai.com/v1")

    def test_placeholder_model_falls_back(self):
        with mock.patch.dict("os.environ", {"OPENAI_MODEL": "placeholder12"}):
            self.assertEqual(model(), DEFAULT_MODEL)

    def test_real_model_is_used(self):
        with mock.patch.dict("os.environ", {"OPENAI_MODEL": "gpt-5.1"}):
            self.assertEqual(model(), "gpt-5.1")

    def test_seed_parsing(self):
        with mock.patch.dict("os.environ", {"BAWASLU_AI_SEED": "11"}):
            self.assertEqual(seed(), 11)
        with mock.patch.dict("os.environ", {"BAWASLU_AI_SEED": "x"}):
            self.assertEqual(seed(), 7)


if __name__ == "__main__":
    unittest.main()
