"""Offline tests for the private V6 calibration review bundle, version 3.

Every fixture here is synthetic: no real post text, no private identifier and no proposed
reference from the restricted store is used. What is checked is the review surface's shape and
its guarantees - every case presented with all twelve derived criteria, uncertain fields flagged,
one consolidated export that is refused until complete, a contradictory relevance outcome that
cannot be exported, an append-only audit log, a review-version ledger, and nothing written into
the repository.
"""
import hashlib
import json

import pytest

from app import benchmark_v6_calibration_20261230 as calibration
from app import v6_criteria_20261230 as criteria
from app import v6_reference_builder_20261230 as builder
from app import v6_review_20261230 as review
from app import v6_review_page_20261230 as page

PROPOSED = "PROPOSED_AI_ASSISTED"

PEMILU = ("KPU Kota Contoh menetapkan jadwal pemungutan suara pada 27 November. "
          "Bawaslu Kota Contoh melakukan pengawasan di setiap TPS.")
UNANCHORED = ("Pemilu 2029 berlangsung tenang di Kota Contoh. "
              "Namun seorang pengamat menyebut adanya dugaan kecurangan di banyak negara.")
PILKADES = ("Pilkades di Desa Contoh berlangsung dengan dugaan serangan fajar. "
            "Warga mempertanyakan transparansi pemungutan suara.")

REGISTRY_ROWS = [{"id": "1", "name": "Budi Santoso", "aliases": ["Budi"], "province": "",
                  "regency_city": "", "participations": [], "channels": []}]

OVERLAY = {
    "categories": ["ELECTORAL_OPERATIONS"],
    "screening": {"status": "POSSIBLE", "possible_types": ["V24"], "needs_context_types": [],
                  "reason": "synthetic screening"},
    "r03": {"proposed": [{"code": "V24", "label": "synthetic", "status": "POSSIBLE",
                          "registry_status": "DRAFT_NOT_APPROVED",
                          "reported_act": "synthetic act", "evidence": "synthetic evidence",
                          "reviewer_check": "synthetic check"}], "rule": "one category"},
    "claim": {"speaker": "synthetic", "nature": "ALLEGATION", "alleged_actor": None},
    "dates": {"dates": [], "temporal_precision": "NONE"},
    "unknowns": ["the actor"],
    "people": [{"display": "Budi", "mentions": ["Budi"]}],
}


def _reference(text):
    return builder.build_reference(text, REGISTRY_ROWS, OVERLAY,
                                   review.registry_records()["criteria"])


def _case(index, text=None):
    text = text or PEMILU
    return {
        "key": "V6-CAL-%02d" % (index + 1),
        "public_id": "synthetic-public-%d" % index,
        "result_id": 1000 + index,
        "case_class": list(calibration.CASE_CLASSES)[index % 5],
        "platform": "synthetic-platform",
        "published_at": "2026-11-0%d" % (index + 1),
        "language": "id",
        "text": text,
        "screening": {"exposure": {"status": "ELIGIBLE"}, "case_class": "SYNTHETIC"},
        "proposed_reference": _reference(text),
        "confirmation": {field: None for field in calibration.REFERENCE_FIELDS},
        "reviewer": {"name": "Bryan", "status": calibration.REVIEWER_STATUS},
        "human_confirmed": False,
        "frozen": False,
        "confirmed_at": None,
    }


def _package(count=5, texts=None):
    texts = texts or [PEMILU] * count
    return {
        "calibration_version": calibration.CALIBRATION_VERSION,
        "dataset_id": calibration.DATASET_ID,
        "exposure_version": calibration.EXPOSURE_VERSION,
        "supersedes": "synthetic-previous",
        "status": calibration.PENDING,
        "reference_status": PROPOSED,
        "reviewer": {"name": "Bryan", "status": calibration.REVIEWER_STATUS},
        "instructions": "synthetic",
        "class_requirements": calibration.CLASS_REQUIREMENT,
        "selection": {"version": calibration.CALIBRATION_VERSION, "seed": 0, "size": count,
                      "covered": [], "missing": [], "shortages": []},
        "cases": [_case(index, texts[index] if index < len(texts) else PEMILU)
                  for index in range(count)],
        "provenance": {"provider_requests_made": 0},
    }


