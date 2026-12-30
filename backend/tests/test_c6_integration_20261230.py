"""End-to-end C6 integration: the three paths, the ten conditional capabilities, registry use.

Every case is a synthetic or reused offline fixture post plus a mocked provider response. The
runner under test is the production runner, so Phase 1 validation, the conditional Phase 2
execution, delta validation and final consolidation are all the real code paths.

What a pass shows: the engine produces one complete validated final record for each shape, and
Phase 2 runs only when a material, evidenced, authorized uncertainty exists. It is not evidence
of model accuracy, and no provider request is made.
"""
import copy
import json

import pytest

import test_c5_unified_pipeline_20261229 as T
from app import assessment_c6_contract_20261230 as contract
from app import assessment_c6_runner_20261230 as runner

AUTH = {"matter_id": "MATTER-C6-INTEGRATION-1", "approved_by": "OFFLINE_TEST_AUTHORIZATION",
        "detailed_violation_scope": True}
CLASSIFICATION = {"matter_id": "MATTER-C6-CLASS-1", "approved_by": "OFFLINE_TEST_AUTHORIZATION"}


class Sender:
    """Answers the real Phase 2 prompt with an authored payload. Records every trigger."""

    last_status = 200

    def __init__(self, payloads=None, default=None):
        self.payloads = payloads or {}
        self.default = default
        self.calls = []

    def __call__(self, messages):
        user = messages[1]["content"]
        trigger = next(line.split(":", 1)[1].strip() for line in user.splitlines()
                       if line.startswith("trigger:"))
        self.calls.append(trigger)
        payload = self.payloads.get(trigger)
        if payload is None:
            payload = self.default or {"contract": contract.DELTA_CONTRACT, "trigger": trigger,
                                       "deltas": [], "unresolved": []}
        return {"choices": [{"message": {"content": json.dumps(payload)}}]}


def payload(trigger, deltas=(), unresolved=()):
    return {"contract": contract.DELTA_CONTRACT, "trigger": trigger,
            "deltas": list(deltas), "unresolved": list(unresolved)}


def delta(field, value, quote, **extra):
    row = {"field": field, "value": value, "evidence_quote": quote,
           "justification": "authored fixture justification", "confidence": "MEDIUM"}
    row.update(extra)
    return row


def case(key):
    return next(item for item in T.CASES if item["key"] == key)


def run(case_key, payloads=None, **kwargs):
    item = case(case_key)
    return runner.assess(T.base(item)["post"], T.answer(item), candidate_rows=T.ROWS,
                         send=Sender(payloads), phase2_authorization=AUTH, **kwargs)


# --- synthetic cases ----------------------------------------------------------------------------

def undetermined_case():
    """One criterion the Phase 1 answer could not decide, with its own excerpt."""
    source = dict(T.PIPE["PL-19"])
    source["c5"] = {"actors": [], "type_claims": [],
                    "confidence": {"relevance": "MEDIUM", "geography": "MEDIUM",
                                   "screening": "LOW", "actors": "LOW"}}
    return source


IDENTITY_POST = ("Pak Budi, calon Wali Kota Surabaya, menghadiri acara silaturahmi warga di "
                 "Kota Surabaya pada 3 Desember 2026. Dalam acara itu, Budi Santoso "
                 "menyampaikan visi pembangunan kota.")


def identity_case():
    """An ambiguous short form the post itself resolves by naming the full identity later."""
    return {"key": "C6-ID-01", "post": IDENTITY_POST,
            "relevance": {
                "ER01": {"state": "Y", "quote": "Pak Budi, calon Wali Kota Surabaya, menghadiri "
                                                "acara silaturahmi warga"},
                "ER02": {"state": "Y", "quote": "acara silaturahmi warga di Kota Surabaya"}},
            "screening": {}, "others": "NNN",
            "context": {
                "locations": [{"mention": "Kota Surabaya",
                               "quote": "acara silaturahmi warga di Kota Surabaya",
                               "role": "ACTIVITY_LOCATION"}],
                "activities": [],
                "dates": [{"value": "3 Desember 2026", "quote": "pada 3 Desember 2026",
                           "kind": "EVENT_DATE"}],
                "event_anchor": None,
                "anchor_status": "NO_QUALIFYING_SUBSTANTIVE_EVENT",
                "anchor_note": "a social visit is not a substantive electoral event",
                "summary_en": "A candidate attended a gathering.",
                "summary_id": "Seorang kandidat menghadiri acara.", "clues": []},
            "c5": {"actors": [{"mention": "Budi Santoso",
                               "quote": "Budi Santoso menyampaikan visi pembangunan kota",
                               "identity_hint": "", "relationship": "PARTICIPANT",
                               "event_ref": "", "confidence": "MEDIUM"}],
                   "type_claims": [],
                   "confidence": {"relevance": "MEDIUM", "geography": "MEDIUM",
                                  "screening": "LOW", "actors": "MEDIUM"}}}


