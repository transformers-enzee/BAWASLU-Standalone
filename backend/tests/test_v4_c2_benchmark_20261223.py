"""Offline checks for the V4 three-group harness. No provider request is sent.

The harness is what the fifteen-post baseline runs, so its frozen versions, its
five-request ceiling and its confirmation gate are pinned here. The gate has to read the
confirmation a developer stored on the test-set page: the frozen dataset file keeps
``expected`` empty, so a file-based check would refuse every group forever.
"""
import importlib.util
import json
import subprocess
import sys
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


def test_the_harness_selects_the_frozen_mode_before_the_layer_is_imported():
    """The layer freezes its mode at import, so the flags have to be set before it.

    The first Group A round (2026-12-24) set the flags after importing the test-set
    module, so the plan reported COMPACT_3 / PROMPT_6 while the request and the validator
    used COMPACT_2 / PROMPT_5. This runs the real ordering in a fresh process.
    """
    code = ("import importlib.util, json\n"
            "spec = importlib.util.spec_from_file_location('v4_c2_benchmark', %r)\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(mod)\n"
            "mod._select_mode()\n"
            "from app import assessment_layer1_20261209 as layer1\n"
            "print(json.dumps(mod._loaded_mode(layer1)))\n"
            "print(json.dumps(mod._mode_problems(layer1)))\n") % str(SCRIPT)
    out = subprocess.run([sys.executable, "-c", code], cwd=str(SCRIPT.parents[1]),
                         capture_output=True, text=True, timeout=180)
    assert out.returncode == 0, out.stderr
    loaded, problems = [json.loads(line) for line in out.stdout.strip().splitlines()]
    assert loaded["contract"] == "LAYER1_20261223_COMPACT_3"
    assert loaded["prompt_version"] == "LAYER1_PROMPT_20261223_6"
    assert loaded["context"] == "C2" and loaded["compact"] is True
    assert loaded["schema_contract"] == ["PHASE1_CONTEXT_20261223_C2"]
    assert loaded["prompt_contract_line"] is True
    assert loaded["prompt_has_date_note"] is True
    assert problems == []


def test_an_import_order_mismatch_aborts_before_any_paid_request():
    """Freeze the C1 mode first, then ask for a paid Group A round: it must refuse.

    This is the failure that produced the first Group A round: the flags were set after the
    layer had already read them. The stub proves the abort happens before the paid path -
    if the guard ever regresses, the stub raises instead of a request being sent.
    """
    code = ("import importlib.util, os, sys\n"
            "os.environ['BAWASLU_LAYER1_COMPACT_CONTRACT'] = '1'\n"
            "os.environ.pop('BAWASLU_LAYER1_CONTEXT_CONTRACT', None)\n"
            "os.environ.pop('BAWASLU_LAYER1_STRICT_SCHEMA', None)\n"
            "import app.ai_test_set_v1 as testset\n"
            "def boom(*args, **kwargs):\n"
            "    raise RuntimeError('PAID PATH REACHED')\n"
            "testset.run_test_set = boom\n"
            "spec = importlib.util.spec_from_file_location('v4_c2_benchmark', %r)\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(mod)\n"
            "sys.argv = ['v4_c2_benchmark', '--group', 'A', '--authorize-paid-requests']\n"
            "try:\n"
            "    mod.main()\n"
            "except SystemExit as exc:\n"
            "    print('SYSTEM_EXIT:', exc.code)\n") % str(SCRIPT)
    out = subprocess.run([sys.executable, "-c", code], cwd=str(SCRIPT.parents[1]),
                         capture_output=True, text=True, timeout=180)
    combined = out.stdout + out.stderr
    assert "SYSTEM_EXIT:" in out.stdout, combined
    assert "did not load the frozen mode" in out.stdout, combined
    assert "context C1" in out.stdout, combined
    assert "PAID PATH REACHED" not in combined


def test_the_gate_reads_stored_confirmations_not_the_dataset_file():
    assert module()._prepare("A", set())["plan"]["unconfirmed"] == GROUP_A
    prepared = module()._prepare("A", set(GROUP_A))
    assert prepared["plan"]["unconfirmed"] == []
    assert all(post["confirmed"] for post in prepared["posts"])
    assert module()._prepare("B", set(GROUP_A))["plan"]["unconfirmed"] == [
        "V4-06", "V4-07", "V4-08", "V4-09", "V4-10"]
