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
            return {"raw": {"issues": [{"line_index": 0,
                                       "statement": "Bawaslu convicts people",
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
    assert data["cited_answer_lines"][0]["line_index"] == 0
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
                    "issues": [{"line_index": 0,
                                "statement": "Bawaslu independently convicts suspects",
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


def test_unverified_answer_is_not_exposed_and_turn_can_continue(monkeypatch):
    bad = answer("Bawaslu independently convicts suspects. [[WEB-YES]]")
    fake_client(monkeypatch, [bad, bad])
    monkeypatch.setattr(verification, "review", lambda *a: {
        "status": "UNSUPPORTED_CLAIMS", "issues": [
            {"line_index": 0, "statement": "Bawaslu independently convicts suspects",
             "reason": "Not in cited passage"}]})
    options = cfg()
    result, status = synthesize(options, [page()], "READ_SOURCES_AVAILABLE", {},
                                "fixture-key", "fixture-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "independently convicts" not in result["body"]
    assert result["source_ids"] == []
    assert options["source_verification"]["status"] == "EVIDENCE_LIMITED"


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



def test_precise_second_audit_removes_only_unsupported_cited_line(monkeypatch):
    disputed = "Bawaslu independently convicts people. [[WEB-YES]]"
    supported = ("For public information monitoring, Bawaslu receives reports "
                 "of alleged election violations and officers can review "
                 "their supporting evidence before any official decision. "
                 "[[WEB-YES]]")
    mixed = answer(disputed + "\n" + supported)
    fake_client(monkeypatch, [mixed, mixed])
    reviews = []
    def reviewer(*args):
        reviews.append(args[0]["body"])
        if len(reviews) == 3:
            return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
        return {"status": "UNSUPPORTED_CLAIMS", "issues": [{
            "line_index": 0, "statement": disputed,
            "reason": "The source does not support convictions"}],
            "total_cited_claims": 2}
    monkeypatch.setattr(verification, "review", reviewer)
    options = cfg()
    response, status = synthesize(options, [page()],
                                  "READ_SOURCES_AVAILABLE", {}, "offline-key",
                                  "offline-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "independently convicts" not in response["body"]
    assert supported in response["body"]
    assert response["source_ids"] == ["WEB-YES"]
    assert options["source_verification"]["status"] == "PARTIAL_SOURCED_ANSWER"
    assert options["source_verification"]["removed_cited_sections"] == 1
    assert options["source_verification"]["post_prune_review"] == "MODEL_REVIEW_NO_ISSUES"
    assert len(reviews) == 3
    assert "**Source note:**" in response["body"]
    assert "1 unsupported cited section(s)" not in response["body"]


def test_review_rejects_unlocatable_issue_index(monkeypatch):
    class Response:
        status_code = 200
        def json(self):
            return {"raw": {"issues": [{
                "line_index": 999, "statement": "Something unsupported",
                "reason": "Incorrect"}]}}

    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def post(self, *args, **kwargs): return Response()

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text", lambda payload: json.dumps(payload["raw"]))
    outcome = verification.review(
        answer("Unverified statement. [[WEB-YES]]"), [page()],
        "Explain Bawaslu", "offline-key", "offline-model",
        "https://example.invalid/v1")
    assert outcome["status"] == "AUDIT_UNAVAILABLE"


def test_claim_aligned_audit_reads_relevant_late_passage():
    row = {**page(), "excerpt": (
        "Introduction to public monitoring. " + ("Other background. " * 300)
        + "Election officers receive reports and verify evidence before decisions.")}
    selected = verification.claim_aligned_excerpt(
        row, ["Election officers receive reports and verify evidence. [[WEB-YES]]"])
    assert "verify evidence" in selected
    assert len(selected) <= 3300



def test_qa3_recovery_repairs_gaps_without_losing_technical_depth(monkeypatch):
    disputed = ("Bawaslu deployed a system with confirmed 99% accuracy. "
                "[[WEB-YES]]")
    explanation = (
        "The system should produce a reason for review, such as repeated "
        "wording, a fabricated voting-date claim, or unusual posting "
        "patterns. Human officers would check context before drawing "
        "any legal conclusion."
    )
    body = (
        "AI could support early warning and review. [[WEB-YES]]\n\n"
        "### 1. Finding potentially relevant content\n\n"
        "Bawaslu may examine alleged violations and reports. [[WEB-YES]]\n\n"
        "### 2. Detecting possible risk patterns\n\n"
        + disputed + "\n\n" + explanation + "\n\n"
        "### 3. Managing evidence\n\n"
        "An officer should preserve links and supporting records."
    )
    fake_client(monkeypatch, [answer(body), answer(body)])
    reviews = []

    def reviewer(candidate, *args):
        reviews.append(candidate["body"])
        if len(reviews) == 3:
            return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
        return {"status": "UNSUPPORTED_CLAIMS", "issues": [{
            "line_index": 2, "statement": disputed,
            "reason": "No verified source demonstrates that accuracy."
        }]}

    monkeypatch.setattr(verification, "review", reviewer)
    options = cfg()
    options["question"] = (
        "Can you explain further how artificial intelligence can improve "
        "detection of election violations on social media?")
    result, status = synthesize(options, [page()], "READ_SOURCES_AVAILABLE",
                                {}, "offline-key", "offline-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "99%" not in result["body"]
    assert "### 2. Detecting possible risk patterns\n\n" + explanation in result["body"]
    assert "\n\n\n" not in result["body"]
    assert "### 3. Managing evidence" in result["body"]
    assert "[[WEB-YES]]" in result["body"]
    assert len(reviews) == 3
    assert options["source_verification"]["status"] == "PARTIAL_SOURCED_ANSWER"
    assert "1 unsupported cited section(s)" not in result["body"]


def test_post_prune_audit_failure_exposes_only_safe_limited_reply(monkeypatch):
    disputed = "Bawaslu independently convicts offenders. [[WEB-YES]]"
    safe = ("Bawaslu receives reports and officers can examine allegations. "
            "[[WEB-YES]]")
    fake_client(monkeypatch, [answer(disputed + "\n\n" + safe)] * 2)
    reviews = []

    def reviewer(candidate, *args):
        reviews.append(candidate["body"])
        if len(reviews) == 3:
            return {"status": "AUDIT_UNAVAILABLE", "issues": []}
        return {"status": "UNSUPPORTED_CLAIMS", "issues": [
            {"line_index": 0, "statement": disputed,
             "reason": "The cited document does not establish convictions."}]}

    monkeypatch.setattr(verification, "review", reviewer)
    options = cfg()
    result, status = synthesize(options, [page()], "READ_SOURCES_AVAILABLE",
                                {}, "offline-key", "offline-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "independently convicts" not in result["body"]
    assert result["source_ids"] == []
    assert options["source_verification"]["status"] == "EVIDENCE_LIMITED"
    assert len(reviews) == 3


def test_qa03_integrated_pruned_example_marks_partial_without_inventing(monkeypatch):
    unsupported = "2. Bawaslu automatically convicts a suspect. [[WEB-YES]]"
    body = (
        "### Practical example: hypothetical election report\n\n"
        "1. Bawaslu receives a report of an alleged violation. [[WEB-YES]]\n"
        + unsupported + "\n"
        "3. Bawaslu examines the reported allegation. [[WEB-YES]]"
    )
    fake_client(monkeypatch, [answer(body), answer(body)])
    reviews = []

    def reviewer(candidate, *args):
        reviews.append(candidate["body"])
        if len(reviews) == 3:
            return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
        return {
            "status": "UNSUPPORTED_CLAIMS",
            "issues": [{
                "line_index": 1,
                "statement": unsupported,
                "reason": "The public source does not support criminal conviction."
            }]
        }

    monkeypatch.setattr(verification, "review", reviewer)
    options = cfg()
    options["question"] = (
        "How does Bawaslu handle an alleged election violation "
        "from the initial report until the final decision? "
        "Include a practical example."
    )
    result, status = synthesize(
        options, [page()], "READ_SOURCES_AVAILABLE", {},
        "offline-key", "offline-model", "https://example.invalid/v1"
    )
    assert status == "COMPLETE"
    assert "automatically convicts" not in result["body"]
    assert "**Illustration limitation:**" in result["body"]
    assert "1. Bawaslu receives" in result["body"]
    assert "2. Bawaslu examines" in result["body"]
    assert result["body"].count("[[WEB-YES]]") == 2
    assert result["source_ids"] == ["WEB-YES"]
    assert options["source_verification"]["status"] == "PARTIAL_SOURCED_ANSWER"
    assert len(reviews) == 3
