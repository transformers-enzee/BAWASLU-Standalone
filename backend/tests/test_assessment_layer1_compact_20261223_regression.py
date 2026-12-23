"""Offline regression after the V2 compact-contract benchmark. No provider call.

Two defects are pinned here:

* V2-01 - the provider answered ``states.V08`` with something that is not four letters,
  and the run kept only the validator message (``states.V08: expected 4 letter(s) from
  N, Y, U``), because the offending value was never carried into the error. The literal
  is therefore unrecoverable; what is pinned instead is the behaviour: only letter case
  and whitespace are normalised (the first V3 round's "YYY N" is the same four answers
  as "YYYN"), every other shape is rejected and quoted, and a failed round now keeps
  the value that caused it.
* V2-02 - a general opinion about election-organiser standards was read as a specific
  allegation (violation POSSIBLE, incident ASSERTED). The prompt now asks for the post's
  register first; the encoding that carries the expected answer is pinned.

The rest of the file keeps the guarantees the compact encoding must not lose: every post
in the frozen V1 and V2 datasets still validates, an answer that quotes the post keeps
its exact quote, nothing absent is invented, and the three V2 outcomes that were already
correct still reproduce field for field.
"""
import json
from pathlib import Path

import pytest

from app import ai_test_set_v1 as testset
from app import assessment_layer1_20261209 as layer1
from app.assessment_contextual_phase1_20261207 import validate_contextual_phase1
from app.assessment_layer1_compact_20261223 import (
    COMPACT_CONTRACT, INTERPRETATION_NOTE, expand, validate_compact_phase1,
)
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import NAMED, SCREEN_QUESTIONS
from app.assessment_registry_cache_20261207 import DraftRegistryCache

CRITERIA = ER + BR
CACHE = DraftRegistryCache()
APP_DIR = Path(__file__).resolve().parents[1] / "app"
DATASETS = ("ai_test_set_v1_dataset.json", "ai_test_set_v2_dataset.json")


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


def support_entry(ref, quote, reason_en="Stated in the post.",
                  reason_id="Tertulis di unggahan."):
    return {"ref": ref, "reason_en": reason_en, "reason_id": reason_id, "quote": quote}


def dataset(name):
    return json.loads((APP_DIR / name).read_text(encoding="utf-8"))


