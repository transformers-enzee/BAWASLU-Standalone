"""Offline tests of the executable Phase 2: authorization, budget, P201-P204, rejection.

Every case runs the production executor against a real validated Phase 1 record produced by the
C5 pipeline, with only the provider call replaced by an authored response. What a pass shows is
that the executor resolves what a registry can resolve, asks once when an answer can settle a
field, and refuses every correction the record, the registry or the evidence does not support.

It is not evidence of model accuracy: no provider request is made, and every answer is authored.
"""
import copy
import json

import pytest

import test_c5_unified_pipeline_20261229 as T
from app import assessment_c6_contract_20261230 as contract
from app import assessment_c6_runner_20261230 as runner
from app import assessment_consolidation_20261230 as consolidation
from app import assessment_phase2_exec_20261230 as phase2
from app import assessment_unified_c5_20261229 as unified
from app.assessment_registry_cache_20261207 import DraftRegistryCache

AUTH = {"matter_id": "MATTER-C6-OFFLINE-1", "approved_by": "OFFLINE_TEST_AUTHORIZATION",
        "detailed_violation_scope": True}


class Sender:
    """A sender that answers the real Phase 2 prompt with an authored payload. No network."""

    last_status = 200

    def __init__(self, payloads):
        self.payloads = payloads
        self.calls = []

    def __call__(self, messages):
        user = messages[1]["content"]
        assert messages[0]["content"] == phase2.SYSTEM_PROMPT
        assert contract.DELTA_CONTRACT in user
        trigger = next(line.split(":", 1)[1].strip() for line in user.splitlines()
                       if line.startswith("trigger:"))
        self.calls.append(trigger)
        payload = self.payloads[trigger]
        if isinstance(payload, Exception):
            raise payload
        return {"choices": [{"message": {"content": json.dumps(payload)}}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0}}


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


def record(key):
    """A real Phase 1 record, produced with the production registry cache.

    The cache matters: without it the record carries no registry identity at all, and the P203
    registry gate has nothing to validate. A production run always pins the snapshot, so the
    trace has to as well.
    """
    out = T.layer.run(T.base(case(key))["post"],
                      T._Authored(T.answer(case(key)), candidate_rows=T.ROWS),
                      cache=DraftRegistryCache())
    assert out["ok"] is True, out.get("detail") or out.get("error")
    return out["record"]


def undetermined_case():
    """PL-19: one criterion the Phase 1 answer could not decide, with its own excerpt."""
    source = dict(T.PIPE["PL-19"])
    source["c5"] = {"actors": [], "type_claims": [],
                    "confidence": {"relevance": "MEDIUM", "geography": "MEDIUM",
                                   "screening": "LOW", "actors": "LOW"}}
    return source


def with_trigger(rec, code, **changes):
    """A copy of a record whose named plan trigger carries the given changes."""
    out = copy.deepcopy(rec)
    for row in out["phase2"]["triggers"]:
        if row["code"] == code:
            row.update(changes)
    if changes.get("status") == "ELIGIBLE":
        out["phase2"]["status"] = "ELIGIBLE"
    return out


# --- contracts ---------------------------------------------------------------------------------

def test_field_ownership_is_by_shape_not_by_name():
    assert contract.field_owned("P201", "relevance.criteria.ER03.state")
    assert not contract.field_owned("P201", "relevance.criteria.ER07.state")
    assert not contract.field_owned("P201", "relevance.label")
    assert contract.field_owned("P202", "candidates.Budi.identity")
    assert contract.field_owned("P202", "geography.Kota Malang.role")
    assert contract.field_owned("P202", "event.dates")
    assert not contract.field_owned("P202", "screening.types.V08")
    assert contract.field_owned("P203", "screening.types.V08")
    assert not contract.field_owned("P203", "screening.types.V25")
    assert contract.field_owned("P204", "reference.V08.status")
    assert contract.field_owned("P204", "reference.LEG01.status")
    assert not contract.field_owned("P204", "reference.V08.value")


def test_authorization_block_states_only_what_the_caller_supplied():
    missing = phase2.authorization_block(None)
    assert missing["established"] is False
    assert missing["detailed_violation_scope"]["established"] is False
    assert missing["paid_provider_request_authorized"] is False
    partial = phase2.authorization_block({"matter_id": "M-1"})
    assert partial["established"] is False
    established = phase2.authorization_block(AUTH)
    assert established["established"] is True
    assert established["detailed_violation_scope"]["established"] is True
    production = phase2.authorization_block(AUTH, classification_mode="PRODUCTION")
    assert production["classification"]["restricted"] is True
    assert production["classification"]["authorized"] is False


