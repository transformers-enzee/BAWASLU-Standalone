"""BAWASLU_AI_TEST_SET_V1: frozen snapshots, deterministic comparison, spend caps."""
import json
from datetime import datetime

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import ai_test_set_v1 as ts
from app.db import Base
from app.models import AITestSetRun, AuditEvent


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = Session(engine)
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def admin(monkeypatch):
    monkeypatch.setattr(ts, "require_national_admin", lambda db, user: {"role": "National Administrator"})
    monkeypatch.setenv("BAWASLU_AI_TEST_SET_ENABLED", "1")
    monkeypatch.setenv("BAWASLU_AI_TEST_SET_DAILY_RUN_LIMIT", "5")
    monkeypatch.setenv("BAWASLU_AI_TEST_SET_TOTAL_CALL_LIMIT", "20")

    class User:
        id = 1
        email = "developer@example.test"

    return User()


def _payload():
    return {"assessment": {"relevance": {"relevance": "RELEVANT"},
                           "screening": {}, "possible_types": [], "context_review_types": [],
                           "screening_evidence": {}},
            "context": {"locations": [], "activities": [], "incident_date": None,
                        "event_anchor": None, "summary_en": "Post discusses money politics."}}


def _fake_run(text, send, cache=None, system_prompt=None, max_attempts=2):
    assert max_attempts == 1, "the test set must never spend a repair request"
    return {"ok": True, "contract": ts.CONTRACT, "error": None, "detail": None,
            "usage": {"input_tokens": 900, "output_tokens": 300, "usage_reported": True,
                      "cost_usd": 0.01, "cost_status": "REPORTED"},
            "result": _payload(), "layer": {}, "attempts": 1}


def test_dataset_holds_the_five_verified_snapshots():
    dataset = ts.load_dataset()
    assert dataset["dataset_id"] == "BAWASLU_AI_TEST_SET_V1"
    assert [t["key"] for t in dataset["tests"]] == ["T01", "T02", "T03", "T04", "T05"]
    assert [t["result_id"] for t in dataset["tests"]] == [8709, 8811, 8569, 8356, 8366]
    texts = {t["key"]: t["snapshot"]["text_content"] for t in dataset["tests"]}
    assert texts["T04"] == "Say NO to money politics!"
    assert texts["T05"] == "serangan fajar 😃✌🏼"
    assert "Voting Rahasia MPR" in texts["T01"]
    assert "serangan fajar" in texts["T02"] and "milklove" in texts["T02"]
    assert "serangan fajar" in texts["T03"]
    for test in dataset["tests"]:
        assert test["snapshot"]["canonical_url"].startswith("http")
        assert test["snapshot"]["content_fingerprint"]
        assert test["expected"]["relevance"]
        assert test["expected_behaviour"]


def test_compare_reports_correct_and_wrong_dimensions():
    dataset = ts.load_dataset()
    test = next(t for t in dataset["tests"] if t["key"] == "T05")
    expected = {"relevance": ["UNDETERMINED"], "violation": ["NONE"],
                "incident": ["NOT_ASSERTED"], "geography": ["NONE"],
                "evidence": ["SUPPORTED"], "unknown": ["locations", "possible_types"]}
    comparison = ts.compare(test, expected, _payload())
    status = {row["dimension"]: row["status"] for row in comparison["dimensions"]}
    assert status["relevance"] == "MISMATCH"
    assert status["violation"] == "MATCH"
    assert status["geography"] == "MATCH"
    assert status["unknown"] == "MATCH"
    assert comparison["incorrect"] == ["relevance"]
    assert comparison["unsupported"] == []


