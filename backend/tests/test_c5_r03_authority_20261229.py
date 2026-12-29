"""R03 is the single authoritative violation vocabulary, in Phase 1 and in Phase 2.

Each test names one requirement of the milestone and proves it against the production code:
the registry the runtime reads, the claim interpreter, the merged screening view and the Phase 2
planner. Nothing here makes a provider call, and no test asserts model accuracy.
"""
import json
from pathlib import Path

import pytest

from app import assessment_c5_contract_20261229 as c5c
from app import assessment_c5_violations_20261229 as claims
from app import assessment_phase2_plan_c4_20261229 as planner
from app.assessment_methodology_20261207 import VIOLATIONS

BACKEND = Path(__file__).resolve().parents[1]
DRAFT = json.loads((BACKEND / "app" /
                    "assessment_reference_seed_20261207_draft2.json").read_text(
                        encoding="utf-8"))
RECORDS = DRAFT["registries"]["R03"]["records"]
BY_ID = {row["id"]: row for row in RECORDS}

POST = ("Budi Santoso diduga membagikan uang kepada warga di Kelurahan Rungkut. Pejabat desa "
        "diduga memakai anggaran desa untuk kampanye. Warga menyebut dugaan pelanggaran.")
ACTORS = {"actors": [
    {"mention": "Budi Santoso", "canonical_name": "Budi Santoso", "candidate_id": "C-1",
     "identity_status": "MATCHED", "primary_role": "SUBJECT_OF_ALLEGATION"},
]}


def claim(code="V08", nature="ALLEGATION", quote="Budi Santoso diduga membagikan uang kepada warga",
          act="membagikan uang kepada warga", actors_=(), gap=""):
    return {"code": code, "claim_nature": nature, "quote": quote, "reported_act": act,
            "event_ref": "", "actors": list(actors_), "taxonomy_gap": gap}


def interpret(rows, **kwargs):
    return claims.claim_block(POST, rows, ACTORS, relevance_label="RELEVANT", **kwargs)


def proposal(block, code="V08"):
    return next(row for row in block["proposals"] if row["code"] == code)


# --- the registry itself ---------------------------------------------------------------------

def test_the_runtime_registry_is_24_named_types_plus_v99():
    assert len(RECORDS) == 25
    assert tuple(row["id"] for row in RECORDS) == VIOLATIONS
    assert VIOLATIONS == tuple("V%02d" % index for index in range(1, 25)) + ("V99",)


def test_every_registry_record_is_draft_not_approved_and_carries_evidence_requirements():
    for row in RECORDS:
        assert row["status"] == "DRAFT_NOT_APPROVED", row["id"]
        assert row["legal_mappings"] == [], row["id"]
        assert row["evidence_requirements"], row["id"]
    assert DRAFT["version"] == "20261207-draft.2"


def test_the_wire_schema_accepts_exactly_the_registry_codes():
    enum = c5c.wire_schema()["properties"]["type_claims"]["items"]["properties"]["code"]["enum"]
    assert enum == list(VIOLATIONS)
    strict = c5c.strict_wire_schema()["properties"]["type_claims"]["items"]["properties"][
        "code"]["enum"]
    assert strict == list(VIOLATIONS)


# --- Phase 1 --------------------------------------------------------------------------------

def test_a_proposal_carries_its_registry_record_version_and_evidence_requirements():
    row = proposal(interpret([claim()]))
    record = BY_ID["V08"]
    assert row["registry_status"] == record["status"]
    assert row["registry_version"] == DRAFT["version"]
    assert row["evidence_requirements"] == record["evidence_requirements"]
    assert row["definition"] and row["exclusion"] is not None


def test_a_code_outside_the_registry_is_rejected_not_coerced():
    diagnostics = []
    block = interpret([claim(code="X01")], diagnostics=diagnostics)
    assert block["proposals"] == []
    assert any(item["code"] == "C5_TYPE_NOT_IN_REGISTRY" for item in diagnostics)


def test_a_legal_code_from_r04_is_not_a_violation_category():
    block = interpret([claim(code="LEG02")])
    assert block["proposals"] == []
    assert not set(row["code"] for row in block["proposals"]) & {"LEG01", "LEG02", "LEG03"}


