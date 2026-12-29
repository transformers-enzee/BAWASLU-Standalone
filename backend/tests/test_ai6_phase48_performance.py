"""AI6 Phase 4.8: latency-budgeted parallel audit, offline and fail-closed."""
import json
import threading

import httpx

from app.ai5 import engine
from app.ai6 import performance, verification


def _source():
    return {"id": "WEB-SOURCE", "type": "PUBLIC_OFFICIAL",
            "read_status": "READ", "title": "Public monitoring report",
            "excerpt": ("Officers recorded documented public monitoring evidence. " * 30),
            "url": "https://example.org/official"}


def _answer(count):
    return {"body": "\n".join(
        f"Officers recorded documented public monitoring evidence, item {i}. "
        "[[WEB-SOURCE]]" for i in range(count)),
        "draft": "", "table": {"title": "", "columns": [], "rows": []},
        "open_questions": []}


def _client(monkeypatch, *, broken=False, disputed=False):
    counts = []
    lock = threading.Lock()

    class Response:
        status_code = 200
        def __init__(self, issues):
            self.issues = issues
        def json(self):
            return {"data": {"issues": self.issues}}

    class Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, url, json, headers):
            payload = __import__("json").loads(json["input"][1]["content"])
            lines = payload["cited_answer_lines"]
            with lock:
                counts.append(len(lines))
            if broken and any("item 12." in row["line"] for row in lines):
                raise httpx.TimeoutException("synthetic source reviewer failure")
            issues = []
            if disputed:
                for i, row in enumerate(lines):
                    if "item 12." in row["line"]:
                        issues.append({"line_index": i,
                                       "statement": "Unsupported item 12",
                                       "reason": "Synthetic source mismatch"})
            return Response(issues)

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text",
                        lambda payload: __import__("json").dumps(payload["data"]))
    return counts


def test_live_parallel_audit_checks_every_claim(monkeypatch):
    counts = _client(monkeypatch)
    with performance.turn_budget(seconds=120):
        result = verification.review(
            _answer(19), [_source()], "Explain the report",
            "fixture-key", "model", "https://fixture.invalid")
    assert result["status"] == "MODEL_REVIEW_NO_ISSUES"
    assert result["examined_claims"] == 19
    assert result["parallel_batches"] == "ALL_CLAIMS_REVIEWED"
    assert sorted(counts) == [3, 8, 8]


def test_live_parallel_audit_maps_disputed_index(monkeypatch):
    counts = _client(monkeypatch, disputed=True)
    with performance.turn_budget(seconds=120):
        result = verification.review(
            _answer(19), [_source()], "Explain the report",
            "fixture-key", "model", "https://fixture.invalid")
    assert result["status"] == "UNSUPPORTED_CLAIMS"
    assert result["issues"][0]["line_index"] == 12
    assert sum(counts) == 19


def test_live_parallel_audit_fails_closed_if_any_batch_unavailable(monkeypatch):
    _client(monkeypatch, broken=True)
    with performance.turn_budget(seconds=120):
        result = verification.review(
            _answer(19), [_source()], "Explain the report",
            "fixture-key", "model", "https://fixture.invalid")
    assert result["status"] == "AUDIT_UNAVAILABLE"
    assert result["examined_claims"] == 0


def test_no_request_context_preserves_existing_audit_path():
    assert not performance.active()
    assert performance.request_timeout(48) == 48
    with performance.turn_budget(seconds=120):
        assert performance.active()
        assert 0 < performance.request_timeout(48) <= 48
    assert not performance.active()
