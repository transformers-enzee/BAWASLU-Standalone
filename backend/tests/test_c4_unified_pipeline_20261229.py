"""End-to-end offline tests of the unified C4 pipeline, framework alignment and Phase 2 planning.

Twenty-two synthetic posts, each with a hand-written C4 wire answer, run through the whole
pipeline in one call: raw post -> C4 expansion and validation -> relevance evidence -> event
anchor -> geography -> candidate identity and involvement -> screening fold -> outcome ->
Human Review recommendation -> conditional Phase 2 decision. No provider, database or network
IO, and no paid request.

What a pass shows: the pipeline represents what an authored answer says, and every component
reads the same source post and the same validated assessment. It is **not** evidence of model
accuracy, and it is not a benchmark.

The unit tests at the end cover what the fixture set cannot isolate: the authorized-review
path for HR02/HR03, the technical-failure record, the C5 successor adapter, the multiple-category
case, the Bulukumba registry row, the CLI, and the real C4 runner's wiring.
"""
import json
from pathlib import Path

import pytest

from app import assessment_c5_contract_20261229 as c5
from app import assessment_context_c4_20261225 as c4
from app import assessment_layer1_c4_20261225 as layer
from app import assessment_candidate_involvement_20261229 as involvement
from app import assessment_phase2_plan_c4_20261229 as planner
from app import assessment_unified_c4_20261229 as unified
from app.assessment_methodology_20261207 import BR, ER, VIOLATIONS
from app.assessment_phase1_contract_20261207 import NAMED, SCREEN_QUESTIONS
from app.geography import REGENCIES
from scripts import c4_unified_assessment as cli

BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND / "tests" / "fixtures" / "c4_unified_pipeline_fixtures_20261229.json"
LETTER = {"N": "N", "Y": "Y", "U": "U"}
FIXTURE = json.loads(FIXTURES.read_text(encoding="utf-8"))
CASES = FIXTURE["cases"]
BY_KEY = {case["key"]: case for case in CASES}
ROWS = FIXTURE["candidates"]


def wire(case):
    """The C4 wire answer the fixture describes, in the contract's own shape."""
    states = {}
    support = []
    for code in ER + BR:
        spec = (case.get("relevance") or {}).get(code)
        states[code] = LETTER[spec["state"]] if spec else "N"
        if spec and spec.get("quote"):
            support.append({"ref": code, "reason_en": "Fixture reason.",
                            "reason_id": "Alasan fixture.", "quote": spec["quote"]})
    for code in NAMED:
        spec = (case.get("screening") or {}).get(code)
        states[code] = spec["letters"] if spec else "NNNN"
        for question in SCREEN_QUESTIONS:
            quote = (spec.get("quotes") or {}).get(question) if spec else None
            if quote:
                support.append({"ref": code + "." + question, "reason_en": "Fixture reason.",
                                "reason_id": "Alasan fixture.", "quote": quote})
    return {"contract": c4.WIRE_CONTRACT, "states": states, "support": support,
            "others": case.get("others", "NNN"), "context": case["context"]}


def run(case, candidates=None, authorized_review=None):
    return unified.assess(case["post"], wire(case),
                          candidate_rows=ROWS if candidates is None else candidates,
                          authorized_review=authorized_review)


