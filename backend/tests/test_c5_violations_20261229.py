"""C5 per-type claim interpretation: nature, support, independence and the restricted gate."""
import pytest

from app import assessment_c5_violations_20261229 as claims
from app.assessment_methodology_20261207 import VIOLATIONS

POST = ("Budi Santoso diduga membagikan uang kepada warga di Kelurahan Rungkut. Pejabat desa "
        "diduga memakai anggaran desa untuk kampanye. Bimtek membahas cara mengenali politik "
        "uang. Jika seorang calon membagikan uang, itu termasuk pelanggaran. Warga menyebut "
        "dugaan pelanggaran.")
ACTORS = {"actors": [
    {"mention": "Budi Santoso", "canonical_name": "Budi Santoso", "candidate_id": "C-1",
     "identity_status": "MATCHED", "primary_role": "SUBJECT_OF_ALLEGATION"},
]}
C4_SCREENING = {"status": "POSSIBLE", "possible_types": ["V08"],
                "needs_context_types": [], "derivation_version": "C4_SCREENING_DERIVATION_20261229_2",
                "types": {"V08": {"status": "POSSIBLE", "evidence": "Budi Santoso diduga "
                                                               "membagikan uang kepada warga",
                                  "claim_status": "REPORTED_ALLEGATION"}}}


def claim(code="V08", nature="ALLEGATION", quote="Budi Santoso diduga membagikan uang kepada warga",
          act="membagikan uang kepada warga", event_ref="", actors_=()):
    return {"code": code, "claim_nature": nature, "quote": quote, "reported_act": act,
            "event_ref": event_ref, "actors": list(actors_)}


def interpret(rows, **kwargs):
    diagnostics = kwargs.pop("diagnostics", [])
    return claims.claim_block(POST, rows, ACTORS, relevance_label="RELEVANT",
                              diagnostics=diagnostics, **kwargs)


def proposal(block, code="V08"):
    return next(row for row in block["proposals"] if row["code"] == code)


@pytest.mark.parametrize("nature,status", [
    ("ALLEGATION", "POSSIBLE"),
    ("OFFICIAL_FINDING", "POSSIBLE"),
    ("GENERAL_DISCUSSION", "NEEDS_CONTEXT"),
    ("TRAINING_OR_EDUCATION", "NONE"),
    ("HYPOTHETICAL", "NONE"),
    ("UNCLEAR", "NEEDS_CONTEXT"),
])
def test_the_nature_of_the_statement_decides_the_status(nature, status):
    block = interpret([claim(nature=nature)])
    row = proposal(block)
    assert row["status"] == status
    assert row["claim_nature"] == nature
    assert row["reason"]
    assert block["natures"][nature] == 1


def test_a_bare_allegation_phrase_is_not_a_category():
    diagnostics = []
    block = interpret([claim(quote="Warga menyebut dugaan pelanggaran",
                             act="dugaan pelanggaran")], diagnostics=diagnostics)
    row = proposal(block)
    assert row["status"] == "NEEDS_CONTEXT"
    assert "GENERIC_ALLEGATION_NO_ACT" in row["support"]["failures"]
    assert row["support"]["adequate"] is False
    assert block["status"] == "NEEDS_CONTEXT"
    assert block["possible_types"] == []


def test_a_reported_act_without_detail_is_not_a_category():
    block = interpret([claim(act="pelanggaran")])
    assert proposal(block)["status"] == "NEEDS_CONTEXT"
    assert "REPORTED_ACT_TOO_GENERIC" in proposal(block)["support"]["failures"]


def test_a_supported_allegation_records_its_checks_and_evidence():
    block = interpret([claim(actors_=["Budi Santoso"])])
    row = proposal(block)
    assert row["status"] == "POSSIBLE"
    assert row["quote"] in POST
    assert row["reported_act"] == "membagikan uang kepada warga"
    assert row["support"]["checks"]["excerpt_verbatim"] is True
    assert row["support"]["failures"] == []
    assert row["actors"][0]["canonical_name"] == "Budi Santoso"
    assert row["confirmed_finding"] is False
    assert row["legal_status"] == "NOT_ASSESSED"
    assert block["violation_established"] is False
    assert block["autonomous_enforcement"] is False


def test_an_unknown_actor_mention_is_dropped_not_invented():
    diagnostics = []
    block = interpret([claim(actors_=["Budi Santoso", "Orang Lain"])], diagnostics=diagnostics)
    assert [row["mention"] for row in proposal(block)["actors"]] == ["Budi Santoso"]
    assert any(item["code"] == "C5_CLAIM_ACTOR_UNKNOWN" for item in diagnostics)


def test_a_code_outside_the_registry_is_rejected_and_recorded():
    diagnostics = []
    block = interpret([claim(code="V77")], diagnostics=diagnostics)
    assert block["proposals"] == []
    assert block["rejected"] == [{"code": "V77", "reason": "NOT_A_REGISTRY_IDENTITY"}]
    assert any(item["code"] == "C5_TYPE_NOT_IN_REGISTRY" for item in diagnostics)