def _digest(package):
    return hashlib.sha256(json.dumps(package, sort_keys=True).encode("utf-8")).hexdigest()


def _decisions(package, digest, complete=True):
    bundle = review.build_bundle(package, digest)
    rows = [{"case_public_id": case["public_id"], "field": field["path"],
             "decision": "CONFIRM", "corrected_value": "", "note": ""}
            for case in bundle["cases"] for field in case["fields"]]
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
        "provenance": {"reviewer": "Bryan", "exported_at": "2026-12-30T08:00:00Z",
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


def test_the_bundle_presents_every_case_and_all_twelve_derived_criteria():
    package = _package()
    bundle = review.build_bundle(package, _digest(package))
    assert len(bundle["cases"]) == 5
    registry = review.registry_records()
    for case in bundle["cases"]:
        paths = {field["path"] for field in case["fields"]}
        assert {"relevance.%s" % code for code in registry["criteria"]} <= paths
        assert {"relevance", "jurisdiction", "geography", "province_regency",
                "candidate_identity", "screening", "r03_categories", "claim_attribution",
                "dates", "unknowns", "phase2", "human_review"} <= paths
        assert case["criteria_counts"]["total"] == 12
        assert case["overall_relevance"]["label"] in criteria.STATES + ("BOTH", "IRRELEVANT")


def test_no_criterion_reaches_the_page_as_an_empty_slot():
    bundle = review.build_bundle(_package(1), "digest")
    for field in bundle["cases"][0]["fields"]:
        if not field["path"].startswith("relevance."):
            continue
        assert field["proposed"] in criteria.STATES
        assert field["basis"] in (criteria.AUTHORED, criteria.TEXT, criteria.ABSENCE,
                                 criteria.OUT_OF_SCOPE, criteria.OTHER_SUBJECT,
                                 criteria.SUBJECT_ONLY, criteria.UNANCHORED,
                                 criteria.UNCLASSIFIED)
        assert field["justification"] and field["registry_definition"]


def test_a_yes_criterion_shows_the_verbatim_span_it_read():
    bundle = review.build_bundle(_package(1), "digest")
    fields = {field["path"]: field for field in bundle["cases"][0]["fields"]}
    field = fields["relevance.ER01"]
    assert field["proposed"] == criteria.YES
    for span in field["evidence"]:
        assert span.strip("…").strip() in PEMILU


def test_an_unresolved_criterion_is_flagged_for_developer_judgment():
    bundle = review.build_bundle(_package(1, texts=[UNANCHORED]), "digest")
    unresolved = [field for field in bundle["cases"][0]["fields"]
                  if field["path"].startswith("relevance.")
                  and field["proposed"] == criteria.UNDETERMINED]
    assert unresolved
    for field in unresolved:
        assert field["requires_developer_judgment"] is True
        assert any("requires developer judgment" in reason
                   for reason in field["attention_reasons"])


def test_an_out_of_mandate_case_is_flagged_and_its_overall_outcome_is_irrelevant():
    bundle = review.build_bundle(_package(1, texts=[PILKADES]), "digest")
    case = bundle["cases"][0]
    flags = {flag["flag"] for flag in case["flags"]}
    assert "OUTSIDE_SUPERVISORY_MANDATE" in flags
    assert case["overall_relevance"]["label"] == "IRRELEVANT"


def test_uncertain_fields_are_flagged_and_sorted_first():
    bundle = review.build_bundle(_package(1), "digest")
    attention = bundle["attention"]
    assert attention and attention[0]["attention"] == review.ATTENTION_HIGH
    flagged = {row["field"] for row in attention}
    assert {"candidate_identity", "r03_categories"} <= flagged
    levels = [row["attention"] for row in attention]
    assert levels == sorted(levels, key=lambda level: 0 if level == review.ATTENTION_HIGH else 1)


def test_the_summary_reports_supported_versus_unresolved_criteria():
    bundle = review.build_bundle(_package(), "digest")
    tally = bundle["criteria_summary"]
    assert tally["total"] == 60
    assert tally["supported"] + tally["undetermined"] == 60
    assert tally["affirmative"] + tally["negative"] == tally["supported"]
    html = review.build(_package(), "digest")["html"]
    assert "%d of 60" % tally["supported"] in html


def test_r03_proposals_carry_the_registry_definition_and_exclusion():
    bundle = review.build_bundle(_package(1), "digest")
    field = [item for item in bundle["cases"][0]["fields"] if item["path"] == "r03_categories"][0]
    record = field["registry_records"][0]
    registry = review.registry_records()["violations"]["V24"]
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
    assert html.count('value="CONFIRM"') == 24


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
    assert oct((tmp_path / review.STORE_DIR / review.HISTORY_NAME).stat().st_mode & 0o777) \
        == "0o600"


def test_regenerating_records_the_superseded_digest_and_moves_the_authority(tmp_path):
    package = _package(1)
    digest = _digest(package)
    first = _written(tmp_path, package, digest)
    second = _written(tmp_path, package, digest, provenance={"synthetic-public-0": {
        "status": "VERIFIED", "disclosure": "synthetic provenance", "checks": []}})
    history = review.review_history(directory=tmp_path)
    assert len(history) == 2
    assert history[-1]["supersedes"]["companion_sha256"] == first["history"]["companion_sha256"]
    assert review.authoritative_review(directory=tmp_path)["companion_sha256"] \
        == second["history"]["companion_sha256"]


def test_decisions_are_appended_and_never_confirm_the_package(tmp_path):
    package = _package(1)
    digest = _digest(package)
    payload, written = _payload(tmp_path, package, digest)
    result = review.record_decisions(payload, package, digest, directory=tmp_path)
    assert result["recorded"] == len(payload["decisions"])
    assert result["package_unchanged"] is True
    entries = review.audit_log(directory=tmp_path)
    assert all(entry["reference_effect"] == "RECORDED_ONLY_NOT_CONFIRMED" for entry in entries)
    assert all(entry["review_bundle_sha256"] == written["history"]["companion_sha256"]
               for entry in entries)


def test_a_contradictory_relevance_export_is_refused(tmp_path):
    package = _package(1)
    digest = _digest(package)
    payload, _ = _payload(tmp_path, package, digest)
    overall_row = next(row for row in payload["decisions"] if row["field"] == "relevance")
    overall_row.update({"decision": "CORRECT", "corrected_value": "IRRELEVANT",
                        "note": "synthetic correction"})
    with pytest.raises(ValueError) as error:
        review.record_decisions(payload, package, digest, directory=tmp_path)
    assert "contradictory relevance" in str(error.value)
    assert review.audit_log(directory=tmp_path) == []


def test_a_corrected_criterion_must_use_a_valid_state(tmp_path):
    package = _package(1)
    digest = _digest(package)
    payload, _ = _payload(tmp_path, package, digest)
    row = next(item for item in payload["decisions"] if item["field"] == "relevance.ER01")
    row.update({"decision": "CORRECT", "corrected_value": "MAYBE", "note": "synthetic"})
    with pytest.raises(ValueError):
        review.record_decisions(payload, package, digest, directory=tmp_path)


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
    payload, _ = _payload(tmp_path, package, digest)
    _written(tmp_path, package, digest, provenance={"synthetic-public-0": {
        "status": "VERIFIED", "disclosure": "regenerated", "checks": []}})
    with pytest.raises(ValueError) as error:
        review.record_decisions(payload, package, digest, directory=tmp_path)
    assert "authoritative review bundle" in str(error.value)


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
    assert built["bundle"]["cases"][0]["sampling_provenance"]["status"] == "VERIFIED"


# --- the five-case review surface ---------------------------------------------------------


def test_the_page_presents_five_case_reviews_with_their_own_progress():
    package = _package()
    html = review.build(package, _digest(package))["html"]
    assert html.count('<section class="case"') == 5
    # one progress element in the overview card and one in the case header, per case
    assert html.count("0 of 24 fields decided") == 10
    assert "of 5 cases complete" in html
    assert "fields decided" in html


def test_each_case_puts_the_source_post_beside_its_assessment():
    html = review.build(_package(1), "digest")["html"]
    assert '<pre class="source">' in html
    assert '<div class="col-review">' in html
    assert "Overall relevance (derived from the twelve criteria)" in html
    assert "direct evidence" in html


def test_fields_are_ordered_by_scrutiny_and_the_supported_group_is_collapsed():
    html = review.build(_package(1), "digest")["html"]
    high = html.index('<details class="group g-high" open>')
    medium = html.index('<details class="group g-medium" open>')
    supported = html.index('<details class="group g-none">')
    assert high < medium < supported
    assert "Needs your judgment" in html and "Check these" in html


def test_the_bulk_action_is_offered_per_case_and_names_its_provenance():
    html = review.build(_package(), "digest")["html"]
    assert html.count("Confirm remaining reviewed fields") == 5
    assert "BULK_CONFIRM" in html
    assert "I have reviewed these fields and confirm each one individually." in html


def test_bulk_confirmation_never_covers_flagged_unresolved_or_evidenceless_fields():
    package = _package(5, texts=[PEMILU, UNANCHORED, PILKADES, PEMILU, UNANCHORED])
    bundle = review.build_bundle(package, _digest(package))
    eligible = 0
    for case in bundle["cases"]:
        for field in case["fields"]:
            ok, reason = page.bulk_confirmable(field, case)
            if field.get("attention") == review.ATTENTION_HIGH \
                    or field["path"] in page.BULK_EXCLUDED_PATHS \
                    or (field["path"].startswith("relevance.")
                        and field.get("proposed") == criteria.UNDETERMINED):
                assert ok is False
                assert reason
            if field.get("basis") == criteria.TEXT and not field.get("evidence"):
                assert ok is False
            if ok:
                eligible += 1
                assert field.get("attention") != review.ATTENTION_HIGH
                assert field.get("proposed") != criteria.UNDETERMINED
    assert eligible > 0


def test_overall_relevance_is_not_bulk_confirmed_over_unresolved_criteria():
    package = _package(1, texts=[UNANCHORED])
    bundle = review.build_bundle(package, _digest(package))
    case = bundle["cases"][0]
    overall_field = next(field for field in case["fields"] if field["path"] == "relevance")
    unresolved = [field for field in case["fields"]
                  if field["path"].startswith("relevance.")
                  and field["proposed"] == criteria.UNDETERMINED]
    assert unresolved
    ok, reason = page.bulk_confirmable(overall_field, case)
    assert ok is False
    assert "unresolved criteria" in reason
    # with no unresolved criterion left the overall field is only limited by its own flag
    settled = {"fields": [{"path": "relevance.ER01", "proposed": criteria.YES}]}
    field = {"path": "relevance", "evidence": ["synthetic span"], "attention": None,
             "basis": "AUTHORED_PROPOSAL"}
    assert page.bulk_confirmable(field, settled) == (True, "")


def test_the_page_marks_each_field_as_bulk_eligible_or_excluded_with_a_reason():
    html = review.build(_package(1), "digest")["html"]
    assert 'data-eligible="1"' in html
    assert 'data-eligible="0"' in html
    assert 'data-reason="' in html
    assert "Not included — these need your own decision:" in html


def test_a_bulk_confirmation_is_recorded_as_its_own_auditable_decision(tmp_path):
    package = _package(1)
    digest = _digest(package)
    payload, _ = _payload(tmp_path, package, digest)
    payload["decisions"][0]["source"] = "BULK_CONFIRM"
    field = payload["decisions"][0]["field"]
    review.record_decisions(payload, package, digest, directory=tmp_path)
    entries = review.audit_log(directory=tmp_path)
    entry = next(item for item in entries if item["field"] == field)
    assert entry["decision_source"] == "BULK_CONFIRM"
    assert entry["decision"] == "CONFIRM"
    assert entry["reference_effect"] == "RECORDED_ONLY_NOT_CONFIRMED"
    others = [item for item in entries if item["field"] != field]
    assert others and all(item["decision_source"] == "INDIVIDUAL" for item in others)


def test_an_unknown_decision_source_is_refused(tmp_path):
    package = _package(1)
    digest = _digest(package)
    payload, _ = _payload(tmp_path, package, digest)
    payload["decisions"][0]["source"] = "AUTO_APPROVED"
    with pytest.raises(ValueError) as error:
        review.record_decisions(payload, package, digest, directory=tmp_path)
    assert "decision source" in str(error.value)
    assert review.audit_log(directory=tmp_path) == []


def test_the_export_carries_the_source_of_every_decision():
    html = review.build(_package(1), "digest")["html"]
    assert "source:d.source||'INDIVIDUAL'" in html
    assert "source:'BULK_CONFIRM'" in html
    assert "source:'INDIVIDUAL'" in html


def test_the_page_exposes_the_dom_contract_its_script_drives():
    package = _package()
    built = review.build(package, _digest(package))
    html = built["html"]
    for element_id in ('id="bar"', 'id="count"', 'id="cases-done"',
                       'id="export"', 'id="gate"', 'id="expected"'):
        assert element_id in html
    # the page never asks for the reviewer's name: the export carries a neutral provenance label
    assert 'id="reviewer"' not in html and "Your name" not in html
    assert "UNNAMED_REVIEWER" in html
    # one bulk control set per case, and every field addressable by case and path
    assert html.count('class="case-actions bulk"') == 5
    for hook in ('class="bulk-open"', 'class="bulk-body"', 'class="bulk-list"',
                 'class="bulk-excluded"', 'class="bulk-ack"', 'class="bulk-record"',
                 'class="bulk-done"'):
        assert html.count(hook) == 5
    fields = [field for case in built["bundle"]["cases"] for field in case["fields"]]
    assert len(fields) == 120
    for case in built["bundle"]["cases"]:
        for field in case["fields"]:
            assert 'data-path="%s"' % field["path"] in html
            assert 'data-case="%s"' % case["public_id"] in html
    expected = json.loads(html.split('<script type="application/json" id="expected">')[1]
                          .split("</script>")[0])
    assert len(expected) == 120
    assert len(set(expected)) == 120
    assert "%s|relevance" % built["bundle"]["cases"][0]["public_id"] in expected


def _relevance_field(package, index, categories):
    package["cases"][index]["proposed_reference"]["relevance"]["proposed"]["categories"] = categories
    bundle = review.build_bundle(package, "digest")
    case = bundle["cases"][index]
    return [item for item in case["fields"] if item["path"] == "relevance"][0], case


def test_a_category_is_shown_with_the_criterion_that_carries_it():
    field = [item for item in review.build_bundle(_package(1), "digest")["cases"][0]["fields"]
             if item["path"] == "relevance"][0]
    proposed = field["proposed"]
    for category in proposed["categories"]:
        assert proposed["category_basis"][category], category
    assert "←" in field["summary"]
    # the pipeline's category names are group labels, so the one whose namesake criterion is NO
    # says which criterion carries it instead
    assert "BAWASLU_REPUTATION" in proposed["categories"]
    assert "BR04 itself is NO" in (field["note"] or "")


def test_a_category_no_criterion_supports_is_flagged_and_never_bulk_confirmed():
    field, case = _relevance_field(_package(1, texts=[PILKADES]), 0, ["BAWASLU_REPUTATION"])
    assert field["attention"] == review.ATTENTION_HIGH
    assert any("no criterion supports it" in reason for reason in field["attention_reasons"])
    assert page.bulk_confirmable(field, case) == (False, field["attention_reasons"][0])


def test_a_supported_group_without_its_category_is_flagged():
    field, case = _relevance_field(_package(1, texts=[PEMILU]), 0, [])
    assert field["attention"] == review.ATTENTION_HIGH
    assert any("is not shown" in reason for reason in field["attention_reasons"])
    assert page.bulk_confirmable(field, case)[0] is False


def test_a_province_read_only_from_the_election_location_is_left_to_the_reviewer():
    block = {"proposed": {"province": "Jakarta", "regency_city": None,
                          "attribution": "EXPLICIT_ROLE", "note": ""},
             "confidence": "MEDIUM"}
    places = [{"mention": "Jakarta", "role": "ELECTION_LOCATION"}]
    outside = {"places": places,
               "jurisdiction": {"primary": "NON_ELECTORAL_CRIME", "in_bawaslu_scope": False}}
    level, reasons = review._attention("province_regency", block, outside)
    assert level == review.ATTENTION_HIGH
    assert any("election's own location" in reason for reason in reasons)
    inside = {"places": places,
              "jurisdiction": {"primary": "PEMILU", "in_bawaslu_scope": True}}
    assert review._attention("province_regency", block, inside)[0] is None
