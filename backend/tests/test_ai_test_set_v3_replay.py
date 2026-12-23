"""Offline replay of the first V3 round. No provider call, no paid request.

Three defects came out of that round, and each is pinned here:

* V3-01 - the answer was rejected with "states: Missing or unexpected contract fields",
  which named neither the field nor its value. The raw answer is never stored, so the
  literal is unrecoverable; what is pinned is the behaviour: the same rejection now
  names every missing and unexpected key with its value, in the error and in a
  diagnostic a failed round keeps. The invented key was the registry's fallback
  category: the prompt listed V99 among the violation types while ``states`` stops at
  V24. The prompt no longer lists it, and a V99 entry is ignored with a diagnostic;
  every other unexpected key is still a contract error.
* V3-02 - ``states.V22`` arrived as "YYY N": the four permitted letters with an inner
  space. The whitespace is now removed, the four answers are unchanged, and the
  normalisation is recorded instead of being silent. Every other shape is still
  rejected and never padded.
* V3-05 - an irrelevant central-bank post produced incident ASSERTED, geography
  REPORTED, an electoral event anchor and a location. The anchor and any incident place
  are now rejected as out-of-scope context - named, never silently dropped - while the
  QA comparison still records what the model claimed.

The two posts that were already correct (V3-03, V3-04) must reproduce field for field.
The frozen V1/V2 behaviour is covered by the two compact-contract suites.
"""
import copy
import json
from pathlib import Path

import pytest

from app import ai_test_set_v1 as testset
from app import assessment_layer1_20261209 as layer1
from app.assessment_contextual_phase1_20261207 import (
    validate_contextual_phase1, reject_out_of_scope_context,
)
from app.assessment_layer1_compact_20261223 import (
    COMPACT_CONTRACT, expand, validate_compact_phase1,
)
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import NAMED, SCREEN_QUESTIONS
from app.assessment_registry_cache_20261207 import DraftRegistryCache

CRITERIA = ER + BR
CACHE = DraftRegistryCache()
APP_DIR = Path(__file__).resolve().parents[1] / "app"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ai_test_set_v3_recorded_round1.json"


def dataset():
    return json.loads((APP_DIR / "ai_test_set_v3_dataset.json").read_text(encoding="utf-8"))


def recorded():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def case(key):
    return next(t for t in dataset()["tests"] if t["key"] == key)


def approved_expected(key):
    """The expectation the owner approved; the dataset carries it as the proposal."""
    test = case(key)
    return test["expected"] or test["proposed_expected"]


def raw_context(context):
    """The recorded context as the validator received it, before it was cleaned."""
    rows = {"locations": ("mention", "quote", "role", "province"),
            "activities": ("mention", "quote", "activity_type", "activity_quote")}
    out = {"locations": [], "activities": [],
           "incident_date": context.get("incident_date"),
           "event_anchor": context.get("event_anchor"),
           "summary_en": context["summary_en"], "summary_id": context["summary_id"],
           "clues": context.get("clues") or []}
    for name, fields in rows.items():
        out[name] = [{f: row[f] for f in fields} for row in context.get(name) or []]
    return out


def replay(key, diagnostics=None):
    """The recorded answer as the QA comparison reads it, through the new guard.

    The stored payload is the validated record, not the raw wire answer, so it cannot
    be re-validated from scratch. What can be replayed exactly is what the comparison
    reads - the recorded assessment and its context - with the out-of-scope guard
    applied to that context.
    """
    post = recorded()["posts"][key]
    context = copy.deepcopy(post["context"])
    relevance = post["assessment"]["relevance"]["relevance"]
    reject_out_of_scope_context(context, relevance, diagnostics)
    return {"status": "DRAFT_OFFLINE_ONLY", "active": False,
            "assessment": post["assessment"], "context": context}


def empty_context():
    return {"locations": [], "activities": [], "incident_date": None, "event_anchor": None,
            "summary_en": "Synthetic post.", "summary_id": "Pos sintetis.", "clues": []}


def states(**overrides):
    return {**{k: "N" for k in CRITERIA}, **{k: "NNNN" for k in NAMED}, **overrides}


def wire(states_value=None, support=None, context=None):
    return {"contract": COMPACT_CONTRACT,
            "states": states_value or states(),
            "others": "NNN", "support": support or [],
            "context": context if context is not None else empty_context()}


