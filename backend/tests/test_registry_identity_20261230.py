"""Registry-identity reconciliation: one authoritative R03 vocabulary, three compatible labels.

The defect this file guards: Phase 1 stamped the composed snapshot identity (``draft.3``) and
Phase 2 validated against the executable bundle (``draft.1``), so a real Phase 1 record made
P203 defer as a mismatch - and a record with no identity at all skipped the comparison. Both
directions are asserted here, together with the compatibility of the catalog label C5 cites.

No provider request, no database, no private data.
"""
import json

import pytest

import test_c5_unified_pipeline_20261229 as T
import test_v6_review_20261230 as V6
from app import assessment_c6_contract_20261230 as contract
from app import assessment_consolidation_20261230 as consolidation
from app import assessment_phase2_exec_20261230 as phase2
from app import assessment_registry_identity_20261230 as identity
from app import v6_review_20261230 as review
from app.assessment_registry_cache_20261207 import DraftRegistryCache
from app.assessment_registry_snapshot_20261207 import SNAPSHOT_VERSION
from app.assessment_unified_c4_20261229 import violation_labels

AUTH = {"matter_id": "MATTER-C6-OFFLINE-1", "approved_by": "OFFLINE_TEST_AUTHORIZATION",
        "detailed_violation_scope": True}


class Sender:
    """The Phase 2 prompt answered with an authored payload. No network."""

    last_status = 200

    def __init__(self, payloads):
        self.payloads = payloads
        self.calls = []

    def __call__(self, messages):
        user = messages[1]["content"]
        trigger = next(line.split(":", 1)[1].strip() for line in user.splitlines()
                       if line.startswith("trigger:"))
        self.calls.append(trigger)
        return {"choices": [{"message": {"content": json.dumps(self.payloads[trigger])}}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0}}


def payload(trigger, deltas=()):
    return {"contract": contract.DELTA_CONTRACT, "trigger": trigger,
            "deltas": list(deltas), "unresolved": []}


def delta(field, value, quote):
    return {"field": field, "value": value, "evidence_quote": quote,
            "justification": "authored fixture justification", "confidence": "MEDIUM"}


def record(key="C5-01"):
    out = T.layer.run(T.base(next(c for c in T.CASES if c["key"] == key))["post"],
                      T._Authored(T.answer(next(c for c in T.CASES if c["key"] == key)),
                                  candidate_rows=T.ROWS),
                      cache=DraftRegistryCache())
    assert out["ok"] is True, out.get("detail") or out.get("error")
    return out["record"]


# --- the labels --------------------------------------------------------------------------------

def test_the_two_seeds_describe_the_same_r03_vocabulary():
    checked = identity.verify_vocabulary()
    assert checked["authoritative"] == identity.AUTHORITATIVE == "20261207-draft.1"
    assert checked["catalog"] == identity.CATALOG == "20261207-draft.2"
    assert len(checked["codes"]) == 25


def test_a_rewritten_definition_is_not_a_compatible_vocabulary(tmp_path, monkeypatch):
    """A code set alone would accept a category whose meaning silently changed."""
    seed = json.loads(identity.AUTHORITATIVE_SEED.read_text(encoding="utf-8"))
    for row in seed["registries"]["R03"]["records"]:
        if row["id"] == "V01":
            row["definition"] = "A different meaning for the same code"
    tampered = tmp_path / "tampered-seed.json"
    tampered.write_text(json.dumps(seed), encoding="utf-8")
    monkeypatch.setattr(identity, "AUTHORITATIVE_SEED", tampered)
    with pytest.raises(ValueError, match="V01"):
        identity.verify_vocabulary()


def test_the_snapshot_constant_is_the_third_label_not_a_fourth_vocabulary():
    assert SNAPSHOT_VERSION == identity.SNAPSHOT == "20261207-draft.3"
    assert identity.resolve(SNAPSHOT_VERSION)["version"] == identity.AUTHORITATIVE
    assert identity.resolve(SNAPSHOT_VERSION)["role"] == "COMPOSED_SNAPSHOT"


@pytest.mark.parametrize("label", [identity.AUTHORITATIVE, identity.CATALOG, identity.SNAPSHOT])
def test_every_compatible_label_resolves_to_the_authoritative_version(label):
    resolved = identity.resolve(label)
    assert resolved["compatible"] is True
    assert resolved["reason_code"] == identity.COMPATIBLE
    assert resolved["version"] == identity.AUTHORITATIVE
    assert identity.require(label) == identity.AUTHORITATIVE


@pytest.mark.parametrize("label", [None, "", "   ", "20261207-draft.4", "20261207-draft.2.1",
                                   "OTHER-REGISTRY-1", "20261207-schedules-draft.1"])
def test_an_empty_or_foreign_label_is_never_compatible(label):
    resolved = identity.resolve(label)
    assert resolved["compatible"] is False
    assert resolved["reason_code"] in (identity.MISSING, identity.MISMATCH)
    with pytest.raises(ValueError):
        identity.require(label)


