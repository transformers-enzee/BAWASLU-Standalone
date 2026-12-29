"""Provider-execution readiness of the C5 pipeline, proven offline with a mocked sender.

``run`` is the function a paid round calls. Here only the provider call is replaced, so prompt
assembly, the strict contract, the frozen C4 validator, candidate and geographic resolution, R03
claim interpretation, the unified record, the Phase 2 plan, the Human Review recommendation and
the private store are production code paths.

What this proves is **offline contract readiness**: one request, the right prompt and schema, a
deterministic validation, and no retry or fallback. It says nothing about how a live model would
answer, and no provider request is made.
"""
import json
import os
from pathlib import Path

import pytest

from app import assessment_c5_contract_20261229 as c5c
from app import assessment_c5_persistence_20261229 as store
from app import assessment_context_c4_20261225 as c4
from app import assessment_diagnostics_20261223 as assessment_diagnostics
from app import assessment_layer1_c5_20261229 as layer
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import NAMED, SCREEN_QUESTIONS

BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND / "tests" / "fixtures"
C5_FIXTURE = json.loads((FIXTURES / "c5_pipeline_fixtures_20261229.json").read_text(
    encoding="utf-8"))
PIPE_FIXTURE = json.loads((FIXTURES / "c4_unified_pipeline_fixtures_20261229.json").read_text(
    encoding="utf-8"))
CASE = next(case for case in C5_FIXTURE["cases"] if case["key"] == "C5-01")
PIPE = {case["key"]: case for case in PIPE_FIXTURE["cases"]}
ROWS = PIPE_FIXTURE["candidates"]


def source():
    return PIPE[CASE["pipeline_key"]]


def wire():
    row = source()
    states, support = {}, []
    for code in ER + BR:
        spec = (row.get("relevance") or {}).get(code)
        states[code] = spec["state"] if spec else "N"
        if spec and spec.get("quote"):
            support.append({"ref": code, "reason_en": "Authored fixture reason.",
                            "reason_id": "Alasan fixture.", "quote": spec["quote"]})
    for code in NAMED:
        spec = (row.get("screening") or {}).get(code)
        states[code] = spec["letters"] if spec else "NNNN"
        for question in SCREEN_QUESTIONS:
            quote = (spec.get("quotes") or {}).get(question) if spec else None
            if quote:
                support.append({"ref": code + "." + question,
                                "reason_en": "Authored fixture reason.",
                                "reason_id": "Alasan fixture.", "quote": quote})
    return {"contract": c4.WIRE_CONTRACT, "states": states, "support": support,
            "others": row.get("others", "NNN"), "context": row["context"]}


def answer():
    payload = dict(wire(), contract=c5c.CONTRACT)
    payload.update(CASE["c5"])
    return payload


def run(**kwargs):
    return layer.run(source()["post"], layer.replay_sender(answer(), candidate_rows=ROWS),
                     **kwargs)


def test_preflight_reports_the_load_is_c5():
    out = layer.preflight()
    assert out["problems"] == []
    assert out["loaded"]["contract"] == "PHASE1_CONTEXT_20261229_C5"
    assert out["loaded"]["prompt_version"] == "LAYER1_PROMPT_20261229_12"
    assert out["loaded"]["supersedes"] == c4.WIRE_CONTRACT


def test_the_strict_schema_uses_only_supported_constructs():
    strict = layer.strict_layer1_schema()
    from app.assessment_layer1_compact_20261223 import validate_strict_schema

    assert validate_strict_schema(strict) == []
    assert strict["properties"]["contract"]["enum"] == [c5c.CONTRACT]


def test_one_request_runs_the_whole_pipeline():
    calls = []
    sender = layer.replay_sender(answer(), candidate_rows=ROWS)

    def counting(messages):
        calls.append(messages)
        return sender(messages)

    counting.c5_kwargs = sender.c5_kwargs
    counting.last_schema_mode = sender.last_schema_mode
    out = layer.run(source()["post"], counting)
    assert out["ok"] is True, out.get("detail") or out.get("error")
    assert len(calls) == 1 and out["attempts"] == 1
    record = out["record"]
    # Phase 1 relevance, candidates, geography, R03 screening, Phase 2, Human Review.
    assert record["relevance"]["label"] in ("RELEVANT", "IRRELEVANT", "UNDETERMINED")
    assert record["candidates"]["status"]
    assert "locations" in record["geography"]
    assert set(record["screening"]["types"]) <= set(
        __import__("app.assessment_methodology_20261207", fromlist=["VIOLATIONS"]).VIOLATIONS)
    assert record["phase2"]["status"] in ("SKIPPED", "DEFERRED", "ELIGIBLE")
    assert record["review"]["review_required"] in (True, False)
    assert isinstance(record["review"]["reasons"], list)
    assert out["identifiers"]["contract"] == c5c.CONTRACT
    assert out["identifiers"]["prompt_version"] == c5c.PROMPT_VERSION


