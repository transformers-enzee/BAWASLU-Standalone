"""R03 is the violation vocabulary and R04 is the legal-reference vocabulary, kept apart.

These are integration tests: each one runs the production C5 pipeline over a synthetic post and
a mocked answer, then asserts a separation property on the record it produced - the same registry
version in Phase 1 and in the P203 plan, a registry record behind every accepted category, R04
references that never become categories, and no approval, liability or automatic referral
anywhere in the record.

No provider request is made, nothing is written, and no test asserts model accuracy.
"""
import json
from pathlib import Path

import pytest

from app import assessment_c5_contract_20261229 as c5c
from app import assessment_c5_violations_20261229 as claims
from app import assessment_context_c4_20261225 as c4
from app import assessment_layer1_c5_20261229 as layer
from app.assessment_methodology_20261207 import BR, ER, VIOLATIONS
from app.assessment_phase1_contract_20261207 import NAMED, SCREEN_QUESTIONS

BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND / "tests" / "fixtures"
DRAFT = json.loads((BACKEND / "app" /
                    "assessment_reference_seed_20261207_draft2.json").read_text(
                        encoding="utf-8"))
R03 = {row["id"]: row for row in DRAFT["registries"]["R03"]["records"]}
R04 = {row["id"]: row for row in DRAFT["registries"]["R04"]["records"]}

C5_FIXTURE = json.loads((FIXTURES / "c5_pipeline_fixtures_20261229.json").read_text(
    encoding="utf-8"))
PIPE_FIXTURE = json.loads((FIXTURES / "c4_unified_pipeline_fixtures_20261229.json").read_text(
    encoding="utf-8"))
CASES = {case["key"]: case for case in C5_FIXTURE["cases"]}
PIPE = {case["key"]: case for case in PIPE_FIXTURE["cases"]}
ROWS = PIPE_FIXTURE["candidates"]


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


def run(key, **c5_kwargs):
    case = CASES[key]
    answer = dict(wire(case), contract=c5c.CONTRACT)
    answer.update(case["c5"])
    out = layer.run(source(case)["post"],
                    layer.replay_sender(answer, candidate_rows=ROWS, **c5_kwargs))
    assert out["ok"] is True, out.get("detail") or out.get("error")
    return out["record"]


# --- the two registries ---------------------------------------------------------------------

def test_the_two_registries_hold_disjoint_vocabularies():
    assert not set(R03) & set(R04)
    assert set(R04) == {"LEG01", "LEG02", "LEG03", "LEG04"}
    assert set(VIOLATIONS) == set(R03)
    for code in R04:
        assert code not in VIOLATIONS
        assert R04[code]["status"] == "DRAFT_NOT_APPROVED"


def test_no_r03_record_carries_a_legal_mapping_or_an_approval():
    assert DRAFT["active"] is False
    for code, row in R03.items():
        assert row["status"] == "DRAFT_NOT_APPROVED", code
        assert row["legal_mappings"] == [], code
        assert row["evidence_requirements"], code
    assert set(R04["LEG01"]) >= {"id", "label", "status", "provisions"}


def test_the_c5_schema_offers_only_violation_codes():
    enum = c5c.wire_schema()["properties"]["type_claims"]["items"]["properties"]["code"]["enum"]
    assert enum == list(VIOLATIONS)
    assert not set(enum) & set(R04)


# --- Phase 1 --------------------------------------------------------------------------------

def test_every_accepted_category_has_a_registry_record_behind_it():
    record = run("C5-01")
    block = record["violation_claims"]
    assert block["possible_types"], "the fixture shortlists a type"
    for row in block["accepted_types"]:
        registry = R03[row["code"]]
        assert row["registry_status"] == registry["status"] == "DRAFT_NOT_APPROVED"
        assert row["registry_version"] == DRAFT["version"]
        assert row["evidence_requirements"] == registry["evidence_requirements"]
        assert row["evidence"] and row["evidence"][0]["quote"]
    for row in block["proposals"]:
        assert row["code"] in R03
        assert row["definition"] and row["exclusion"] is not None


