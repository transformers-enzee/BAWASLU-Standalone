"""Offline tests for the private V6 calibration review bundle.

Every fixture here is synthetic: no real post text, no private identifier and no proposed
reference from the restricted store is used. What is checked is the review surface's shape and
its independence guarantees - all five cases presented, every field actionable, the registry's
own definitions attached, nothing self-confirming and nothing written into the repository.
"""
import hashlib
import json

import pytest

from app import benchmark_v6_calibration_20261229 as calibration
from app import v6_review_20261229 as review

PROPOSED = "PROPOSED_AI_ASSISTED"


def _block(proposed, excerpt=None, confidence="MEDIUM", note=None):
    return {"status": PROPOSED, "proposed": proposed, "basis_excerpt": excerpt,
            "confidence": confidence, "note": note}


def _reference(**overrides):
    reference = {
        "status": PROPOSED,
        "provenance": "synthetic",
        "relevance": _block({"label": "RELEVANT", "categories": ["ELECTORAL_OPERATIONS"],
                             "criteria": {"ER01": "YES", "BR02": "NO"},
                             "reason": "synthetic reason"}, excerpt="synthetic excerpt"),
        "geography": _block([{"mention": "Jakarta", "role": "MENTION_ONLY", "reason": "synthetic"}]),
        "province_regency": _block({"province": "DKI Jakarta", "attribution": "EXPLICIT_MENTION",
                                    "regency_city": None}),
        "candidate_identity": _block([{"mention": "A", "canonical_name": "A",
                                       "identity_status": "MATCHED", "involvement": "NOT_STATED"}]),
        "screening": _block({"status": "POSSIBLE", "possible_types": ["V24"],
                             "needs_context_types": [], "reason": "synthetic"}),
        "r03_categories": _block({"proposed": [{"code": "V24", "label": "synthetic",
                                                "status": "POSSIBLE",
                                                "registry_status": "DRAFT_NOT_APPROVED",
                                                "reported_act": "synthetic act",
                                                "evidence": "synthetic evidence",
                                                "reviewer_check": "synthetic check"}],
                                  "rule": "one category"}),
        "claim_attribution": _block({"speaker": "synthetic", "nature": "ALLEGATION",
                                     "alleged_actor": "synthetic"}),
        "dates": _block({"dates": [], "temporal_precision": "NONE"}),
        "unknowns": _block(["synthetic unknown"]),
        "phase2": _block({"P201": "SKIPPED", "P202": "SKIPPED", "P203": "DEFERRED",
                          "P204": "SKIPPED", "reason": "synthetic", "execution_allowed": False}),
        "human_review": _block({"recommendation": "NONE", "reasons": [],
                                "automatic_referral": False}),
    }
    reference.update(overrides)
    return reference


def _case(index, **overrides):
    case = {
        "key": "synthetic-%d" % index,
        "public_id": "synthetic-public-%d" % index,
        "case_class": list(calibration.CASE_CLASSES)[index % 5],
        "platform": "synthetic-platform",
        "published_at": "2026-11-0%d" % (index + 1),
        "language": "id",
        "text": "synthetic calibration post text number %d with a synthetic excerpt" % index,
        "screening": {"exposure": {"status": "ELIGIBLE", "checks": []}, "registry_mentions": [],
                      "province_mentions": [], "case_class": "SYNTHETIC", "note": "synthetic"},
        "proposed_reference": _reference(),
        "confirmation": {field: None for field in calibration.REFERENCE_FIELDS},
        "human_confirmed": False,
        "frozen": False,
        "confirmed_at": None,
        "reviewer": {"name": "Bryan", "status": "PROPOSED_REVIEWER_PENDING_CONFIRMATION"},
    }
    case.update(overrides)
    return case


def _package(count=5):
    return {
        "calibration_version": calibration.CALIBRATION_VERSION,
        "dataset_id": calibration.DATASET_ID,
        "exposure_version": calibration.EXPOSURE_VERSION,
        "status": calibration.PENDING,
        "reference_status": PROPOSED,
        "reviewer": {"name": "Bryan", "status": "PROPOSED_REVIEWER_PENDING_CONFIRMATION"},
        "instructions": "synthetic",
        "screening_summary": {"corpus_examined": 0},
        "selection": {"version": calibration.CALIBRATION_VERSION, "seed": 0, "size": count,
                      "covered": [], "missing": [], "shortages": []},
        "cases": [_case(index) for index in range(count)],
        "provenance": {"provider_requests_made": 0},
    }


def _digest(package):
    return hashlib.sha256(json.dumps(package, sort_keys=True).encode("utf-8")).hexdigest()


def test_the_bundle_presents_every_case_and_all_twelve_criteria():
    package = _package()
    bundle = review.build_bundle(package, _digest(package))
    assert len(bundle["cases"]) == 5
    registry = review.registry_records()
    assert len(registry["criteria"]) == 12
    for case in bundle["cases"]:
        paths = {field["path"] for field in case["fields"]}
        assert {"relevance.%s" % code for code in registry["criteria"]} <= paths
        assert {"relevance", "geography", "province_regency", "candidate_identity", "screening",
                "r03_categories", "claim_attribution", "dates", "unknowns", "phase2",
                "human_review"} <= paths