def test_p203_is_planned_and_never_executed():
    record = run()["record"]
    p203 = next(row for row in record["phase2"]["triggers"] if row["code"] == "P203")
    assert p203["status"] in ("ELIGIBLE", "DEFERRED", "SKIPPED")
    assert p203["execution_allowed"] is False
    assert record["phase2"]["execution_allowed"] is False
    assert record["phase2"]["provider_calls_executed"] == 0
    for code in p203.get("targeted_types") or ():
        assert code in record["screening"]["types"]


def test_every_evidence_excerpt_is_a_verbatim_source_slice():
    record = run()["record"]
    for row in record["evidence"]["refs"]:
        if row.get("quote"):
            assert row["quote"] in source()["post"]


def test_a_failing_sender_is_not_retried():
    calls = []

    def failing(messages):
        calls.append(messages)
        raise RuntimeError("Provider rejected request (HTTP 500): synthetic failure")

    failing.c5_kwargs = {}
    out = layer.run(source()["post"], failing)
    assert len(calls) == 1
    assert out["ok"] is False
    assert out["attempts"] == 1
    assert "synthetic failure" in (out["detail"] or "")
    assert "record" not in out


def test_a_malformed_answer_fails_closed():
    sender = layer.replay_sender(dict(answer(), type_claims=[{"code": "X01"}]),
                                 candidate_rows=ROWS)
    out = layer.run(source()["post"], sender)
    assert out["ok"] is False
    assert out["attempts"] == 1


def test_the_prompt_carries_the_registry_brief_but_not_the_frozen_record_bodies():
    messages = layer.build_messages(source()["post"])
    prompt = messages[1]["content"]
    assert "VIOLATION TYPES" in prompt and "V08" in prompt
    for fragment in ("detailed_criteria", "criterion_status", "decision_rule_status",
                     "assessment_reference_seed_20261207"):
        assert fragment not in prompt
    assert messages[0]["content"] == layer.SYSTEM_PROMPT


def test_the_prompt_is_deterministic_for_the_same_post():
    first = layer.build_messages(source()["post"])
    second = layer.build_messages(source()["post"])
    assert first == second


def test_diagnostics_are_recorded_when_enabled_and_off_by_default(monkeypatch, tmp_path):
    monkeypatch.delenv("BAWASLU_ASSESSMENT_DIAGNOSTICS", raising=False)
    assert assessment_diagnostics.enabled() is False
    assert run()["diagnostics_file"] is None

    monkeypatch.setenv("BAWASLU_ASSESSMENT_DIAGNOSTICS", "1")
    monkeypatch.setenv("BAWASLU_DURABLE_HISTORY_DIR", str(tmp_path))
    out = layer.run(source()["post"], layer.replay_sender(answer(), candidate_rows=ROWS),
                    diagnostic_context={"run_id": "OFFLINE-READINESS-1",
                                        "test_key": "C5-01", "dataset_id": "V6-TEST"})
    assert out["diagnostics_file"]
    line = json.loads(Path(out["diagnostics_file"]["file"]).read_text(
        encoding="utf-8").strip().splitlines()[-1])
    assert line["run_id"] == "OFFLINE-READINESS-1"
    assert line["raw"]["type_claims"][0]["code"] == "V08"


def test_persistence_is_opt_in_and_writes_only_to_the_private_store(tmp_path, monkeypatch):
    monkeypatch.setenv(store.ENABLE_ENV, "0")
    assert "evaluation_record" not in run()
    out = run(persist=True, evaluation_directory=str(tmp_path))
    assert out["evaluation_record"]["written"] is True
    assert Path(out["evaluation_record"]["path"]).parent == tmp_path
