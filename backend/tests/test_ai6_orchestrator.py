"""AI6 orchestration fixtures: no network, credentials or database required."""
import unittest
from unittest.mock import Mock
from app.ai6.orchestrator import plan_research, respond


class OrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.research = Mock(return_value={"status": "READ_SOURCES_AVAILABLE",
            "sources": [{"id": "WEB-1", "type": "PUBLIC_REPORT",
                         "read_status": "READ", "excerpt": "Read evidence"},
                        {"id": "INT-1", "type": "SAVED_REPORT",
                         "read_status": "READ", "excerpt": "Not public"}]})
        self.synthesis = Mock(return_value=({"body": "Fixture"}, "COMPLETE"))

    def run_turn(self, question="Explain election oversight", **kwargs):
        options = dict(as_of="2026-11-30", key="fixture", model="fixture",
                       base="https://example.invalid", public_clearance="PUBLIC",
                       researcher=self.research, synthesizer=self.synthesis)
        options.update(kwargs)
        return respond(question, **options)

    def test_public_factual_default(self):
        out = self.run_turn()
        self.assertEqual(out["assistant"], "AI-6")
        self.assertEqual(out["synthesis_status"], "COMPLETE")
        self.assertEqual(out["read_public_count"], 1)
        self.assertEqual(out["internal_status"], "NOT_CONNECTED")
        self.assertFalse(out["actions_executed"])
        self.assertEqual(self.research.call_args.args, ("Explain election oversight",))
        self.assertEqual(len(self.synthesis.call_args.args[1]), 1)

    def test_unclassified_or_private_never_calls_provider(self):
        for value in ("PRIVATE", "UNCLASSIFIED", None):
            out = self.run_turn(public_clearance=value)
            self.assertEqual(out["synthesis_status"], "PRIVATE_CONTEXT_NOT_SUPPORTED")
        self.research.assert_not_called()
        self.synthesis.assert_not_called()

    def test_creative_no_search(self):
        out = self.run_turn("Write a poem about the sea")
        self.assertEqual(out["research_status"], "NOT_NEEDED")
        self.research.assert_not_called()
        self.synthesis.assert_called_once()

    def test_rewrite_plan_and_fresh_override(self):
        self.assertFalse(plan_research("Rewrite this", public_clearance="PUBLIC",
                                       has_prior=True)["search"])
        self.assertTrue(plan_research("Rewrite this with latest news", public_clearance="PUBLIC",
                                      has_prior=True)["search"])

    def test_current_evidence_unavailable(self):
        self.research.return_value = {"status": "TIMEOUT", "sources": []}
        out = self.run_turn("Latest election news")
        self.assertEqual(out["synthesis_status"], "CURRENT_EVIDENCE_UNAVAILABLE")
        self.assertIsNone(out["answer"])
        self.synthesis.assert_not_called()

    def test_history_not_transmitted(self):
        out = self.run_turn("Explain election rules", history=[{"private": "record"}])
        self.assertEqual(out["synthesis_status"], "HISTORY_INTEGRATION_PENDING")
        self.assertNotIn("private", str(self.research.call_args))
        self.synthesis.assert_not_called()

    def test_management_requires_leadership(self):
        with self.assertRaises(PermissionError):
            self.run_turn(action_mode="MANAGEMENT", scope={"role": "Regency/City Officer"})
        self.research.assert_not_called()

    def test_web_disabled(self):
        out = self.run_turn(allow_web=False)
        self.assertEqual(out["research_status"], "NOT_SELECTED")
        self.research.assert_not_called()

    def test_invalid_question(self):
        with self.assertRaises(ValueError):
            self.run_turn(" ")
        self.research.assert_not_called()


if __name__ == "__main__":
    unittest.main()