GEOGRAPHY_POST = ("Bawaslu Provinsi Jawa Timur dan Bawaslu Provinsi Jawa Barat menggelar rapat "
                  "koordinasi pengawasan pemilu pada 2 Desember 2026. Warga Desa Sukamaju "
                  "mengeluhkan dugaan pelanggaran pemungutan suara.")


def geography_case():
    """Two provinces in the post and one place the registry cannot attribute."""
    return {"key": "C6-GEO-01", "post": GEOGRAPHY_POST,
            "relevance": {
                "ER01": {"state": "Y", "quote": "rapat koordinasi pengawasan pemilu"},
                "BR01": {"state": "Y",
                         "quote": "Bawaslu Provinsi Jawa Timur dan Bawaslu Provinsi Jawa Barat "
                                  "menggelar rapat koordinasi pengawasan pemilu"}},
            "screening": {}, "others": "NNN",
            "context": {
                "locations": [
                    {"mention": "Jawa Timur",
                     "quote": "Bawaslu Provinsi Jawa Timur dan Bawaslu Provinsi Jawa Barat",
                     "role": "INSTITUTIONAL_JURISDICTION"},
                    {"mention": "Jawa Barat",
                     "quote": "Bawaslu Provinsi Jawa Barat menggelar rapat koordinasi",
                     "role": "INSTITUTIONAL_JURISDICTION"},
                    {"mention": "Desa Sukamaju",
                     "quote": "Warga Desa Sukamaju mengeluhkan dugaan pelanggaran pemungutan "
                              "suara",
                     "role": "MENTION_ONLY"}],
                "activities": [{"mention": "rapat koordinasi pengawasan pemilu",
                                "quote": "rapat koordinasi pengawasan pemilu",
                                "activity_type": "MEETING"}],
                "dates": [{"value": "2 Desember 2026", "quote": "pada 2 Desember 2026",
                           "kind": "EVENT_DATE"}],
                "event_anchor": None,
                "anchor_status": "NO_QUALIFYING_SUBSTANTIVE_EVENT",
                "anchor_note": "a coordination meeting is not a substantive electoral event",
                "summary_en": "Two provincial offices held a coordination meeting.",
                "summary_id": "Dua kantor provinsi menggelar rapat.", "clues": []},
            "c5": {"actors": [], "type_claims": [],
                   "confidence": {"relevance": "MEDIUM", "geography": "MEDIUM",
                                  "screening": "LOW", "actors": "LOW"}}}


# --- the three paths ----------------------------------------------------------------------------

def test_path_a_phase1_is_sufficient_and_phase2_never_runs():
    sender = Sender()
    out = runner.assess(T.base(case("C5-03"))["post"], T.answer(case("C5-03")),
                        candidate_rows=T.ROWS, send=sender, phase2_authorization=AUTH)
    runner.validate(out)
    assert out["phase2_execution"]["status"] == contract.NO_UNCERTAINTY
    assert sender.calls == []
    assert out["final"]["changes"] == []
    assert out["final"]["screening"]["possible_types"] == []


def test_path_b_authorized_phase2_produces_validated_corrections():
    out = run("C5-01", {"P203": payload("P203", [delta(
        "screening.types.V08", "NEEDS_CONTEXT", "dugaan politik uang")])})
    runner.validate(out)
    assert out["phase2_execution"]["status"] == contract.EXECUTED
    assert out["phase2_execution"]["provider_calls_executed"] == 1
    assert out["final"]["change_count"] == 1
    assert out["final"]["screening"]["types"]["V08"]["phase1_status"] == "POSSIBLE"


def test_path_c_unsupported_correction_is_rejected_and_phase1_stands():
    out = run("C5-01", {"P203": payload("P203", [delta(
        "screening.types.V08", "NONE", "a sentence that is not in the post")])})
    runner.validate(out)
    assert out["phase2_execution"]["status"] == contract.REJECTED_UNSUPPORTED
    assert out["final"]["changes"] == []
    assert out["final"]["rejected"][0]["code"] == "QUOTE_NOT_IN_SOURCE"
    assert out["final"]["screening"]["possible_types"] == ["V08"]


