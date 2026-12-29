"""The three finalized R03 classification rules, in Phase 1 and in the P203 plan.

Each test names one decision of the milestone and proves it against the production code: one
accepted category per canonical code, V99 only with a stated taxonomy gap, and a generic
allegation that stays NEEDS_CONTEXT however it is worded. The last group proves the same
decisions reach the Phase 2 planner through the merged screening view, and that P203 cannot
bypass Phase 1's registry validation.

No provider request is made, nothing is written, and no test asserts model accuracy.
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

POST = ("Budi Santoso diduga membagikan uang kepada warga di Kelurahan Rungkut. "
        "Tim relawan juga membagikan sembako kepada warga Kelurahan Rungkut. "
        "Pejabat desa diduga memakai anggaran desa untuk kampanye. "
        "Bimtek membahas cara mengenali politik uang. "
        "Misalnya seorang calon membagikan uang kepada warga. "
        "Jika seorang calon membagikan uang kepada warga, itu termasuk pelanggaran. "
        "Pengamat menilai seharusnya Bawaslu menindak pelanggaran pemilu dengan cepat. "
        "Menurut warga, ada penyimpangan di desa. "
        "Petugas desa menyegel kantor desa pada hari pemungutan suara. "
        "Warga menyebut dugaan pelanggaran.")
ACTORS = {"actors": [
    {"mention": "Budi Santoso", "canonical_name": "Budi Santoso", "candidate_id": "C-1",
     "identity_status": "MATCHED", "primary_role": "SUBJECT_OF_ALLEGATION"},
]}

MONEY = "Budi Santoso diduga membagikan uang kepada warga"
MONEY_ACT = "membagikan uang kepada warga"
FOOD = "Tim relawan juga membagikan sembako kepada warga Kelurahan Rungkut"
FOOD_ACT = "membagikan sembako kepada warga"
SEAL = "Petugas desa menyegel kantor desa pada hari pemungutan suara"
SEAL_ACT = "menyegel kantor desa"
EXAMPLE = "Misalnya seorang calon membagikan uang kepada warga"
COMMENTARY = ("Pengamat menilai seharusnya Bawaslu menindak pelanggaran pemilu dengan cepat")
GAP = ("Petugas membagikan kartu undangan rapat desa kepada warga; pembagian undangan rapat "
       "desa itu di luar kategori R03 yang ada.")


def claim(code="V08", nature="ALLEGATION", quote=MONEY, act=MONEY_ACT, gap="", actors_=()):
    return {"code": code, "claim_nature": nature, "quote": quote, "reported_act": act,
            "event_ref": "", "actors": list(actors_), "taxonomy_gap": gap}


def interpret(rows, **kwargs):
    diagnostics = kwargs.pop("diagnostics", [])
    return claims.claim_block(POST, rows, ACTORS, relevance_label="RELEVANT",
                              diagnostics=diagnostics, **kwargs)


def proposal(block, code="V08"):
    return next(row for row in block["proposals"] if row["code"] == code)


def diagnostic_codes(diagnostics):
    return [item["code"] for item in diagnostics]


# --- A. one accepted category per canonical code ---------------------------------------------

def test_a_repeated_code_is_accepted_once_and_the_repeat_is_rejected():
    diagnostics = []
    block = interpret([claim(), claim()], diagnostics=diagnostics)
    rows = [row for row in block["proposals"] if row["code"] == "V08"]
    assert len(rows) == 2
    assert [row["accepted"] for row in rows] == [True, False]
    assert rows[1]["deduplicated_into"] == "V08"
    assert block["possible_types"] == ["V08"]
    assert [row["code"] for row in block["accepted_types"]] == ["V08"]
    assert block["deduplication"]["rejected_claims"] == 1
    assert block["deduplication"]["duplicate_codes"] == ["V08"]
    assert "C5_DUPLICATE_CLAIM_REJECTED" in diagnostic_codes(diagnostics)
    assert claims.validate_claim_block(block) is True


def test_a_second_claim_on_another_excerpt_is_kept_as_supporting_evidence():
    diagnostics = []
    block = interpret([claim(), claim(quote=FOOD, act=FOOD_ACT)], diagnostics=diagnostics)
    accepted = block["accepted_types"][0]
    assert accepted["code"] == "V08"
    assert accepted["claims"] == 2 and accepted["independent_claims"] == 2
    assert [item["quote"] for item in accepted["evidence"]] == [MONEY, FOOD]
    assert block["possible_types"] == ["V08"]
    assert block["deduplication"]["merged_claims"] == 1
    assert "C5_DUPLICATE_CATEGORY_MERGED" in diagnostic_codes(diagnostics)


def test_a_duplicate_claim_never_counts_as_a_second_independent_violation():
    block = interpret([claim(), claim()])
    assert block["independent_categories"] == ["V08"]
    assert block["accepted_types"][0]["independent_claims"] == 1
    assert block["counts"]["POSSIBLE"] == 2  # both rows stay visible to a reviewer


def test_an_unsupported_duplicate_is_not_an_accepted_category():
    block = interpret([claim(quote="Warga menyebut dugaan pelanggaran", act="dugaan pelanggaran"),
                       claim()])
    rejected_row = block["proposals"][0]
    assert rejected_row["accepted"] is False
    assert rejected_row["status"] == "NEEDS_CONTEXT"
    assert [row["code"] for row in block["accepted_types"]] == ["V08"]
    assert block["accepted_types"][0]["claims"] == 1


def test_the_contract_accepts_both_claim_shapes_and_asks_for_the_gap():
    assert frozenset(c5c.TYPE_CLAIM_KEYS) in c5c.TYPE_CLAIM_KEY_SETS
    assert frozenset(c5c.TYPE_CLAIM_KEYS_V3) in c5c.TYPE_CLAIM_KEY_SETS
    schema = c5c.wire_schema()["properties"]["type_claims"]["items"]["properties"]
    assert set(schema) == set(c5c.TYPE_CLAIM_KEYS_V3)
    assert c5c.additions()["type_claims"]["items"]["taxonomy_gap"]


# --- B. V99 Others needs a stated taxonomy gap ----------------------------------------------

def test_v99_is_refused_without_a_taxonomy_gap():
    diagnostics = []
    block = interpret([claim(code="V99")], diagnostics=diagnostics)
    row = proposal(block, "V99")
    assert row["status"] == "NEEDS_CONTEXT"
    assert row["support"]["failures"] == ["V99_TAXONOMY_GAP_MISSING"]
    assert block["possible_types"] == []
    assert block["v99"] == {"proposed": 1, "accepted": False,
                            "rejections": [{"code": "V99",
                                            "reason": "V99_TAXONOMY_GAP_MISSING"}],
                            "rule": block["v99"]["rule"]}
    assert "V99_TAXONOMY_GAP_MISSING" in diagnostic_codes(diagnostics)


def test_v99_is_refused_when_the_gap_only_restates_uncertainty():
    block = interpret([claim(code="V99",
                             gap="Tidak yakin apakah ini termasuk pelanggaran, mungkin tidak "
                                 "jelas.")])
    row = proposal(block, "V99")
    assert row["status"] == "NEEDS_CONTEXT"
    assert row["support"]["failures"] == ["V99_USED_AS_UNCERTAINTY"]


def test_v99_is_refused_when_the_gap_names_no_outside_category():
    block = interpret([claim(code="V99",
                             gap="Petugas membagikan kartu undangan rapat desa kepada warga "
                                 "kemarin pagi.")])
    assert proposal(block, "V99")["support"]["failures"] == ["V99_TAXONOMY_GAP_NOT_EXPLAINED"]


def test_a_v99_with_conduct_and_a_stated_gap_is_accepted_with_its_registry_record():
    block = interpret([claim(code="V99", gap=GAP)])
    row = proposal(block, "V99")
    assert row["status"] == "POSSIBLE"
    assert row["accepted"] is True
    assert row["taxonomy_gap"]["adequate"] is True
    assert block["v99"]["accepted"] is True
    assert row["registry_status"] == "DRAFT_NOT_APPROVED"
    assert row["registry_version"] == DRAFT["version"]
    assert row["legal_status"] == "NOT_ASSESSED"


def test_a_version_2_claim_shape_cannot_produce_a_v99_category():
    legacy = {key: value for key, value in claim(code="V99").items() if key != "taxonomy_gap"}
    block = interpret([legacy])
    row = proposal(block, "V99")
    assert row["status"] == "NEEDS_CONTEXT"
    assert "V99_TAXONOMY_GAP_MISSING" in row["support"]["failures"]
    assert block["possible_types"] == []


def test_v99_is_refused_when_a_named_category_carries_the_same_conduct():
    diagnostics = []
    block = interpret([claim(code="V08"), claim(code="V99", gap=GAP)], diagnostics=diagnostics)
    row = proposal(block, "V99")
    assert row["status"] == "NEEDS_CONTEXT"
    assert "V99_DUPLICATES_NAMED_CATEGORY" in row["support"]["failures"]
    assert block["possible_types"] == ["V08"]
    assert {"code": "V99", "reason": "V99_DUPLICATES_NAMED_CATEGORY"} in block["v99"]["rejections"]
    assert "V99_DUPLICATES_NAMED_CATEGORY" in diagnostic_codes(diagnostics)


def test_v99_is_never_the_route_for_a_vague_allegation():
    block = interpret([claim(code="V99", quote="Warga menyebut dugaan pelanggaran",
                             act="dugaan pelanggaran", gap=GAP)])
    row = proposal(block, "V99")
    assert row["status"] == "NEEDS_CONTEXT"
    assert "GENERIC_ALLEGATION_NO_ACT" in row["support"]["failures"]
    assert block["possible_types"] == []


# --- C. a generic allegation is never a category --------------------------------------------

@pytest.mark.parametrize("code", ["V08", "V10", "V99"])
def test_a_bare_allegation_phrase_produces_no_category_whatever_the_code(code):
    block = interpret([claim(code=code, quote="Warga menyebut dugaan pelanggaran",
                             act="dugaan pelanggaran")])
    row = block["proposals"][0]
    assert row["status"] == "NEEDS_CONTEXT"
    assert "GENERIC_ALLEGATION_NO_ACT" in row["support"]["failures"]
    assert block["possible_types"] == []


def test_the_guard_does_not_depend_on_the_phrase_list():
    """A reworded abstraction with no conduct is generic, and the phrase is not in the list."""
    quote = "Menurut warga, ada penyimpangan di desa"
    assert not any(form in quote.casefold() for form in claims.GENERIC_FORMS)
    block = interpret([claim(quote=quote, act="penyimpangan")])
    row = block["proposals"][0]
    assert row["status"] == "NEEDS_CONTEXT"
    assert "GENERIC_ALLEGATION_NO_ACT" in row["support"]["failures"]
    assert row["support"]["checks"]["act_names_conduct"] is False
    assert row["support"]["checks"]["act_is_allegation_abstraction"] is True


def test_an_unfamiliar_verb_is_read_as_conduct_from_its_morphology():
    """``menyegel`` is in no cue list; the Indonesian verb prefix is what reads it as conduct."""
    assert "menyegel" not in claims.ACT_CUES
    block = interpret([claim(quote=SEAL, act=SEAL_ACT)])
    row = proposal(block)
    assert row["status"] == "POSSIBLE"
    assert row["support"]["checks"]["conduct_signal"] == "menyegel"


def test_a_reporting_verb_is_not_read_as_the_reported_conduct():
    block = interpret([claim(quote="Warga menyebut dugaan pelanggaran",
                             act="dugaan pelanggaran")])
    row = block["proposals"][0]
    assert row["support"]["checks"]["conduct_signal"] == ""
    assert row["status"] == "NEEDS_CONTEXT"


def test_an_illustrative_example_is_not_a_reported_act():
    diagnostics = []
    block = interpret([claim(quote=EXAMPLE, act="membagikan uang kepada warga")],
                      diagnostics=diagnostics)
    row = proposal(block)
    assert row["status"] == "NONE"
    assert "ILLUSTRATIVE_EXAMPLE" in row["frame"]
    assert block["possible_types"] == []
    assert "C5_CLAIM_NATURE_CONTRADICTED" in diagnostic_codes(diagnostics)


def test_commentary_is_not_a_report_of_conduct():
    block = interpret([claim(quote=COMMENTARY,
                             act="menindak pelanggaran pemilu dengan cepat")])
    row = proposal(block)
    assert row["status"] == "NEEDS_CONTEXT"
    assert "COMMENTARY" in row["frame"]
    assert "commentary" in row["reason"]
    assert block["possible_types"] == []


def test_a_hypothetical_nature_is_none_and_a_conditional_frame_is_never_possible():
    hypothetical = interpret([claim(quote=EXAMPLE, nature="HYPOTHETICAL")])
    assert proposal(hypothetical)["status"] == "NONE"
    conditional = interpret([claim(quote="Jika seorang calon membagikan uang kepada warga",
                                   act="membagikan uang kepada warga")])
    assert "CONDITIONAL" in proposal(conditional)["frame"]
    assert conditional["possible_types"] == []


def test_no_frame_ever_upgrades_a_status():
    """A training frame on an adequately supported allegation is recorded, not promoted."""
    block = interpret([claim(quote="Bimtek membahas cara mengenali politik uang",
                             act="membahas cara mengenali politik uang",
                             nature="TRAINING_OR_EDUCATION")])
    row = proposal(block)
    assert row["status"] == "NONE"
    assert "TRAINING" in row["frame"]


# --- the same decisions in the merged view and in the P203 plan ------------------------------

def test_the_merged_view_carries_the_deduplicated_categories():
    block = interpret([claim(), claim(), claim(quote=FOOD, act=FOOD_ACT)])
    merged = claims.screening_view(block, {"status": "POSSIBLE", "possible_types": [],
                                           "needs_context_types": [], "types": {}})
    assert merged["possible_types"] == ["V08"]
    assert merged["status"] == "POSSIBLE"


def test_p203_plans_from_the_deduplicated_accepted_categories():
    block = interpret([claim(), claim(), claim(quote=FOOD, act=FOOD_ACT),
                       claim(code="V10", quote="Pejabat desa diduga memakai anggaran desa untuk "
                                               "kampanye",
                             act="memakai anggaran desa untuk kampanye")])
    merged = claims.screening_view(block, {"status": "POSSIBLE", "possible_types": [],
                                           "needs_context_types": [], "types": {}})
    row = planner.violation_trigger(merged, in_scope=True)
    assert row["targeted_types"] == ["V08", "V10"]
    assert row["targeted_types"] == block["possible_types"]
    assert len(set(row["targeted_types"])) == len(row["targeted_types"])
    assert row["execution_allowed"] is False


def test_a_v99_refused_in_phase_1_cannot_be_planned_in_phase_2():
    block = interpret([claim(code="V99")])
    merged = claims.screening_view(block, {"status": "POSSIBLE", "possible_types": [],
                                           "needs_context_types": [], "types": {}})
    row = planner.violation_trigger(merged, in_scope=True)
    # Nothing is shortlisted, so P203 has no target; the uncharacterised V99 defers it instead
    # of letting the catch-all into a Phase 2 plan.
    assert row["status"] == planner.DEFERRED
    assert row["reason_code"] == "NEEDS_ADDITIONAL_EVIDENCE"
    assert row.get("targeted_types") in (None, [])
    assert row["deferred_types"] == ["V99"]
    assert row["execution_allowed"] is False


def test_phase_2_still_refuses_a_category_phase_1_would_reject():
    with pytest.raises(ValueError):
        planner.violation_trigger({"possible_types": ["X01"], "needs_context_types": []},
                                  in_scope=True)
    with pytest.raises(ValueError):
        planner.violation_trigger({"possible_types": ["LEG02"], "needs_context_types": []},
                                  in_scope=True)
    assert set(VIOLATIONS) == set(row["id"] for row in DRAFT["registries"]["R03"]["records"])
