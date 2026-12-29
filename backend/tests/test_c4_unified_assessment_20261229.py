"""The unified C4 assessment record: candidates, screening fold, review reasons. Offline only.

Fifteen synthetic Indonesian posts, each with a hand-written C4 answer, run from the raw wire
answer through the frozen C4 validator to the unified record. No provider, database or network
IO, and no paid request: every answer in the fixture file is authored, so a pass shows the
pipeline represents what an answer says. It is **not** evidence of model accuracy.

What is asserted, per case: the relevance label and its twelve criterion results, the three-way
screening fold, the possible types, the review reasons, the claim status, the candidate block
and the geography roles. The unit tests below cover the pieces the fixture cannot isolate - the
evidence-kind classifier, the claim-status reader, the involvement guard that keeps a name in
one clause from inheriting an allegation in another, and the validators that refuse a record
whose new fields are placeholders.
"""
import json
from pathlib import Path

import pytest

from app import assessment_candidate_involvement_20261229 as involvement
from app import assessment_context_c4_20261225 as c4
from app import assessment_unified_c4_20261229 as unified
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import NAMED, SCREEN_QUESTIONS

BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND / "tests" / "fixtures" / "c4_unified_fixtures_20261229.json"
LETTER = {"N": "N", "Y": "Y", "U": "U"}


def load_fixtures():
    return json.loads(FIXTURES.read_text(encoding="utf-8"))


def wire(case):
    """The C4 wire answer the fixture describes, in the contract's own shape."""
    states = {}
    support = []
    for code in ER + BR:
        spec = (case.get("relevance") or {}).get(code)
        states[code] = LETTER[spec["state"]] if spec else "N"
        if spec:
            support.append({"ref": code, "reason_en": "Fixture reason.",
                            "reason_id": "Alasan fixture.", "quote": spec.get("quote")})
    for code in NAMED:
        spec = (case.get("screening") or {}).get(code)
        letters = spec["letters"] if spec else "NNNN"
        states[code] = letters
        for index, question in enumerate(SCREEN_QUESTIONS):
            if letters[index] in "YU":
                support.append({"ref": code + "." + question, "reason_en": "Fixture reason.",
                                "reason_id": "Alasan fixture.",
                                "quote": (spec.get("quotes") or {}).get(question)})
    return {"contract": c4.WIRE_CONTRACT, "states": states, "support": support,
            "others": case.get("others", "NNN"), "context": case["context"]}


def run(case, candidates=None):
    fixtures = load_fixtures()
    rows = fixtures["candidates"] if candidates is None else candidates
    return unified.assess(case["post"], wire(case), candidate_rows=rows)


CASES = load_fixtures()["cases"]
BY_KEY = {case["key"]: case for case in CASES}


def test_fixture_set_is_complete():
    assert len(CASES) == 15
    assert len({case["key"] for case in CASES}) == 15
    scenarios = {case["scenario"] for case in CASES}
    for required in ("ELECTORAL_CONTENT_WITHOUT_VIOLATION", "CLEAR_NON_ELECTORAL",
                     "WRONGDOING_WITH_SUPPORTING_EVIDENCE", "VAGUE_ALLEGATION",
                     "MULTIPLE_CANDIDATES", "CANDIDATE_NICKNAME",
                     "CANDIDATE_MENTION_WITHOUT_WRONGDOING", "MULTIPLE_GEOGRAPHICAL_ROLES",
                     "MISSING_GEOGRAPHIC_INFORMATION",
                     "CANDIDATE_AND_VIOLATION_IN_THE_SAME_EVENT",
                     "TRAINING_CONTENT_MENTIONING_VIOLATION_TERMS",
                     "FORMAL_ADMINISTRATIVE_ACTION", "AMBIGUOUS_TRUNCATED_POST"):
        assert required in scenarios