# --- P201 --------------------------------------------------------------------------------------

def test_p201_resolves_an_undecided_criterion_and_recomputes_relevance():
    source = undetermined_case()
    rec = unified.assess(source["post"], T.answer(source), candidate_rows=T.ROWS)
    assert rec["phase2"]["triggers"][0]["status"] == "ELIGIBLE"
    sender = Sender({"P201": payload("P201", [delta(
        "relevance.criteria.ER01.state", "YES",
        "Panitia menyebut acara itu bagian dari tahapan pemilihan")])})
    execution = phase2.execute(rec, send=sender, authorization=AUTH)
    assert execution["status"] == contract.EXECUTED
    assert execution["provider_calls_executed"] == 1
    assert [row["field"] for row in execution["deltas"]["accepted"]] == [
        "relevance.criteria.ER01.state"]
    result = consolidation.consolidate(rec, execution)
    final = result["final"]
    assert final["relevance"]["criteria"]["ER01"]["state"] == "YES"
    assert final["relevance"]["category_label"] == "ELECTORAL"
    assert final["relevance"]["label"] == "RELEVANT"
    assert final["relevance"]["categories"] == ["ELECTORAL_OPERATIONS"]
    assert final["relevance"]["phase1_label"] == "UNDETERMINED"
    assert final["changes"][0]["before"] == "UNDETERMINED"


def test_p201_refuses_a_criterion_phase1_already_decided():
    rec = record("C5-01")
    rec = with_trigger(rec, "P201", status="ELIGIBLE", fields=["relevance.criteria.ER01.state"],
                       targeted_criteria=["ER01"])
    execution = phase2.execute(rec, send=Sender({"P201": payload("P201", [delta(
        "relevance.criteria.ER01.state", "NO", "dugaan politik uang")])}),
        authorization=AUTH)
    assert execution["deltas"]["accepted"] == []
    assert execution["deltas"]["rejected"][0]["code"] == "CRITERION_ALREADY_DECIDED"


# --- P203 --------------------------------------------------------------------------------------

def test_p203_refines_a_shortlisted_type_with_its_own_evidence():
    rec = record("C5-01")
    execution = phase2.execute(rec, send=Sender({"P203": payload("P203", [delta(
        "screening.types.V08", "NEEDS_CONTEXT", "dugaan politik uang")])}),
        authorization=AUTH)
    assert execution["status"] == contract.EXECUTED
    result = consolidation.consolidate(rec, execution)
    screening = result["final"]["screening"]
    assert screening["types"]["V08"]["status"] == "NEEDS_CONTEXT"
    assert screening["types"]["V08"]["source"] == "PHASE2"
    assert screening["status"] == "NEEDS_CONTEXT"
    assert screening["possible_types"] == []
    assert screening["types"]["V08"]["label"] == "Money Politics"


def test_p203_v99_needs_a_taxonomy_gap():
    rec = record("C5-01")
    rec = with_trigger(rec, "P203", targeted_types=["V99"], fields=["screening.types.V99"])
    execution = phase2.execute(rec, send=Sender({"P203": payload("P203", [delta(
        "screening.types.V99", "POSSIBLE", "dugaan politik uang")])}), authorization=AUTH)
    assert execution["deltas"]["rejected"][0]["code"] == "V99_WITHOUT_TAXONOMY_GAP"
    execution = phase2.execute(rec, send=Sender({"P203": payload("P203", [delta(
        "screening.types.V99", "POSSIBLE", "dugaan politik uang",
        taxonomy_gap="conduct outside the 24 named types")])}), authorization=AUTH)
    assert execution["deltas"]["accepted"][0]["taxonomy_gap"]


def test_p203_rejects_a_duplicate_category_in_one_answer():
    rec = record("C5-19")
    quote = rec["screening"]["types"]["V08"]["evidence"]
    execution = phase2.execute(rec, send=Sender({"P203": payload("P203", [
        delta("screening.types.V08", "NEEDS_CONTEXT", quote),
        delta("screening.types.V08", "NONE", quote)])}), authorization=AUTH)
    assert execution["deltas"]["accepted"]
    codes = [row["code"] for row in execution["deltas"]["rejected"]]
    assert "DUPLICATE_CATEGORY" in codes