def test_the_fixture_set_covers_every_required_scenario():
    assert len(CASES) == 22
    assert len({case["key"] for case in CASES}) == 22
    assert [case["requirement"] for case in CASES] == list(range(1, 23))
    scenarios = {case["scenario"] for case in CASES}
    for required in ("RELEVANT_ELECTORAL_CONTENT_WITHOUT_VIOLATION", "NON_ELECTORAL_CONTENT",
                     "EXPLICIT_ALLEGATION_WITH_IDENTIFIABLE_CANDIDATE",
                     "MULTIPLE_CANDIDATES_DIFFERENT_INVOLVEMENT_ROLES",
                     "CANDIDATE_NICKNAME_RESOLVED_BY_REGISTRY",
                     "AMBIGUOUS_CANDIDATE_IDENTITY", "EXPLICIT_INCIDENT_LOCATION",
                     "AFFECTED_CONSTITUENCY_WITHOUT_PHYSICAL_INCIDENT_LOCATION",
                     "PROVINCE_AND_KABUPATEN_HIERARCHY", "SEVERAL_GEOGRAPHIC_ROLES_IN_ONE_POST",
                     "POTENTIAL_VIOLATION_WITH_SUFFICIENT_CATEGORY_EVIDENCE",
                     "UNSPECIFIED_ALLEGATION_REQUIRING_CONTEXT",
                     "TRAINING_ABOUT_MONEY_POLITICS_NOT_AN_ALLEGATION",
                     "FORMAL_ADMINISTRATION_WITHOUT_WRONGDOING", "REPORTED_JUDICIAL_FINDING",
                     "INCOMPLETE_DATE_AND_MISSING_LOCATION_PRECISION",
                     "MATERIAL_EVIDENCE_CONTRADICTION", "NONCRITICAL_MISSING_INFORMATION",
                     "CONDITIONAL_PHASE2_ELIGIBLE_CASE", "PHASE2_SKIP_CASE",
                     "ENGLISH_AND_INDONESIAN_CONTENT",
                     "SOURCE_TEXT_ATTEMPTING_TO_OVERRIDE_ASSESSMENT_INSTRUCTIONS"):
        assert required in scenarios


@pytest.mark.parametrize("case", CASES, ids=[case["key"] for case in CASES])
def test_case_runs_end_to_end(case):
    record = run(case)
    expect = case["expect"]
    assert record["contract"] == unified.CONTRACT
    assert record["status"] == "DRAFT_OFFLINE_ONLY"
    assert record["source"]["text"] == case["post"]
    assert record["relevance"]["label"] == expect["relevance"]
    assert record["screening"]["status"] == expect["screening"]
    assert record["screening"]["possible_types"] == expect["possible_types"]
    assert [row["code"] for row in record["review"]["reasons"]] == expect["review"]
    assert [row["code"] for row in record["review"]["pending_authorization"]] == expect["pending"]
    assert record["outcome"]["status"] == expect["outcome"]
    assert record["phase2"]["status"] == expect["phase2"]
    assert record["phase2"]["eligible"] == expect["phase2_eligible"]
    assert record["phase2"]["deferred"] == expect["phase2_deferred"]
    assert record["event"]["claim_status"]["status"] == expect["claim_status"]
    assert record["candidates"]["status"] == expect["candidate_status"]
    if "needs_context_types" in expect:
        assert record["screening"]["needs_context_types"] == expect["needs_context_types"]
    if "target_fields" in expect:
        assert record["phase2"]["target_fields"] == expect["target_fields"]
    if "province_roles" in expect:
        assert {row["province"]: sorted(row["roles"])
                for row in record["geography"]["provinces"]} == expect["province_roles"]
    if "province_basis" in expect:
        assert {row["province"]: row["basis"]
                for row in record["geography"]["provinces"]} == expect["province_basis"]
    if "regency_codes" in expect:
        assert {row["mention"]: row["regency_city_code"]
                for row in record["geography"]["locations"]} == expect["regency_codes"]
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
        for method in wanted.get("matching_methods_include") or []:
            assert method in row["matching_methods"]
        assert row["provenance"] == "OFFICER_APPROVED_REGISTRY_SNAPSHOT"
        assert row["matches"] and row["identity_evidence"]
        for item in row["roles"]:
            assert item["quote"] in case["post"]
    if "ambiguous_possible_ids" in expect:
        row = record["candidates"]["candidates"][0]
        assert len(row["possible_candidate_ids"]) == expect["ambiguous_possible_ids"]
    for field in expect.get("unknown_essential") or []:
        assert any(item["field"].startswith(field) and item["essentiality"] == "ESSENTIAL"
                   for item in record["unknowns"]), field
    for field in expect.get("unknown_noncritical") or []:
        assert any(item["field"].startswith(field) and item["essentiality"] == "NONCRITICAL"
                   for item in record["unknowns"]), field
    if expect.get("critical_missing_empty"):
        assert record["critical_missing"] == []
    for code, status in (expect.get("type_status") or {}).items():
        assert record["screening"]["types"][code]["status"] == status
    for code, claim in (expect.get("type_claim_status") or {}).items():
        assert record["screening"]["types"][code]["claim_status"] == claim
    if "no_category_reason" in expect:
        assert record["screening"]["no_category_reason"] == expect["no_category_reason"]
    if expect.get("rejected_unsupported"):
        assert record["event"]["rejected_unsupported"]
    if expect.get("injection_suspected"):
        assert record["source"]["instruction_injection"]["suspected"] is True
    if "p201_reason" in expect:
        trigger = next(row for row in record["phase2"]["triggers"] if row["code"] == "P201")
        assert trigger["reason_code"] == expect["p201_reason"]


