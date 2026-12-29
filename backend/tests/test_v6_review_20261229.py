"""Offline tests for the private V6 calibration review bundle.

Every fixture here is synthetic: no real post text, no private identifier and no proposed
reference from the restricted store is used. What is checked is the review surface's shape and
its independence guarantees - all five cases presented, all twelve criteria proposed with a
state and a basis, uncertain fields flagged, one consolidated export that is refused until it is
complete, an append-only audit log, a review-version ledger, and nothing written into the
repository.
"""
import hashlib
import json

import pytest

from app import benchmark_v6_calibration_20261229 as calibration
from app import v6_criteria_20261229 as criteria
from app import v6_review_20261229 as review

PROPOSED = "PROPOSED_AI_ASSISTED"

SPARSE_TEXT = "Warga berkumpul di balai kota membahas harga pasar dan layanan publik."
RICH_TEXT = ("KPU Kota Contoh menetapkan jadwal pemungutan suara pada 27 November. "
             "Bawaslu Kota Contoh menyatakan pengawasan dilakukan di setiap TPS. "
             "Warga mempertanyakan keterbukaan rekapitulasi penghitungan suara.")


def _block(proposed, excerpt=None, confidence="MEDIUM", note=None):
    return {"status": PROPOSED, "proposed": proposed, "basis_excerpt": excerpt,
            "confidence": confidence, "note": note}


def _reference(**overrides):
    reference = {
        "status": PROPOSED,
        "provenance": "synthetic",
        "relevance": _block({"label": "RELEVANT", "categories": ["ELECTORAL_OPERATIONS"],
                             "criteria": {"ER01": "YES", "BR02": "UNDETERMINED"},
                             "reason": "synthetic reason"}, excerpt="synthetic excerpt"),
        "geography": _block([{"mention": "Kota Contoh", "role": "MENTION_ONLY",
                              "reason": "synthetic"}], confidence="LOW"),
        "province_regency": _block({"province": "DKI Jakarta", "attribution": "AMBIGUOUS",
                                    "regency_city": None}, confidence="LOW"),
        "candidate_identity": _block([{"mention": "A", "canonical_name": "A",
                                       "identity_status": "UNMATCHED",
                                       "involvement": "NOT_STATED"}], confidence="LOW"),
        "screening": _block({"status": "POSSIBLE", "possible_types": ["V24"],
                             "needs_context_types": ["V10"], "reason": "synthetic"}),
        "r03_categories": _block({"proposed": [{"code": "V24", "label": "synthetic",
                                                "status": "POSSIBLE",
                                                "registry_status": "DRAFT_NOT_APPROVED",
                                                "reported_act": "synthetic act",
                                                "evidence": "synthetic evidence",
                                                "reviewer_check": "synthetic check"}],
                                  "rule": "one category"}),
        "claim_attribution": _block({"speaker": "synthetic", "nature": "ALLEGATION",
                                     "alleged_actor": None}),
        "dates": _block({"dates": [], "temporal_precision": "NONE"}),
        "unknowns": _block(["synthetic unknown"]),
        "phase2": _block({"P201": "SKIPPED", "P202": "SKIPPED", "P203": "DEFERRED",
                          "P204": "SKIPPED", "reason": "synthetic", "execution_allowed": False}),
        "human_review": _block({"recommendation": "NONE", "reasons": [],
                                "automatic_referral": False}),
    }
    reference.update(overrides)
    return reference


def _case(index, text=None, **overrides):
    case = {
        "key": "synthetic-%d" % index,
        "public_id": "synthetic-public-%d" % index,
        "case_class": list(calibration.CASE_CLASSES)[index % 5],
        "platform": "synthetic-platform",
        "published_at": "2026-11-0%d" % (index + 1),
        "language": "id",
        "text": text or RICH_TEXT,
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


def _package(count=5, text=None):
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
        "cases": [_case(index, text=text) for index in range(count)],
        "provenance": {"provider_requests_made": 0},
    }


def _digest(package):
    return hashlib.sha256(json.dumps(package, sort_keys=True).encode("utf-8")).hexdigest()


