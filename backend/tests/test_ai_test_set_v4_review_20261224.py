"""The 2026-12-24 developer review of the V4 expectations. No provider call.

Four posts were corrected and the rest clarified. These pin what the corrections changed:
the V4-11 plenary now asserts the incident through its event anchor, V4-06 no longer
counts Senayan as geography, V4-05's ticket pair is documented as unrepresentable in the
frozen contract, and truncated sources are flagged rather than filled in. They also pin
the separate, versioned legal-reference metric and that the extraction metric is untouched.
"""
from app import ai_test_set_v1 as ts

V4 = "BAWASLU_AI_TEST_SET_V4"


def _v4():
    return ts.load_dataset(V4)


def _case(key):
    return next(test for test in _v4()["tests"] if test["key"] == key)


def _payload(relevance="RELEVANT", locations=(), activities=(), incident_date=None,
             event_anchor=None):
    return {"assessment": {"relevance": {"relevance": relevance}, "screening": {},
                           "possible_types": [], "context_review_types": [],
                           "screening_evidence": {}},
            "context": {"locations": list(locations), "activities": list(activities),
                        "incident_date": incident_date, "event_anchor": event_anchor,
                        "summary_en": "", "rejected_unsupported": []}}


def _plenary_answer(date=True):
    text = _case("V4-11")["snapshot"]["text_content"]
    anchor = {"value": "Rapat Pleno Pemutakhiran Data Pemilih Berkelanjutan (PDPB)",
              "quote": "Rapat Pleno Pemutakhiran Data Pemilih Berkelanjutan (PDPB)"}
    day = {"value": "2026", "quote": "Selasa (29/9/2026)",
           "about": "Rapat Pleno Pemutakhiran Data Pemilih Berkelanjutan (PDPB)"}
    payload = _payload(
        locations=[{"mention": "Aceh Barat Daya", "quote": text.split("Kabupaten ")[1][:18],
                    "role": "INCIDENT", "province": "Aceh"}],
        incident_date=day if date else None, event_anchor=anchor)
    assert anchor["quote"] in text
    return payload


def _comparison(test, payload):
    comparison = ts.compare(test, test["proposed_expected"], payload)
    comparison["extraction"] = ts._extraction_comparison(test, payload)
    comparison["legal_references"] = ts._legal_reference_comparison(test, payload)
    return comparison


def test_v4_11_the_plenary_anchor_asserts_the_incident():
    case = _case("V4-11")
    assert case["proposed_expected"]["incident"] == ["ASSERTED"]
    assert case["proposed_expected"]["unknown"] == ["possible_types"]
    comparison = ts.compare(case, case["proposed_expected"], _plenary_answer())
    status = {row["dimension"]: row["status"] for row in comparison["dimensions"]}
    assert comparison["actual"]["incident"] == "ASSERTED"
    assert status["incident"] == "MATCH"
    assert status["unknown"] == "MATCH", "the anchor is expected, not forbidden"
    assert status["violation"] == "MATCH", "a formal plenary is not a violation"


def test_v4_11_a_dropped_day_is_not_an_error():
    """The contract cannot carry a '29/9/2026' span as a day, so a drop must not fail."""
    case = _case("V4-11")
    comparison = ts.compare(case, case["proposed_expected"], _plenary_answer(date=False))
    status = {row["dimension"]: row["status"] for row in comparison["dimensions"]}
    assert status["incident"] == "MATCH"
    assert status["unknown"] == "MATCH"


def test_v4_12_stays_an_activity_so_the_two_posts_stay_consistent():
    case = _case("V4-12")
    assert case["proposed_expected"]["incident"] == ["NOT_ASSERTED"]
    assert "V4-11" in case["proposed_extraction"]["notes"]


def test_v4_06_senayan_is_not_event_geography():
    case = _case("V4-06")
    assert "Senayan" not in case["proposed_extraction"]["locations"]
    assert {"Solo", "Purworejo", "Pasuruan", "Jawa Tengah", "Banten", "Sumatera Utara"} == set(
        case["proposed_extraction"]["locations"])
    assert "Senayan" in case["proposed_extraction"]["notes"]
    assert case["proposed_expected"]["violation"] == ["POSSIBLE"]
    assert "approximate" in case["uncertainty"]


def test_v4_05_pasangan_02_is_documented_but_unscored():
    case = _case("V4-05")
    assert "pasangan 02" not in case["proposed_extraction"]["actors"]
    assert "pasangan 02" in " ".join(case["proposed_extraction"]["contract_limits"])
    observed = {"actors": [], "locations": [], "dates": [], "evidence": []}
    assert ts._extraction(case["proposed_extraction"], {})["actors"]["expected"] == 0, observed


def test_truncated_sources_are_flagged_not_filled_in():
    for key in ("V4-06", "V4-09", "V4-12", "V4-13"):
        case = _case(key)
        flag = case["source_truncated"]
        assert flag["truncated"] is True
        assert len(case["snapshot"]["text_content"]) == flag["at_chars"], key
        assert case["snapshot"]["text_content"].endswith(flag["ends_with"]), key


def test_the_anchor_and_date_rules_are_recorded_for_review():
    assert "Pemilu 29 September 1955" == _case("V4-13")["proposed_extraction"]["event_anchor"]
    assert _case("V4-13")["proposed_expected"]["unknown"] == ["locations", "possible_types"]
    assert "2029 only" in _case("V4-07")["proposed_extraction"]["notes"]
    assert "2029 only" in _case("V4-15")["proposed_extraction"]["notes"]
    assert "taxonomy screening" in _case("V4-14")["uncertainty"]
    assert _case("V4-14")["proposed_expected"]["legal"] == ["NONE"]
    assert len(_case("V4-14")["proposed_extraction"]["legal_references"]) == 2


def test_every_entry_is_still_proposed():
    assert _v4()["ground_truth_status"] == "AWAITING_DEVELOPER_CONFIRMATION"
    assert {test["confirmation_status"] for test in _v4()["tests"]} == {"PROPOSED"}


def test_the_legal_reference_metric_is_versioned_apart_from_extraction():
    case = _case("V4-14")
    payload = _payload(
        locations=[{"mention": "Nunukan", "quote": "Pengadilan Negeri Nunukan",
                    "role": "INCIDENT", "province": "Kalimantan Utara"}])
    payload["assessment"]["screening_evidence"] = {
        "VS01": "Pasal 521 Undang-undang Nomor 7 Tahun 2017"}
    comparison = _comparison(case, payload)
    report = ts.build_report([comparison], [], [{"test_key": "V4-14", "status": "OK",
                                                 "attempts": 1, "diagnostics": []}])
    legal = report["quality"]["legal_references"]
    assert legal["version"] == ts.LEGAL_REFERENCE_VERSION
    assert legal["accepted"]["expected"] == 2
    assert legal["accepted"]["found"] == 1, "one of the two references appears in the answer"
    assert legal["per_post"][0]["found"] == ["Pasal 521 Undang-undang Nomor 7 Tahun 2017"]
    assert legal["per_post"][0]["test_key"] == "V4-14"
    assert report["quality"]["extraction"]["version"] == "AI_TEST_SET_EXTRACTION_20261223_1"
    assert set(report["quality"]["extraction"]["accepted"]) == {
        "actors", "locations", "dates", "evidence"}, "legal refs stay out of the scored metric"


def test_a_test_without_legal_references_reports_none():
    assert ts._legal_reference_comparison(_case("V4-01"), _payload()) is None