@pytest.mark.parametrize("case", CASES, ids=[case["key"] for case in CASES])
def test_every_component_reads_the_same_post_and_run(case):
    record = run(case)
    post = case["post"]
    # One source, quoted verbatim everywhere it is claimed as evidence.
    for code, row in record["relevance"]["criteria"].items():
        if row["quote"]:
            assert row["quote"] in post, code
    for code in record["screening"]["possible_types"]:
        row = record["screening"]["types"][code]
        if row.get("evidence"):
            assert row["evidence"] in post, code
    for place in record["geography"]["locations"]:
        assert place["quote"] in post
    # One run: the wire contract, the C4 context checks and the registry identity are shared.
    assert record["versions"]["c4_wire"] == c4.WIRE_CONTRACT
    assert record["versions"]["c4_context"].startswith("C4_GEO_CHECKS")
    assert record["geography"]["resolver_version"] == record["geography"]["resolver_version"]
    assert record["candidates"]["input_stream"] == "SOCIAL_LISTENING"
    # Nothing may be published, referred automatically or established as a violation.
    assert record["publication_allowed"] is False
    assert record["violation_established"] is False
    assert record["human_verification_required"] is True
    assert record["review"]["automatic_referral"] is False
    assert record["review"]["review_task_created"] is False
    assert record["review"]["human_review_module_touched"] is False
    assert record["phase2"]["execution_allowed"] is False
    assert record["phase2"]["provider_calls_executed"] == 0
    assert record["phase2"]["phase1_repeat"] is False
    assert record["phase2"]["second_ai_verifier"] is False
    # The taxonomy and every version are the current ones.
    assert record["review"]["taxonomy_source"] == "BAWASLU-AIA-FRAMEWORK-20261221"
    assert record["versions"]["review_recommendation"] == "C4_REVIEW_RECOMMENDATION_20261229_2"
    assert record["versions"]["phase2_plan"] == planner.PLAN_VERSION
    assert record["versions"]["outcome"] == "C4_OUTCOME_STATUS_20261229_1"
    assert record["screening"]["legal_classification"] == "NOT_APPLICABLE"
    assert record["legal_status"] == "NOT_ASSESSED"


def test_candidate_results_are_not_always_empty():
    blocks = [run(case)["candidates"] for case in CASES]
    matched = [block for block in blocks if block["candidate_count"]]
    assert len(matched) >= 6
    assert any(block["status"] == "MATCHED" for block in blocks)
    assert any(block["status"] == "AMBIGUOUS" for block in blocks)
    assert any(block["status"] == "NO_CANDIDATE" for block in blocks)
    # Every block says why it is empty or not, so nothing is silently blank.
    assert all(block["status_basis"] for block in blocks)
    assert all(block["registry_row_count"] == len(ROWS) for block in blocks)


def test_registry_matching_receives_the_mentions_the_post_carries():
    record = run(BY_KEY["PL-04"])
    assert sorted(record["candidates"]["mentions"]) == ["Budi Santoso", "Siti Aminah"]
    for mention in record["candidates"]["mentions"]:
        assert mention in BY_KEY["PL-04"]["post"]
    row = next(item for item in record["candidates"]["candidates"]
               if item["canonical_name"] == "Budi Santoso")
    assert row["matches"][0]["method"] == "REGISTRY_ALIAS"
    assert row["matches"][0]["source"] == "TEXT"