def test_a_criterion_the_proposal_does_not_address_is_marked_not_stated():
    bundle = review.build_bundle(_package(1), "digest")
    criteria = {field["path"]: field for field in bundle["cases"][0]["fields"]
                if field["path"].startswith("relevance.")}
    assert criteria["relevance.ER01"]["summary"] == "YES"
    assert criteria["relevance.ER02"]["summary"] == "NOT_STATED"
    assert "does not address" in criteria["relevance.ER02"]["note"]


def test_r03_proposals_carry_the_registry_definition_and_exclusion():
    bundle = review.build_bundle(_package(1), "digest")
    field = [item for item in bundle["cases"][0]["fields"] if item["path"] == "r03_categories"][0]
    record = field["registry_records"][0]
    registry = review.registry_records()["violations"]["V24"]
    assert record["label"] == registry["label"]
    assert record["definition"] == registry["definition"]
    assert record["status"] == "DRAFT_NOT_APPROVED"


def test_the_page_is_self_contained_and_needs_no_network():
    package = _package()
    html = review.build(package, _digest(package))["html"]
    assert "http://" not in html and "https://" not in html
    assert "<script src" not in html and "<link " not in html
    assert "noindex" in html


def test_every_field_offers_confirm_correct_and_unresolved():
    package = _package(1)
    html = review.build(package, _digest(package))["html"]
    assert html.count('value="CONFIRM"') == html.count('value="CORRECT"') == html.count('value="UNRESOLVED"')
    assert html.count('value="CONFIRM"') >= 12 + 10


def test_the_page_states_that_nothing_is_confirmed():
    html = review.build(_package(1), "digest")["html"]
    assert "not a reference" in html
    assert calibration.PENDING in html


def test_writing_inside_the_repository_is_refused(tmp_path):
    package = _package(1)
    with pytest.raises(SystemExit):
        review.write_bundle(package, _digest(package), directory=review._repository_root())
    assert not (review._repository_root() / review.STORE_DIR).exists()


def test_writing_into_a_private_directory_produces_owner_only_files(tmp_path):
    package = _package(1)
    written = review.write_bundle(package, _digest(package), directory=tmp_path)
    for name, info in written.items():
        assert info["bytes"] > 0
        assert oct((tmp_path / review.STORE_DIR / name).stat().st_mode & 0o777) == "0o600"
    assert oct((tmp_path / review.STORE_DIR).stat().st_mode & 0o777) == "0o700"


def test_decisions_are_appended_and_never_confirm_the_package(tmp_path):
    package = _package(1)
    digest = _digest(package)
    payload = {"package_sha256": digest, "reviewer": "Bryan",
               "decisions": [{"field": "relevance", "decision": "CORRECT",
                              "corrected_value": "UNDETERMINED", "note": "synthetic"},
                             {"field": "relevance.ER02", "decision": "UNRESOLVED"}]}
    result = review.record_decisions(payload, digest, directory=tmp_path)
    assert result["recorded"] == 2 and result["package_unchanged"] is True
    entries = review.audit_log(directory=tmp_path)
    assert [entry["field"] for entry in entries] == ["relevance", "relevance.ER02"]
    assert all(entry["reference_effect"] == "RECORDED_ONLY_NOT_CONFIRMED" for entry in entries)
    assert all(entry["package_sha256"] == digest for entry in entries)
    assert review.audit_log(directory=tmp_path)[0]["recorded_at"].endswith("Z")


def test_a_second_import_appends_rather_than_replacing_history(tmp_path):
    digest = _digest(_package(1))
    for decision in ("CONFIRM", "UNRESOLVED"):
        review.record_decisions({"package_sha256": digest, "reviewer": "Bryan",
                                 "decisions": [{"field": "screening", "decision": decision}]},
                                digest, directory=tmp_path)
    entries = review.audit_log(directory=tmp_path)
    assert [entry["decision"] for entry in entries] == ["CONFIRM", "UNRESOLVED"]


def test_an_unknown_field_or_decision_is_refused(tmp_path):
    digest = _digest(_package(1))
    with pytest.raises(ValueError):
        review.record_decisions({"package_sha256": digest,
                                 "decisions": [{"field": "invented.field", "decision": "CONFIRM"}]},
                                digest, directory=tmp_path)
    with pytest.raises(ValueError):
        review.record_decisions({"package_sha256": digest,
                                 "decisions": [{"field": "screening", "decision": "APPROVED"}]},
                                digest, directory=tmp_path)


def test_decisions_for_another_package_digest_are_refused(tmp_path):
    with pytest.raises(ValueError):
        review.record_decisions({"package_sha256": "other",
                                 "decisions": [{"field": "screening", "decision": "CONFIRM"}]},
                                _digest(_package(1)), directory=tmp_path)


def test_sampling_provenance_is_rendered_with_its_disclosure():
    package = _package(1)
    public_id = package["cases"][0]["public_id"]
    provenance = {public_id: {"status": "VERIFIED", "collected_at": "2026-11-17",
                              "disclosure": "Collected 2026-11-17, provisional candidate.",
                              "checks": [{"check": "no prior C4/C5 assessment", "passed": True,
                                          "detail": "0 stored assessment row(s)"}]}}
    built = review.build(package, _digest(package), provenance=provenance)
    assert "Sampling provenance" in built["html"]
    assert "provisional candidate" in built["html"]
    assert built["bundle"]["cases"][0]["sampling_provenance"]["status"] == "VERIFIED"
