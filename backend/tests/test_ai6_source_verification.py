"""AI6 Stage B source audit and controlled correction, no real model calls."""
import json

import httpx

from app.ai5 import engine
from app.ai6 import verification
from app.ai6.reasoning import synthesize


def page(sid="WEB-YES"):
    return {"id": sid, "type": "PUBLIC_OFFICIAL", "read_status": "READ",
            "title": "Official Bawaslu reference",
            "url": "https://bawaslu.go.id/example",
            "excerpt": ("Bawaslu supervises election stages and receives reports "
                        "of alleged election violations. The source does not "
                        "say that Bawaslu makes criminal convictions.")}


def answer(body):
    return {"title": "Election supervision", "body": body, "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [], "source_ids": ["WEB-YES"]}


def cfg():
    return {"question": "Explain Bawaslu election supervision and its powers.",
            "today": "2026-12-23", "mode": "GENERAL_RESEARCH",
            "action_mode": "OPERATIONAL", "source_mode": "WEB_ONLY",
            "recent": False, "source_support_audit_required": True}


def fake_client(monkeypatch, answers):
    posts = []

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
            posts.append(json)
            return Response(answers.pop(0))

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text", lambda payload: json.dumps(payload["raw"]))
    return posts


def test_source_audit_uses_actual_excerpt_not_url_only(monkeypatch):
    captured = {}

    class Response:
        status_code = 200

        def json(self):
            return {"raw": {"issues": [{"statement": "Bawaslu convicts people",
                                       "reason": "The read excerpt only says reports."}]}}

    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def post(self, url, json, headers):
            captured["payload"] = json
            return Response()

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text", lambda payload: json.dumps(payload["raw"]))
    result = verification.review(
        answer("Bawaslu convicts people. [[WEB-YES]]"), [page()],
        "Explain Bawaslu powers", "fixture-key", "fixture-model",
        "https://example.invalid/v1")
    assert result["status"] == "UNSUPPORTED_CLAIMS"
    data = json.loads(captured["payload"]["input"][1]["content"])
    assert "Bawaslu supervises election stages" in data["source_passages"][0]["read_excerpt"]
    assert data["source_passages"][0]["id"] == "WEB-YES"
    assert "https://bawaslu.go.id" not in json.dumps(data)


def test_uncited_and_unread_answers_not_marked_verified():
    uncited = verification.review(answer("A statement without sources."),
                                  [page()], "Explain powers", "fixture-key",
                                  "fixture-model", "https://example.invalid/v1")
    assert uncited["status"] == "NO_CITED_CLAIMS"
    unread = verification.review(
        answer("Statement. [[WEB-YES]]"),
        [{**page(), "read_status": "SNIPPET_ONLY"}],
        "Explain powers", "fixture-key", "fixture-model",
        "https://example.invalid/v1")
    assert unread["status"] == "NO_READABLE_CITED_SOURCE"


def test_unsupported_claim_gets_one_grounded_rewrite(monkeypatch):
    bad = answer("Bawaslu independently convicts suspects. [[WEB-YES]]")
    corrected = answer("Bawaslu receives reports about alleged violations. [[WEB-YES]]")
    posts = fake_client(monkeypatch, [bad, corrected])
    calls = []

    def reviewer(ans, sources, question, key, model, base):
        calls.append(ans["body"])
        if len(calls) == 1:
            return {"status": "UNSUPPORTED_CLAIMS",
                    "issues": [{"statement": "Bawaslu independently convicts suspects",
                                "reason": "Not supported by cited passage."}]}
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}

    monkeypatch.setattr(verification, "review", reviewer)
    options = cfg()
    result, status = synthesize(options, [page()], "READ_SOURCES_AVAILABLE", {},
                                "fixture-key", "fixture-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "receives reports" in result["body"]
    assert len(posts) == 2 and len(calls) == 2
    assert options["source_verification"]["correction_attempted"] is True
    correction = json.loads(posts[1]["input"][1]["content"])
    assert correction["independent_source_audit"]["issues"]
    assert "source" in correction["correction_instruction"].lower()


def test_unsupported_claim_is_not_returned_if_rewrite_still_fails(monkeypatch):
    bad = answer("Bawaslu independently convicts suspects. [[WEB-YES]]")
    fake_client(monkeypatch, [bad, bad])
    monkeypatch.setattr(verification, "review", lambda *a: {
        "status": "UNSUPPORTED_CLAIMS", "issues": [
            {"statement": "Bawaslu independently convicts suspects",
             "reason": "Not in cited passage"}]})
    result, status = synthesize(cfg(), [page()], "READ_SOURCES_AVAILABLE", {},
                                "fixture-key", "fixture-model",
                                "https://example.invalid/v1")
    assert result is None
    assert status == "MODEL_SOURCE_SUPPORT_UNVERIFIED"


def test_audit_unavailable_is_not_mislabeled_as_verified(monkeypatch):
    posts = fake_client(monkeypatch, [
        answer("Bawaslu receives reports. [[WEB-YES]]")])
    monkeypatch.setattr(verification, "review", lambda *a: {
        "status": "AUDIT_UNAVAILABLE", "issues": []})
    options = cfg()
    result, status = synthesize(options, [page()], "READ_SOURCES_AVAILABLE", {},
                                "fixture-key", "fixture-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE" and result["body"]
    assert options["source_verification"]["status"] == "AUDIT_UNAVAILABLE"
    assert len(posts) == 1