def test_several_categories_are_independent_only_when_their_evidence_differs():
    diagnostics = []
    block = interpret([
        claim(code="V08"),
        claim(code="V10", quote="Pejabat desa diduga memakai anggaran desa untuk kampanye",
              act="memakai anggaran desa untuk kampanye"),
        claim(code="V20"),
    ], diagnostics=diagnostics)
    rows = {row["code"]: row for row in block["proposals"]}
    assert rows["V08"]["independent"] is True
    assert rows["V10"]["independent"] is True
    assert rows["V20"]["independent"] is False
    assert rows["V20"]["duplicate_of"] == "V08"
    assert block["independent_categories"] == ["V08", "V10"]
    assert any(item["code"] == "C5_CLAIM_NOT_INDEPENDENT" for item in diagnostics)
    assert block["possible_types"] == ["V08", "V10", "V20"]


def test_every_proposal_is_a_registry_identity_with_its_definition():
    block = interpret([claim()])
    row = proposal(block)
    assert row["code"] in VIOLATIONS
    assert row["label"] and row["definition"] and row["exclusion"]
    assert row["registry_status"] == "DRAFT_NOT_APPROVED"


def test_evaluation_mode_produces_the_proposal():
    block = interpret([claim()])
    assert block["restricted_classification"]["mode"] == "EVALUATION"
    assert block["restricted_classification"]["applied"] is True
    assert block["possible_types"] == ["V08"]


def test_production_mode_withholds_the_proposal_without_authorization():
    block = interpret([claim()], classification_mode="PRODUCTION")
    row = proposal(block)
    assert block["status"] == claims.PENDING_AUTHORIZATION
    assert block["possible_types"] == []
    assert row["status"] == claims.PENDING_AUTHORIZATION
    assert row["provisional_status"] == "POSSIBLE"
    assert block["restricted_classification"]["authorization_established"] is False
    assert claims.validate_claim_block(block) is True


def test_production_mode_with_authorization_produces_the_proposal():
    block = interpret([claim()], classification_mode="PRODUCTION",
                      classification_authorization={"matter_id": "M-1",
                                                    "approved_by": "OFFICER"})
    assert block["status"] == "POSSIBLE"
    assert block["restricted_classification"]["applied"] is True
    assert block["restricted_classification"]["authorization_established"] is True


def test_an_incomplete_authorization_is_refused():
    with pytest.raises(ValueError):
        interpret([claim()], classification_mode="PRODUCTION",
                  classification_authorization={"matter_id": "M-1"})
    with pytest.raises(ValueError):
        interpret([claim()], classification_mode="SOMETHING")


def test_the_agreement_with_the_c4_fold_is_recorded_not_reconciled():
    agree = interpret([claim()], c4_possible=["V08"])
    assert agree["agreement_with_c4"]["verdict"] == "FULL"
    disagree = interpret([claim()], c4_possible=["V10"])
    assert disagree["agreement_with_c4"]["verdict"] == "DISAGREEMENT"
    assert disagree["agreement_with_c4"]["only_c4"] == ["V10"]
    assert disagree["agreement_with_c4"]["only_c5"] == ["V08"]
    # Neither read is deleted to make them agree.
    assert disagree["possible_types"] == ["V08"]


def test_a_possible_type_on_an_irrelevant_post_is_recorded_as_a_scope_conflict():
    block = claims.claim_block(POST, [claim()], ACTORS, relevance_label="IRRELEVANT")
    assert block["scope_conflict"] is True


def test_the_merged_view_keeps_the_c4_fold_and_adds_the_c5_read():
    block = interpret([claim(code="V10", quote="Pejabat desa diduga memakai anggaran desa untuk "
                                               "kampanye",
                             act="memakai anggaran desa untuk kampanye")])
    merged = claims.screening_view(block, C4_SCREENING)
    assert merged["possible_types"] == ["V08", "V10"]
    assert merged["status"] == "POSSIBLE"
    assert merged["types"]["V08"]["evidence"]  # C4's own row is untouched
    assert merged["types"]["V10"]["source"] == "C5_CLAIM_BLOCK"
    assert merged["types"]["V10"]["claim_status"] == "REPORTED_ALLEGATION"
    assert merged["merged_from"] == ["C4_SCREENING_FOLD", "C5_CLAIM_BLOCK"]


def test_the_merged_view_falls_back_to_the_c4_status():
    block = interpret([])
    merged = claims.screening_view(block, C4_SCREENING)
    assert merged["status"] == "POSSIBLE"
    assert merged["possible_types"] == ["V08"]
    assert merged["needs_context_types"] == []


def test_validate_claim_block_refuses_an_overstated_block():
    block = interpret([claim()])
    with pytest.raises(ValueError):
        claims.validate_claim_block(dict(block, violation_established=True))
    with pytest.raises(ValueError):
        claims.validate_claim_block(dict(block, autonomous_enforcement=True))
    broken = dict(block, proposals=[dict(block["proposals"][0], confirmed_finding=True)])
    with pytest.raises(ValueError):
        claims.validate_claim_block(broken)
    broken = dict(block, proposals=[dict(block["proposals"][0], code="V77")])
    with pytest.raises(ValueError):
        claims.validate_claim_block(broken)


def test_the_unassessed_block_is_not_mistaken_for_a_clear_result():
    block = claims.unassessed_block("a C4 answer carries no per-type claim")
    assert block["status"] == claims.NOT_ASSESSED
    assert block["proposals"] == []
    assert block["agreement_with_c4"]["verdict"] == "NOT_ASSESSED"
    assert claims.validate_claim_block(block) is True
    with pytest.raises(ValueError):
        claims.validate_claim_block(dict(block, proposals=[claim()]))
