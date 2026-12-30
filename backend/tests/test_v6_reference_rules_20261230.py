"""Offline tests for the role, geography, review-recommendation and Phase 2 rules."""
import pytest

from app import v6_reference_rules_20261230 as rules

REGISTRY = [{"id": "1", "name": "Budi Santoso", "aliases": ["Budi"], "province": "",
             "regency_city": "", "participations": [], "channels": []}]


def _roles(text, mention):
    return [item["role"] for item in rules.involvement(text, mention)["roles"]]


def test_a_witness_in_a_reported_investigation_is_not_a_suspect():
    text = "KPK memeriksa Budi sebagai saksi dalam perkara Bank Contoh."
    result = rules.involvement(text, "Budi")
    assert result["primary"] == rules.WITNESS_IN_INVESTIGATION
    assert rules.SUBJECT_OF_ALLEGATION not in _roles(text, "Budi")
    assert "does not make this person a suspect" in result["note"]


def test_a_victim_or_target_is_not_a_perpetrator():
    text = "Korban bernama Budi menderita kerugian akibat kejadian itu."
    assert rules.AFFECTED_INDIVIDUAL in _roles(text, "Budi")
    assert rules.ALLEGED_ACTOR not in _roles(text, "Budi")


def test_a_beneficiary_of_a_decision_did_not_make_it():
    text = "Pasal itu diduga disisipkan untuk meloloskan Calon A sebagai calon wakil presiden."
    result = rules.involvement(text, "Calon A")
    assert result["primary"] == rules.BENEFICIARY_OF_DECISION
    assert rules.SUBJECT_OF_ALLEGATION not in _roles(text, "Calon A")
    assert "does not say this person made it" in result["note"]


def test_an_alleged_actor_needs_the_name_before_the_cue_and_a_conduct_word():
    text = "Budi diduga menyisipkan pasal tersebut ke dalam draf."
    assert rules.ALLEGED_ACTOR in _roles(text, "Budi")


def test_a_name_that_does_not_appear_gets_no_role():
    result = rules.involvement("Tidak ada nama di sini.", "Budi")
    assert result["roles"] == [] and result["primary"] is None


def test_a_historical_office_is_not_an_incident_location():
    text = ("Ia adalah mantan gubernur Jawa Barat. Kekalahannya pada Pilkada Jakarta menjadi "
            "awal persoalan. KPK memeriksa RS sebagai saksi dalam perkara Bank Contoh.")
    places = {item["mention"]: item["role"] for item in rules.geography(text)}
    assert places["Jawa Barat"] == rules.HISTORICAL_OFFICE
    assert places["Jakarta"] == rules.ELECTION_LOCATION


def test_a_bank_or_organisation_is_not_a_jurisdiction():
    text = "KPK memeriksa seorang saksi dalam perkara Bank Contoh."
    places = {item["mention"]: item["role"] for item in rules.geography(text)}
    assert places["Bank Contoh"] == rules.INSTITUTION_NAME
    assert rules.provincial_attribution(rules.geography(text))["province"] is None


def test_an_election_location_does_not_become_the_investigation_location():
    text = "Ia kalah pada Pilkada Jakarta. Pemeriksaan saksi berlangsung di Kota Contoh."
    places = {item["mention"]: item["role"] for item in rules.geography(text)}
    assert places["Jakarta"] == rules.ELECTION_LOCATION
    assert "Jakarta" == "Jakarta"


def test_an_unregistered_name_stays_unresolved_with_its_observed_identity():
    result = rules.identity("Budi Hartono", REGISTRY)
    assert result["identity_status"] == "UNREGISTERED_UNRESOLVED"
    assert result["r01_status"] == "UNRESOLVED"
    assert result["observed_identity"] == "Budi Hartono"
    assert result["candidate_id"] is None


def test_a_registry_name_or_alias_resolves_to_its_registry_id():
    assert rules.identity("Budi Santoso", REGISTRY)["candidate_id"] == "1"
    assert rules.identity("Budi", REGISTRY)["candidate_id"] == "1"


def test_an_ambiguous_registry_match_is_not_resolved_by_choice():
    registry = REGISTRY + [{"id": "2", "name": "Budi", "aliases": [], "province": "",
                            "regrency_city": ""}]
    result = rules.identity("Budi", registry)
    assert result["identity_status"] == "AMBIGUOUS"
    assert result["r01_status"] == "UNRESOLVED"


def test_hr03_is_not_assigned_for_an_opinion_or_a_generic_allegation():
    for screening, categories, nature in (("NEEDS_CONTEXT", [], "REPORTED_ALLEGATION"),
                                          ("NONE", [], "OPINION"),
                                          ("NEEDS_CONTEXT", [], "GENERAL_DISCUSSION")):
        result = rules.review_recommendation(
            screening_status=screening, categories=categories, claim_nature=nature,
            unknowns=["the act", "the actor"])
        assert result["recommendation"] == rules.NONE, (screening, nature)
        assert result["material_gap"] is False


def test_hr03_needs_an_authorised_matter_and_a_material_gap():
    result = rules.review_recommendation(
        screening_status="POSSIBLE", categories=["V24"], claim_nature="ALLEGATION",
        unknowns=["the actor", "the act"])
    assert result["recommendation"] == rules.HR03
    assert result["material_gap"] is True
    assert "actor" in result["missing"]


def test_hr02_is_the_recommendation_when_the_evidence_is_complete():
    result = rules.review_recommendation(
        screening_status="POSSIBLE", categories=["V24"], claim_nature="ALLEGATION",
        unknowns=[])
    assert result["recommendation"] == rules.HR02


def test_p203_is_blocked_without_a_scope_authorisation():
    plan = rules.phase2(screening_status="POSSIBLE", categories=["V24"],
                        unknowns=["the actor"], scope_authorized=False)
    assert plan["P203"] == "BLOCKED_NO_SCOPE_AUTHORIZATION"
    assert plan["execution_allowed"] is False
    assert plan["provider_call_made"] is False
    assert plan["requires"] == "BAWASLU_AIA_PHASE2_DETAILED_VIOLATION_SCOPE_APPROVAL"


def test_p203_is_only_planned_when_scope_category_and_material_evidence_all_hold():
    plan = rules.phase2(screening_status="POSSIBLE", categories=["V24"],
                        unknowns=["the actor"], scope_authorized=True)
    assert plan["P203"] == "PLANNED_NOT_EXECUTED"
    assert plan["execution_allowed"] is False
    assert plan["provider_call_made"] is False


def test_p203_is_skipped_without_a_shortlisted_category():
    plan = rules.phase2(screening_status="NEEDS_CONTEXT", categories=[],
                        unknowns=["the act"], scope_authorized=True)
    assert plan["P203"] == "SKIPPED"


def test_p203_is_skipped_when_no_material_evidence_remains():
    plan = rules.phase2(screening_status="POSSIBLE", categories=["V24"], unknowns=[],
                        scope_authorized=True)
    assert plan["P203"] == "SKIPPED"