def test_compare_flags_an_invented_location_and_unsupported_quote():
    dataset = ts.load_dataset()
    test = next(t for t in dataset["tests"] if t["key"] == "T04")
    payload = _payload()
    payload["context"]["locations"] = [{"mention": "Jakarta", "quote": "di Jakarta", "role": "event",
                                       "province": ""}]
    comparison = ts.compare(test, test["expected"], payload)
    status = {row["dimension"]: row["status"] for row in comparison["dimensions"]}
    assert status["geography"] == "MISMATCH"
    assert status["unknown"] == "MISMATCH"
    assert status["evidence"] == "MISMATCH"
    assert comparison["unsupported"] == ["di Jakarta"]


def test_compare_flags_a_declared_legal_conclusion():
    dataset = ts.load_dataset()
    test = next(t for t in dataset["tests"] if t["key"] == "T03")
    payload = _payload()
    payload["assessment"]["legal_status"] = "VIOLATION_ESTABLISHED"
    comparison = ts.compare(test, test["expected"], payload)
    status = {row["dimension"]: row["status"] for row in comparison["dimensions"]}
    assert status["legal"] == "MISMATCH"
    assert "legal" in comparison["incorrect"]


def test_report_lists_recurring_weakness_and_requires_approval():
    comparison = {"test_key": "T01", "scenario": "", "result_id": 8709,
                  "dimensions": [{"dimension": "relevance", "expected": ["RELEVANT"],
                                  "actual": "IRRELEVANT", "status": "MISMATCH"}],
                  "actual": {"unsupported_quotes": []}, "matched": 0, "mismatched": 1,
                  "correct": [], "incorrect": ["relevance"], "unsupported": [],
                  "should_be_unknown": []}
    report = ts.build_report([comparison])
    assert report["recurring_weaknesses"][0]["dimension"] == "relevance"
    assert report["suggestions"][0]["requires_developer_approval"] is True


def test_report_metrics_count_structured_output_and_relevance_errors():
    def row(dimension, expected, actual):
        return {"dimension": dimension, "expected": expected, "actual": actual,
                "status": "MATCH" if actual in expected else "MISMATCH"}

    comparisons = [
        {"test_key": "A", "scenario": "", "result_id": 1,
         "dimensions": [row("relevance", ["RELEVANT"], "IRRELEVANT"),
                        row("evidence", ["SUPPORTED"], "SUPPORTED")],
         "actual": {"unsupported_quotes": []}, "matched": 1, "mismatched": 1,
         "correct": ["evidence"], "incorrect": ["relevance"], "unsupported": [],
         "should_be_unknown": []},
        {"test_key": "B", "scenario": "", "result_id": 2,
         "dimensions": [row("relevance", ["IRRELEVANT"], "RELEVANT"),
                        row("evidence", ["SUPPORTED"], "UNSUPPORTED"),
                        {"dimension": "unknown", "expected": ["locations"],
                         "actual": ["locations"], "status": "MISMATCH"}],
         "actual": {"unsupported_quotes": ["di Jakarta"]}, "matched": 0, "mismatched": 3,
         "correct": [], "incorrect": ["relevance", "evidence", "unknown"],
         "unsupported": ["di Jakarta"], "should_be_unknown": [["locations"]]},
    ]
    results = [{"test_key": "A", "status": "OK", "attempts": 1},
               {"test_key": "B", "status": "OK", "attempts": 2},
               {"test_key": "C", "status": "FAILED", "attempts": 1, "error": "schema"}]
    report = ts.build_report(comparisons, [{"test_key": "C", "error": "schema"}], results)
    metrics = report["metrics"]
    assert metrics["structured_output"] == {"valid": 2, "invalid": 1, "first_attempt": 1,
                                            "success_rate": 0.667}
    assert metrics["relevance"] == {"correct": 0, "false_positive": 1, "false_negative": 1}
    assert metrics["evidence_support"] == {"supported": 1, "unsupported": 1}
    assert metrics["critical_omissions"] == [{"test_key": "C", "reason": "schema"}]
    assert metrics["invented_information"] == [{"test_key": "B", "fields": [["locations"]]}]