@pytest.mark.parametrize("case", CASES, ids=[case["key"] for case in CASES])
def test_case_end_to_end(case):
    record = run(case)
    expect = case["expect"]
    assert record["contract"] == unified.CONTRACT
    assert record["status"] == "DRAFT_OFFLINE_ONLY"
    assert record["relevance"]["label"] == expect["relevance"]
    assert record["screening"]["status"] == expect["screening"]
    assert record["screening"]["possible_types"] == expect["possible_types"]
    assert [row["code"] for row in record["review"]["reasons"]] == expect["review"]
    assert [row["code"] for row in record["review"]["pending_authorization"]] == \
        (expect.get("pending") or [])
    assert record["event"]["claim_status"]["status"] == expect["claim_status"]
    assert record["candidates"]["candidate_count"] == expect.get(
        "candidate_count", len(expect.get("candidates") or []))
    for wanted in expect.get("candidates") or []:
        found = [row for row in record["candidates"]["candidates"]
                 if row["canonical_name"] == wanted["canonical_name"]]
        assert len(found) == 1, wanted["canonical_name"]
        row = found[0]
        assert row["identity_status"] == wanted["identity_status"]
        assert row["primary_role"] == wanted["primary_role"]
        roles = {item["role"] for item in row["roles"]}
        for role in wanted.get("roles_include") or []:
            assert role in roles
        for role in wanted.get("roles_exclude") or []:
            assert role not in roles
        for item in row["roles"]:
            assert item["quote"] in case["post"]
    if "province_roles" in expect:
        assert {row["province"]: sorted(row["roles"])
                for row in record["geography"]["provinces"]} == expect["province_roles"]
    if "provinces" in expect:
        assert [row["province"] for row in record["geography"]["provinces"]] == expect["provinces"]
    if "multi_province" in expect:
        assert record["geography"]["multi_province"] is expect["multi_province"]
    for field in expect.get("unknown_fields_include") or []:
        assert any(row["field"].startswith(field) for row in record["unknowns"]), field
    assert record["publication_allowed"] is False
    assert record["violation_established"] is False
    assert record["review"]["automatic_referral"] is False
    assert record["review"]["human_review_module_touched"] is False


def test_record_is_not_a_placeholder_shell():
    record = run(BY_KEY["UF-03"])
    assert set(record["relevance"]["criteria"]) == set(ER + BR)
    assert all(row["state"] in ("YES", "NO", "UNDETERMINED")
               for row in record["relevance"]["criteria"].values())
    assert record["relevance"]["criteria"]["ER04"]["evidence_kind"] == "ALLEGATION"
    assert record["relevance"]["criteria"]["ER04"]["quote"] == "dugaan politik uang"
    assert record["relevance"]["criteria"]["ER03"]["evidence_kind"] == "ABSENT"
    assert len(record["screening"]["types"]) == 25
    assert record["screening"]["taxonomy"] == {"named_types": 24, "catch_all": "V99",
                                               "registry_status": "DRAFT_NOT_APPROVED"}
    assert record["screening"]["types"]["V08"]["label"] == "Money Politics"
    assert record["screening"]["types"]["V08"]["evidence"]
    assert record["versions"]["candidate_involvement"] == involvement.INVOLVEMENT_VERSION
    assert record["versions"]["review_recommendation"] == "C4_REVIEW_RECOMMENDATION_20261229_2"
    assert record["review"]["taxonomy_source"] == "BAWASLU-AIA-FRAMEWORK-20261221"
    assert record["versions"]["c4_wire"] == c4.WIRE_CONTRACT
    assert record["versions"]["screening_derivation"] == unified.FOLD_VERSION
    assert "registry_version" in record["versions"]


def test_a_potential_violation_is_pending_until_an_approval_exists():
    record = run(BY_KEY["UF-03"])
    assert record["review"]["reasons"] == []
    pending = record["review"]["pending_authorization"][0]
    assert pending["code"] == "HR02"
    assert pending["status"] == "PENDING_AUTHORIZATION"
    assert pending["fields"] == ["screening.possible_types"]
    assert pending["excerpts"] and all(item in record["source"]["text"]
                                      for item in pending["excerpts"])
    assert pending["approval_required"].startswith("BAWASLU_AIA_")


def test_an_authorized_matter_raises_hr02_and_its_essential_gaps_hr03():
    case = json.loads(json.dumps(BY_KEY["UF-03"]))
    case["context"]["dates"] = []
    record = unified.assess(case["post"], wire(case),
                            candidate_rows=load_fixtures()["candidates"],
                            authorized_review={"matter_id": "MATTER-TEST",
                                               "kind": "POTENTIAL_VIOLATION",
                                               "approved_by": "OFFLINE_TEST"})
    assert [row["code"] for row in record["review"]["reasons"]] == ["HR02", "HR03"]
    reason = record["review"]["reasons"][1]
    assert "event.dates" in reason["fields"]
    assert reason["excerpts"] is not None
    assert reason["human_action"]


