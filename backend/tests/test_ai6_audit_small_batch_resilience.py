"""AI6 citation reviewer resilience: small complete audits, never bypass claims.

Simulates a reviewer timing out on a large batch, then succeeding or failing
on smaller exact-source batches. Network-free and AI5/DANIA-independent.
"""
import json

import httpx

from app.ai5 import engine
from app.ai6 import verification


def source():
    return {
        "id": "WEB-OFFICIAL-READ", "type": "PUBLIC_OFFICIAL",
        "read_status": "READ",
        "title": "Official election monitoring report",
        "url": "https://www.bawaslu.go.id/public-monitoring",
        "excerpt": (
            "Bawaslu received reports from supervisors during the election. "
            "Officers documented monitoring activities and classified "
            "alleged violations based on independently reviewed evidence. "
        ) * 15,
    }


def answer(n):
    return {
        "title": "Review",
        "body": "\n".join(
            "Bawaslu recorded monitoring reports in the public "
            "supervision process, as stated by the official report. "
            f"Instance {i}. [[WEB-OFFICIAL-READ]]"
            for i in range(n)),
        "draft": "", "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [],
    }


def fake_audit(monkeypatch, failure_mode):
    counts = []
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
            data = __import__("json").loads(json["input"][1]["content"])
            lines = data["cited_answer_lines"]
            count = len(lines)
            counts.append(count)
            if failure_mode == "always" or count > 8:
                raise httpx.TimeoutException("offline simulated reviewer timeout")
            if failure_mode == "issue" and len(counts) == 3:
                return Response({"issues": [{
                    "line_index": 0,
                    "statement": "Second short batch needs correction",
                    "reason": "The source does not support one claim."
                }]})
            return Response({"issues": []})

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text",
                        lambda payload: __import__("json").dumps(payload["raw"]))
    return counts


def test_large_audit_retries_and_all_short_groups_pass(monkeypatch):
    counts = fake_audit(monkeypatch, "pass")
    result = verification.review(
        answer(19), [source()], "Explain election monitoring",
        "fixture-key", "fixture-model", "https://fixture.invalid")
    assert result["status"] == "MODEL_REVIEW_NO_ISSUES"
    assert result["examined_claims"] == 19
    assert result["total_cited_claims"] == 19
    assert result["small_batch_retry"] == "COMPLETED_ALL_GROUPS"
    assert counts == [19, 8, 8, 3]


def test_short_group_issue_keeps_exact_original_global_index(monkeypatch):
    counts = fake_audit(monkeypatch, "issue")
    result = verification.review(
        answer(19), [source()], "Explain monitoring",
        "fixture-key", "fixture-model", "https://fixture.invalid")
    assert counts == [19, 8, 8, 3]
    assert result["status"] == "UNSUPPORTED_CLAIMS"
    assert result["issues"][0]["line_index"] == 8
    assert result["small_batch_retry"] == "COMPLETED_ALL_GROUPS"


def test_review_outage_still_fails_closed_with_no_verified_claims(monkeypatch):
    counts = fake_audit(monkeypatch, "always")
    result = verification.review(
        answer(19), [source()], "Explain monitoring",
        "fixture-key", "fixture-model", "https://fixture.invalid")
    assert result["status"] == "AUDIT_UNAVAILABLE"
    assert result["examined_claims"] == 0
    assert result["issues"] == []
    assert result["small_batch_retry"] == "FAILED_CLOSED"
    assert counts == [19, 8]


def test_small_audit_outage_has_no_unbounded_retry(monkeypatch):
    counts = fake_audit(monkeypatch, "always")
    result = verification.review(
        answer(6), [source()], "Explain monitoring",
        "fixture-key", "fixture-model", "https://fixture.invalid")
    assert result["status"] == "AUDIT_UNAVAILABLE"
    assert counts == [6]