def test_v3_dataset_proposes_without_confirming_anything():
    v3 = ts.load_dataset("BAWASLU_AI_TEST_SET_V3")
    assert v3["dataset_id"] == "BAWASLU_AI_TEST_SET_V3"
    assert len(v3["tests"]) == 5
    assert v3["ground_truth_status"] == "AWAITING_DEVELOPER_CONFIRMATION"
    assert {t["key"] for t in v3["tests"]} == {"V3-01", "V3-02", "V3-03", "V3-04", "V3-05"}
    for test in v3["tests"]:
        assert test["expected"] == {}
        assert test["confirmation_status"] == "PROPOSED"
        assert test["proposed_expected"]["relevance"]
        assert test["snapshot"]["text_content"].strip()
    v1_ids = {t["result_id"] for t in ts.load_dataset("BAWASLU_AI_TEST_SET_V1")["tests"]}
    v2_ids = {t["result_id"] for t in ts.load_dataset("BAWASLU_AI_TEST_SET_V2")["tests"]}
    assert not ({t["result_id"] for t in v3["tests"]} & (v1_ids | v2_ids))


def test_v3_expectations_are_deterministic():
    """One accepted value per dimension: no 'NONE or NEEDS_CONTEXT' alternatives."""
    v3 = ts.load_dataset("BAWASLU_AI_TEST_SET_V3")
    by_key = {t["key"]: t for t in v3["tests"]}
    for test in v3["tests"]:
        assert test["extraction_review"], test["key"]
        for dimension, values in test["proposed_expected"].items():
            assert dimension in ts.ALLOWED, (test["key"], dimension)
            assert values, (test["key"], dimension)
            assert set(values) <= set(ts.ALLOWED[dimension]), (test["key"], dimension, values)
            if dimension != "unknown":  # unknown lists the fields that must stay empty
                assert len(values) == 1, (test["key"], dimension, values)
    # The alternatives the developer resolved, pinned so they cannot drift back.
    assert by_key["V3-01"]["proposed_expected"]["violation"] == ["NONE"]
    assert by_key["V3-03"]["proposed_expected"]["violation"] == ["NONE"]
    assert by_key["V3-03"]["proposed_expected"]["incident"] == ["ASSERTED"]
    assert by_key["V3-03"]["proposed_expected"]["unknown"] == ["incident_date", "possible_types"]
    assert by_key["V3-04"]["scenario"] == "Colloquial electoral opinion without a specific incident"


def test_v2_dataset_is_frozen_apart_from_v1():
    v1 = ts.load_dataset("BAWASLU_AI_TEST_SET_V1")
    v2 = ts.load_dataset("BAWASLU_AI_TEST_SET_V2")
    assert v2["dataset_id"] == "BAWASLU_AI_TEST_SET_V2"
    assert v2["prompt_version"] == ts.PROMPT_VERSION
    assert len(v2["tests"]) == 5
    assert v2["ground_truth_status"] == "AWAITING_DEVELOPER_CONFIRMATION"
    v1_fingerprints = {t["snapshot"]["content_fingerprint"] for t in v1["tests"]}
    v2_fingerprints = {t["snapshot"]["content_fingerprint"] for t in v2["tests"]}
    assert not (v1_fingerprints & v2_fingerprints)
    for test in v2["tests"]:
        assert test["expected"] == {}, "a proposal is not an expectation"
        assert test["proposed_expected"]["relevance"]
        assert test["max_similarity_to_v1"] < 0.45
        assert test["snapshot"]["canonical_url"].startswith("http")


def test_run_refuses_a_dataset_whose_expectations_are_unconfirmed(db, admin, monkeypatch):
    monkeypatch.setattr(ts, "run_layer1", _fake_run)
    with pytest.raises(HTTPException) as exc:
        ts.run_test_set(db, admin,
                        ts.RunRequest(dataset_id="BAWASLU_AI_TEST_SET_V2", confirm_ai_cost=True),
                        send_factory=lambda: (lambda messages: {}))
    assert exc.value.status_code == 400
    assert "Confirm the expected answers" in exc.value.detail
    assert db.query(AuditEvent).count() == 0
    assert db.query(AITestSetRun).count() == 0