def test_p203_refuses_a_registry_version_mismatch():
    rec = record("C5-01")
    rec["versions"]["r03_registry_version"] = "OTHER-REGISTRY-1"
    sender = Sender({"P203": payload("P203", [])})
    execution = phase2.execute(rec, send=sender, authorization=AUTH)
    assert execution["provider_calls_executed"] == 0
    assert sender.calls == []
    assert execution["triggers"][2]["reason_code"] == "REGISTRY_VERSION_MISMATCH"


def test_p203_runs_on_a_record_whose_identity_is_the_composed_snapshot():
    """The regression this milestone fixes: a real Phase 1 record stamps draft.3, not draft.1."""
    rec = record("C5-01")
    assert rec["versions"]["registry_version"] == "20261207-draft.3"
    assert rec["versions"]["r03_registry_version"] == "20261207-draft.1"
    execution = phase2.execute(rec, send=Sender({"P203": payload("P203", [delta(
        "screening.types.V08", "NEEDS_CONTEXT", "dugaan politik uang")])}), authorization=AUTH)
    assert execution["triggers"][2]["status"] == contract.EXECUTED
    assert execution["registry"]["phase1_registry_version"] == "20261207-draft.3"
    assert execution["registry"]["version"] == "20261207-draft.1"


def test_p203_refuses_a_record_with_no_registry_identity():
    rec = record("C5-01")
    rec["versions"]["registry_version"] = ""
    rec["versions"]["r03_registry_version"] = None
    sender = Sender({"P203": payload("P203", [])})
    execution = phase2.execute(rec, send=sender, authorization=AUTH)
    assert execution["provider_calls_executed"] == 0
    assert sender.calls == []
    assert execution["triggers"][2]["reason_code"] == "REGISTRY_IDENTITY_MISSING"


def test_p203_needs_the_detailed_violation_scope():
    rec = record("C5-01")
    sender = Sender({"P203": payload("P203", [])})
    execution = phase2.execute(
        rec, send=sender,
        authorization={"matter_id": "M-1", "approved_by": "OFFLINE"})
    assert execution["provider_calls_executed"] == 0
    assert execution["triggers"][2]["status"] == contract.DEFERRED
    assert execution["triggers"][2]["reason_code"] == "DETAILED_VIOLATION_SCOPE_NOT_AUTHORIZED"


def test_p203_refuses_a_production_classification_without_authorization():
    rec = record("C5-01")
    sender = Sender({"P203": payload("P203", [])})
    execution = phase2.execute(rec, send=sender, authorization=AUTH,
                               classification_mode="PRODUCTION")
    assert execution["provider_calls_executed"] == 0
    assert execution["triggers"][2]["reason_code"] == (
        "RESTRICTED_CLASSIFICATION_NOT_AUTHORIZED")


# --- P204 --------------------------------------------------------------------------------------

def test_p204_verifies_a_registry_record_and_rejects_an_unknown_one():
    rec = record("C5-10")
    assert "P204" in [row["code"] for row in rec["phase2"]["triggers"]
                      if row["status"] == "ELIGIBLE"]
    good = delta("reference.V08.status", "VERIFIED", "terbukti melakukan politik uang",
                 provenance={"registry": "R03", "record_id": "V08"})
    execution = phase2.execute(rec, send=Sender({"P204": payload("P204", [good])}),
                               authorization=AUTH)
    assert execution["deltas"]["accepted"][0]["value"] == "VERIFIED"
    bad = delta("reference.V08.status", "VERIFIED", "terbukti melakukan politik uang",
                provenance={"registry": "R04", "record_id": "LEG99"})
    execution = phase2.execute(rec, send=Sender({"P204": payload("P204", [bad])}),
                               authorization=AUTH)
    assert execution["deltas"]["rejected"][0]["code"] == "REFERENCE_NOT_IN_REGISTRY"


def test_p204_unavailable_reference_is_unresolved_without_a_provider_call():
    rec = record("C5-10")
    rec = with_trigger(rec, "P203", status="SKIPPED")
    rec = with_trigger(rec, "P204", targeted_types=["LEG09"],
                       fields=["reference.LEG09.status"])
    sender = Sender({"P204": payload("P204", [])})
    execution = phase2.execute(rec, send=sender, authorization=AUTH)
    assert sender.calls == []
    assert execution["provider_calls_executed"] == 0
    accepted = execution["deltas"]["accepted"]
    assert accepted and accepted[0]["value"] == contract.UNRESOLVED
    assert accepted[0]["source"] == "DETERMINISTIC"
    result = consolidation.consolidate(rec, execution)
    assert result["final"]["changes"] == []
    assert any(row["field"] == "reference.LEG09.status"
               for row in result["final"]["unresolved"])


