"""The versioned C4 comparison: what ``unknown_outcome`` means on each side, and what is scored.

No provider, database or network IO. Two things are asserted and they are different:

* the comparison rules - a boolean reference is scored against the answer's flag, a structured
  reference is reported not comparable with its reason, an unavailable actual value is never a
  MATCH, and the scored denominator counts only the dimensions that were actually compared;
* the historical record - the preserved V5-079 canary row keeps its own numbers and its own
  definition, and the frozen V5-079 reference is byte-identical.

**Nothing here is model accuracy.** A comparison rule says how an answer would be scored; it
does not score one.
"""
import importlib.util
import json
from pathlib import Path

import pytest

from app import benchmark_private_20261229 as benchmark
from app import c4_comparison_20261228 as comparison

BACKEND = Path(__file__).resolve().parents[1]
CANARY = BACKEND / "scripts" / "c4_canary.py"
# The tracked V5 file is a public manifest, and this module only needs the split and the
# identifiers from it - never a post or a label - so it keeps reading the tracked file.
DATASET = BACKEND / "app" / "ai_test_set_v5_dataset.json"
# The durable V5-079 record left the repository: it is read from the private benchmark store
# through the reference below. A checkout without the store raises the store's own controlled
# PrivateBenchmarkUnavailable from the one test that needs it, never a silent empty record.
DURABLE = "review/ground_truth/V5-079_durable_ground_truth.json"
PRESERVED = Path("/data/uploads/v5-review/c4_canary_V5-079_20261228.json")

# The frozen V5-079 reference's own shape: no province left unknown, three fields undetermined.
STRUCTURED = {"provinces": [], "fields": ["kabupaten_kota", "incident_location",
                                         "incident_date"]}