def test_phase_1_and_the_p203_plan_read_the_same_registry_version():
    record = run("C5-01")
    block = record["violation_claims"]
    # Phase 1: every proposal names the R03 bundle it was validated against.
    assert {row["registry_version"] for row in block["proposals"]} == {DRAFT["version"]}
    # The planner validates against the same vocabulary, so a planned type is a Phase 1 type.
    assert set(VIOLATIONS) == set(R03)
    p203 = next(row for row in record["phase2"]["triggers"] if row["code"] == "P203")
    planned = set(p203.get("targeted_types") or [])
    assert planned <= set(R03)
    assert planned <= set(block["possible_types"])
    assert planned == set(row["code"] for row in block["accepted_types"])
    assert p203["execution_allowed"] is False
    assert p203["registry_lookup_sufficient"] is True
    # The record's own registry identity is the cache identity of the run, kept separate from
    # the R03 bundle version the claims cite.
    assert "registry_version" in record["versions"]


def test_an_r04_reference_is_never_a_violation_category():
    post = "Panitia diduga melanggar aturan kampanye di Kelurahan Rungkut."
    answer = {"contract": c5c.CONTRACT, "actors": [], "confidence": {},
              "type_claims": [{"code": "LEG02", "claim_nature": "ALLEGATION",
                               "quote": "Panitia diduga melanggar aturan kampanye",
                               "reported_act": "melanggar aturan kampanye",
                               "event_ref": "", "actors": [], "taxonomy_gap": ""}]}
    with pytest.raises(ValueError):
        c5c.validate_c5(answer, post)
    block = claims.claim_block(post, [{"code": "LEG02", "claim_nature": "ALLEGATION",
                                       "quote": "Panitia diduga melanggar aturan kampanye",
                                       "reported_act": "melanggar aturan kampanye",
                                       "event_ref": "", "actors": []}], {"actors": []})
    assert block["proposals"] == []
    assert block["rejected"] == [{"code": "LEG02", "reason": "NOT_A_REGISTRY_IDENTITY"}]


def test_a_production_run_withholds_a_draft_category_without_authorization():
    record = run("C5-01", classification_mode="PRODUCTION")
    block = record["violation_claims"]
    assert block["possible_types"] == []
    assert block["restricted_classification"]["applied"] is False
    assert all(row["status"] == claims.PENDING_AUTHORIZATION for row in block["proposals"])
    assert all(row["registry_status"] == "DRAFT_NOT_APPROVED" for row in block["proposals"])


def test_an_authorized_production_run_still_establishes_no_liability():
    record = run("C5-01", classification_mode="PRODUCTION",
                 classification_authorization={"matter_id": "MATTER-OFFLINE-1",
                                               "approved_by": "OFFLINE_TEST_AUTHORIZATION"})
    block = record["violation_claims"]
    assert block["restricted_classification"]["applied"] is True
    assert all(row["registry_status"] == "DRAFT_NOT_APPROVED" for row in block["proposals"])
    assert all(row["legal_status"] == "NOT_ASSESSED" for row in block["proposals"])
    assert all(row["confirmed_finding"] is False for row in block["proposals"])
    assert record["legal_status"] == "NOT_ASSESSED"
    assert record["violation_established"] is False
    assert record["publication_allowed"] is False


def test_the_record_never_carries_an_approval_or_an_automatic_referral():
    record = run("C5-01")
    payload = json.dumps(record)
    assert '"APPROVED"' not in payload
    assert "HUMAN_CONFIRMED" not in payload
    review = record["review"]
    assert review["automatic_referral"] is False
    assert review["review_task_created"] is False
    assert review["human_review_module_touched"] is False
    assert record["violation_established"] is False
    assert record["human_verification_required"] is True
    assert record["phase2"]["execution_allowed"] is False
    assert record["phase2"]["provider_calls_executed"] in (0, False)


def test_a_record_built_from_a_c4_answer_reports_no_category_at_all():
    """C4 compatibility: no claim block, so no R03 category is read out of a C4 field."""
    record = run("C5-01", )
    assert record["c5_status"] == "ASSESSED_C5"
    compat = c5c.from_c4(wire(CASES["C5-01"]))
    assert compat["c5"]["compatibility_status"] == "NOT_ASSESSED_C4_COMPATIBILITY"
    assert compat["c5"]["type_claims"] == []
