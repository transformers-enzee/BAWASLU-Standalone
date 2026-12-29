"""The committed C5 example records are exactly what the offline pipeline produces.

Each example under ``docs/architecture/samples`` is regenerated from the real calibration post
text and the fixture's authored C5 answer, through
:func:`assessment_layer1_c5_20261229.run` - the function a paid round calls - with only the
provider call replaced. The regenerated record must equal the committed file, so an example can
never drift from the code that produced it.

No provider request is made, no holdout post is used and nothing is written to the repository.
"""
import json
from pathlib import Path

import pytest

from app import assessment_c4_replay_20261229 as replay
from app import assessment_c5_contract_20261229 as c5c
from app import assessment_context_c4_20261225 as c4
from app import assessment_layer1_c5_20261229 as layer
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import NAMED, SCREEN_QUESTIONS

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
FIXTURE = json.loads((BACKEND / "tests" / "fixtures" /
                      "c5_real_text_candidate_fixtures_20261229.json").read_text(encoding="utf-8"))
CASES = FIXTURE["cases"]
C4_FIXTURE = json.loads((BACKEND / "tests" / "fixtures" /
                         "c4_real_text_candidate_fixtures_20261229.json").read_text(
                             encoding="utf-8"))
C4_CASES = {case["dataset_key"]: case for case in C4_FIXTURE["cases"]}
TEXTS = replay.dataset_texts()
BASE_REGISTRY = replay.load()["registry"]


def _calibration_keys():
    from app import ai_test_set_v5_20261225 as v5

    dataset = json.loads((BACKEND / "app" / "ai_test_set_v5_dataset.json")
                         .read_text(encoding="utf-8"))
    return set(v5.split(dataset)["calibration"])


CALIBRATION = _calibration_keys()


def wire(case):
    """The C4 answer the real-text fixture authored for this post, in the frozen shape."""
    states, support = {}, []
    for code in ER + BR:
        spec = (case.get("relevance") or {}).get(code)
        states[code] = spec["state"] if spec else "N"
        if spec and spec.get("quote"):
            support.append({"ref": code, "reason_en": "Authored fixture reason.",
                            "reason_id": "Alasan fixture.", "quote": spec["quote"]})
    for code in NAMED:
        spec = (case.get("screening") or {}).get(code)
        states[code] = spec["letters"] if spec else "NNNN"
        for question in SCREEN_QUESTIONS:
            quote = (spec.get("quotes") or {}).get(question) if spec else None
            if quote:
                support.append({"ref": code + "." + question,
                                "reason_en": "Authored fixture reason.",
                                "reason_id": "Alasan fixture.", "quote": quote})
    return {"contract": c4.WIRE_CONTRACT, "states": states, "support": support,
            "others": case.get("others", "NNN"), "context": case["context"]}


def registry(case):
    rows = [dict(row, aliases=list(row.get("aliases") or [])) for row in BASE_REGISTRY]
    if case.get("use_alias_registry"):
        for row in rows:
            extra = FIXTURE["alias_additions"].get(row["name"]) or []
            row["aliases"] = sorted(set(row["aliases"]) | set(extra))
    return rows


def answer(case):
    payload = dict(wire(C4_CASES[case["dataset_key"]]), contract=c5c.CONTRACT)
    payload.update(case["c5"])
    return payload


def regenerate(case):
    out = layer.run(TEXTS[case["dataset_key"]],
                    layer.replay_sender(answer(case), candidate_rows=registry(case)))
    assert out["ok"] is True, out.get("detail") or out.get("error")
    return out["record"]


def test_the_fixture_uses_calibration_posts_and_authored_answers_only():
    assert FIXTURE["provenance"]["answers"] == "AUTHORED_FOR_TEST_NOT_PROVIDER_OUTPUT"
    assert FIXTURE["provenance"]["paid_requests_made_for_this_fixture"] == 0
    assert FIXTURE["provenance"]["holdout_posts_used"] == 0
    for case in CASES:
        assert case["dataset_key"] in CALIBRATION, case["dataset_key"]


@pytest.mark.parametrize("case", CASES, ids=[case["key"] for case in CASES])
def test_the_committed_example_matches_the_regenerated_record(case):
    committed = json.loads((ROOT / case["example"]).read_text(encoding="utf-8"))
    assert regenerate(case) == committed


def test_the_examples_carry_an_assessed_c5_status():
    for case in CASES:
        record = json.loads((ROOT / case["example"]).read_text(encoding="utf-8"))
        assert record["contract"] == "C5_UNIFIED_ASSESSMENT_20261229_1"
        assert record["c5_status"] == "ASSESSED_C5"
        assert record["legal_status"] == "NOT_ASSESSED"
        assert record["violation_established"] is False