# --- gates -------------------------------------------------------------------------------------

def test_no_authorization_means_no_correction_and_no_call():
    rec = record("C5-01")
    sender = Sender({"P203": payload("P203", [delta(
        "screening.types.V08", "NEEDS_CONTEXT", "dugaan politik uang")])})
    execution = phase2.execute(rec, send=sender)
    assert execution["status"] == contract.NOT_AUTHORIZED
    assert execution["provider_calls_executed"] == 0
    assert sender.calls == []
    result = consolidation.consolidate(rec, execution)
    assert result["final"]["changes"] == []


def test_budget_is_shared_and_exhaustion_makes_no_call():
    rec = record("C5-01")
    sender = Sender({"P203": payload("P203", [])})
    execution = phase2.execute(rec, send=sender, authorization=AUTH,
                               budget={"max_requests": 0})
    assert execution["status"] == contract.BUDGET_EXHAUSTED
    assert execution["provider_calls_executed"] == 0
    assert sender.calls == []
    assert execution["budget"]["remaining"] == 0


def test_a_technical_error_is_not_a_negative_assessment():
    rec = record("C5-01")
    sender = Sender({"P203": RuntimeError("provider timeout")})
    execution = phase2.execute(rec, send=sender, authorization=AUTH)
    assert execution["status"] == contract.TECHNICAL_ERROR
    assert execution["provider_calls_executed"] == 1
    result = consolidation.consolidate(rec, execution)
    assert result["final"]["changes"] == []
    assert result["final"]["screening"]["possible_types"] == ["V08"]
    assert result["final"]["phase2"]["technical_errors"] == 1
    assert result["final"]["status"] == "PHASE1_ONLY_TECHNICAL_ERROR"


def test_duplicate_request_id_is_refused():
    rec = record("C5-01")
    view = contract.phase1_view(rec)
    request_id = contract.request_id(view["digest"], "P203",
                                     view["registry"]["R03"]["version"])
    sender = Sender({"P203": payload("P203", [])})
    execution = phase2.execute(rec, send=sender, authorization=AUTH, seen={request_id})
    assert execution["provider_calls_executed"] == 0
    assert execution["requests"][0]["status"] == "DUPLICATE_REQUEST"
    assert sender.calls == []


def test_ambiguous_identity_evidence_is_rejected():
    rec = record("C5-04")
    assert rec["candidates"]["status"] == "AMBIGUOUS"
    sender = Sender({"P202": payload("P202", [delta(
        "candidates.Budi.identity", "C-PL-01",
        "Pak Budi, calon Wali Kota Surabaya")])})
    execution = phase2.execute(rec, send=sender, authorization=AUTH,
                               candidate_rows=T.ROWS)
    codes = [row["code"] for row in execution["deltas"]["rejected"]]
    assert "IDENTITY_EVIDENCE_AMBIGUOUS" in codes
    assert execution["deltas"]["accepted"] == []


def test_a_unique_registry_alias_resolves_without_a_provider_call():
    rec = record("C5-04")
    rows = [row for row in T.ROWS if row["id"] != "C-PL-06"]
    sender = Sender({"P202": payload("P202", [])})
    execution = phase2.execute(rec, send=sender, authorization=AUTH, candidate_rows=rows)
    assert sender.calls == []
    accepted = execution["deltas"]["accepted"]
    assert accepted and accepted[0]["value"] == "C-PL-01"
    assert accepted[0]["source"] == "DETERMINISTIC"
    result = consolidation.consolidate(rec, execution)
    assert result["final"]["changes"][0]["field"] == "candidates.Budi.identity"


def test_date_normalization_is_explicit_only():
    assert phase2.normalize_date("12 Desember 2026") == "2026-12-12"
    assert phase2.normalize_date("2026-12-12") == "2026-12-12"
    assert phase2.normalize_date("pekan lalu") is None
    assert phase2.normalize_date("kemarin") is None


def test_validate_execution_refuses_a_retry_or_a_real_provider():
    rec = record("C5-01")
    execution = phase2.execute(rec, send=Sender({"P203": payload("P203", [])}),
                               authorization=AUTH)
    broken = copy.deepcopy(execution)
    broken["real_provider"] = True
    with pytest.raises(ValueError):
        phase2.validate_execution(broken)
    broken = copy.deepcopy(execution)
    broken["requests"][0]["attempts"] = 2
    with pytest.raises(ValueError):
        phase2.validate_execution(broken)
