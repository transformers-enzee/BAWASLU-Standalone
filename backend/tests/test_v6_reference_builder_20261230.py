"""Offline tests for the reference builder's internal consistency guard."""
import copy

import pytest

from app import v6_reference_builder_20261230 as builder
from app import v6_review_20261230 as review

REGISTRY_ROWS = [{"id": "1", "name": "Budi Santoso", "aliases": ["Budi"], "province": "",
                  "regency_city": "", "participations": [], "channels": []}]

TEXT = ("KPU Kota Contoh menetapkan jadwal pemungutan suara pada 27 November. "
        "Bawaslu Kota Contoh melakukan pengawasan di setiap TPS. "
        "Budi Santoso diduga menyisipkan klausul ke dalam draf peraturan.")

OVERLAY = {
    "categories": ["ELECTORAL_OPERATIONS"],
    "screening": {"status": "POSSIBLE", "possible_types": ["V24"], "needs_context_types": [],
                  "reason": "synthetic"},
    "r03": {"proposed": [{"code": "V24", "label": "synthetic", "status": "POSSIBLE",
                          "registry_status": "DRAFT_NOT_APPROVED", "reported_act": "synthetic",
                          "evidence": "synthetic", "reviewer_check": "synthetic"}],
            "rule": "one category"},
    "claim": {"speaker": "synthetic", "nature": "ALLEGATION", "alleged_actor": None},
    "dates": {"dates": [], "temporal_precision": "NONE"},
    "unknowns": ["the actor"],
    "people": [{"display": "Budi", "mentions": ["Budi Santoso", "Budi"]}],
}


def _reference(overlay=None):
    return builder.build_reference(TEXT, REGISTRY_ROWS, overlay or OVERLAY,
                                   review.registry_records()["criteria"])


def test_a_freshly_built_reference_carries_no_internal_contradiction():
    reference = _reference()
    assert builder.consistency(reference) == []
    assert reference["relevance"]["proposed"]["label"] in ("ELECTORAL", "BOTH")
    assert reference["jurisdiction"]["primary"] == "PEMILU"


def test_the_overall_outcome_is_derived_and_marked_as_such():
    reference = _reference()
    relevance = reference["relevance"]
    assert relevance["basis_kind"] == "DERIVED_FROM_CRITERIA"
    assert relevance["proposed"]["derived_by"].startswith("C4_OVERALL_RELEVANCE_")
    assert relevance["proposed"]["legacy_label"] == "RELEVANT"


def test_a_stated_outcome_that_contradicts_the_criteria_is_caught():
    reference = _reference()
    reference["relevance"]["proposed"]["label"] = "IRRELEVANT"
    issues = builder.consistency(reference)
    assert any(issue["issue"] == "OVERALL_RELEVANCE_INCONSISTENT" for issue in issues)


def test_a_matched_candidate_without_a_registry_id_is_caught():
    reference = _reference()
    reference["candidate_identity"]["proposed"][0]["candidate_id"] = None
    issues = builder.consistency(reference)
    assert any(issue["issue"] == "MATCHED_WITHOUT_REGISTRY_ID" for issue in issues)


def test_an_unresolved_identity_without_its_observed_name_is_caught():
    reference = _reference({"people": [{"display": "Seseorang", "mentions": ["Budi Santoso"]}]})
    row = reference["candidate_identity"]["proposed"][0]
    row["identity_status"] = "UNREGISTERED_UNRESOLVED"
    row["observed_identities"] = []
    issues = builder.consistency(reference)
    assert any(issue["issue"] == "UNRESOLVED_WITHOUT_OBSERVED_IDENTITY" for issue in issues)


def test_an_institution_listed_as_a_location_is_caught():
    reference = _reference()
    reference["geography"]["proposed"].append(
        {"mention": "KPU", "role": "ELECTION_LOCATION", "reason": "synthetic"})
    reference["geography"]["proposed"].append(
        {"mention": "KPU", "role": "INSTITUTION_NAME", "reason": "synthetic"})
    issues = builder.consistency(reference)
    assert any(issue["issue"] == "INSTITUTION_TREATED_AS_LOCATION" for issue in issues)


def test_hr03_without_an_authorised_matter_is_caught():
    reference = _reference()
    reference["screening"]["proposed"]["status"] = "NEEDS_CONTEXT"
    reference["human_review"]["proposed"]["recommendation"] = "HR03_CRITICAL_INCOMPLETE_INFORMATION"
    issues = builder.consistency(reference)
    assert any(issue["issue"] == "HR03_WITHOUT_AUTHORIZED_MATTER" for issue in issues)


def test_the_phase2_plan_never_authorizes_or_makes_a_call():
    plan = _reference()["phase2"]["proposed"]
    assert plan["execution_allowed"] is False
    assert plan["provider_call_made"] is False


def test_the_built_reference_is_proposed_and_never_confirmed():
    reference = _reference()
    assert reference["status"] == "PROPOSED_AI_ASSISTED"
    assert reference["provenance"].startswith("AI-assisted proposal")
    for field in review.case_fields({"text": TEXT, "proposed_reference": reference},
                                    review.registry_records())[0]:
        assert field["status"] == "PROPOSED_AI_ASSISTED"