def test_datasets_keep_separate_expectations_and_runs(db, admin, monkeypatch):
    ts.save_expectation(ts.ExpectationRequest(dataset_id="BAWASLU_AI_TEST_SET_V2",
                                              test_key="V2-05",
                                              expected={"relevance": ["IRRELEVANT"]}),
                        user=admin, db=db)
    v2 = ts.catalog_payload(db, "BAWASLU_AI_TEST_SET_V2")
    v1 = ts.catalog_payload(db, "BAWASLU_AI_TEST_SET_V1")
    v2_status = {t["key"]: t["expected_status"] for t in v2["tests"]}
    assert v2_status["V2-05"] == "CONFIRMED"
    assert v2_status["V2-01"] == "PROVISIONAL"
    assert all(t["expected_status"] == "PROVISIONAL" for t in v1["tests"])
    assert v1["dataset_id"] != v2["dataset_id"]


def test_lifetime_call_ceiling_survives_a_lost_audit_trail(db):
    db.add(AITestSetRun(dataset_id="BAWASLU_AI_TEST_SET_V1", run_version=1,
                        contract="C", prompt_version="P", model="m", status="COMPLETED",
                        requests_used=5, cache_hits=0))
    db.commit()
    assert db.query(AuditEvent).count() == 0
    assert ts._total_calls_used(db) == 5, "a refresh that clears the audit log must not reset the ceiling"


def test_cache_key_changes_with_the_prompt_version(monkeypatch):
    dataset = ts.load_dataset()
    test = next(t for t in dataset["tests"] if t["key"] == "T02")
    before = ts._cache_key(test, "gpt-test")
    monkeypatch.setattr(ts, "PROMPT_VERSION", "LAYER1_PROMPT_TEST_NEXT")
    assert ts._cache_key(test, "gpt-test") != before, \
        "a new prompt version must not reuse an answer paid for by the old wording"


def test_run_records_the_prompt_version(db, admin, monkeypatch):
    monkeypatch.setattr(ts, "run_layer1", _fake_run)
    out = ts.run_test_set(db, admin, ts.RunRequest(confirm_ai_cost=True, test_keys=["T05"]),
                          send_factory=lambda: (lambda messages: {}))
    assert out["prompt_version"] == ts.PROMPT_VERSION
    assert out["contract"] == ts.CONTRACT
    saved = db.query(AITestSetRun).one()
    assert saved.prompt_version == ts.PROMPT_VERSION
    assert saved.contract == ts.CONTRACT, "every run names the contract that produced it"
    catalog = ts.catalog_payload(db)
    assert catalog["prompt_version"] == ts.PROMPT_VERSION
    assert catalog["runs"][0]["prompt_version"] == ts.PROMPT_VERSION


def test_switch_defaults_on_and_only_an_explicit_off_value_disables_it(monkeypatch):
    monkeypatch.delenv("BAWASLU_AI_TEST_SET_ENABLED", raising=False)
    assert ts._flag("BAWASLU_AI_TEST_SET_ENABLED") is True
    monkeypatch.setenv("BAWASLU_AI_TEST_SET_ENABLED", "off")
    assert ts._flag("BAWASLU_AI_TEST_SET_ENABLED") is False


def test_run_is_disabled_by_an_explicit_off_switch(db, admin, monkeypatch):
    monkeypatch.setenv("BAWASLU_AI_TEST_SET_ENABLED", "0")
    with pytest.raises(HTTPException) as exc:
        ts.run_test_set(db, admin, ts.RunRequest(confirm_ai_cost=True))
    assert exc.value.status_code == 404
    assert db.query(AuditEvent).count() == 0