def _decisions(package, digest, complete=True):
    bundle = review.build_bundle(package, digest)
    rows = []
    for case in bundle["cases"]:
        for field in case["fields"]:
            row = {"case_public_id": case["public_id"], "field": field["path"],
                   "decision": "CONFIRM", "corrected_value": "", "note": ""}
            rows.append(row)
    if not complete:
        rows = rows[:-1]
    return {
        "package_identity": {"dataset_id": package["dataset_id"],
                             "calibration_version": package["calibration_version"],
                             "review_version": review.REVIEW_VERSION,
                             "package_sha256": digest,
                             "review_bundle_sha256": "pending"},
        "reference_versions": {"registry_version": review.registry_records()["version"],
                               "criteria_version": criteria.CRITERIA_VERSION,
                               "calibration_version": package["calibration_version"]},
        "provenance": {"reviewer": "Bryan", "exported_at": "2026-12-29T08:00:00Z",
                       "exported_from": "PRIVATE_REVIEW_PAGE",
                       "package_status": calibration.PENDING, "reference_status": PROPOSED},
        "completeness": {"expected_fields": len(rows), "decided_fields": len(rows),
                         "cases_expected": 5, "cases_decided": 5, "complete": True},
        "decisions": rows,
    }


def _written(tmp_path, package, digest, provenance=None):
    return review.write_bundle(package, digest, directory=tmp_path, provenance=provenance)


def _payload(tmp_path, package, digest, complete=True):
    written = _written(tmp_path, package, digest)
    payload = _decisions(package, digest, complete=complete)
    payload["package_identity"]["review_bundle_sha256"] = written["history"]["companion_sha256"]
    return payload, written


def test_the_bundle_presents_every_case_and_all_twelve_criteria_with_a_state():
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
        assert case["criteria_counts"]["total"] == 12
        assert case["criteria_counts"]["supported"] \
            + case["criteria_counts"]["undetermined"] == 12


def test_no_criterion_reaches_the_page_as_an_empty_slot():
    bundle = review.build_bundle(_package(1), "digest")
    for field in bundle["cases"][0]["fields"]:
        if not field["path"].startswith("relevance."):
            continue
        assert field["proposed"] in criteria.STATES
        assert field["basis"] in (criteria.AUTHORED, criteria.TEXT, criteria.PIPELINE,
                                 criteria.ABSENCE, criteria.UNRESOLVED)
        assert field["justification"]
        assert field["registry_definition"]


def test_a_yes_criterion_shows_the_verbatim_span_it_read():
    bundle = review.build_bundle(_package(1), "digest")
    fields = {field["path"]: field for field in bundle["cases"][0]["fields"]}
    field = fields["relevance.ER01"]
    assert field["proposed"] == criteria.YES
    assert field["evidence"]
    for span in field["evidence"]:
        assert span.strip("…").strip() in RICH_TEXT
    assert field["summary"] == criteria.YES


def test_an_unresolved_criterion_is_flagged_for_developer_judgment():
    bundle = review.build_bundle(_package(1), "digest")
    unresolved = [field for field in bundle["cases"][0]["fields"]
                  if field["path"].startswith("relevance.")
                  and field["proposed"] == criteria.UNDETERMINED]
    assert unresolved
    for field in unresolved:
        assert field["attention"] == review.ATTENTION_MEDIUM
        assert field["requires_developer_judgment"] is True
        assert any("requires developer judgment" in reason
                   for reason in field["attention_reasons"])


def test_uncertain_fields_are_flagged_and_sorted_first():
    bundle = review.build_bundle(_package(1), "digest")
    attention = bundle["attention"]
    assert attention
    assert attention[0]["attention"] == review.ATTENTION_HIGH
    flagged = {(row["field"]) for row in attention}
    assert {"candidate_identity", "province_regency", "r03_categories", "screening"} <= flagged
    levels = [row["attention"] for row in attention]
    assert levels == sorted(levels, key=lambda level: 0 if level == review.ATTENTION_HIGH else 1)


def test_a_case_thin_on_source_evidence_carries_a_flag():
    bundle = review.build_bundle(_package(1, text=SPARSE_TEXT), "digest")
    flags = {flag["flag"] for flag in bundle["cases"][0]["flags"]}
    assert "INSUFFICIENT_SOURCE_EVIDENCE" in flags
    assert "NO_ELECTORAL_ANCHOR" in flags
    assert "INSUFFICIENT_SOURCE_EVIDENCE" in review.build(_package(1, text=SPARSE_TEXT), "d")["html"]


def test_the_summary_reports_supported_versus_unresolved_criteria():
    bundle = review.build_bundle(_package(), "digest")
    tally = bundle["criteria_summary"]
    assert tally["total"] == 60
    assert tally["supported"] + tally["undetermined"] == 60
    assert tally["affirmative"] + tally["verified_absence"] == tally["supported"]
    html = review.build(_package(), "digest")["html"]
    assert "%d of 60" % tally["supported"] in html


