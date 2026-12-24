"""QA04/QA04B consistency: offline, source-grounded and AI6-isolated."""
import json

import httpx

from app.ai5 import engine
from app.ai6 import verification
from app.ai6.reasoning import synthesize


def source():
    return {
        "id": "WEB-CASE", "type": "PUBLIC_OFFICIAL", "read_status": "READ",
        "url": verification._JAKARTA_CASE_URL,
        "title": "Official Jakarta Timur Pemilu 2024 case report",
        "ai6_verified_pemilu_case": True,
        "excerpt": (
            "Bawaslu Kota Jakarta Timur menerima laporan Saskia Khairunnisa. "
            "Kajian dan klarifikasi dilakukan. Setelah pembahasan Gakkumdu, "
            "kasus Saskia tidak dapat diteruskan ke tahap penyidikan. "
            "Penanganan perkara berdasarkan bukti dan pembahasan resmi. "
        ) * 4,
    }


def reply(body):
    return {"title": "Penanganan Pemilu", "body": body, "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [], "source_ids": ["WEB-CASE"]}


def test_outcome_omission_detected_only_when_official_report_read():
    incorrect = reply("Saskia Khairunnisa diteruskan dalam proses Gakkumdu. [[WEB-CASE]]")
    assert verification.final_case_outcome_gaps(incorrect, [source()]) == ["Saskia"]
    assert verification.final_case_outcome_gaps(
        incorrect, [{**source(), "read_status": "SNIPPET_ONLY"}]) == []
    assert verification.final_case_outcome_gaps(
        incorrect, [{**source(), "url": "https://example.org/irrelevant"}]) == []
    assert verification.final_case_outcome_gaps(
        reply("Saskia tidak dapat diteruskan ke tahap penyidikan. [[WEB-CASE]]"),
        [source()]) == []


def test_batches_cover_all_cited_claims_and_preserve_absolute_indices(monkeypatch):
    calls = []

    class Response:
        status_code = 200

        def json(self):
            index = len(calls) - 1
            return {"raw": {"issues": (
                [{"line_index": 2, "statement": "Incorrect outcome",
                  "reason": "Actual documented case outcome differs"}]
                if index == 1 else [])}}

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json, headers):
            calls.append(json)
            return Response()

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text", lambda data: json.dumps(data["raw"]))
    all_lines = [f"Legal proposition {i}. [[WEB-CASE]]" for i in range(27)]
    ans = reply("\n".join(all_lines))
    result = verification.review(
        ans, [source()], "Explain Bawaslu case outcomes", "fixture-key",
        "fixture-model", "https://example.invalid/v1")
    assert len(calls) == 2
    assert result["status"] == "UNSUPPORTED_CLAIMS"
    assert result["examined_claims"] == 27
    assert result["issues"][0]["line_index"] == 24
    retained = verification.prune_disputed_lines(ans, result)
    assert retained is not None
    assert all_lines[24] not in retained[0]["body"]
    assert all_lines[25] in retained[0]["body"]


def test_more_than_three_batches_fail_closed():
    body = "\n".join(f"Claim {i}. [[WEB-CASE]]" for i in range(67))
    result = verification.review(
        reply(body), [source()], "Explain Bawaslu", "offline",
        "fixture", "https://example.invalid/v1")
    assert result["status"] == "AUDIT_LIMIT_EXCEEDED"
    assert result["total_cited_claims"] == 67


def test_answer_with_unresolved_case_outcome_is_rewritten(monkeypatch):
    bad = reply("Saskia Khairunnisa telah dibahas dalam Gakkumdu. [[WEB-CASE]]")
    fixed = reply(
        "Saskia Khairunnisa tidak dapat diteruskan ke tahap penyidikan. [[WEB-CASE]]"
    )
    replies = [bad, fixed]
    prompts = []

    class Response:
        status_code = 200

        def __init__(self, result):
            self.result = result

        def json(self):
            return {"raw": self.result}

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json, headers):
            prompts.append(json)
            return Response(replies.pop(0))

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text", lambda data: json.dumps(data["raw"]))
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "MODEL_REVIEW_NO_ISSUES", "issues": []})
    cfg = {"question": "Jelaskan kasus Saskia Bawaslu dan hasil akhirnya.",
           "today": "2026-12-24", "mode": "GENERAL_RESEARCH",
           "action_mode": "OPERATIONAL", "source_mode": "WEB_ONLY",
           "recent": False, "source_support_audit_required": True}
    result, status = synthesize(
        cfg, [source()], "READ_SOURCES_AVAILABLE", {}, "test-key",
        "test-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "tidak dapat diteruskan" in result["body"]
    assert len(prompts) == 2
    assert cfg["source_verification"]["correction_attempted"] is True