def test_two_categories_resting_on_one_excerpt_are_not_independent():
    diagnostics = []
    block = interpret([claim(code="V08"), claim(code="V10")], diagnostics=diagnostics)
    first, second = proposal(block, "V08"), proposal(block, "V10")
    assert first["independent"] is True and first["duplicate_of"] is None
    assert second["independent"] is False and second["duplicate_of"] == "V08"
    assert any(item["code"] == "C5_CLAIM_NOT_INDEPENDENT" for item in diagnostics)


def test_a_vague_allegation_is_needs_context_and_not_v99():
    block = interpret([claim(code="V99", quote="Warga menyebut dugaan pelanggaran",
                             act="dugaan pelanggaran")])
    row = proposal(block, "V99")
    assert row["status"] == "NEEDS_CONTEXT"
    assert "GENERIC_ALLEGATION_NO_ACT" in row["support"]["failures"]
    assert block["possible_types"] == []


def test_v99_is_a_category_only_with_a_stated_taxonomy_gap():
    gap = ("Petugas membagikan kartu undangan rapat desa kepada warga; itu di luar kategori R03 "
           "yang ada.")
    block = interpret([claim(code="V99", gap=gap)])
    row = proposal(block, "V99")
    assert row["status"] == "POSSIBLE"
    assert row["registry_status"] == "DRAFT_NOT_APPROVED"
    assert row["taxonomy_gap"]["adequate"] is True
    # Without a stated gap the catch-all is not a category.
    without = interpret([claim(code="V99")])
    assert proposal(without, "V99")["status"] == "NEEDS_CONTEXT"
    assert without["possible_types"] == []
    assert proposal(without, "V99")["support"]["failures"] == ["V99_TAXONOMY_GAP_MISSING"]


def test_restricted_classification_stays_pending_without_authorization():
    block = interpret([claim()], classification_mode="PRODUCTION")
    row = proposal(block)
    assert row["status"] == "NOT_ASSESSED_PENDING_AUTHORIZATION"
    assert block["possible_types"] == []
    assert block["violation_established"] is False


def test_an_authorization_record_is_what_unlocks_restricted_classification():
    block = interpret([claim()], classification_mode="PRODUCTION",
                      classification_authorization={
                          "matter_id": "MATTER-OFFLINE-1",
                          "approved_by": "OFFLINE_TEST_AUTHORIZATION"})
    assert proposal(block)["status"] == "POSSIBLE"


def test_the_merged_view_keeps_the_c4_fold_and_adds_the_c5_read():
    c4 = {"status": "POSSIBLE", "possible_types": ["V08"], "needs_context_types": [],
          "types": {"V08": {"status": "POSSIBLE", "evidence": "Budi Santoso diduga "
                                                            "membagikan uang kepada warga"}}}
    merged = claims.screening_view(interpret([claim()]), c4)
    assert "V08" in merged["possible_types"]
    assert set(merged["types"]) <= set(VIOLATIONS)


# --- Phase 2 --------------------------------------------------------------------------------

def test_p203_shortlists_only_registry_codes_and_retrieves_no_record_itself():
    screening = {"possible_types": ["V08"], "needs_context_types": []}
    row = planner.violation_trigger(screening, in_scope=True)
    assert row["status"] == planner.ELIGIBLE
    assert row["targeted_types"] == ["V08"]
    assert set(row["targeted_types"]) <= set(VIOLATIONS)
    # The planner names the registry as sufficient and executes nothing.
    assert row["registry_lookup_sufficient"] is True
    assert row["execution_allowed"] is False


def test_p203_refuses_a_category_outside_r03():
    with pytest.raises(ValueError):
        planner.violation_trigger({"possible_types": ["X01"]}, in_scope=True)


def test_a_phase2_plan_cannot_carry_a_category_outside_r03():
    block = {
        "version": planner.PLAN_VERSION,
        "status": planner.SKIPPED,
        "triggers": [{"code": code, "name": planner.TRIGGERS[code], "status": planner.SKIPPED,
                      "fields": [], "execution_allowed": False}
                     for code in planner.TRIGGERS],
        "execution_allowed": False, "provider_calls_executed": False,
        "phase1_repeat": False, "second_ai_verifier": False,
    }
    assert planner.validate_plan(block) is True
    block["triggers"][2]["targeted_types"] = ["X01"]
    with pytest.raises(ValueError):
        planner.validate_plan(block)


def test_p203_is_skipped_when_nothing_is_shortlisted():
    row = planner.violation_trigger({"possible_types": [], "needs_context_types": []},
                                    in_scope=True)
    assert row["status"] == planner.SKIPPED
    assert row["reason_code"] == "NO_SHORTLISTED_TYPE"
