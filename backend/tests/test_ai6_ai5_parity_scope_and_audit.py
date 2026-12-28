"""AI6 reproduces AI5 answer-completeness behavior without modifying AI5.

Regression for the real extra-verifier divergences: 850-character source-ID
truncation, silently omitted cited sources, and missing AI5 completeness
revision. All fixtures are offline and all verified claims remain audited.
"""
import json

import httpx
import pytest

from app.ai5 import engine
from app.ai6 import ai5_replica, verification


def official(index=1):
    return {
        "id": f"WEB-OFFICIAL-{index:02d}",
        "type": "PUBLIC_OFFICIAL",
        "read_status": "READ",
        "url": f"https://www.bawaslu.go.id/official/{index}",
        "title": f"Official report {index}",
        "excerpt": (
            "Bawaslu documents its supervision and election reports, "
            "while human officers verify potential violations. "
            f"Report number {index} describes a particular field activity. "
        ) * 12,
    }


def response(body, ids=None):
    return {
        "title": "Election supervision",
        "body": body,
        "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [],
        "source_ids": ids or ["WEB-OFFICIAL-01"],
    }


def config():
    return {
        "question": ("How does Bawaslu monitor violations and how can "
                     "its supervision be improved? Give real examples."),
        "today": "2026-12-28",
        "mode": "GENERAL_RESEARCH", "action_mode": "OPERATIONAL",
        "source_mode": "WEB_ONLY", "recent": False,
        "source_support_audit_required": True,
        "ai6_ai5_scope_review": True,
        "research_dimensions": [
            {"name": "monitoring"},
            {"name": "real-world examples"},
            {"name": "improvement proposals"},
        ],
    }


def audit_stub(monkeypatch, *, fail_index=None):
    """Simulate exact READ-source batches sent to a provider."""
    received = []

    class Response:
        status_code = 200

        def __init__(self, issues):
            self.issues = issues

        def json(self):
            return {"issues": self.issues}

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json, headers):
            data = __import__("json").loads(json["input"][1]["content"])
            ids = [s["id"] for s in data["source_passages"]]
            lines = data["cited_answer_lines"]
            received.append((ids, lines))
            issues = []
            if fail_index is not None:
                for i, line in enumerate(lines):
                    if f"WEB-OFFICIAL-{fail_index:02d}" in line["line"]:
                        issues.append({
                            "line_index": i,
                            "statement": "Not confirmed by cited report",
                            "reason": "The cited passage does not support "
                                      "this material claim.",
                        })
            return Response(issues)

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text",
                        lambda raw: __import__("json").dumps(raw["issues"]
                                                             and {"issues": raw["issues"]}
                                                             or {"issues": []}))
    return received


def test_long_cited_paragraph_keeps_trailing_id_and_source_support(monkeypatch):
    received = audit_stub(monkeypatch)
    paragraph = ("Bawaslu publishes official oversight records and "
                 "documents field supervision activities. " * 20)
    assert len(paragraph) > 850
    body = paragraph + "[[WEB-OFFICIAL-01]]"
    assert verification.claims_to_check(response(body)) == [body]
    result = verification.review(
        response(body), [official()], "How does Bawaslu supervise?",
        "key", "model", "https://fixture.invalid")
    assert result["status"] == "MODEL_REVIEW_NO_ISSUES"
    assert received[0][0] == ["WEB-OFFICIAL-01"]
    assert received[0][1][0]["line"].endswith("[[WEB-OFFICIAL-01]]")


def test_overlong_claim_fails_closed_rather_than_checking_truncated_text(
        monkeypatch):
    received = audit_stub(monkeypatch)
    body = "A long, unsupported assertion. " * 150 + "[[WEB-OFFICIAL-01]]"
    assert len(body) > verification.MAX_CITED_LINE_CHARS
    result = verification.review(
        response(body), [official()], "Is this supported?",
        "key", "model", "https://fixture.invalid")
    assert result["status"] == "AUDIT_LIMIT_EXCEEDED"
    assert result["examined_claims"] == 0
    assert received == []


def test_more_than_twenty_distinct_cited_sources_all_reach_independent_review(
        monkeypatch):
    received = audit_stub(monkeypatch)
    src = [official(i) for i in range(1, 22)]
    answer = response(
        "\n".join(
            f"Report {i} documents a field-supervision activity. "
            f"[[WEB-OFFICIAL-{i:02d}]]"
            for i in range(1, 22)),
        [s["id"] for s in src],
    )
    verdict = verification.review(
        answer, src, "What happened in all field reports?",
        "key", "model", "https://fixture.invalid")
    assert verdict["status"] == "MODEL_REVIEW_NO_ISSUES"
    assert verdict["examined_claims"] == 21
    assert verdict["reviewed_source_batches"] == 2
    assert len(received) == 2
    assert set(received[0][0]) == {s["id"] for s in src[:20]}
    assert received[1][0] == ["WEB-OFFICIAL-21"]