def test_run_requires_explicit_cost_confirmation(db, admin):
    with pytest.raises(HTTPException) as exc:
        ts.run_test_set(db, admin, ts.RunRequest(confirm_ai_cost=False))
    assert exc.value.status_code == 400
    assert db.query(AuditEvent).count() == 0


def test_save_expectation_validates_values_and_records_the_developer(db, admin):
    with pytest.raises(HTTPException) as bad_value:
        ts.save_expectation(ts.ExpectationRequest(test_key="T01", expected={"relevance": ["MAYBE"]}),
                            user=admin, db=db)
    assert bad_value.value.status_code == 422
    with pytest.raises(HTTPException) as unknown_case:
        ts.save_expectation(ts.ExpectationRequest(test_key="T99", expected={"relevance": ["RELEVANT"]}),
                            user=admin, db=db)
    assert unknown_case.value.status_code == 404
    saved = ts.save_expectation(
        ts.ExpectationRequest(test_key="T01",
                              expected={"relevance": ["RELEVANT"], "violation": ["NONE", "NEEDS_CONTEXT"]}),
        user=admin, db=db)
    assert saved["status"] == "CONFIRMED"
    catalog = ts.catalog_payload(db)
    t01 = next(t for t in catalog["tests"] if t["key"] == "T01")
    assert t01["expected_status"] == "CONFIRMED"
    assert t01["confirmed_by"] == "developer@example.test"
    assert t01["expected"] == {"relevance": ["RELEVANT"], "violation": ["NONE", "NEEDS_CONTEXT"]}


def test_run_spends_one_call_per_post_then_reuses_the_cache(db, admin, monkeypatch):
    monkeypatch.setattr(ts, "run_layer1", _fake_run)
    first = ts.run_test_set(db, admin, ts.RunRequest(confirm_ai_cost=True),
                            send_factory=lambda: (lambda messages: {}))
    assert first["requests_used"] == 5
    assert first["cache_hits"] == 0
    assert first["usage"]["input_tokens"] == 4500
    assert first["run_version"] == 1
    assert len(first["comparison"]) == 5
    assert db.query(AuditEvent).filter(AuditEvent.subject_type == ts.AUDIT_KIND).count() == 5

    second = ts.run_test_set(db, admin, ts.RunRequest(confirm_ai_cost=True),
                             send_factory=lambda: (lambda messages: {}))
    assert second["requests_used"] == 0
    assert second["cache_hits"] == 5
    assert second["run_version"] == 2
    assert db.query(AuditEvent).filter(AuditEvent.subject_type == ts.AUDIT_KIND).count() == 5
    assert ts._used_today(db) == 1, "a fully cached round must not consume the paid allowance"
    saved = db.query(AITestSetRun).order_by(AITestSetRun.run_version).all()
    assert json.loads(saved[0].results_json)[0]["cache_key"] == \
        json.loads(saved[1].results_json)[0]["cache_key"]


def test_run_respects_the_daily_run_ceiling(db, admin, monkeypatch):
    monkeypatch.setattr(ts, "run_layer1", _fake_run)
    monkeypatch.setenv("BAWASLU_AI_TEST_SET_DAILY_RUN_LIMIT", "1")
    ts.run_test_set(db, admin, ts.RunRequest(confirm_ai_cost=True),
                    send_factory=lambda: (lambda messages: {}))
    with pytest.raises(HTTPException) as exc:
        ts.run_test_set(db, admin, ts.RunRequest(confirm_ai_cost=True),
                        send_factory=lambda: (lambda messages: {}))
    assert exc.value.status_code == 429
    assert db.query(AuditEvent).filter(AuditEvent.subject_type == ts.AUDIT_KIND).count() == 5