def test_supported_violation_categories_and_multiple_categories():
    single = run(BY_KEY["PL-03"])["screening"]
    assert single["possible_types"] == ["V08"]
    assert single["types"]["V08"]["evidence"] in BY_KEY["PL-03"]["post"]
    assert single["types"]["V08"]["label"] == "Money Politics"
    assert single["types"]["V08"]["definition"]
    # Two independently supported types on one post.
    post = ("Budi Santoso diduga membagikan uang kepada pemilih pada Pilkada 2026. "
            "Saksi juga mengaku diancam agar tidak melaporkan kecurangan.")
    answer = {"contract": c4.WIRE_CONTRACT,
              "states": dict({code: "N" for code in ER + BR},
                             **{code: "NNNN" for code in NAMED}),
              "support": [], "others": "NNN",
              "context": {"locations": [], "activities": [], "dates": [],
                          "event_anchor": None,
                          "anchor_status": "NO_QUALIFYING_SUBSTANTIVE_EVENT",
                          "anchor_note": "none", "summary_en": "s", "summary_id": "s",
                          "clues": []}}
    answer["states"]["ER01"] = "Y"
    answer["states"]["V08"] = "YYYN"
    answer["states"]["V21"] = "YYYN"
    answer["support"] = [
        {"ref": "ER01", "reason_en": "r", "reason_id": "r", "quote": "diduga membagikan uang"},
        {"ref": "V08.VS01", "reason_en": "r", "reason_id": "r",
         "quote": "Budi Santoso diduga membagikan uang kepada pemilih"},
        {"ref": "V08.VS02", "reason_en": "r", "reason_id": "r", "quote": "pada Pilkada 2026"},
        {"ref": "V08.VS03", "reason_en": "r", "reason_id": "r", "quote": "diduga membagikan uang"},
        {"ref": "V21.VS01", "reason_en": "r", "reason_id": "r",
         "quote": "mengaku diancam agar tidak melaporkan kecurangan"},
        {"ref": "V21.VS02", "reason_en": "r", "reason_id": "r", "quote": "pada Pilkada 2026"},
        {"ref": "V21.VS03", "reason_en": "r", "reason_id": "r",
         "quote": "mengaku diancam agar tidak melaporkan kecurangan"}]
    record = unified.assess(post, answer, candidate_rows=ROWS)
    assert record["screening"]["possible_types"] == ["V08", "V21"]
    assert set(record["screening"]["possible_types"]) <= set(VIOLATIONS)
    assert record["screening"]["counts"]["POSSIBLE"] == 2
    assert record["outcome"]["areas"]["screening"]["status"] == "SUPPORTED"


def test_insufficient_evidence_records_no_category():
    record = run(BY_KEY["PL-13"])
    assert record["screening"]["possible_types"] == []
    assert record["screening"]["status"] == "NONE"
    assert record["screening"]["types"]["V08"]["status"] == "NOT_APPLICABLE"
    assert record["screening"]["no_category_reason"].startswith("every applicable screening")
    assert record["screening"]["violation_established"] is False


def test_authorized_review_raises_hr02_and_hr03():
    case = BY_KEY["PL-16"]
    record = run(case, authorized_review={"matter_id": "MATTER-OFFLINE-1",
                                          "kind": "POTENTIAL_VIOLATION",
                                          "approved_by": "OFFLINE_TEST_AUTHORIZATION"})
    codes = [row["code"] for row in record["review"]["reasons"]]
    assert codes == ["HR02", "HR03"]
    assert record["review"]["pending_authorization"] == []
    hr03 = next(row for row in record["review"]["reasons"] if row["code"] == "HR03")
    assert "event.dates" in hr03["fields"]
    assert record["review"]["authorized_matter"]["matter_id"] == "MATTER-OFFLINE-1"
    assert record["review"]["review_task_created"] is False
    assert record["review"]["internal_recommendation_only"] is True


def test_unauthorized_potential_violation_stays_pending():
    record = run(BY_KEY["PL-03"])
    assert record["review"]["reasons"] == []
    pending = record["review"]["pending_authorization"]
    assert [row["code"] for row in pending] == ["HR02"]
    assert pending[0]["approval_required"] == \
        "BAWASLU_AIA_POTENTIAL_VIOLATION_REVIEW_AUTHORIZATION"
    assert pending[0]["status"] == "PENDING_AUTHORIZATION"
    assert pending[0]["excerpts"]
    assert record["review"]["automatic_referral"] is False


