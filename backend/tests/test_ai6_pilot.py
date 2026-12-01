"""Public pilot contract and evidence boundaries: standard library only."""
import unittest
from unittest.mock import Mock
from app.ai6.pilot import list_prompts, select_prompt
from app.ai6.orchestrator import respond


class PilotTests(unittest.TestCase):
    def test_only_server_approved_questions(self):
        for p in list_prompts():
            self.assertEqual(select_prompt({"prompt_id": p["id"]}), p["question"])

    def test_client_cannot_supply_question_clearance_or_history(self):
        for bad in (None, {}, {"prompt_id": "unknown"}, {"prompt_id": []},
                    {"prompt_id": "general", "question": "private"},
                    {"prompt_id": "general", "public_clearance": "PUBLIC"},
                    {"prompt_id": "general", "history": []}):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    select_prompt(bad)

    def test_blocked_public_query_never_reaches_synthesis(self):
        researcher = Mock(return_value={"status": "PUBLIC_QUERY_BLOCKED", "sources": []})
        synthesis = Mock()
        out = respond("Explain oversight", as_of="2026-12-01", key="fixture",
                      model="fixture", base="https://example.invalid",
                      public_clearance="PUBLIC", researcher=researcher, synthesizer=synthesis)
        self.assertEqual(out["synthesis_status"], "PUBLIC_QUERY_BLOCKED")
        synthesis.assert_not_called()

    def test_source_metadata_only_and_bounded(self):
        rows = [{"id": "WEB-" + str(i), "type": "PUBLIC_REPORT", "read_status": "READ",
                 "excerpt": "Readable source", "title": "Test", "url": "https://example.org"}
                for i in range(40)]
        rows.append(dict(rows[0]))
        synthesis = Mock(return_value=({"body": "fixture"}, "COMPLETE"))
        out = respond("Explain oversight", as_of="2026-12-01", key="fixture",
                      model="fixture", base="https://example.invalid",
                      public_clearance="PUBLIC", researcher=Mock(return_value={
                          "status": "READ_SOURCES_AVAILABLE", "sources": rows}),
                      synthesizer=synthesis)
        self.assertEqual(len(out["sources"]), 34)
        self.assertEqual(len({r["id"] for r in out["sources"]}), 34)
        self.assertNotIn("excerpt", out["sources"][0])
        self.assertEqual(len(synthesis.call_args.args[1]), 34)
        self.assertFalse(out["actions_executed"])


if __name__ == "__main__":
    unittest.main()
