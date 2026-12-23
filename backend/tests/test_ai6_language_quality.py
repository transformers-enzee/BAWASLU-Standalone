"""AI-6 keeps user-question language, and corrects obvious model drift offline."""
import json

import httpx

from app.ai5 import engine
from app.ai6.language import preferred_language, strongly_mismatched
from app.ai6.reasoning import synthesize

EN_QUESTION = "If citizens report suspected vote-buying but provide limited evidence, how should BAWASLU handle the report?"
ID_QUESTION = "Bagaimana sebaiknya BAWASLU menangani laporan dugaan politik uang dengan bukti terbatas?"
ID_BODY = ("BAWASLU sebaiknya tidak menolak informasi hanya karena pelapor "
           "belum memiliki foto atau bukti lengkap. Laporan tersebut harus "
           "dicatat agar petugas dapat memeriksa informasi yang diberikan, "
           "menilai dugaan, dan melakukan langkah penanganan dengan benar. "
           "Semua keputusan memerlukan bukti yang dapat diverifikasi.")
EN_BODY = ("BAWASLU should record the citizens' information and assess the "
           "available evidence before treating it as a formal report. "
           "Officers can verify the alleged incident, preserve the "
           "information supplied by witnesses, and explain the next steps. "
           "The lack of a photograph does not automatically invalidate "
           "a lead, and a finding requires independent review.")


def response(body):
    return {"title": "Handling reports", "body": body, "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [], "source_ids": ["WEB-FIX-1"]}


def test_question_language_selection():
    assert preferred_language(EN_QUESTION) == "English"
    assert preferred_language(ID_QUESTION) == "Indonesian"
    assert preferred_language("Please translate the answer into Indonesian.") == "Indonesian"
    assert preferred_language("Tolong terjemahkan jawaban ke bahasa Inggris.") == "English"
    assert strongly_mismatched(response(ID_BODY), "English")
    assert strongly_mismatched(response(EN_BODY), "Indonesian")
    assert not strongly_mismatched(response(EN_BODY), "English")
    assert not strongly_mismatched(response(ID_BODY), "Indonesian")
    assert not strongly_mismatched(response("BAWASLU reported a case."), "English")


def test_wrong_language_draft_gets_one_grounded_correction(monkeypatch):
    posted = []
    outputs = [response(ID_BODY), response(EN_BODY)]

    class FakeResponse:
        status_code = 200

        def __init__(self, raw):
            self.raw = raw

        def json(self):
            return {"raw": self.raw}

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json, headers):
            posted.append(json)
            return FakeResponse(outputs.pop(0))

    monkeypatch.setattr(httpx, "Client", FakeClient)
    monkeypatch.setattr(engine, "_text", lambda payload: json.dumps(payload["raw"]))
    cfg = {"question": EN_QUESTION, "mode": "GENERAL_RESEARCH",
           "action_mode": "OPERATIONAL", "source_mode": "WEB_ONLY",
           "today": "2026-12-23", "recent": False}
    sources = [{"id": "WEB-FIX-1", "type": "PUBLIC_REPORT",
                "read_status": "READ", "title": "Official source",
                "url": "https://example.org/evidence", "excerpt": "Public example."}]
    answer, status = synthesize(cfg, sources, "READ_SOURCES_AVAILABLE", {},
                                "synthetic-key", "synthetic-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "should record the citizens" in answer["body"]
    assert len(posted) == 2
    first_context = json.loads(posted[0]["input"][1]["content"])
    correction_context = json.loads(posted[1]["input"][1]["content"])
    assert first_context["response_language_required"] == "English"
    assert "English" in posted[0]["input"][0]["content"]
    assert correction_context["previous_draft_wrong_language"]["body"] == ID_BODY
    assert "Preserve verifiable claims" in correction_context["correction_instruction"]
    assert all(p["store"] is False for p in posted)


def test_correct_language_requires_no_second_call(monkeypatch):
    calls = []

    class FakeResponse:
        status_code = 200
        def json(self):
            return {"raw": response(EN_BODY)}

    class FakeClient:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, url, json, headers):
            calls.append(url)
            return FakeResponse()

    monkeypatch.setattr(httpx, "Client", FakeClient)
    monkeypatch.setattr(engine, "_text", lambda payload: json.dumps(payload["raw"]))
    cfg = {"question": EN_QUESTION, "mode": "GENERAL_RESEARCH",
           "action_mode": "OPERATIONAL", "source_mode": "WEB_ONLY",
           "today": "2026-12-23", "recent": False}
    answer, status = synthesize(cfg, [], "READ_SOURCES_AVAILABLE", {},
                                "synthetic-key", "synthetic-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert answer["body"]
    assert len(calls) == 1
