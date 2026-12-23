"""AI6 legal QA02: useful answers only from READ official duties passages."""
import json

import httpx

from app.ai5 import engine
from app.ai6 import legal, verification
from app.ai6.reasoning import synthesize

Q2 = "What are the main responsibilities of Bawaslu under Indonesian election laws?"


def page(read_status="READ", kind="PUBLIC_OFFICIAL", excerpt=None):
    return {
        "id": "WEB-DUTIES-01",
        "url": "https://bawaslu.go.id/id/profil/tugas-wewenang-dan-kewajiban",
        "type": kind, "read_status": read_status,
        "title": "Tugas, Wewenang, dan Kewajiban Bawaslu",
        "excerpt": excerpt or (
            "Bawaslu bertugas: menyusun standar tata laksana pengawasan "
            "Penyelenggaraan Pemilu untuk pengawas Pemilu di setiap tingkatan. "
            "Bawaslu melakukan pencegahan dan penindakan terhadap pelanggaran "
            "Pemilu dan sengketa proses Pemilu. Bawaslu mengawasi pelaksanaan "
            "tahapan Penyelenggaraan Pemilu. "
            "Bawaslu berwenang menerima dan menindaklanjuti laporan berkaitan "
            "dengan dugaan pelanggaran Pemilu. "
            "Bawaslu berkewajiban bersikap adil dalam menjalankan tugas dan "
            "wewenangnya.")
    }


def config():
    return {"question": Q2, "today": "2026-12-23",
            "mode": "GENERAL_RESEARCH", "action_mode": "OPERATIONAL",
            "source_mode": "WEB_ONLY", "recent": False,
            "source_support_audit_required": True}


def fake_client(monkeypatch, responses):
    sent = []

    class Response:
        status_code = 200
        def __init__(self, raw):
            self.raw = raw
        def json(self):
            return {"raw": self.raw}

    class Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, url, json, headers):
            sent.append(json)
            return Response(responses.pop(0))

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text",
                        lambda payload: json.dumps(payload["raw"]))
    return sent


def raw(body):
    return {"title": "Bawaslu overview", "body": body, "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [], "source_ids": ["WEB-DUTIES-01"]}


def test_source_bounded_official_legal_answer_when_both_drafts_fail(monkeypatch):
    unverified = raw(
        "Bawaslu may imprison every election offender directly. [[WEB-DUTIES-01]]")
    posts = fake_client(monkeypatch, [unverified, unverified])
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "UNSUPPORTED_CLAIMS",
        "issues": [{"line_index": 0, "statement": "imprison every offender",
                    "reason": "This is not in the READ source"}]})
    cfg = config()
    answer, state = synthesize(
        cfg, [page()], "READ_SOURCES_AVAILABLE", {}, "fixture-key",
        "fixture-model", "https://example.invalid/v1")
    assert state == "COMPLETE"
    assert "Set standards for election supervision" in answer["body"]
    assert "Prevent and address alleged election violations" in answer["body"]
    assert "Monitor election preparation" in answer["body"]
    assert "[[WEB-DUTIES-01]]" in answer["body"]
    assert "imprison" not in answer["body"]
    assert answer["source_ids"] == ["WEB-DUTIES-01"]
    assert cfg["source_verification"]["status"] == "SOURCE_BOUNDED_OFFICIAL_OVERVIEW"
    assert cfg["source_verification"]["independently_model_verified"] is False
    assert len(posts) == 2


def test_source_bounded_overview_contains_only_categories_in_read_text():
    overview = legal.read_source_outline(
        Q2, [page(excerpt=(
            "Bawaslu bertugas menyusun standar tata laksana pengawasan "
            "dan melakukan pencegahan dan penindakan terhadap pelanggaran Pemilu."
        ))], "English")
    assert overview
    assert "Set standards" in overview["body"]
    assert "Prevent and address" in overview["body"]
    assert "politics activity" not in overview["body"]
    assert "Article 93" not in overview["body"]
    assert overview["source_ids"] == ["WEB-DUTIES-01"]


def test_unread_third_party_or_unrelated_page_cannot_authorize_duty_answer():
    for wrong in (page(read_status="SNIPPET_ONLY"),
                  page(kind="PUBLIC_REPORT"),
                  {**page(), "url": "https://example.net/duties"}):
        assert legal.read_source_outline(Q2, [wrong], "English") is None
    short = page(excerpt="Pasal 93 mengatur tugas Bawaslu.")
    assert legal.has_official_duties([short]) is False
    assert legal.read_source_outline(Q2, [short], "English") is None
    assert legal.read_source_outline("How does quantum computing work?",
                                    [page()], "English") is None
    assert legal.read_source_outline(Q2, [page()], "Indonesian") is None


def test_full_official_duties_context_preserves_late_obligations():
    full = page(excerpt=(
        "Bawaslu bertugas menyusun standar tata laksana pengawasan. "
        + ("Other official explanatory text. " * 210)
        + " Bawaslu berwenang menerima dan menindaklanjuti laporan dugaan "
          "pelanggaran Pemilu. "
        + ("Other official explanatory text. " * 150)
        + " Bawaslu berkewajiban bersikap adil dalam menjalankan tugas "
          "dan wewenangnya."
    ))
    packet = [{"id": "WEB-DUTIES-01", "eligible": True, "excerpt": "intro"}]
    enhanced = legal.enrich_model_packet({"question": Q2}, [full], packet)
    assert "Bawaslu bertugas" in enhanced[0]["excerpt"]
    assert "Bawaslu berwenang" in enhanced[0]["excerpt"]
    assert "Bawaslu berkewajiban" in enhanced[0]["excerpt"]
    assert enhanced[0]["eligible"] is True
    assert packet[0]["excerpt"] == "intro"



def test_q2_recovery_explains_legal_duties_rather_than_only_listing_them():
    overview = legal.read_source_outline(Q2, [page()], "English")
    assert overview is not None
    body = overview["body"]
    assert "### Supervision and prevention" in body
    assert "### Reports, disputes and referrals" in body
    assert "### Institutional accountability" in body
    assert "A shared standard helps supervisors" in body
    assert "Reports provide leads for supervisory examination" in body
    assert "Fair treatment and clear supervisory records" in body
    assert "Illustrative example (not a reported case)" in body
    assert "Legal-scope note" in body
    assert body.count("[[WEB-DUTIES-01]]") >= 4
    assert len(body) >= 1700
    assert "Article 93 requires" not in body
    assert "independently convicts" not in body


def test_q2_recovery_only_explains_duties_present_in_readable_evidence():
    partial = page(excerpt=(
        "Bawaslu bertugas menyusun standar tata laksana pengawasan "
        "dan melakukan pencegahan dan penindakan terhadap pelanggaran Pemilu."
    ))
    overview = legal.read_source_outline(Q2, [partial], "English")
    assert overview is not None
    body = overview["body"]
    assert "Set standards for election supervision" in body
    assert "Prevent and address alleged election violations" in body
    assert "Handle election-process disputes" not in body
    assert "Monitor neutrality requirements" not in body
    assert "Refer suspected ethics violations" not in body
    assert "### Reports, disputes and referrals" not in body
    assert "### Institutional accountability" not in body
    assert overview["source_ids"] == ["WEB-DUTIES-01"]