def test_last_source_unsupported_has_global_index_not_silently_dropped(
        monkeypatch):
    received = audit_stub(monkeypatch, fail_index=21)
    src = [official(i) for i in range(1, 22)]
    answer = response(
        "\n".join(
            f"Report {i} documents this supervision activity. "
            f"[[WEB-OFFICIAL-{i:02d}]]"
            for i in range(1, 22)),
        [s["id"] for s in src],
    )
    verdict = verification.review(
        answer, src, "Evaluate the cited reports", "key", "model",
        "https://fixture.invalid")
    assert verdict["status"] == "UNSUPPORTED_CLAIMS"
    assert verdict["issues"][0]["line_index"] == 20
    assert len(received) == 2


def test_ai5_scope_parity_improves_source_verified_multi_part_answer(
        monkeypatch):
    first = response(
        "Bawaslu documents supervision reports. [[WEB-OFFICIAL-01]]")
    improved = response(
        "Bawaslu documents supervision reports. [[WEB-OFFICIAL-01]]\n\n"
        "An actual documented field example in the official report is "
        "supervision activity 1. [[WEB-OFFICIAL-01]]")
    generated = [first, improved]
    prompts = []
    def generate(context, *unused):
        prompts.append(context)
        return generated.pop(0), "COMPLETE"

    monkeypatch.setattr(ai5_replica, "_generate_request", generate)
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "MODEL_REVIEW_NO_ISSUES", "issues": []})
    observations = []
    def scope_review(cfg, candidate, *args):
        observations.append(candidate["body"])
        if "actual documented field example" in candidate["body"]:
            return {"status": "COVERED", "missing_requests": []}
        return {"status": "GAPS_FOUND", "missing_requests": [
            "Provide an actual documented example",
        ]}
    monkeypatch.setattr(engine, "review_scope", scope_review)
    cfg = config()
    value, status = ai5_replica.synthesize(
        cfg, [official()], "READ_SOURCES_AVAILABLE",
        {}, "key", "model", "https://fixture.invalid")
    assert status == "COMPLETE"
    assert len(prompts) == 2
    assert len(observations) == 2
    assert "actual documented field example" in value["body"]
    assert prompts[1]["answer_revision"][
        "unanswered_parts_to_address_or_explicitly_disclose"] == [
            "Provide an actual documented example"]
    assert cfg["source_verification"]["ai5_scope_revision"] == (
        "SUPPORTED_AND_IMPROVED")


def test_verified_original_retained_if_scope_rewrite_loses_evidence(
        monkeypatch):
    first = response(
        "Bawaslu documents its supervision reports. [[WEB-OFFICIAL-01]]")
    bad = response(
        "Bawaslu automatically convicts every person it monitors. "
        "[[WEB-OFFICIAL-01]]")
    candidates = [first, bad]
    monkeypatch.setattr(
        ai5_replica, "_generate_request",
        lambda *args: (candidates.pop(0), "COMPLETE"))
    monkeypatch.setattr(verification, "review",
                        lambda candidate, *args: {
                            "status": ("UNSUPPORTED_CLAIMS" if
                                       "automatically convicts" in candidate["body"]
                                       else "MODEL_REVIEW_NO_ISSUES"),
                            "issues": []})
    monkeypatch.setattr(engine, "review_scope", lambda *args: {
        "status": "GAPS_FOUND",
        "missing_requests": ["Explain supported limitations"],
    })
    cfg = config()
    value, status = ai5_replica.synthesize(
        cfg, [official()], "READ_SOURCES_AVAILABLE",
        {}, "key", "model", "https://fixture.invalid")
    assert status == "COMPLETE"
    assert "automatically convicts" not in str(value)
    assert "documents its supervision" in value["body"]
    assert cfg["source_verification"]["ai5_scope_revision"] == (
        "RETAINED_VERIFIED_ORIGINAL")
    assert "Explain supported limitations" in value["open_questions"][0]


def test_specialist_qa04_and_qa04b_do_not_run_new_scope_gate(monkeypatch):
    monkeypatch.setattr(engine, "review_scope", lambda *a: pytest.fail(
        "QA04 specialist should not run generalized AI5 completeness review"))
    cfg = config()
    cfg["qa04_plenary_comparison"] = True
    cfg["source_verification"] = {"status": "MODEL_REVIEW_NO_ISSUES"}
    answer = response("Verified primary procedure claim. [[WEB-OFFICIAL-01]]")
    out = ai5_replica._ai5_completeness_parity(
        answer, cfg, {}, [official()], "READ_SOURCES_AVAILABLE",
        "key", "model", "https://fixture.invalid", "English")
    assert out is answer


def test_single_topic_question_receives_read_only_ai5_scope_review(monkeypatch):
    checked = []
    def scope_review(cfg, candidate, *args):
        checked.append(cfg["question"])
        return {"status": "COVERED", "missing_requests": []}
    monkeypatch.setattr(engine, "review_scope", scope_review)
    cfg = config()
    cfg["question"] = "Define a polling station."
    cfg["research_dimensions"] = []
    cfg["source_verification"] = {"status": "MODEL_REVIEW_NO_ISSUES"}
    answer = response("A polling station is used for voting. [[WEB-OFFICIAL-01]]")
    out = ai5_replica._ai5_completeness_parity(
        answer, cfg, {}, [official()], "READ_SOURCES_AVAILABLE",
        "key", "model", "https://fixture.invalid", "English")
    assert out is answer
    assert checked == [cfg["question"]]
    assert cfg["source_verification"]["ai5_scope_review"] == "COVERED"