def test_identity_uncertainty_raises_hr01():
    # The post names only the shared alias, so two registry candidates match it equally.
    rows = [{"id": "C-1", "name": "Budi Santoso", "aliases": ["Pak Budi"]},
            {"id": "C-2", "name": "Budi Hartono", "aliases": ["Pak Budi"]}]
    record = run(BY_KEY["UF-06"], candidates=rows)
    assert record["candidates"]["status"] == "AMBIGUOUS"
    codes = [row["code"] for row in record["review"]["reasons"]]
    assert "HR01" in codes
    reason = next(row for row in record["review"]["reasons"] if row["code"] == "HR01")
    assert reason["candidates"] and reason["candidates"][0]["possible_candidate_ids"]


def test_bulukumba_mismatch_is_explained_without_a_new_mapping():
    record = run(BY_KEY["UF-14"])
    row = next(item for item in record["unknowns"]
               if item["field"] == "geography.unknown_locations")
    assert row["detail"] == "Kota Bulukumba"
    hint = row["registry_hint"]
    assert hint["registry_name"] == "Kabupaten Bulukumba"
    assert hint["regency_city_code"] == "73.02"
    assert hint["province_code"] == "73"
    # The hint explains the gap; it does not resolve the place or invent a city row.
    assert record["geography"]["provinces"] == []
    assert unified.registry_hint("Kota Surabaya") is None


def test_unregistered_post_names_are_not_invented():
    record = run(BY_KEY["UF-02"])
    assert record["candidates"]["status"] == "NOT_APPLICABLE"
    assert record["candidates"]["candidates"] == []
    assert any(row["field"] == "candidates.unregistered_person_extraction"
               for row in record["unknowns"])


def test_evidence_kind_classifier():
    assert unified.evidence_kind("YES", "diduga membagikan uang") == "ALLEGATION"
    assert unified.evidence_kind("YES", "menurut saya sebaiknya ditunda") == "OPINION"
    assert unified.evidence_kind("YES", "tahun lalu prosesnya berbeda") == "BACKGROUND"
    assert unified.evidence_kind("YES", "KPU mengumumkan jadwal") == "EXPLICIT"
    assert unified.evidence_kind("UNDETERMINED", None) == "INSUFFICIENT"
    assert unified.evidence_kind("NO", None) == "ABSENT"
    with pytest.raises(ValueError):
        unified.evidence_kind("MAYBE", None)


def test_claim_status_reads_a_finding_but_never_verifies_it():
    finding = unified.claim_status({"event_anchor": {
        "anchor_class": c4.ALLEGED_CONDUCT,
        "quote": "memutuskan tim kampanye terbukti melakukan pelanggaran"}})
    assert finding["status"] == "REPORTED_FINDING"
    assert finding["independently_verified"] is False
    allegation = unified.claim_status({"event_anchor": {
        "anchor_class": c4.ALLEGED_CONDUCT,
        "quote": "menemukan dugaan politik uang dalam kampanye"}})
    assert allegation["status"] == "REPORTED_ALLEGATION"
    assert unified.claim_status({})["status"] == "NO_EVENT_REPORTED"


def test_involvement_never_crosses_a_clause():
    post = "Budi Santoso menghadiri debat publik. Seorang oknum diduga membagikan uang."
    answer = {"contract": c4.WIRE_CONTRACT,
              "states": dict({code: "N" for code in ER + BR},
                          **{code: "NNNN" for code in NAMED}),
              "support": [], "others": "NNN",
              "context": {"locations": [], "activities": [], "dates": [],
                          "event_anchor": None,
                          "anchor_status": "NO_QUALIFYING_SUBSTANTIVE_EVENT",
                          "anchor_note": "none", "summary_en": "s", "summary_id": "s",
                          "clues": []}}
    result = c4.validate_phase1_c4(answer, post)
    roles = involvement.involvement_roles("Budi Santoso", post, result)
    assert [item["role"] for item in roles] == ["MENTIONED"]


def test_involvement_needs_the_assessment_evidence_for_an_allegation():
    post = "Budi Santoso diduga terlibat dalam pertemuan itu."
    answer = {"contract": c4.WIRE_CONTRACT,
              "states": dict({code: "N" for code in ER + BR},
                          **{code: "NNNN" for code in NAMED}),
              "support": [], "others": "NNN",
              "context": {"locations": [], "activities": [], "dates": [],
                          "event_anchor": None,
                          "anchor_status": "NO_QUALIFYING_SUBSTANTIVE_EVENT",
                          "anchor_note": "none", "summary_en": "s", "summary_id": "s",
                          "clues": []}}
    result = c4.validate_phase1_c4(answer, post)
    # No possible type, no anchor and no conduct word: the answer relies on no evidence for
    # anything done, so the candidate is implicated by the clause but never recorded as actor.
    roles = {item["role"] for item in involvement.involvement_roles("Budi Santoso", post, result)}
    assert "ALLEGED_ACTOR" not in roles
    assert "SUBJECT_OF_ALLEGATION" in roles