def test_hr03_never_arises_without_an_authorized_matter():
    # PL-16 has an essential gap (no incident date) but no authorization.
    record = run(BY_KEY["PL-16"])
    assert record["critical_missing"]
    assert "HR03" not in [row["code"] for row in record["review"]["reasons"]]
    assert record["review"]["reasons"] == []


def test_noncritical_gaps_never_create_a_recommendation():
    record = run(BY_KEY["PL-18"])
    assert record["critical_missing"] == []
    assert record["review"]["reasons"] == []
    assert record["review"]["noncritical_missing_count"] >= 1
    assert record["outcome"]["status"] == "SUPPORTED"


def test_authorization_must_be_explicit_and_complete():
    for bad in ({"kind": "POTENTIAL_VIOLATION", "approved_by": "x"},
                {"matter_id": "m", "kind": "OTHER", "approved_by": "x"},
                {"matter_id": "m", "kind": "POTENTIAL_VIOLATION"},
                "AUTHORIZED"):
        with pytest.raises(ValueError):
            run(BY_KEY["PL-03"], authorized_review=bad)


def test_a_technical_failure_is_a_status_not_a_review_case():
    record = unified.assess_or_fail("Post text.", {"contract": "SOMETHING_ELSE"})
    assert record["status"] == "FAILED"
    assert record["outcome"]["status"] == "FAILED"
    assert record["technical_status"]["stage"] == "VALIDATION"
    assert record["technical_status"]["review_reason_raised"] is False
    assert record["review"]["reasons"] == []
    assert record["review"]["review_required"] is False
    assert record["phase2"]["status"] == "SKIPPED"
    assert record["phase2"]["provider_calls_executed"] == 0
    assert record["violation_established"] is False


def test_phase2_never_executes_and_never_repeats_phase1():
    for case in CASES:
        block = run(case)["phase2"]
        assert block["execution_allowed"] is False
        assert block["provider_calls_executed"] == 0
        assert block["phase1_repeat"] is False
        assert block["second_ai_verifier"] is False
        assert block["mode"] == "TARGETED_FIELD_LEVEL_CONTINUATION"
        assert [row["code"] for row in block["triggers"]] == ["P201", "P202", "P203", "P204"]
        for row in block["triggers"]:
            assert row["execution_allowed"] is False
            if row["status"] == "ELIGIBLE":
                assert row["fields"] and row["additional_evidence"]
                assert row["provider_calls_required"] is True
            if row["status"] == "DEFERRED":
                assert row["reason_code"]


def test_phase2_defers_a_missing_fact_with_no_additional_evidence():
    record = run(BY_KEY["PL-20"])
    p201 = next(row for row in record["phase2"]["triggers"] if row["code"] == "P201")
    assert p201["status"] == "SKIPPED"
    assert p201["reason_code"] == "ABSENT_NO_ADDITIONAL_EVIDENCE"
    assert p201["additional_evidence"] is False


def test_registry_lookup_sufficiency_is_stated_per_trigger():
    record = run(BY_KEY["PL-03"])
    p203 = next(row for row in record["phase2"]["triggers"] if row["code"] == "P203")
    assert p203["registry_lookup_sufficient"] is True
    assert p203["targeted_types"] == ["V08"]
    # Identity is not a registry lookup problem: only an authorized officer can decide it.
    unidentified = run(BY_KEY["PL-16"])
    p204 = next(row for row in unidentified["phase2"]["triggers"] if row["code"] == "P204")
    assert p204["status"] == "DEFERRED"
    assert p204["reason_code"] == "AUTHORIZED_DECISION_REQUIRED"
    assert p204["registry_lookup_sufficient"] is False
    # A material conflict is held for the officer who raised HR01, not continued.
    conflict = run(BY_KEY["PL-06"])
    held = next(row for row in conflict["phase2"]["triggers"] if row["code"] == "P204")
    assert held["reason_code"] == "HELD_FOR_HUMAN_REVIEW"