def canary():
    spec = importlib.util.spec_from_file_location("c4_canary_script", CANARY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def frozen():
    return benchmark.artifact_json(DURABLE)["frozen_record"]


# --- the two representations --------------------------------------------------------------

def test_a_boolean_reference_is_scored_against_the_answers_own_flag():
    """The flag states one proposition - no province identified - and a boolean says the same."""
    match = comparison.compare_unknown_outcome(False, False)
    assert match["status"] == comparison.MATCH
    assert match["scored_dimensions"] == 1
    assert [row["dimension"] for row in match["dimensions"]] == ["outcome_unknown"]
    mismatch = comparison.compare_unknown_outcome(True, False)
    assert mismatch["status"] == comparison.MISMATCH
    assert mismatch["expected"] is True and mismatch["actual"] is False


def test_a_structured_reference_is_not_comparable_rather_than_a_guaranteed_miss():
    """The answer carries no per-province and no per-field unknown list, so nothing is scored."""
    row = comparison.compare_unknown_outcome(STRUCTURED, False)
    assert row["status"] == comparison.NOT_COMPARABLE
    assert row["scored_dimensions"] == 0
    assert [item["dimension"] for item in row["dimensions"]] == ["provinces", "fields"]
    assert {item["status"] for item in row["dimensions"]} == {comparison.NOT_COMPARABLE}
    for item in row["dimensions"]:
        assert item["reason"] == comparison.NO_COUNTERPART[item["dimension"]]
    assert row["expected"] == STRUCTURED


def test_an_empty_structured_reference_is_still_not_a_match():
    """Nothing being unknown is a claim about the post, and the answer never made it."""
    row = comparison.compare_unknown_outcome({"provinces": [], "fields": []}, False)
    assert row["status"] == comparison.NOT_COMPARABLE
    assert row["scored_dimensions"] == 0


def test_no_field_level_value_is_invented_from_the_boolean():
    row = comparison.compare_unknown_outcome(STRUCTURED, True)
    assert row["status"] == comparison.NOT_COMPARABLE
    for item in row["dimensions"]:
        assert "actual" not in item
    assert row["actual"] is True


def test_an_unavailable_actual_value_is_never_awarded_a_match():
    row = comparison.compare_unknown_outcome(False, None)
    assert row["status"] == comparison.NOT_COMPARABLE
    assert row["scored_dimensions"] == 0
    assert "no province-identification flag" in row["reason"]


@pytest.mark.parametrize("expected", ["UNKNOWN", ["kabupaten_kota"], 0, None, {"other": []}])
def test_an_incompatible_representation_is_not_comparable_and_never_a_match(expected):
    row = comparison.compare_unknown_outcome(expected, False)
    assert row["status"] == comparison.NOT_COMPARABLE
    assert row["scored_dimensions"] == 0
    assert row["dimensions"] == []
    assert row["reason"]


def test_a_dimension_the_answer_cannot_carry_is_named_as_such():
    row = comparison.compare_unknown_outcome(
        {"provinces": [], "fields": [], "confidence": "LOW"}, False)
    assert row["status"] == comparison.NOT_COMPARABLE
    names = [item["dimension"] for item in row["dimensions"]]
    assert names == ["provinces", "fields", "confidence"]
    assert "does not carry" in row["dimensions"][2]["reason"]


def test_a_dimension_the_reference_omits_is_reported_not_assumed():
    row = comparison.compare_unknown_outcome({"fields": []}, False)
    provinces = row["dimensions"][0]
    assert provinces["dimension"] == "provinces"
    assert provinces["reason"] == comparison.NOT_STATED


# --- the canary's comparison and its denominator ------------------------------------------

def expected_every_field(unknown):
    return {"provinces": ["35"], "provinces_basis": {"35": "EXPLICIT"},
            "geographic_roles": {"Jawa Timur VI": "AFFECTED_LOCATION"},
            "event_anchor_class": "REPORTED_ALLEGED_CONDUCT",
            "unknown_outcome": unknown, "relevance": "RELEVANT",
            "violation_screening": "POSSIBLE", "dates": []}


def actual_every_field():
    return {"provinces": ["35"], "basis": {"35": "EXPLICIT"},
            "roles": {"Jawa Timur VI": "AFFECTED_LOCATION"},
            "anchor_class": "REPORTED_ALLEGED_CONDUCT", "unknown": False,
            "relevance": "RELEVANT", "violation": "POSSIBLE", "dates": []}


def test_the_scored_denominator_drops_only_the_dimension_that_could_not_be_compared():
    module = canary()
    structured = module._compare(expected_every_field(STRUCTURED), actual_every_field())
    score = comparison.score(structured)
    assert score["fields"] == 8
    assert score["scored_fields"] == 7
    assert score["scored_dimensions"] == 7
    assert score["not_comparable"] == ["unknown_outcome"]
    assert score["matched"] == 7 and score["mismatched"] == 0
    boolean = module._compare(expected_every_field(False), actual_every_field())
    assert comparison.score(boolean)["scored_fields"] == 8
    assert comparison.score(boolean)["not_comparable"] == []


def test_a_missing_reference_field_is_counted_as_no_ground_truth_not_as_a_miss():
    module = canary()
    expected = expected_every_field(STRUCTURED)
    expected.pop("unknown_outcome")
    checks = module._compare(expected, actual_every_field())
    row = next(item for item in checks if item["field"] == "unknown_outcome")
    assert row["status"] == comparison.NO_GROUND_TRUTH
    score = comparison.score(checks)
    assert score["no_ground_truth"] == ["unknown_outcome"]
    assert score["scored_fields"] == 7


def test_the_canary_reports_the_comparison_version_it_scored_under():
    module = canary()
    assert module.comparison_version() == comparison.COMPARISON_VERSION
    plan = module._prepare(None, json.loads(DATASET.read_text(encoding="utf-8")))["plan"]
    assert plan["comparison_version"] == comparison.COMPARISON_VERSION


def test_the_readiness_view_carries_the_dimensions_and_the_reason():
    module = canary()
    views = module._views(module._compare(expected_every_field(STRUCTURED),
                                          actual_every_field()))
    unknown = views["province"]["unknown"]
    assert unknown["status"] == comparison.NOT_COMPARABLE
    assert [item["dimension"] for item in unknown["dimensions"]] == ["provinces", "fields"]
    assert unknown["reason"]


# --- the historical record is preserved ---------------------------------------------------

def test_the_frozen_v5_079_reference_is_byte_identical():
    record = frozen()
    assert record["snapshot"]["content_fingerprint"] == (
        "1adcf378c1bb338605d21d6b797f2e7dd048bf0169fbb5960d26fe4ec1d00595")
    assert record["expected"]["unknown_outcome"] == STRUCTURED
    assert record["ground_truth"]["status"] == "FROZEN"


def test_the_preserved_v5_079_canary_row_keeps_its_own_numbers_and_definition():
    """The row was scored under the earlier comparison; this change does not rewrite it."""
    if not PRESERVED.exists():
        pytest.skip("the preserved V5-079 canary record is not in this checkout")
    record = json.loads(PRESERVED.read_text(encoding="utf-8"))
    assert "comparison_version" not in record
    assert "score" not in (record.get("report") or {})
    row = next(item for item in record["comparison"] if item["field"] == "unknown_outcome")
    assert row["status"] == "MISMATCH"
    assert row["expected"] == STRUCTURED
    assert row["actual"] is False
    # The same answer compared under the corrected definition is reported, not scored.
    assert comparison.compare_unknown_outcome(row["expected"], row["actual"])["status"] == (
        comparison.NOT_COMPARABLE)