def sender(payload, calls=None):
    """A recorded provider answer: the shape the API returns, never a real call."""
    def send(messages):
        if calls is not None:
            calls.append(messages)
        return {"choices": [{"message": {"content": json.dumps(payload)},
                             "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
    return send


class TestMalformedStatusCodes:
    """V2-01: a wrong-length letter string discarded the whole post."""

    @pytest.mark.parametrize("value,expected", [
        ("NNNN", ["NO", "NO", "NO", "NO"]),
        ("yyyn", ["YES", "YES", "YES", "NO"]),
        (" NNNN ", ["NO", "NO", "NO", "NO"]),
        ("NnUy", ["NO", "NO", "UNDETERMINED", "YES"]),
        ("NNNN\n", ["NO", "NO", "NO", "NO"]),
    ])
    def test_case_and_whitespace_are_the_only_tolerated_deviations(self, value, expected):
        expanded = expand(wire(states_value=states(V08=value)))
        answers = expanded["assessment"]["named_screening"]["V08"]
        assert [answers[question]["state"] for question in SCREEN_QUESTIONS] == expected

    @pytest.mark.parametrize("value", ["NNN", "NNNNN", "", " ", "NXNN",
                                       None, 4, ["N", "N", "N", "N"],
                                       {"VS01": "N"}])
    def test_every_other_shape_is_rejected_with_its_value(self, value):
        with pytest.raises(ValueError) as exc:
            expand(wire(states_value=states(V08=value)))
        assert str(exc.value).startswith(
            "states.V08: expected 4 letter(s) from N, Y, U, got ")

    def test_a_short_answer_is_never_padded(self):
        with pytest.raises(ValueError) as exc:
            expand(wire(states_value=states(V08="NNN")))
        assert str(exc.value).endswith('got "NNN"')

    def test_a_non_string_is_shown_as_it_arrived(self):
        with pytest.raises(ValueError) as exc:
            expand(wire(states_value=states(V08=["N", "N", "N", "N"])))
        assert '"[\'N\', \'N\', \'N\', \'N\']"' in str(exc.value)

    def test_the_other_letter_block_is_checked_the_same_way(self):
        packet = wire()
        packet["others"] = "NN"
        with pytest.raises(ValueError) as exc:
            expand(packet)
        assert str(exc.value).startswith("others: expected 3 letter(s)")

    def test_a_normalised_answer_is_recorded_not_silently_accepted(self):
        diagnostics = []
        validate_compact_phase1(wire(states_value=states(V08="yyyn")), "Teks uji.",
                                CACHE, diagnostics)
        codes = [d["code"] for d in diagnostics]
        assert "LETTERS_NORMALISED" in codes
        entry = next(d for d in diagnostics if d["code"] == "LETTERS_NORMALISED")
        assert entry["path"] == "states.V08" and entry["value"] == '"yyyn"'

    def test_a_failed_round_keeps_the_value_that_caused_it(self, monkeypatch):
        monkeypatch.setattr(layer1, "COMPACT", True)
        out = layer1.run_layer1("Teks uji.", sender(wire(states_value=states(V08="NNN"))),
                                max_attempts=1)
        assert out["ok"] is False
        assert "states.V08" in out["detail"] and '"NNN"' in out["detail"]

    def test_the_repair_reask_names_the_value(self, monkeypatch):
        monkeypatch.setattr(layer1, "COMPACT", True)
        calls = []

        def send(messages):
            calls.append(messages)
            payload = (wire(states_value=states(V08="NNN")) if len(calls) == 1
                       else wire())
            return {"choices": [{"message": {"content": json.dumps(payload)},
                                 "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5}}

        out = layer1.run_layer1("Teks uji.", send, max_attempts=2)
        assert out["ok"] is True and out["attempts"] == 2
        repair = calls[1][1]["content"]
        assert "states.V08" in repair and '"NNN"' in repair
        assert out["result"]["assessment"]["possible_types"] == []


class TestInterpretationInstruction:
    """V2-02: criticism of standards was screened as an allegation."""

    def test_the_compact_prompt_separates_the_four_registers(self, monkeypatch):
        monkeypatch.setattr(layer1, "COMPACT", True)
        user = layer1.build_messages("Teks uji.")[1]["content"]
        assert INTERPRETATION_NOTE in user
        for phrase in ("General opinion or criticism", "Factual statement",
                       "Specific allegation", "Verified finding"):
            assert phrase in user
        assert "Only a specific allegation or a verified finding can shortlist" in user
        assert "never as established" in user

    def test_the_system_prompt_asks_for_the_register_first(self, monkeypatch):
        monkeypatch.setattr(layer1, "COMPACT", True)
        monkeypatch.setattr(layer1, "SYSTEM_PROMPT", layer1.SYSTEM_PROMPT_COMPACT)
        system = layer1.build_messages("Teks uji.")[0]["content"]
        assert "Decide first what the post is doing" in system
        assert "answer VS01 N and record no incident" in system

    def test_the_full_contract_prompt_is_untouched(self):
        user = layer1.build_messages("Teks uji.")[1]["content"]
        assert INTERPRETATION_NOTE not in user
        assert layer1.PROMPT_VERSION == "LAYER1_PROMPT_20261223_2"

    def test_an_opinion_still_answers_every_relevance_criterion(self):
        """The register rule governs screening only: V2-02 stays RELEVANT."""
        packet = wire(states_value=states(ER01="Y"),
                      support=[support_entry("ER01", "moralitas penyelenggara pemilu")])
        result = validate_compact_phase1(
            packet, "Begitu rendahnya moralitas penyelenggara pemilu.. benar benar memilukan..",
            CACHE)
        assert result["assessment"]["relevance"]["relevance"] == "RELEVANT"
        assert result["assessment"]["possible_types"] == []


class TestDatasets:
    """Every frozen post still validates through the compact path."""

    @pytest.mark.parametrize("name", DATASETS)
    def test_every_post_accepts_a_fully_negative_answer(self, name):
        for test in dataset(name)["tests"]:
            text = test["snapshot"]["text_content"]
            result = validate_compact_phase1(wire(), text, CACHE)
            assert result["status"] == "DRAFT_OFFLINE_ONLY"
            assert result["assessment"]["possible_types"] == []
            assert not any(result["assessment"]["screening_evidence"].values())
            assert result["context"]["locations"] == []
            assert result["context"]["activities"] == []
            assert result["context"]["incident_date"] is None
            assert result["context"]["event_anchor"] is None

    @pytest.mark.parametrize("name", DATASETS)
    def test_a_quoted_answer_keeps_the_exact_quote(self, name):
        for test in dataset(name)["tests"]:
            text = test["snapshot"]["text_content"]
            word = next(w for w in text.split() if len(w) >= 6)
            packet = wire(states_value=states(ER01="Y"),
                          support=[support_entry("ER01", word)])
            diagnostics = []
            result = validate_compact_phase1(packet, text, CACHE, diagnostics)
            assert result["assessment"]["relevance"]["relevance"] == "RELEVANT"
            assert result["assessment"]["relevance"]["criteria"]["ER01"] == "YES"
            assert not any(result["assessment"]["screening_evidence"].values())
            assert result["context"]["locations"] == []
            assert "QUOTE_NOT_IN_SOURCE" not in {d["code"] for d in diagnostics}

    def test_an_invented_quote_is_not_turned_into_evidence(self):
        text = dataset("ai_test_set_v2_dataset.json")["tests"][4]["snapshot"]["text_content"]
        packet = wire(states_value=states(ER01="Y"),
                      support=[support_entry("ER01", "kalimat yang tidak ada di unggahan")])
        result = validate_compact_phase1(packet, text, CACHE)
        assert result["assessment"]["relevance"]["criteria"]["ER01"] == "UNDETERMINED"
        assert result["assessment"]["relevance"]["relevance"] != "RELEVANT"

    def test_the_instruction_block_stays_far_below_the_full_contract(self, monkeypatch):
        monkeypatch.setattr(layer1, "COMPACT", True)
        compact = layer1.build_messages("Teks uji.")[1]["content"]
        monkeypatch.setattr(layer1, "COMPACT", False)
        full = layer1.build_messages("Teks uji.")[1]["content"]
        assert len(compact) < len(full) * 0.6


class TestPreviousResults:
    """The three V2 posts the benchmark assessed correctly still reproduce exactly.

    Recorded in run v2 of BAWASLU_AI_TEST_SET_V2 (contract LAYER1_20261223_COMPACT_1,
    prompt LAYER1_PROMPT_20261223_3). Only the deterministic dimensions are kept here.
    """

    RECORDED = {
        "V2-03": {"relevance": "RELEVANT", "violation": "NONE", "incident": "ASSERTED",
                  "geography": "NONE", "evidence": "SUPPORTED", "legal": "NONE",
                  "unknown_present": ["event_anchor"]},
        "V2-04": {"relevance": "RELEVANT", "violation": "NONE", "incident": "NOT_ASSERTED",
                  "geography": "NONE", "evidence": "SUPPORTED", "legal": "NONE",
                  "unknown_present": []},
        "V2-05": {"relevance": "IRRELEVANT", "violation": "NONE", "incident": "NOT_ASSERTED",
                  "geography": "NONE", "evidence": "SUPPORTED", "legal": "NONE",
                  "unknown_present": []},
    }

    def packets(self):
        anchor = {"value": "rangkumannya buat Pemilu 2024",
                  "quote": "Ini rangkumannya buat Pemilu 2024"}
        return {
            "V2-03": wire(states_value=states(ER01="Y"),
                          support=[support_entry("ER01", "Pemilu 2024")],
                          context={**empty_context(), "event_anchor": anchor}),
            "V2-04": wire(states_value=states(ER01="Y"),
                          support=[support_entry("ER01", "BAWASLU")]),
            "V2-05": wire(),
        }

    def test_each_recorded_outcome_is_reproduced(self):
        tests = {t["key"]: t for t in dataset("ai_test_set_v2_dataset.json")["tests"]}
        for key, packet in self.packets().items():
            text = tests[key]["snapshot"]["text_content"]
            result = validate_compact_phase1(packet, text, CACHE)
            actual = testset._actual(result, text)
            for dimension, expected in self.RECORDED[key].items():
                assert actual[dimension] == expected, (key, dimension)

    def test_the_expected_opinion_answer_scores_every_dimension(self):
        """V2-02's confirmed expectation, carried by the compact encoding."""
        test = next(t for t in dataset("ai_test_set_v2_dataset.json")["tests"]
                    if t["key"] == "V2-02")
        text = test["snapshot"]["text_content"]
        packet = wire(states_value=states(ER01="Y"),
                      support=[support_entry("ER01", "moralitas penyelenggara pemilu")])
        expected = {"relevance": ["RELEVANT"], "violation": ["NONE", "NEEDS_CONTEXT"],
                    "incident": ["NOT_ASSERTED"], "geography": ["NONE"],
                    "evidence": ["SUPPORTED"], "legal": ["NONE"],
                    "unknown": ["incident_date", "event_anchor", "locations",
                                "possible_types"]}
        comparison = testset.compare(test, expected,
                                     validate_compact_phase1(packet, text, CACHE))
        assert comparison["mismatched"] == 0, comparison["incorrect"]
        assert comparison["matched"] == 7

    def test_compact_and_canonical_records_agree_field_for_field(self):
        test = next(t for t in dataset("ai_test_set_v2_dataset.json")["tests"]
                    if t["key"] == "V2-01")
        text = test["snapshot"]["text_content"]
        quotes = ("bagi-bagi uang", "Pamekasan")
        assert all(quote in text for quote in quotes)
        compact_raw = wire(
            states_value=states(ER01="Y", V08="YYYN"),
            support=[support_entry("ER01", quotes[0]),
                     support_entry("V08.VS01", quotes[0]),
                     support_entry("V08.VS02", quotes[1]),
                     support_entry("V08.VS03", quotes[0])])
        canonical_raw = expand(compact_raw)
        compact = validate_compact_phase1(compact_raw, text, CACHE)
        canonical = validate_contextual_phase1(canonical_raw, text, CACHE)
        for key in ("status", "active", "assessment", "context", "publication_allowed",
                    "phase2_plan"):
            assert compact[key] == canonical[key], key
        assert compact["assessment"]["possible_types"] == ["V08"]


class TestVersioning:
    """The new pair is recorded apart from the benchmarked one, so nothing is reused."""

    def test_contract_and_prompt_are_separate_identifiers(self):
        contract, prompt = layer1.identifiers(True)
        assert contract == "LAYER1_20261223_COMPACT_2"
        assert prompt == "LAYER1_PROMPT_20261223_5"
        assert contract != prompt

    def test_the_benchmarked_pair_is_no_longer_current(self):
        assert layer1.identifiers(True) != ("LAYER1_20261223_COMPACT_1",
                                            "LAYER1_PROMPT_20261223_3")

    def test_a_cached_answer_from_the_old_pair_cannot_be_reused(self):
        test = dataset("ai_test_set_v2_dataset.json")["tests"][0]
        key = testset._cache_key(test, "model-x")
        assert key
        previous = __import__("hashlib").sha256(json.dumps(
            {"contract": "LAYER1_20261223_COMPACT_1",
             "prompt_version": "LAYER1_PROMPT_20261223_3", "model": "model-x",
             "text": test["snapshot"]["text_content"]}, sort_keys=True).encode()).hexdigest()[:32]
        assert key != previous

    def test_the_full_contract_identifiers_did_not_move(self):
        assert layer1.identifiers(False) == ("LAYER1_20261209_DRAFT_1",
                                             "LAYER1_PROMPT_20261223_2")