def test_a_missing_label_is_reported_apart_from_a_foreign_one():
    assert identity.resolve(None)["reason_code"] == identity.MISSING
    assert identity.resolve("OTHER-REGISTRY-1")["reason_code"] == identity.MISMATCH


# --- what each consumer actually reads ---------------------------------------------------------

def test_phase_one_names_both_the_snapshot_identity_and_the_authoritative_vocabulary():
    rec = record()
    versions = rec["versions"]
    assert versions["registry_version"] == identity.SNAPSHOT
    assert versions["r03_registry_version"] == identity.AUTHORITATIVE
    assert versions["r03_registry_status"] == identity.STATUS
    assert versions["registry_identity"]["authoritative"] == identity.AUTHORITATIVE


def test_the_c5_proposal_cites_the_catalog_it_read_and_the_vocabulary_it_describes():
    rec = record()
    proposals = rec["violation_claims"]["proposals"]
    assert proposals
    assert {row["registry_version"] for row in proposals} == {identity.CATALOG}
    assert {row["r03_registry_version"] for row in proposals} == {identity.AUTHORITATIVE}
    accepted = rec["violation_claims"]["accepted_types"]
    assert all(row["r03_registry_version"] == identity.AUTHORITATIVE for row in accepted)


def test_the_label_projection_keeps_the_catalog_and_the_authoritative_version_apart():
    labels = violation_labels()
    assert {row["registry_version"] for row in labels.values()} == {identity.CATALOG}
    assert {row["r03_registry_version"] for row in labels.values()} == {identity.AUTHORITATIVE}


def test_phase_two_and_the_record_resolve_to_the_same_authoritative_version():
    rec = record()
    execution = phase2.execute(rec, send=Sender({"P203": payload("P203", [delta(
        "screening.types.V08", "NEEDS_CONTEXT", "dugaan politik uang")])}), authorization=AUTH)
    registry = execution["registry"]
    assert registry["version"] == contract.registry_snapshot()["R03"]["version"]
    assert identity.resolve(registry["phase1_registry_version"])["version"] == registry["version"]
    assert registry["identity"]["authoritative"] == identity.AUTHORITATIVE


def test_consolidation_stamps_the_authoritative_version_and_keeps_phase_one_beside_it():
    rec = record()
    execution = phase2.execute(rec, send=Sender({"P203": payload("P203", [delta(
        "screening.types.V08", "NEEDS_CONTEXT", "dugaan politik uang")])}), authorization=AUTH)
    result = consolidation.consolidate(rec, execution)
    screening = result["final"]["screening"]
    assert screening["registry_version"] == identity.AUTHORITATIVE
    assert screening["phase1_registry_version"] == identity.SNAPSHOT
    assert screening["registry_identity"]["catalog"] == identity.CATALOG
    assert result["versions"]["registry"] == identity.AUTHORITATIVE


def test_the_v6_review_reads_the_authoritative_bundle():
    registry = review.registry_records()
    assert registry["version"] == identity.AUTHORITATIVE
    assert registry["identity"]["snapshot"] == identity.SNAPSHOT
    assert identity.compatible(registry["version"])


# --- mismatch rejection at the two decision points ---------------------------------------------

@pytest.mark.parametrize("label", ["", None, "OTHER-REGISTRY-1"])
def test_p203_never_executes_against_an_unusable_registry_label(label):
    rec = record()
    rec["versions"]["r03_registry_version"] = label
    rec["versions"]["registry_version"] = label
    sender = Sender({"P203": payload("P203", [])})
    execution = phase2.execute(rec, send=sender, authorization=AUTH)
    assert execution["provider_calls_executed"] == 0
    assert sender.calls == []
    entry = execution["triggers"][2]
    assert entry["code"] == "P203"
    assert entry["status"] == contract.DEFERRED
    assert entry["reason_code"] in ("REGISTRY_IDENTITY_MISSING", "REGISTRY_VERSION_MISMATCH")


@pytest.mark.parametrize("label", [identity.CATALOG, identity.SNAPSHOT])
def test_a_decisions_file_may_name_any_compatible_label(tmp_path, label):
    package = V6._package(1)
    digest = V6._digest(package)
    payload, _ = V6._payload(tmp_path, package, digest)
    payload["reference_versions"]["registry_version"] = label
    assert review.validate_decisions(payload, package, digest, directory=tmp_path)


@pytest.mark.parametrize("label", ["", None, "OTHER-REGISTRY-1", "20261207-draft.4"])
def test_a_decisions_file_naming_a_foreign_label_is_refused(tmp_path, label):
    package = V6._package(1)
    digest = V6._digest(package)
    payload, _ = V6._payload(tmp_path, package, digest)
    payload["reference_versions"]["registry_version"] = label
    with pytest.raises(ValueError) as error:
        review.validate_decisions(payload, package, digest, directory=tmp_path)
    assert "registry version mismatch" in str(error.value)