def test_catch_all_category_is_answered_by_the_others_block():
    case = json.loads(json.dumps(BY_KEY["UF-04"]))
    case["screening"] = {}
    answer = wire(case)
    answer["others"] = "YYY"
    for key in ("specific_conduct", "in_scope", "not_covered"):
        answer["support"].append({"ref": "others." + key, "reason_en": "Fixture reason.",
                                  "reason_id": "Alasan fixture.",
                                  "quote": "dugaan kecurangan"})
    record = unified.assess(case["post"], answer,
                            candidate_rows=load_fixtures()["candidates"])
    assert record["screening"]["types"]["V99"]["status"] == "POSSIBLE"
    assert record["screening"]["types"]["V99"]["label"].startswith("Others")
    assert "V99" in record["screening"]["possible_types"]
    assert record["screening"]["taxonomy"]["catch_all"] == "V99"


def test_successor_fold_keeps_an_uncharacterised_allegation_out_of_none():
    # The frozen fold reads this answer as NONE: no possible type, no UNDETERMINED question.
    record = run(BY_KEY["UF-15"])
    assert record["screening"]["types"]["V08"]["status"] == "NEEDS_CONTEXT"
    assert record["screening"]["status"] == "NEEDS_CONTEXT"
    assert record["screening"]["needs_context_types"] == ["V08"]
    assert record["screening"]["base_derivation_version"] == \
        "C4_SCREENING_DERIVATION_20261228_1"
    assert record["screening"]["derivation_version"] == unified.FOLD_VERSION
    assert record["review"]["reasons"] == []
    assert record["outcome"]["status"] == "UNRESOLVED"
    assert record["phase2"]["deferred"] == ["P203"]


def test_validate_unified_rejects_placeholders():
    record = run(BY_KEY["UF-03"])
    broken = json.loads(json.dumps(record))
    broken["relevance"]["criteria"]["ER01"]["quote"] = None
    with pytest.raises(ValueError):
        unified.validate_unified(broken)

    broken = json.loads(json.dumps(record))
    broken["relevance"]["criteria"]["ER01"]["quote"] = "not in the post"
    with pytest.raises(ValueError):
        unified.validate_unified(broken)

    broken = json.loads(json.dumps(record))
    broken["screening"]["types"]["V08"]["evidence"] = None
    with pytest.raises(ValueError):
        unified.validate_unified(broken)

    broken = json.loads(json.dumps(record))
    broken["review"]["automatic_referral"] = True
    with pytest.raises(ValueError):
        unified.validate_unified(broken)

    broken = json.loads(json.dumps(record))
    broken["candidates"]["candidates"][0]["roles"] = []
    with pytest.raises(ValueError):
        unified.validate_unified(broken)


def test_assemble_requires_a_validated_c4_result():
    with pytest.raises(ValueError):
        unified.assemble({"contract": "SOMETHING_ELSE"}, "post text")
    with pytest.raises(ValueError):
        unified.assemble({"contract": c4.WIRE_CONTRACT}, "  ")


def test_candidate_block_rejects_unknown_stream():
    with pytest.raises(ValueError):
        involvement.candidate_block("Budi Santoso hadir.", {"assessment": {}},
                                    stream="SOMETHING_ELSE")


def test_candidate_streams_are_recorded_without_live_integration():
    case = BY_KEY["UF-07"]
    answer = wire(case)
    result = c4.validate_phase1_c4(answer, case["post"])
    for stream in involvement.STREAMS:
        block = involvement.candidate_block(case["post"], result,
                                            candidate_rows=load_fixtures()["candidates"],
                                            stream=stream)
        assert block["input_stream"] == stream
        assert block["candidates"]


def test_historical_c4_answer_keeps_its_own_contract():
    case = BY_KEY["UF-03"]
    answer = wire(case)
    answers = {}
    result = c4.validate_phase1_c4(answer, case["post"], None, [], answers=answers)
    assert result["contract"] == c4.WIRE_CONTRACT
    assert result["assessment"]["contract"] == "PHASE1_20261207_DRAFT_1"
    assert "candidates" not in result
    block = involvement.candidate_block(case["post"], result,
                                        candidate_rows=load_fixtures()["candidates"])
    record = unified.assemble(result, case["post"], candidates=block, answers=answers)
    assert record["contract"] == unified.CONTRACT
    assert record["versions"]["c4_wire"] == c4.WIRE_CONTRACT
