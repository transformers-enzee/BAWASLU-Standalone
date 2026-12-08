import json
import unittest
from unittest.mock import Mock, patch

from app.anonymous_research_assessment import build_request, parse_response, preview, run_paid


COUNTS = {"voter_education": 80, "bawaslu_public_information": 40}


def response(data):
    return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(data)}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 10}}


class AnonymousResearchTests(unittest.TestCase):
    def test_preview_is_offline(self):
        with patch("app.anonymous_research_assessment._send") as sender:
            self.assertEqual(preview(COUNTS)["provider_requests"], 0)
            sender.assert_not_called()

    def test_rejects_identifiable_and_small_cells(self):
        for counts in ({"post_id": 100}, {"profile": 100}, {"voter_education": 1},
                       {"voter_education": 100, "other": True}, {"other": 99},
                       {"other": "100"}, {"other": {"id": 100}}):
            with self.subTest(counts=counts), self.assertRaises(ValueError):
                build_request(counts, "gpt-4o-mini")

    def test_request_only_contains_coarse_proportions(self):
        request = build_request(COUNTS, "gpt-4o-mini")
        data = json.loads(request["messages"][1]["content"])
        self.assertEqual(data, {"rounded_topic_percentages": {"voter_education": 67, "bawaslu_public_information": 33}})

    def test_paid_opt_in_is_required(self):
        sender = Mock()
        for args in ({}, {"confirm": True}, {"anonymous_research": True}):
            with self.assertRaises(PermissionError):
                run_paid(COUNTS, sender=sender, **args)
        sender.assert_not_called()

    def test_one_provider_call_and_whole_aggregate_result(self):
        result = {"overall_relevance": "BOTH", "topic_mix": "CLEAR"}
        sender = Mock(return_value=response(result))
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-only"}):
            out = run_paid(COUNTS, confirm=True, anonymous_research=True, sender=sender)
        sender.assert_called_once()
        self.assertEqual(out["result"], result)
        self.assertEqual(out["provider_requests"], 1)

    def test_extra_fields_and_invalid_labels_rejected(self):
        for data in ({"overall_relevance": "BOTH", "topic_mix": "CLEAR", "post_id": 3},
                     {"overall_relevance": "SUSPICIOUS", "topic_mix": "CLEAR"},
                     {"overall_relevance": "BOTH", "topic_mix": "CLEAR", "recommendation": "review"}):
            with self.assertRaises(ValueError):
                parse_response(response(data))

    def test_refusal_and_truncation_are_not_results(self):
        for choice in ({"finish_reason": "length", "message": {"content": "{}"}},
                       {"finish_reason": "stop", "message": {"refusal": "unavailable"}}):
            with self.assertRaises(ValueError):
                parse_response({"choices": [choice]})