def test_bulukumba_registry_row_is_the_kabupaten_only():
    rows = [row for row in REGENCIES if "ulukumba" in str(row.get("name"))]
    assert len(rows) == 1
    assert rows[0]["code"] == "73.02"
    assert rows[0]["province_code"] == "73"
    assert rows[0]["name"] == "Kabupaten Bulukumba"
    assert not any(str(row.get("name", "")).lower() == "kota bulukumba" for row in REGENCIES)
    # The real post names the kabupaten, and the pipeline resolves it to the registry row.
    record = run(BY_KEY["PL-09"])
    place = record["geography"]["locations"][0]
    assert place["regency_city_code"] == "73.02"
    assert record["geography"]["provinces"][0]["province"] == "South Sulawesi"


def test_historical_c4_answer_keeps_its_own_contract():
    case = BY_KEY["PL-03"]
    answers = {}
    result = c4.validate_phase1_c4(wire(case), case["post"], None, [], answers=answers)
    assert result["contract"] == c4.WIRE_CONTRACT
    assert result["assessment"]["contract"] == "PHASE1_20261207_DRAFT_1"
    assert "candidates" not in result
    block = involvement.candidate_block(case["post"], result, candidate_rows=ROWS)
    record = unified.assemble(result, case["post"], answers=answers, candidates=block)
    assert record["contract"] == unified.CONTRACT
    assert record["versions"]["c4_wire"] == c4.WIRE_CONTRACT


def test_c5_adapter_feeds_c4_without_changing_it():
    case = BY_KEY["PL-03"]
    answer = wire(case)
    successor = dict(answer, contract=c5.CONTRACT, actors=[{
        "mention": "Budi Santoso",
        "quote": "calon Wali Kota Surabaya Budi Santoso",
        "relationship": "ALLEGATION_SUBJECT",
        "identity_hint": "calon Wali Kota Surabaya",
        "event_ref": "",
        "confidence": "MEDIUM"}],
        type_claims=[{"code": "V08", "claim_nature": "ALLEGATION",
                      "quote": "tim Budi Santoso diduga membagikan uang Rp50.000 kepada warga",
                      "reported_act": "tim membagikan uang Rp50.000 kepada warga",
                      "event_ref": "", "actors": ["Budi Santoso"]}],
        confidence={"relevance": "HIGH", "geography": "HIGH", "screening": "MEDIUM",
                    "actors": "MEDIUM"})
    adapted = c5.to_c4(successor, case["post"])
    assert adapted["c5"]["adapter_version"] == c5.ADAPTER_VERSION
    assert adapted["c5"]["actors"][0]["involvement"] == "SUBJECT_OF_ALLEGATION"
    assert adapted["c5"]["type_claims"][0]["claim_nature"] == "ALLEGATION"
    assert "actors" not in adapted["answer"] and "type_claims" not in adapted["answer"]
    # The adapter restores the frozen C4 contract enum, so the frozen validator accepts it.
    assert adapted["answer"]["contract"] == c4.WIRE_CONTRACT
    # The adapted answer is exactly what the frozen C4 validator accepts.
    answers = {}
    result = c4.validate_phase1_c4(adapted["answer"], case["post"], None, [], answers=answers)
    assert result["contract"] == c4.WIRE_CONTRACT
    block = involvement.candidate_block(case["post"], result, candidate_rows=ROWS)
    record = unified.assemble(result, case["post"], candidates=block, answers=answers)
    assert record["screening"]["possible_types"] == ["V08"]
    unregistered = c5.unregistered_mentions(adapted["c5"])
    assert unregistered[0]["source"] == "MODEL_ACTOR_BLOCK_C5"


