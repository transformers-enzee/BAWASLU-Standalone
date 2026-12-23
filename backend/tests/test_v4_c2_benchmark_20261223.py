"""Offline checks for the V4 three-group harness. No provider request is sent.

The harness is what the fifteen-post baseline runs, so its frozen versions, its
five-request ceiling and its confirmation gate are pinned here. The gate has to read the
confirmation a developer stored on the test-set page: the frozen dataset file keeps
``expected`` empty, so a file-based check would refuse every group forever.
"""
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "v4_c2_benchmark.py"
GROUP_A = ["V4-01", "V4-02", "V4-03", "V4-04", "V4-05"]


@pytest.fixture(autouse=True)
def restore_mode_env(monkeypatch):
    """_prepare sets the mode in this process; keep that out of the rest of the suite."""
    for name in ("BAWASLU_LAYER1_COMPACT_CONTRACT", "BAWASLU_LAYER1_STRICT_SCHEMA",
                 "BAWASLU_LAYER1_CONTEXT_CONTRACT"):
        monkeypatch.delenv(name, raising=False)


def module():
    spec = importlib.util.spec_from_file_location("v4_c2_benchmark", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_plan_pins_the_frozen_pair_and_five_requests():
    plan = module()._prepare("A", set())["plan"]
    assert plan["versions"] == {"contract": "LAYER1_20261223_COMPACT_3",
                               "context": "PHASE1_CONTEXT_20261223_C2",
                               "prompt_version": "LAYER1_PROMPT_20261223_6",
                               "scorer": "AI_TEST_SET_SCORER_20261223_2"}
    assert plan["strict_schema_problems"] == []
    assert plan["posts"] == GROUP_A
    assert plan["max_provider_requests"] == 5
    assert plan["retries"] is False
    assert plan["fallback"] is False
    assert plan["phase2_enabled"] is False


def test_the_gate_reads_stored_confirmations_not_the_dataset_file():
    assert module()._prepare("A", set())["plan"]["unconfirmed"] == GROUP_A
    prepared = module()._prepare("A", set(GROUP_A))
    assert prepared["plan"]["unconfirmed"] == []
    assert all(post["confirmed"] for post in prepared["posts"])
    assert module()._prepare("B", set(GROUP_A))["plan"]["unconfirmed"] == [
        "V4-06", "V4-07", "V4-08", "V4-09", "V4-10"]