def sender(payload):
    def send(messages):
        return {"choices": [{"message": {"content": json.dumps(payload)},
                             "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
    return send


class TestV301KeyDiagnostics:
    """V3-01: the rejection named neither the field nor its value."""

    def test_a_missing_code_is_named(self):
        packet = wire()
        del packet["states"]["V12"]
        with pytest.raises(ValueError) as exc:
            expand(packet)
        message = str(exc.value)
        assert message.startswith("states: Missing or unexpected contract fields")
        assert "missing V12" in message

    def test_an_unexpected_code_is_named_with_its_value(self):
        packet = wire()
        packet["states"]["V25"] = "NNNN"
        with pytest.raises(ValueError) as exc:
            expand(packet)
        assert 'unexpected V25="NNNN"' in str(exc.value)

    def test_the_invented_fallback_code_no_longer_costs_the_post(self):
        """V99 is the registry's fallback category: answered by others, never by states."""
        diagnostics = []
        packet = wire()
        packet["states"]["V99"] = "YYYN"
        expanded = expand(packet, diagnostics)
        assert "V99" not in expanded["assessment"]["named_screening"]
        entry = next(d for d in diagnostics if d["code"] == "UNEXPECTED_KEY_IGNORED")
        assert entry["path"] == "states.V99" and entry["value"] == '"YYYN"'

    def test_the_rejection_is_recorded_as_a_diagnostic(self):
        diagnostics = []
        packet = wire()
        del packet["states"]["V12"]
        with pytest.raises(ValueError):
            validate_compact_phase1(packet, "Teks uji.", CACHE, diagnostics)
        entry = next(d for d in diagnostics if d["code"] == "CONTRACT_KEYS_INVALID")
        assert entry["path"] == "states" and "missing V12" in entry["detail"]

    def test_a_failed_round_keeps_the_diagnostic(self, monkeypatch):
        monkeypatch.setattr(layer1, "COMPACT", True)
        packet = wire()
        del packet["states"]["V12"]
        out = layer1.run_layer1("Teks uji.", sender(packet), max_attempts=1)
        assert out["ok"] is False
        assert "missing V12" in out["detail"]
        codes = [d["code"] for d in out["diagnostics"]]
        assert "CONTRACT_KEYS_INVALID" in codes

    def test_no_field_is_added_to_fill_the_gap(self):
        packet = wire()
        del packet["states"]["V12"]
        with pytest.raises(ValueError):
            expand(packet)
        assert "V12" not in packet["states"]


class TestV302StatusWhitespace:
    """V3-02: "YYY N" is the four recorded answers, not a malformed status."""

    def test_the_recorded_value_becomes_four_letters(self):
        expanded = expand(wire(states_value=states(V22="YYY N")))
        answers = expanded["assessment"]["named_screening"]["V22"]
        assert [answers[q]["state"] for q in SCREEN_QUESTIONS] == \
            ["YES", "YES", "YES", "NO"]

    def test_the_normalisation_is_recorded(self):
        diagnostics = []
        validate_compact_phase1(wire(states_value=states(V22="YYY N")), "Teks uji.",
                                CACHE, diagnostics)
        entry = next(d for d in diagnostics if d["code"] == "LETTERS_NORMALISED")
        assert entry["path"] == "states.V22"
        assert entry["value"] == '"YYY N"' and entry["normalised"] == "YYYN"

    @pytest.mark.parametrize("value,expected", [
        ("YYY N", ["YES", "YES", "YES", "NO"]),
        (" y y y n ", ["YES", "YES", "YES", "NO"]),
        ("Y\tY Y\nN", ["YES", "YES", "YES", "NO"]),
        ("N N N N", ["NO", "NO", "NO", "NO"]),
    ])
    def test_whitespace_anywhere_is_the_same_answer(self, value, expected):
        expanded = expand(wire(states_value=states(V22=value)))
        answers = expanded["assessment"]["named_screening"]["V22"]
        assert [answers[q]["state"] for q in SCREEN_QUESTIONS] == expected

    @pytest.mark.parametrize("value", ["YYY", "YYYNN", "YYYNX", "YYXN", "Y,Y,Y,N",
                                       "", " ", None, 4, ["Y", "Y", "Y", "N"]])
    def test_missing_extra_or_unknown_letters_are_still_rejected(self, value):
        with pytest.raises(ValueError) as exc:
            expand(wire(states_value=states(V22=value)))
        assert str(exc.value).startswith("states.V22: expected 4 letter(s)")

    def test_a_short_answer_is_never_padded(self):
        with pytest.raises(ValueError) as exc:
            expand(wire(states_value=states(V22="YYY")))
        assert str(exc.value).endswith('got "YYY"')

    def test_the_other_letter_block_normalises_the_same_way(self):
        packet = wire()
        packet["others"] = "Y Y N"
        expanded = expand(packet)
        assert [expanded["assessment"]["others"][k]["state"]
                for k in ("specific_conduct", "in_scope", "not_covered")] == \
            ["YES", "YES", "NO"]


class TestV305OutOfScopeContext:
    """V3-05: an ordinary economic event must not become an electoral incident."""

    KEY = "V3-05"

    def test_the_recorded_claim_is_still_visible_to_the_comparison(self):
        """The rejected claim is recorded as an intervention, never scored as an error."""
        post = recorded()["posts"][self.KEY]
        actual = testset._actual(post, case(self.KEY)["snapshot"]["text_content"])
        assert actual["incident"] == "NOT_ASSERTED"
        assert actual["geography"] == "NONE"
        # The recorded round kept the anchor in the answer; the place is not geography.
        assert actual["unknown_present"] == ["event_anchor"]
        fields = {item["field"] for item in actual["unsupported_context"]}
        assert fields == {"event_anchor", "locations"}

    def test_validation_rejects_the_anchor_and_keeps_the_evidence_of_it(self):
        """End to end: an irrelevant answer carrying the recorded context."""
        diagnostics = []
        raw = expand(wire())
        raw["context"] = raw_context(recorded()["posts"][self.KEY]["context"])
        result = validate_contextual_phase1(
            raw, case(self.KEY)["snapshot"]["text_content"], CACHE,
            tolerant=True, diagnostics=diagnostics)
        context = result["context"]
        assert result["assessment"]["relevance"]["relevance"] == "IRRELEVANT"
        assert context["event_anchor"] is None and context["incident_date"] is None
        rejected = {item["field"]: item for item in context["rejected_unsupported"]}
        assert rejected["event_anchor"]["value"] == "Pertemuan Tahunan BI 2026"
        assert rejected["event_anchor"]["reason"] == "POST_OUT_OF_ELECTORAL_SCOPE"
        assert "CONTEXT_REJECTED_OUT_OF_SCOPE" in {d["code"] for d in diagnostics}

    def test_a_country_mention_is_recorded_and_is_not_an_incident_place(self):
        """The country name leaves the accepted context but stays in the record."""
        context = replay(self.KEY)["context"]
        assert context["locations"] == []
        assert context["incident_geography"] is None
        rejected = [item for item in context["rejected_unsupported"]
                    if item["field"] == "locations"]
        assert [item["value"] for item in rejected] == ["Indonesia"]
        assert rejected[0]["quote"] == "Indonesia"

    def test_the_activity_the_post_really_reports_is_not_deleted(self):
        context = replay(self.KEY)["context"]
        assert [row["activity_type"] for row in context["activities"]] == ["OFFICIAL_DUTY"]

    def test_the_quotes_were_real_so_the_hallucination_was_classification(self):
        result = replay(self.KEY)
        actual = testset._actual(result, case(self.KEY)["snapshot"]["text_content"])
        assert actual["evidence"] == "SUPPORTED" and actual["unsupported_quotes"] == []

    def test_the_comparison_records_the_rejected_claim_not_a_silent_pass(self):
        result = replay(self.KEY)
        comparison = testset.compare(case(self.KEY), approved_expected(self.KEY),
                                     result)
        verdict = {row["dimension"]: row["status"] for row in comparison["dimensions"]}
        assert verdict["incident"] == "MATCH" and verdict["geography"] == "MATCH"
        assert verdict["unknown"] == "MATCH", "a rejected field is not accepted output"
        assert comparison["matched"] == 7 and comparison["mismatched"] == 0
        assert comparison["should_be_unknown"] == []
        assert {item["field"] for item in comparison["unsupported_context"]} == \
            {"event_anchor", "locations"}

    def test_the_run_report_names_the_unsupported_fields(self):
        result = replay(self.KEY)
        comparison = testset.compare(case(self.KEY), approved_expected(self.KEY),
                                     result)
        report = testset.build_report([comparison], [])
        assert report["metrics"]["unsupported_context"] == [
            {"test_key": self.KEY, "fields": ["event_anchor", "locations"],
             "values": ["Pertemuan Tahunan BI 2026", "Indonesia"]}]


class TestRawVersusValidated:
    """A mistake the validator rejects must never score as a correct raw prediction."""

    TEXT = "Bank Indonesia (Pertemuan Tahunan BI 2026) melihat ketidakpastian global."

    def packet(self):
        anchor = {"value": "Pertemuan Tahunan BI 2026",
                  "quote": "Pertemuan Tahunan BI 2026"}
        context = {**empty_context(),
                   "locations": [{"mention": "Indonesia", "quote": "Indonesia",
                                  "role": "MENTION_ONLY", "province": ""}],
                   "event_anchor": anchor,
                   "summary_en": "Bank Indonesia's annual meeting.",
                   "summary_id": "Pertemuan tahunan Bank Indonesia."}
        return wire(context=context)

    def test_raw_keeps_the_model_error_and_validated_rejects_it(self):
        packet = self.packet()
        raw = testset._raw_payload(packet, self.TEXT)
        raw_actual = testset._actual(raw, self.TEXT, guarded=False)
        validated_actual = testset._actual(validate_compact_phase1(packet, self.TEXT, CACHE),
                                           self.TEXT)
        assert raw_actual["incident"] == "ASSERTED"
        assert raw_actual["geography"] == "REPORTED"
        assert "event_anchor" in raw_actual["unknown_present"]
        assert validated_actual["incident"] == "NOT_ASSERTED"
        assert validated_actual["geography"] == "NONE"
        assert validated_actual["unknown_present"] == []
        assert {item["field"] for item in validated_actual["unsupported_context"]} == \
            {"event_anchor", "locations"}

    def test_the_raw_comparison_names_the_rejected_context(self):
        test = {"key": "T", "scenario": "", "result_id": 1,
                "snapshot": {"text_content": self.TEXT}}
        expected = {"relevance": ["IRRELEVANT"], "incident": ["NOT_ASSERTED"],
                    "geography": ["NONE"], "unknown": ["event_anchor", "locations"]}
        raw = testset._raw_comparison(test, expected, self.packet(), self.TEXT)
        assert raw["status"] == "COMPARED"
        assert raw["incorrect"] == ["incident", "geography", "unknown"]
        assert raw["context_claims"] == ["event_anchor", "locations"]

    def test_a_structural_failure_is_unusable_not_correct(self):
        packet = wire()
        del packet["states"]["V12"]
        test = {"key": "T", "scenario": "", "result_id": 1,
                "snapshot": {"text_content": "Teks uji."}}
        raw = testset._raw_comparison(test, {"relevance": ["IRRELEVANT"]}, packet, "Teks uji.")
        assert raw["status"] == "UNUSABLE_STRUCTURE"
        assert "missing V12" in raw["error"] and raw["matched"] == 0


class TestPublicExportStaysScrubbed:
    """The new diagnostic names the claim; the public history must not publish it."""

    def test_the_unsupported_context_values_never_reach_the_export(self):
        import importlib.util

        script = Path(__file__).resolve().parents[1] / "scripts" / "export_test_set_runs.py"
        spec = importlib.util.spec_from_file_location("export_test_set_runs", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        comparison = testset.compare(case("V3-05"), approved_expected("V3-05"),
                                     replay("V3-05"))
        scrubbed = module.scrub({"comparison": [comparison]})
        published = json.dumps(scrubbed, ensure_ascii=False)
        assert "Pertemuan Tahunan BI 2026" not in published
        assert "Indonesia" not in published
        item = scrubbed["comparison"][0]["unsupported_context"][0]
        assert item["field"] == "event_anchor"
        assert item["reason"] == "POST_OUT_OF_ELECTORAL_SCOPE"
        assert item["value_present"] is True and item["quote_present"] is True


class TestPreviousV3PostsStillCorrect:
    """V3-03 and V3-04 were correct in the round and must stay correct."""

    @pytest.mark.parametrize("key", ["V3-03", "V3-04"])
    def test_each_recorded_answer_still_scores_every_dimension(self, key):
        result = replay(key)
        comparison = testset.compare(case(key), approved_expected(key), result)
        assert comparison["mismatched"] == 0, comparison["incorrect"]
        assert comparison["matched"] == 7
        assert comparison["unsupported_context"] == []

    @pytest.mark.parametrize("key", ["V3-03", "V3-04"])
    def test_a_relevant_post_keeps_its_anchor_and_places(self, key):
        post = recorded()["posts"][key]
        result = replay(key)
        assert result["context"]["event_anchor"] == post["context"]["event_anchor"]
        assert [row["mention"] for row in result["context"]["locations"]] == \
            [row["mention"] for row in post["context"]["locations"]]
        assert "rejected_unsupported" not in result["context"]