def test_c5_contract_rejects_an_actor_that_is_not_a_source_excerpt():
    case = BY_KEY["PL-03"]
    confidence = {"relevance": "HIGH", "geography": "HIGH", "screening": "MEDIUM",
                  "actors": "MEDIUM"}
    answer = dict(wire(case), contract=c5.CONTRACT, confidence=confidence,
                  type_claims=[], actors=[{"mention": "Siti Aminah", "quote": "not in the post",
                                           "relationship": "MENTIONED",
                                           "identity_hint": "calon", "event_ref": "",
                                           "confidence": "HIGH"}])
    with pytest.raises(ValueError):
        c5.to_c4(answer, case["post"])
    unknown = dict(answer, actors=[{"mention": "Budi Santoso",
                                    "quote": "calon Wali Kota Surabaya Budi Santoso",
                                    "relationship": "KINGMAKER", "identity_hint": "calon",
                                    "event_ref": "", "confidence": "HIGH"}])
    with pytest.raises(ValueError):
        c5.to_c4(unknown, case["post"])


def test_the_frozen_c4_contract_is_unchanged():
    assert c4.WIRE_CONTRACT == "PHASE1_CONTEXT_20261225_C4"
    assert c5.SUPERSEDES == c4.WIRE_CONTRACT
    assert c5.CONTRACT != c4.WIRE_CONTRACT
    schema = c5.wire_schema()
    assert set(c5.additions()) == {"actors", "type_claims", "confidence"}
    # The C5 schema is the C4 schema plus the three blocks, with only the contract enum changed.
    c4_schema = c4.wire_schema()
    assert set(schema["properties"]) - set(c4_schema["properties"]) == {
        "actors", "type_claims", "confidence"}
    assert set(c4_schema["properties"]) - set(schema["properties"]) == set()
    assert schema["properties"]["states"] == c4_schema["properties"]["states"]
    assert schema["properties"]["context"] == c4_schema["properties"]["context"]


def test_cli_runs_the_whole_pipeline(tmp_path, capsys):
    case = BY_KEY["PL-03"]
    payload = {"post": case["post"], "answer": wire(case), "candidates": ROWS}
    path = tmp_path / "input.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert cli.main([str(path), "--summary"]) == 0
    text = capsys.readouterr().out
    assert "contract: %s" % unified.CONTRACT in text
    assert "relevance: RELEVANT" in text
    assert "candidates: Budi Santoso [MATCHED, ALLEGED_ACTOR]" in text
    assert "screening: POSSIBLE -> V08" in text
    assert "outcome: SUPPORTED" in text
    assert "phase2: ELIGIBLE (P203)" in text
    assert "review: none; HR02 pending authorization" in text
    assert cli.main([str(path)]) == 0
    full = json.loads(capsys.readouterr().out)
    assert full["contract"] == unified.CONTRACT
    assert full["review"]["pending_authorization"][0]["code"] == "HR02"


class _Sender:
    """A synthetic provider response. No network, no key, no model."""

    last_status = 200
    last_schema_mode = "STRICT_JSON_SCHEMA"

    def __init__(self, content):
        self.content = content

    def __call__(self, messages):
        assert [row["role"] for row in messages] == ["system", "user"]
        return {"choices": [{"message": {"content": self.content}}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18}}


def test_the_standalone_c4_runner_attaches_the_unified_record(monkeypatch):
    monkeypatch.delenv("BAWASLU_ASSESSMENT_DIAGNOSTICS", raising=False)
    case = BY_KEY["PL-03"]
    out = layer.run(case["post"], _Sender(json.dumps(wire(case))), candidates=ROWS)
    assert out["ok"] is True
    record = out["unified"]
    assert record is not None and out["unified_error"] is None
    assert record["candidates"]["candidate_count"] == 1
    assert record["screening"]["possible_types"] == ["V08"]
    assert out["layer"]["candidates"] == record["candidates"]["candidates"]
    assert out["layer"]["critical_missing"] == record["critical_missing"]


def test_the_runner_without_a_registry_snapshot_says_so(monkeypatch):
    monkeypatch.delenv("BAWASLU_ASSESSMENT_DIAGNOSTICS", raising=False)
    case = BY_KEY["PL-03"]
    out = layer.run(case["post"], _Sender(json.dumps(wire(case))))
    assert out["ok"] is True
    block = out["unified"]["candidates"]
    assert block["registry_row_count"] == 0
    assert block["registry_provenance"] == "NO_REGISTRY_SNAPSHOT"
    assert any(row["field"] == "candidates.registry_snapshot"
               for row in out["unified"]["unknowns"])