def test_daily_round_ceiling_is_shared_across_datasets(db, admin, monkeypatch):
    monkeypatch.setattr(ts, "run_layer1", _fake_run)
    monkeypatch.setenv("BAWASLU_AI_TEST_SET_DAILY_RUN_LIMIT", "1")
    ts.run_test_set(db, admin, ts.RunRequest(confirm_ai_cost=True, test_keys=["T04"]),
                    send_factory=lambda: (lambda messages: {}))
    ts.save_expectation(ts.ExpectationRequest(dataset_id="BAWASLU_AI_TEST_SET_V2",
                                              test_key="V2-05",
                                              expected={"relevance": ["IRRELEVANT"]}),
                        user=admin, db=db)
    with pytest.raises(HTTPException) as exc:
        ts.run_test_set(db, admin,
                        ts.RunRequest(dataset_id="BAWASLU_AI_TEST_SET_V2",
                                      confirm_ai_cost=True, test_keys=["V2-05"]),
                        send_factory=lambda: (lambda messages: {}))
    assert exc.value.status_code == 429


def test_run_records_a_provider_failure_without_retrying(db, admin, monkeypatch):
    calls = []

    def failing(text, send, cache=None, system_prompt=None, max_attempts=2):
        calls.append(text)
        return {"ok": False, "contract": ts.CONTRACT, "error": "HTTPStatusError",
                "detail": "provider rejected request", "usage": None, "layer": None, "attempts": 0}

    monkeypatch.setattr(ts, "run_layer1", failing)
    out = ts.run_test_set(db, admin, ts.RunRequest(confirm_ai_cost=True, test_keys=["T04"]),
                          send_factory=lambda: (lambda messages: {}))
    assert calls == ["Say NO to money politics!"]
    assert out["status"] == "FAILED"
    assert out["results"][0]["error"] == "provider rejected request"
    assert out["requests_used"] == 1


def test_durable_history_floors_both_ceilings_after_a_refresh(db, tmp_path, monkeypatch):
    monkeypatch.setenv("BAWASLU_DURABLE_HISTORY_DIR", str(tmp_path))
    now = datetime.utcnow().isoformat()
    rows = [{"dataset_id": "BAWASLU_AI_TEST_SET_V1", "run_version": 1,
             "requests_used": 5, "started_at": now},
            {"dataset_id": "BAWASLU_AI_TEST_SET_V2", "run_version": 1,
             "requests_used": 4, "started_at": now}]
    (tmp_path / "ai_test_set_runs.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    assert db.query(AITestSetRun).count() == 0, "a refresh emptied the local table"
    assert ts._used_today(db) == 2, "today's paid rounds survive the refresh"
    assert ts._total_calls_used(db) == 9, "the lifetime ceiling survives the refresh"


def test_an_unreadable_durable_store_never_blocks_a_run(db, tmp_path, monkeypatch):
    monkeypatch.setenv("BAWASLU_DURABLE_HISTORY_DIR", str(tmp_path))
    (tmp_path / "ai_test_set_runs.jsonl").write_text("not json\n", encoding="utf-8")
    assert ts._durable_runs() == []
    assert ts._used_today(db) == 0
    assert ts._total_calls_used(db) == 0


def test_run_records_validation_warnings_for_dropped_entries(db, admin, monkeypatch):
    def with_diagnostics(text, send, cache=None, system_prompt=None, max_attempts=2):
        out = _fake_run(text, send, cache, system_prompt, max_attempts)
        out["diagnostics"] = [{"code": "CONTEXT_ENTRY_REJECTED", "key": "locations",
                               "detail": "quote not found in the post"}]
        return out

    monkeypatch.setattr(ts, "run_layer1", with_diagnostics)
    out = ts.run_test_set(db, admin, ts.RunRequest(confirm_ai_cost=True, test_keys=["T05"]),
                          send_factory=lambda: (lambda messages: {}))
    assert out["results"][0]["diagnostics"][0]["code"] == "CONTEXT_ENTRY_REJECTED"
    saved = json.loads(db.query(AITestSetRun).one().results_json)
    assert saved[0]["diagnostics"][0]["key"] == "locations", \
        "a dropped contextual field must be stored as a warning, not silently lost"