# --- the ten conditional capabilities -----------------------------------------------------------

def test_c2_1_p201_relevance_ambiguity_resolved():
    source = undetermined_case()
    out = runner.assess(source["post"], T.answer(source), candidate_rows=T.ROWS,
                        send=Sender({"P201": payload("P201", [delta(
                            "relevance.criteria.ER01.state", "YES",
                            "Panitia menyebut acara itu bagian dari tahapan pemilihan")])}),
                        phase2_authorization=AUTH)
    runner.validate(out)
    assert out["phase2_execution"]["triggers"][0]["code"] == "P201"
    assert out["final"]["relevance"]["category_label"] == "ELECTORAL"
    assert out["final"]["relevance"]["criteria"]["ER01"]["phase1_state"] == "UNDETERMINED"


def test_c2_2_p202_candidate_identity_corrected():
    source = identity_case()
    out = runner.assess(source["post"], T.answer(source), candidate_rows=T.ROWS,
                        send=Sender({"P202": payload("P202", [delta(
                            "candidates.Budi.identity", "C-PL-01",
                            "Budi Santoso menyampaikan visi pembangunan kota")])}),
                        phase2_authorization=AUTH)
    runner.validate(out)
    matched = [row for row in out["final"]["candidates"]["candidates"]
               if row.get("candidate_id") == "C-PL-01"]
    assert matched and all(row["identity_status"] == "MATCHED" for row in matched)
    assert out["final"]["changes"][0]["field"] == "candidates.Budi.identity"
    assert out["final"]["candidates"]["status"] == "MATCHED"


def test_c2_3_p202_geographic_attribution_corrected():
    source = geography_case()
    out = runner.assess(source["post"], T.answer(source), candidate_rows=T.ROWS,
                        send=Sender({"P202": payload("P202", [delta(
                            "geography.Desa Sukamaju.role", "INCIDENT_LOCATION",
                            "Warga Desa Sukamaju mengeluhkan dugaan pelanggaran pemungutan "
                            "suara")])}), phase2_authorization=AUTH)
    runner.validate(out)
    place = next(row for row in out["final"]["geography"]["locations"]
                 if row["mention"] == "Desa Sukamaju")
    assert place["role"] == "INCIDENT_LOCATION"
    assert place["phase1_role"] == "MENTION_ONLY"
    assert out["final"]["changes"][0]["trigger"] == "P202"


def test_c2_4_p203_r03_type_refined_using_supporting_evidence():
    rec = T.run(case("C5-08"))
    quote = rec["screening"]["types"]["V20"]["evidence"]
    out = run("C5-08", {"P203": payload("P203", [delta(
        "screening.types.V20", "NEEDS_CONTEXT", quote)])})
    runner.validate(out)
    assert out["final"]["screening"]["types"]["V20"]["status"] == "NEEDS_CONTEXT"
    assert out["final"]["screening"]["types"]["V20"]["definition"]


def test_c2_5_p204_material_reference_verified():
    out = run("C5-10", {"P204": payload("P204", [delta(
        "reference.V08.status", "VERIFIED", "terbukti melakukan politik uang",
        provenance={"registry": "R03", "record_id": "V08"})])})
    runner.validate(out)
    assert out["final"]["references"][0]["reference"] == "V08"
    assert out["final"]["references"][0]["status"] == "VERIFIED"
    assert out["final"]["references"][0]["provenance"]["record_id"] == "V08"


def test_c2_6_phase2_unavailable_or_unauthorized():
    item = case("C5-01")
    unauthorized = runner.assess(T.base(item)["post"], T.answer(item), candidate_rows=T.ROWS,
                                 send=Sender(), phase2_authorization=None)
    assert unauthorized["phase2_execution"]["status"] == contract.NOT_AUTHORIZED
    assert unauthorized["final"]["changes"] == []
    unavailable = runner.assess(T.base(item)["post"], T.answer(item), candidate_rows=T.ROWS,
                                send=None, phase2_authorization=AUTH)
    assert unavailable["phase2_execution"]["status"] == contract.UNAVAILABLE
    assert unavailable["phase2_execution"]["provider_calls_executed"] == 0
    assert unavailable["final"]["changes"] == []