def test_r03_proposals_carry_the_registry_definition_and_exclusion():
    bundle = review.build_bundle(_package(1), "digest")
    field = [item for item in bundle["cases"][0]["fields"] if item["path"] == "r03_categories"][0]
    record = field["registry_records"][0]
    registry = review.registry_records()["violations"]["V24"]
    assert record["label"] == registry["label"]
    assert record["definition"] == registry["definition"]
    assert record["status"] == "DRAFT_NOT_APPROVED"


def test_the_page_is_self_contained_and_needs_no_network():
    html = review.build(_package(), _digest(_package()))["html"]
    assert "http://" not in html and "https://" not in html
    assert "<script src" not in html and "<link " not in html
    assert "noindex" in html


def test_every_field_offers_confirm_correct_and_unresolved():
    html = review.build(_package(1), "digest")["html"]
    assert html.count('value="CONFIRM"') == html.count('value="CORRECT"') \
        == html.count('value="UNRESOLVED"')
    assert html.count('value="CONFIRM"') == 23


def test_the_page_states_that_nothing_is_confirmed_and_exports_once():
    html = review.build(_package(1), "digest")["html"]
    assert "not a reference" in html
    assert calibration.PENDING in html
    assert "Export all five reviews" in html
    assert "All five cases must be complete" in html


def test_writing_inside_the_repository_is_refused():
    package = _package(1)
    with pytest.raises(SystemExit):
        review.write_bundle(package, _digest(package), directory=review._repository_root())
    assert not (review._repository_root() / review.STORE_DIR).exists()


def test_writing_into_a_private_directory_produces_owner_only_files(tmp_path):
    written = _written(tmp_path, _package(1), _digest(_package(1)))
    for name, info in written["files"].items():
        assert info["bytes"] > 0
        assert oct((tmp_path / review.STORE_DIR / name).stat().st_mode & 0o777) == "0o600"
    assert oct((tmp_path / review.STORE_DIR).stat().st_mode & 0o777) == "0o700"
    assert written["history"]["companion_sha256"] == written["files"][review.COMPANION_NAME]["sha256"]
    assert oct((tmp_path / review.STORE_DIR / review.HISTORY_NAME).stat().st_mode & 0o777) == "0o600"


def test_regenerating_records_the_superseded_digest_and_moves_the_authority(tmp_path):
    package = _package(1)
    digest = _digest(package)
    first = _written(tmp_path, package, digest)
    second = _written(tmp_path, package, digest, provenance={"synthetic-public-0": {
        "status": "VERIFIED", "disclosure": "synthetic provenance", "checks": []}})
    history = review.review_history(directory=tmp_path)
    assert len(history) == 2
    assert history[-1]["supersedes"]["companion_sha256"] == first["history"]["companion_sha256"]
    assert history[-1]["supersedes"]["review_version"] == review.REVIEW_VERSION
    assert second["supersedes"]["page_sha256"] == first["history"]["page_sha256"]
    assert review.authoritative_review(directory=tmp_path)["companion_sha256"] \
        == second["history"]["companion_sha256"]
    html = (tmp_path / review.STORE_DIR / review.PAGE_NAME).read_text(encoding="utf-8")
    assert "supersedes" in html


def test_decisions_are_appended_and_never_confirm_the_package(tmp_path):
    package = _package(1)
    digest = _digest(package)
    payload, written = _payload(tmp_path, package, digest)
    result = review.record_decisions(payload, package, digest, directory=tmp_path)
    assert result["recorded"] == len(payload["decisions"])
    assert result["package_unchanged"] is True
    entries = review.audit_log(directory=tmp_path)
    assert [entry["field"] for entry in entries] == [row["field"] for row in payload["decisions"]]
    assert all(entry["reference_effect"] == "RECORDED_ONLY_NOT_CONFIRMED" for entry in entries)
    assert all(entry["package_sha256"] == digest for entry in entries)
    assert all(entry["review_bundle_sha256"] == written["history"]["companion_sha256"]
               for entry in entries)
    assert all(entry["reviewer"] == "Bryan" for entry in entries)
    assert entries[0]["recorded_at"].endswith("Z")


