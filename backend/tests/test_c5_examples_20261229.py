"""The committed C5 example records are exactly what the offline pipeline produces.

Each example under ``docs/architecture/samples`` is regenerated from a **synthetic** post and a
mocked C5 answer - the fixtures every CI run can read - through
:func:`assessment_layer1_c5_20261229.run`, the function a paid round calls, with only the
provider call replaced. The regenerated record must equal the committed file, so an example can
never drift from the code that produced it and no real post text enters the public tree.

Records produced from real calibration text live in the restricted private benchmark store; they
are not regenerated here and are never tracked.

No provider request is made and nothing is written to the repository.
"""
import json
from pathlib import Path

import pytest

from app import assessment_c5_contract_20261229 as c5c
from app import assessment_context_c4_20261225 as c4
from app import assessment_layer1_c5_20261229 as layer
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import NAMED, SCREEN_QUESTIONS

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
SAMPLES = ROOT / "docs" / "architecture" / "samples"
C5_FIXTURE = json.loads((BACKEND / "tests" / "fixtures" /
                         "c5_pipeline_fixtures_20261229.json").read_text(encoding="utf-8"))
PIPE_FIXTURE = json.loads((BACKEND / "tests" / "fixtures" /
                           "c4_unified_pipeline_fixtures_20261229.json").read_text(
                               encoding="utf-8"))
CASES = {case["key"]: case for case in C5_FIXTURE["cases"]}
PIPE = {case["key"]: case for case in PIPE_FIXTURE["cases"]}
ROWS = PIPE_FIXTURE["candidates"]

EXAMPLES = [
    ("C5-01", "c5-example-a-synthetic-v08-20261229.json"),
    ("C5-12", "c5-example-b-synthetic-hr01-20261229.json"),
    ("C5-06", "c5-example-c-synthetic-clean-20261229.json"),
]


def source(case):
    return PIPE[case["pipeline_key"]] if case.get("pipeline_key") else case


def wire(case):
    """The C4 wire answer for the case's synthetic post, in the frozen contract's shape."""
    row = source(case)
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


def regenerate(key):
    case = CASES[key]
    answer = dict(wire(case), contract=c5c.CONTRACT)
    answer.update(case["c5"])
    out = layer.run(source(case)["post"],
                    layer.replay_sender(answer, candidate_rows=ROWS))
    assert out["ok"] is True, out.get("detail") or out.get("error")
    return out["record"]


def test_the_fixture_is_synthetic_and_needs_no_private_store():
    assert C5_FIXTURE["provenance"]["answers"] == "AUTHORED_FOR_TEST_NOT_PROVIDER_OUTPUT"
    assert C5_FIXTURE["provenance"]["provider_requests_made"] == 0
    assert C5_FIXTURE["provenance"]["holdout_posts_used"] == 0


@pytest.mark.parametrize("key,name", EXAMPLES, ids=[name for _, name in EXAMPLES])
def test_the_committed_example_matches_the_regenerated_record(key, name):
    committed = json.loads((SAMPLES / name).read_text(encoding="utf-8"))
    assert regenerate(key) == committed


def test_no_example_carries_a_real_dataset_post():
    keys = {test["key"] for test in
            json.loads((BACKEND / "app" / "ai_test_set_v5_dataset.json")
                       .read_text(encoding="utf-8"))["tests"]}
    for _, name in EXAMPLES:
        record = json.loads((SAMPLES / name).read_text(encoding="utf-8"))
        text = record["source"]["text"]
        assert not any(key in text for key in keys)
        assert record["source"]["input_stream"] == "SOCIAL_LISTENING"


def test_the_examples_carry_an_assessed_c5_status():
    for _, name in EXAMPLES:
        record = json.loads((SAMPLES / name).read_text(encoding="utf-8"))
        assert record["contract"] == "C5_UNIFIED_ASSESSMENT_20261229_1"
        assert record["c5_status"] == "ASSESSED_C5"
        assert record["legal_status"] == "NOT_ASSESSED"
        assert record["violation_established"] is False