def test_c2_7_phase2_produces_no_useful_additional_evidence():
    out = run("C5-01", {"P203": payload(
        "P203", [], [{"field": "screening.types.V08",
                      "reason": "the post does not characterise the act"}])})
    runner.validate(out)
    assert out["phase2_execution"]["status"] == contract.NO_USEFUL_EVIDENCE
    assert out["final"]["changes"] == []
    assert any(row.get("field") == "screening.types.V08"
               for row in out["final"]["unresolved"])


def test_c2_8_phase2_proposes_an_unsupported_correction():
    out = run("C5-01", {"P203": payload("P203", [delta(
        "screening.types.V24", "POSSIBLE", "dugaan politik uang")])})
    runner.validate(out)
    assert out["phase2_execution"]["status"] == contract.REJECTED_UNSUPPORTED
    assert out["final"]["rejected"][0]["code"] == "FIELD_NOT_TARGETED"


def test_c2_9_multiple_compatible_uncertainties_addressed_safely():
    rec = T.run(case("C5-19"))
    quote = rec["screening"]["types"]["V08"]["evidence"]
    out = run("C5-19", {"P203": payload("P203", [
        delta("screening.types.V08", "NEEDS_CONTEXT", quote),
        delta("screening.types.V10", "NONE", quote)])})
    runner.validate(out)
    assert out["phase2_execution"]["status"] == contract.EXECUTED
    assert out["final"]["change_count"] == 2
    assert out["final"]["screening"]["types"]["V08"]["status"] == "NEEDS_CONTEXT"
    assert out["final"]["screening"]["types"]["V10"]["status"] == "NONE"


def test_c2_10_phase1_sufficient_without_phase2():
    out = run("C5-06")
    assert out["phase2_execution"]["status"] == contract.NO_UNCERTAINTY
    assert out["final"]["changes"] == []


# --- framework guarantees -----------------------------------------------------------------------

def test_phase2_does_not_run_for_every_post():
    calls, clean = 0, []
    for item in T.CASES:
        sender = Sender()
        out = runner.assess_or_fail(T.base(item)["post"], T.answer(item),
                                    candidate_rows=T.ROWS, send=sender,
                                    phase2_authorization=AUTH)
        if out.get("status") == "FAILED":
            assert sender.calls == [], item["key"]
            continue
        assert out["final"] is not None, item["key"]
        calls += len(sender.calls)
        if not sender.calls:
            clean.append(item["key"])
    assert len(clean) >= 6, clean
    assert calls < len(T.CASES)


def test_every_final_record_uses_only_registry_codes_and_ids():
    snapshot = contract.registry_snapshot()
    outputs = [run("C5-01"), run("C5-08"), run("C5-10"), run("C5-19")]
    for out in outputs:
        final = out["final"]
        for code in final["screening"]["possible_types"]:
            assert code in snapshot["R03"]["codes"]
        for code, row in final["screening"]["types"].items():
            assert code in snapshot["R03"]["codes"]
        for row in final["candidates"]["candidates"]:
            if row.get("candidate_id"):
                assert row["candidate_id"] in {item["id"] for item in T.ROWS}
        for row in final["references"]:
            assert row["reference"] in (snapshot["R03"]["codes"] + snapshot["R04"]["codes"])


def test_diagnostics_and_requests_carry_no_post_text():
    item = case("C5-01")
    text = T.base(item)["post"]
    out = runner.assess(text, T.answer(item), candidate_rows=T.ROWS,
                        send=Sender({"P203": payload("P203", [])}),
                        phase2_authorization=AUTH)
    execution = out["phase2_execution"]
    serialized = json.dumps({key: execution[key] for key in
                             ("requests", "diagnostics", "triggers", "deltas")})
    assert text not in serialized
    assert "dugaan politik uang" not in serialized


def test_historical_c4_answer_still_runs_through_the_c6_runner():
    item = case("C5-03")
    out = runner.assess(T.base(item)["post"], T.wire(item), candidate_rows=T.ROWS)
    runner.validate(out)
    assert out["phase1"]["c5_status"] == "C4_COMPATIBILITY_ONLY"
    assert out["final"] is not None
    assert out["final"]["changes"] == []


def test_a_technical_failure_has_no_final_assessment():
    out = runner.assess_or_fail("a post", {"contract": "UNKNOWN", "states": {}})
    assert out["status"] == "FAILED"
    assert out["final"] is None
    assert out["phase2_execution"]["provider_calls_executed"] == 0
    assert out["technical_status"]["review_reason_raised"] is False
