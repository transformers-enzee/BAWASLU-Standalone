"""Offline tests of the shared C6 architecture: interface, registries, fields, uncertainties.

These tests pin the contract both workstreams build against. They read the real registry bundle
and real C5 records; they make no provider request and author no post text.
"""
import copy
import json

import pytest

import test_c5_unified_pipeline_20261229 as T
from app import assessment_c6_contract_20261230 as contract
from app import assessment_c6_runner_20261230 as runner
from app import assessment_unified_c5_20261229 as unified


def record(key):
    return T.run(next(item for item in T.CASES if item["key"] == key))


# --- registries ---------------------------------------------------------------------------------

def test_all_six_registries_are_named_and_read_at_their_own_state():
    snapshot = contract.registry_snapshot()
    assert set(snapshot["identifiers"]) == {"R01", "R02", "R03", "R04", "R05", "R06"}
    assert snapshot["identifiers"]["R03"] == "Violation Registry"
    assert snapshot["identifiers"]["R01"] == "Candidate Registry"
    assert snapshot["status"] == "DRAFT_NOT_APPROVED"
    assert snapshot["R03"]["status"] == "DRAFT_NOT_APPROVED"
    assert snapshot["version"]


def test_r03_carries_the_full_taxonomy_and_r04_the_legal_records():
    snapshot = contract.registry_snapshot()
    assert len(snapshot["R03"]["codes"]) == 25
    assert {"V01", "V08", "V24", "V99"} <= set(snapshot["R03"]["codes"])
    assert snapshot["R04"]["codes"] == ["LEG01", "LEG02", "LEG03", "LEG04"]
    assert "PEMILU-2024" in snapshot["R06"]["codes"]
    assert contract.reference_record("R03", "V08", snapshot)["label"] == "Money Politics"
    assert contract.reference_record("R04", "LEG99", snapshot) is None


def test_every_phase1_record_uses_only_registry_codes():
    snapshot = contract.registry_snapshot()
    for key in ("C5-01", "C5-08", "C5-19"):
        rec = record(key)
        for code in rec["screening"]["possible_types"]:
            assert code in snapshot["R03"]["codes"], (key, code)
        for code in rec["screening_merged"]["types"]:
            assert code in snapshot["R03"]["codes"], (key, code)


# --- the interface ------------------------------------------------------------------------------

def test_the_interface_is_versioned_and_carries_a_stable_digest():
    rec = record("C5-01")
    view = contract.phase1_view(rec)
    assert view["interface"] == contract.INTERFACE_VERSION
    assert view["digest"] == contract.phase1_view(rec)["digest"]
    contract.validate_phase1_view(view)
    changed = copy.deepcopy(rec)
    changed["relevance"]["criteria"]["ER01"]["state"] = "NO"
    assert contract.phase1_view(changed)["digest"] != view["digest"]


def test_the_interface_reads_a_c4_compatibility_record():
    case = next(item for item in T.CASES if item["key"] == "C5-05")
    rec = T.run_c4_answer(case)
    assert rec["c5_status"] == "C4_COMPATIBILITY_ONLY"
    view = contract.phase1_view(rec)
    assert view["c5_status"] == "C4_COMPATIBILITY_ONLY"
    assert set(view["relevance"]["criteria"]) == set(contract.ER + contract.BR)


def test_the_interface_refuses_a_failed_record_and_a_plan_that_executed():
    failed = unified.failed_record("post", ValueError("bad answer"))
    with pytest.raises(ValueError):
        contract.phase1_view(failed)
    rec = copy.deepcopy(record("C5-01"))
    rec["phase2"]["execution_allowed"] = True
    with pytest.raises(ValueError):
        contract.phase1_view(rec)


def test_the_interface_refuses_a_criterion_quote_that_is_not_in_the_post():
    rec = copy.deepcopy(record("C5-01"))
    rec["relevance"]["criteria"]["ER01"]["quote"] = "a sentence the post does not contain"
    view = contract.phase1_view(rec)
    with pytest.raises(ValueError):
        contract.validate_phase1_view(view)


# --- uncertainties ------------------------------------------------------------------------------

def test_a_clean_post_has_no_executable_uncertainty():
    rec = record("C5-03")
    rows = contract.uncertainties(rec, candidate_rows=T.ROWS)
    assert rows
    assert not any(row["executable"] for row in rows)
    assert all(row["plan_status"] in ("SKIPPED", "DEFERRED") for row in rows)


def test_a_shortlisted_type_is_executable_and_carries_its_field():
    rec = record("C5-01")
    rows = contract.uncertainties(rec, candidate_rows=T.ROWS)
    executable = [row for row in rows if row["executable"]]
    assert [row["trigger"] for row in executable] == ["P203"]
    assert executable[0]["field"] == "screening.types.V08"
    assert executable[0]["phase1_value"] == "POSSIBLE"
    contract.validate_uncertainties(rows)


def test_an_unresolved_candidate_identity_is_the_one_contextual_extension():
    rec = record("C5-04")
    rows = contract.uncertainties(rec, candidate_rows=T.ROWS)
    extension = [row for row in rows if row["basis"] == "C6_CONTEXTUAL_EXTENSION"]
    assert len(extension) == 1
    assert extension[0]["field"] == "candidates.Budi.identity"
    assert extension[0]["additional_evidence"] is True
    assert extension[0]["deterministic"] is False


def test_an_uncertainty_without_additional_evidence_is_not_executable():
    rec = record("C5-04")
    rows = contract.uncertainties(rec, candidate_rows=())
    extension = [row for row in rows if row["basis"] == "C6_CONTEXTUAL_EXTENSION"]
    assert extension and extension[0]["executable"] is False


def test_validate_uncertainties_refuses_an_out_of_scope_executable_row():
    rec = record("C5-01")
    rows = contract.uncertainties(rec, candidate_rows=T.ROWS)
    broken = copy.deepcopy(rows)
    for row in broken:
        if row["executable"]:
            row["in_scope"] = False
    with pytest.raises(ValueError):
        contract.validate_uncertainties(broken)


def test_deterministic_identity_is_narrow():
    rows = T.ROWS
    assert contract.deterministic_identity("Budi Santoso", rows) == "C-PL-01"
    assert contract.deterministic_identity("Budi", rows) is None
    assert contract.deterministic_identity("Budi", [r for r in rows if r["id"] != "C-PL-06"]) == (
        "C-PL-01")
    assert contract.deterministic_identity("Nobody", rows) is None


def test_request_id_is_deterministic_and_trigger_specific():
    view = contract.phase1_view(record("C5-01"))
    first = contract.request_id(view["digest"], "P203", "20261207-draft.1")
    assert first == contract.request_id(view["digest"], "P203", "20261207-draft.1")
    assert first != contract.request_id(view["digest"], "P204", "20261207-draft.1")
    assert first != contract.request_id(view["digest"], "P203", "20261207-draft.2")


# --- runner contract ----------------------------------------------------------------------------

def test_the_runner_refuses_a_result_whose_phase1_was_modified():
    out = runner.assess(T.base(next(c for c in T.CASES if c["key"] == "C5-03"))["post"],
                        T.answer(next(c for c in T.CASES if c["key"] == "C5-03")),
                        candidate_rows=T.ROWS)
    runner.validate(out)
    broken = copy.deepcopy(out)
    broken["phase1"]["relevance"]["label"] = "IRRELEVANT"
    with pytest.raises(ValueError):
        runner.validate(broken)
