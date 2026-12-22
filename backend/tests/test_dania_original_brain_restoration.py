"""Contract QA: actual DANIA generation request after historical prompt restoration.

Offline, synthetic inputs. Never contacts OpenAI, WWW, SmartRadar or KD.
"""
import json
import pytest
from app.dania import engine


@pytest.mark.parametrize("question", [
    "Explain BAWASLU's election oversight responsibilities.",
    "What are the important challenges facing election supervisors?",
    "Compare Indonesian and Malaysian election supervision.",
    "Analyse the reported voter turnout for 2024.",
])
def test_general_generation_uses_original_brain_without_forced_statistics(monkeypatch, question):
    captured = []
    answer = {
        "body": "A direct evidence-aware response to the user's question.",
        "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "source_ids": [],
        "open_questions": [],
        "follow_up_suggestions": [],
        "title": "",
    }

    class Response:
        status_code = 200
        def json(self):
            return {
                "status": "completed",
                "output": [{"type": "message", "content": [
                    {"type": "output_text", "text": json.dumps(answer)}
                ]}],
            }

    class Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, url, json, headers):
            captured.append(json)
            assert url.endswith("/responses")
            return Response()

    monkeypatch.setattr(engine.httpx, "Client", Client)
    monkeypatch.setattr(engine.budget, "request_remaining", lambda *args, **kwargs: 80)
    monkeypatch.setattr(engine.budget, "remaining", lambda *args, **kwargs: 80)
    cfg = {
        "question": question,
        "response_language": "English",
        "today": "2026-12-22",
        "mode": "GENERAL_RESEARCH",
        "action_mode": "MANAGEMENT",
        "source_mode": "WEB_ONLY",
    }
    result, status = engine.generate(
        cfg, [], [], "NOT_NEEDED", {}, "synthetic-only", "gpt-test", "https://api.example.test/v1"
    )
    assert status == "COMPLETE"
    assert result == answer
    assert len(captured) == 1
    payload = captured[0]
    assert payload["input"][0]["role"] == "system"
    prompt = payload["input"][0]["content"]
    assert prompt.startswith(engine.SYSTEM)
    assert engine.SYSTEM.startswith("You are DANIA AI:")
    assert "For this statistical question" not in prompt
    assert "Automatically supply one or two charts" not in prompt
    schema = payload["text"]["format"]["schema"]["properties"]
    assert "charts" not in schema
    user_data = json.loads(payload["input"][1]["content"])
    assert user_data["user_request"] == question
    assert user_data["source_mode"] == "WEB_ONLY"
