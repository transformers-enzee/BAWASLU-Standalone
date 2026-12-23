"""Offline checks for the five-post C2 benchmark harness. No provider request is sent.

The harness is what a paid five-post round will run, so its plan, its counting rules and
its durable row are pinned here: the C2 pair, five posts, no retries, no fallback, Phase 2
off, a validator-corrected post never counted as a raw success, and no raw excerpt in the
durable usage history.
"""
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "v3_c2_benchmark.py"


@pytest.fixture(autouse=True)
def restore_mode_env(monkeypatch):
    """_prepare sets the mode in this process; keep that out of the rest of the suite."""
    for name in ("BAWASLU_LAYER1_COMPACT_CONTRACT", "BAWASLU_LAYER1_STRICT_SCHEMA",
                 "BAWASLU_LAYER1_CONTEXT_CONTRACT", "BAWASLU_ASSESSMENT_DIAGNOSTICS"):
        monkeypatch.delenv(name, raising=False)


def module():
    spec = importlib.util.spec_from_file_location("v3_c2_benchmark", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def synthetic(corrected=True):
    diagnostics = ([{"code": "YES_DOWNGRADED_TO_UNDETERMINED",
                     "path": "others.specific_conduct", "reference": "others.specific_conduct"}]
                   if corrected else [])
    return {"key": "V3-01", "scenario": "test", "contract": "LAYER1_20261223_COMPACT_3",
            "prompt_version": "LAYER1_PROMPT_20261223_6", "ok": True, "error": None,
            "detail": None, "provider_status": 200, "schema_mode": "STRICT_JSON_SCHEMA",
            "attempts": 1, "duration_ms": 1200,
            "tokens": {"input_tokens": 10, "output_tokens": 5},
            "diagnostics": diagnostics, "corrections": [],
            "raw": {"states": {"ER01": "Y"}, "others": "YYY", "support": [
                {"ref": "ER01", "quote": "RAHASIA-EXCERPT"}], "context": {}},
            "validated": {"assessment": {"relevance": {"relevance": "RELEVANT"},
                                         "possible_types": []}, "context": {}},
            "comparison": {"correct": ["relevance", "incident"], "incorrect": [],
                           "matched": 2, "mismatched": 0},
            "actual": {"relevance": "RELEVANT"},
            "reservation": {"daily_rounds_before": 8, "lifetime_calls_before": 32},
            "started_at": "2026-12-23T08:00:00"}


def test_the_plan_names_the_c2_pair_and_five_posts():
    prepared = module()._prepare()
    plan = prepared["plan"]
    assert plan["contract"] == "LAYER1_20261223_COMPACT_3"
    assert plan["prompt_version"] == "LAYER1_PROMPT_20261223_6"
    assert plan["context_contract"] == "PHASE1_CONTEXT_20261223_C2"
    assert plan["schema_mode"] == "STRICT_JSON_SCHEMA"
    assert plan["max_provider_requests"] == 5
    assert plan["retries"] is False and plan["fallback"] is False
    assert plan["phase2_enabled"] is False
    assert prepared["problems"] == []
    assert [post["key"] for post in prepared["posts"]] == list(module().KEYS)


def test_nothing_is_sent_without_the_authorisation_flag(capsys):
    assert module().main([]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["status"] == "READY_NOT_SENT"
    assert printed["plan"]["max_provider_requests"] == 5


def test_a_corrected_post_is_not_counted_as_a_raw_success():
    mod = module()
    record = synthetic(corrected=True)
    record["corrections"] = mod._corrections(record["diagnostics"])
    report = mod._report([record])
    assert report["usable_posts"] == 1
    assert report["expectation_checks"] == {"matched": 2, "mismatched": 0, "corrected": 2}
    assert report["validator_corrected_posts"] == ["V3-01"]
    assert report["tokens"] == {"input_tokens": 10, "output_tokens": 5}
    assert report["per_post"][0]["validated"]["relevance"] == "RELEVANT"
    assert report["per_post"][0]["raw"]["others"] == "YYY"


def test_a_clean_post_has_no_validator_correction():
    mod = module()
    record = synthetic(corrected=False)
    record["corrections"] = mod._corrections(record["diagnostics"])
    report = mod._report([record])
    assert report["expectation_checks"]["corrected"] == 0
    assert report["validator_corrected_posts"] == []


def test_the_durable_row_keeps_counts_and_no_raw_excerpt(tmp_path, monkeypatch):
    monkeypatch.setenv("BAWASLU_DURABLE_HISTORY_DIR", str(tmp_path))
    mod = module()
    record = synthetic(corrected=True)
    record["corrections"] = mod._corrections(record["diagnostics"])
    written = mod._log_durable([record], "model")
    body = (tmp_path / "ai_test_set_runs.jsonl").read_text(encoding="utf-8")
    assert written["requests_used"] == 1
    assert written["dataset_id"] == mod.BENCHMARK_DATASET
    assert "RAHASIA-EXCERPT" not in body, "raw excerpts belong only to the restricted store"
    row = json.loads(body.splitlines()[-1])
    assert row["requests_used"] == 1
    assert row["report"]["usable_posts"] == 1
    assert row["report"]["per_post"][0]["key"] == "V3-01"
