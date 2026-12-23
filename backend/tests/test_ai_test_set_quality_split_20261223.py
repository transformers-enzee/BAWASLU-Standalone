"""Geography roles, and the split between raw and accepted scoring. No provider call.

These pin the two rules the V3 C2 benchmark exposed:

* an ORGANIZATION row is actor information, never event geography, while a physical
  place such as an office keeps its geography;
* a field the validator rejected is counted under raw quality and listed as an
  intervention, and never as an error in the accepted assessment.
"""
from app import ai_test_set_v1 as ts
from app.assessment_context_c2_20261223 import WIRE_CONTRACT as C2_WIRE_CONTRACT
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import NAMED

TEXT = "BAWASLU di hack, minimal sejak september 2023. Warga mendatangi Kantor Bawaslu Banten."
EXPECTED = {"relevance": ["RELEVANT"], "violation": ["NONE"], "incident": ["NOT_ASSERTED"],
            "geography": ["NONE"], "evidence": ["SUPPORTED"], "legal": ["NONE"],
            "unknown": ["locations", "possible_types"]}


def _payload(locations=(), relevance="RELEVANT", rejected=()):
    return {"assessment": {"relevance": {"relevance": relevance}, "screening": {},
                           "possible_types": [], "context_review_types": [],
                           "screening_evidence": {}},
            "context": {"locations": list(locations), "activities": [],
                        "incident_date": None, "event_anchor": None, "summary_en": "",
                        "rejected_unsupported": list(rejected)}}


def _test(text=TEXT):
    return {"key": "SYN-01", "scenario": "synthetic", "result_id": 1,
            "snapshot": {"text_content": text}}


def _wire(context):
    """A C2 wire answer whose every code is answered once."""
    return {"contract": C2_WIRE_CONTRACT,
            "states": {**{code: "N" for code in ER + BR},
                       **{code: "NNNN" for code in NAMED}},
            "others": "NNN", "support": [], "context": context}


def test_an_organization_row_is_not_event_geography():
    organization = {"mention": "BAWASLU", "quote": "BAWASLU di hack",
                    "role": "ORGANIZATION", "province": ""}
    comparison = ts.compare(_test(), EXPECTED, _payload([organization]))
    status = {row["dimension"]: row["status"] for row in comparison["dimensions"]}
    assert comparison["actual"]["geography"] == "NONE"
    assert status["geography"] == "MATCH"
    assert status["unknown"] == "MATCH"
    assert comparison["actual"]["locations"] == ["BAWASLU"], "the organization is kept"


def test_a_physical_place_keeps_its_geography():
    office = {"mention": "Kantor Bawaslu Banten", "quote": "mendatangi Kantor Bawaslu Banten",
              "role": "ACTIVITY", "province": "Banten"}
    comparison = ts.compare(_test(), EXPECTED, _payload([office]))
    assert comparison["actual"]["geography"] == "REPORTED"


def test_a_bare_mention_is_not_event_geography_but_stays_a_raw_claim():
    mention = {"mention": "Indonesia", "quote": "BAWASLU", "role": "MENTION_ONLY",
               "province": ""}
    accepted = ts.compare(_test(), EXPECTED, _payload([mention]))
    assert accepted["actual"]["geography"] == "NONE"
    raw = ts.compare(_test(), EXPECTED, _payload([mention]), guarded=False, raw=True)
    assert raw["actual"]["geography"] == "REPORTED", "the model did put a place in the answer"


def test_a_rejected_location_is_not_an_accepted_error_but_stays_visible():
    rejected = [{"field": "locations", "value": "Indonesia", "quote": "BAWASLU",
                 "reason": "POST_OUT_OF_ELECTORAL_SCOPE"}]
    comparison = ts.compare(_test(), EXPECTED,
                            _payload(relevance="IRRELEVANT", rejected=rejected))
    status = {row["dimension"]: row["status"] for row in comparison["dimensions"]}
    assert status["unknown"] == "MATCH", "a rejected claim is not an accepted-answer error"
    assert comparison["actual"]["geography"] == "NONE"
    assert comparison["actual"]["unsupported_context"][0]["value"] == "Indonesia"


def test_a_c2_wire_answer_can_be_scored_as_raw_quality():
    context = {"locations": [{"mention": "BAWASLU", "quote": "BAWASLU di hack",
                              "role": "ORGANIZATION", "province": ""}],
               "activities": [],
               "incident_date": {"value": "september 2023",
                                 "quote": "minimal sejak september 2023",
                                 "about": "BAWASLU di hack"},
               "event_anchor": {"value": "BAWASLU di hack", "quote": "BAWASLU di hack"}}
    raw = ts._raw_comparison(_test(), EXPECTED, _wire(context), TEXT)
    assert raw["status"] == "COMPARED", raw.get("error")
    assert raw["context_claims"] == ["incident_date", "event_anchor", "locations"]
    assert {"geography", "unknown"} <= set(raw["incorrect"]), \
        "the raw view still scores the place it put in locations"


def test_the_report_separates_raw_accepted_and_interventions():
    organization = {"mention": "BAWASLU", "quote": "BAWASLU di hack",
                    "role": "ORGANIZATION", "province": ""}
    rejected = [{"field": "locations", "value": "Indonesia", "quote": "BAWASLU",
                 "reason": "POST_OUT_OF_ELECTORAL_SCOPE"}]
    first = ts.compare(_test(), EXPECTED, _payload([organization]))
    first["raw"] = ts._raw_comparison(_test(), EXPECTED, _wire({
        "locations": [organization], "activities": [], "incident_date": None,
        "event_anchor": None}), TEXT)
    second = ts.compare(_test(), EXPECTED, _payload(rejected=rejected))
    results = [{"test_key": "SYN-01", "diagnostics": [
        {"code": "YES_DOWNGRADED_TO_UNDETERMINED", "path": "others.specific_conduct",
         "reason": "no supporting quote supplied", "original_state": "YES",
         "final_state": "UNDETERMINED"},
        {"code": "INCIDENT_REFERENCE_WITHOUT_CONDUCT", "path": "context"}]},
        {"test_key": "SYN-02", "diagnostics": [
            {"code": "CONTEXT_REJECTED_OUT_OF_SCOPE", "path": "context",
             "field": "locations", "reason": "POST_OUT_OF_ELECTORAL_SCOPE"}]}]
    quality = ts.build_report([first, second], [], results)["quality"]
    assert quality["scorer_version"] == ts.SCORER_VERSION
    assert quality["accepted"]["posts"] == 2
    assert quality["accepted"]["mismatched"] == 0
    assert quality["raw"]["posts"] == 1
    raw_incorrect = {row["test_key"]: row["dimensions"]
                     for row in quality["raw"]["incorrect"]}
    assert {"geography", "unknown"} <= set(raw_incorrect["SYN-01"])
    assert quality["interventions"]["by_kind"] == {"DOWNGRADED": 1, "OBSERVED": 1,
                                                   "REJECTED": 1}
    assert quality["interventions"]["total"] == 2, "an observation changed no value"
    assert quality["interventions"]["fields"][0]["reason"] == "no supporting quote supplied"
