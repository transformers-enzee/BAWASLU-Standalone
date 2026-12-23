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


# Regression: an English question about the country of Indonesia is not a
# request to answer in the Indonesian language (AI6 QA Test 5).
COUNTRY_QUESTION = (
    "Compare the challenges of monitoring election-related social media "
    "activities in Indonesia, Malaysia, and Hong Kong. Explain the "
    "differences, risks, and practical recommendations for Bawaslu."
)


def test_geographical_indonesia_does_not_force_indonesian_language():
    assert preferred_language(COUNTRY_QUESTION) == "English"
    assert preferred_language("Explain election oversight in Indonesia.") == "English"
    assert preferred_language("Explain the process in Indonesian.") == "Indonesian"
    assert preferred_language("Write the answer in Bahasa Indonesia.") == "Indonesian"
    assert preferred_language("Terangkan perkara ini dalam bahasa Melayu.") == "Malay"
    assert preferred_language("Bagaimanakah AI boleh membantu pengawasan pilihan raya?") == "Malay"


def test_comparative_english_question_retries_indonesian_model_drift(monkeypatch):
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
    cfg = {"question": COUNTRY_QUESTION, "mode": "GENERAL_RESEARCH",
           "action_mode": "OPERATIONAL", "source_mode": "WEB_ONLY",
           "today": "2026-12-23", "recent": False}
    answer, status = synthesize(cfg, [], "READ_SOURCES_AVAILABLE", {},
                                "synthetic-key", "synthetic-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "should record" in answer["body"]
    assert len(posted) == 2
    assert json.loads(posted[0]["input"][1]["content"])["response_language_required"] == "English"