def test_an_incomplete_decision_set_is_refused(tmp_path):
    package = _package(5)
    digest = _digest(package)
    payload, _ = _payload(tmp_path, package, digest, complete=False)
    payload["completeness"]["complete"] = False
    with pytest.raises(ValueError):
        review.record_decisions(payload, package, digest, directory=tmp_path)
    assert review.audit_log(directory=tmp_path) == []


def test_decisions_against_a_superseded_bundle_are_refused(tmp_path):
    package = _package(1)
    digest = _digest(package)
    payload, first = _payload(tmp_path, package, digest)
    _written(tmp_path, package, digest, provenance={"synthetic-public-0": {
        "status": "VERIFIED", "disclosure": "regenerated", "checks": []}})
    with pytest.raises(ValueError) as error:
        review.record_decisions(payload, package, digest, directory=tmp_path)
    assert "authoritative review bundle" in str(error.value)
    assert review.audit_log(directory=tmp_path) == []


def test_package_identity_and_reference_versions_are_validated(tmp_path):
    package = _package(1)
    digest = _digest(package)
    payload, _ = _payload(tmp_path, package, digest)
    for path, value in (("package_identity", "dataset_id"),
                        ("package_identity", "calibration_version"),
                        ("package_identity", "review_version"),
                        ("package_identity", "package_sha256"),
                        ("reference_versions", "registry_version"),
                        ("reference_versions", "criteria_version")):
        broken = json.loads(json.dumps(payload))
        broken[path][value] = "something-else"
        with pytest.raises(ValueError):
            review.validate_decisions(broken, package, digest, directory=tmp_path)


def test_an_unnamed_reviewer_or_bad_timestamp_is_refused(tmp_path):
    package = _package(1)
    digest = _digest(package)
    payload, _ = _payload(tmp_path, package, digest)
    for patch in ({"reviewer": ""}, {"exported_at": "not-a-date"}, {"exported_at": ""}):
        broken = json.loads(json.dumps(payload))
        broken["provenance"].update(patch)
        with pytest.raises(ValueError):
            review.validate_decisions(broken, package, digest, directory=tmp_path)


def test_a_second_import_appends_rather_than_replacing_history(tmp_path):
    package = _package(1)
    digest = _digest(package)
    payload, _ = _payload(tmp_path, package, digest)
    review.record_decisions(payload, package, digest, directory=tmp_path)
    second = json.loads(json.dumps(payload))
    for row in second["decisions"]:
        row["decision"] = "UNRESOLVED"
        row["note"] = "synthetic reason"
    review.record_decisions(second, package, digest, directory=tmp_path)
    entries = review.audit_log(directory=tmp_path)
    assert len(entries) == 2 * len(payload["decisions"])
    assert entries[-1]["decision"] == "UNRESOLVED"
    assert entries[-1]["note"] == "synthetic reason"


def test_an_unknown_field_or_decision_is_refused(tmp_path):
    package = _package(1)
    digest = _digest(package)
    payload, _ = _payload(tmp_path, package, digest)
    broken = json.loads(json.dumps(payload))
    broken["decisions"][0]["field"] = "invented.field"
    with pytest.raises(ValueError):
        review.record_decisions(broken, package, digest, directory=tmp_path)
    broken = json.loads(json.dumps(payload))
    broken["decisions"][0]["decision"] = "APPROVED"
    with pytest.raises(ValueError):
        review.record_decisions(broken, package, digest, directory=tmp_path)


def test_a_correction_without_its_value_and_an_unresolved_without_a_reason_are_refused(tmp_path):
    package = _package(1)
    digest = _digest(package)
    payload, _ = _payload(tmp_path, package, digest)
    broken = json.loads(json.dumps(payload))
    broken["decisions"][0].update({"decision": "CORRECT", "corrected_value": "", "note": ""})
    with pytest.raises(ValueError):
        review.record_decisions(broken, package, digest, directory=tmp_path)
    broken = json.loads(json.dumps(payload))
    broken["decisions"][0].update({"decision": "UNRESOLVED", "note": ""})
    with pytest.raises(ValueError):
        review.record_decisions(broken, package, digest, directory=tmp_path)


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


def test_an_unverified_provenance_becomes_a_case_flag():
    package = _package(1)
    public_id = package["cases"][0]["public_id"]
    provenance = {public_id: {"status": "REVIEW_REQUIRED", "disclosure": "synthetic", "checks": []}}
    bundle = review.build_bundle(package, _digest(package), provenance=provenance)
    flags = {flag["flag"] for flag in bundle["cases"][0]["flags"]}
    assert "PROVENANCE_REVIEW_REQUIRED" in flags
