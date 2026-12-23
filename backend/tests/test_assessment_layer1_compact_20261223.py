"""Offline regression for the compact Phase 1 contract and the V2 failure fixes.

No provider call: every answer is built here, and the recorded provider shapes are
constructed from the field names the provider actually returns. The three V2 posts that
returned no usable result are reproduced from the failure they raised, because a failed
answer was never stored - the failure itself is the recorded evidence.
"""
import json

import pytest

from app import assessment_layer1_20261209 as layer1
from app.assessment_contextual_phase1_20261207 import (
    CONTEXT_CONTRACT, contextual_schema, validate_contextual_phase1,
)
from app.assessment_layer1_compact_20261223 import (
    COMPACT_CONTRACT, SCHEMA_NOTE, expand, validate_compact_phase1, wire_schema,
)
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import NAMED, SCREEN_QUESTIONS
from app.assessment_registry_cache_20261207 import DraftRegistryCache

SOURCE = "Kegiatan kampanye pemilu di Jakarta diduga membagikan uang."
OTHER = "Begitu rendahnya moralitas penyelenggara pemilu.. benar benar memilukan.."
CRITERIA = ER + BR
OTHERS = ("specific_conduct", "in_scope", "not_covered")
CACHE = DraftRegistryCache()


def answer(state="NO", quote=None):
    return {"state": state, "quote": quote,
            "reason_en": "Synthetic fixture.", "reason_id": "Contoh fiktif."}


def canonical_packet(relevance=None, screening=None, context=None):
    return {"contract": CONTEXT_CONTRACT,
            "assessment": {"contract": "PHASE1_20261207_DRAFT_1",
                           "relevance": relevance or {k: answer() for k in CRITERIA},
                           "named_screening": screening or
                           {k: {q: answer() for q in SCREEN_QUESTIONS} for k in NAMED},
                           "others": {k: answer() for k in OTHERS}},
            "context": context if context is not None else empty_context()}


def empty_context():
    return {"locations": [], "activities": [], "incident_date": None, "event_anchor": None,
            "summary_en": "Synthetic post.", "summary_id": "Pos sintetis.", "clues": []}


def wire(states=None, support=None, context=None, others="NNN"):
    return {"contract": COMPACT_CONTRACT,
            "states": states or {**{k: "N" for k in CRITERIA},
                                 **{k: "NNNN" for k in NAMED}},
            "others": others, "support": support or [],
            "context": context if context is not None else empty_context()}


def money_politics():
    """A post with a stated money-politics indication, in both encodings."""
    quotes = ("membagikan uang", "Kegiatan kampanye pemilu")
    screening = {k: {q: answer() for q in SCREEN_QUESTIONS} for k in NAMED}
    screening["V08"] = {"VS01": answer("YES", quotes[0]), "VS02": answer("YES", quotes[1]),
                        "VS03": answer("YES", quotes[0]), "VS04": answer("NO")}
    states = {**{k: "N" for k in CRITERIA}, **{k: "NNNN" for k in NAMED}, "V08": "YYYN"}
    support = [{"ref": "V08.VS01", "reason_en": "Hands out money.",
                "reason_id": "Membagikan uang.", "quote": quotes[0]},
               {"ref": "V08.VS02", "reason_en": "During a campaign.",
                "reason_id": "Saat kampanye.", "quote": quotes[1]},
               {"ref": "V08.VS03", "reason_en": "Stated in the post.",
                "reason_id": "Tertulis di unggahan.", "quote": quotes[0]}]
    return canonical_packet(screening=screening), wire(states=states, support=support)


class TestWireSchema:
    def test_every_code_is_required_exactly_once(self):
        schema = wire_schema()
        assert set(schema["properties"]["states"]["properties"]) == set(CRITERIA + NAMED)
        assert schema["properties"]["others"]["pattern"] == "^[NYU]{3}$"
        assert schema["properties"]["states"]["properties"]["V08"]["pattern"] == "^[NYU]{4}$"
        assert schema["properties"]["states"]["properties"]["ER01"]["pattern"] == "^[NYU]$"

    def test_schema_is_a_fraction_of_the_full_one(self):
        compact = len(json.dumps(wire_schema(), separators=(",", ":")))
        full = len(json.dumps(contextual_schema(), separators=(",", ":")))
        assert compact < 5000
        assert compact < full * 0.15

    def test_prompt_lists_all_criteria_and_violation_types(self, monkeypatch):
        monkeypatch.setattr(layer1, "COMPACT", True)
        user = layer1.build_messages(SOURCE)[1]["content"]
        assert COMPACT_CONTRACT in user
        assert SCHEMA_NOTE in user
        for code in ("ER01", "BR06", "V01", "V24"):
            assert code in user
        assert "V99" not in user, "the fallback category is answered by others"
        assert "NNNN" in user

    def test_compact_prompt_states_that_criticism_is_not_conduct(self, monkeypatch):
        """V2-02: an opinion comment was shortlisted as a violation type."""
        monkeypatch.setattr(layer1, "COMPACT", True)
        user = layer1.build_messages(OTHER)[1]["content"]
        assert "opinion, criticism, insult, satire or general grievance" in user
        assert "Answer VS01 N unless the post describes who did what" in user
        assert "do not turn criticism of an institution into a violation type" in user

    def test_full_prompt_is_unchanged_when_the_switch_is_off(self):
        user = layer1.build_messages(SOURCE)[1]["content"]
        assert layer1.COMPACT is False
        assert CONTEXT_CONTRACT in user
        assert layer1.PROMPT_VERSION == "LAYER1_PROMPT_20261223_2"
        assert layer1.CONTRACT == "LAYER1_20261209_DRAFT_1"


class TestExpansion:
    def test_incomplete_states_are_a_contract_error_not_a_silent_no(self):
        packet = wire()
        del packet["states"]["V08"]
        with pytest.raises(ValueError) as exc:
            expand(packet)
        assert "states" in str(exc.value)

    def test_wrong_letter_count_names_the_path(self):
        packet = wire(states={**{k: "N" for k in CRITERIA},
                              **{k: "NNNN" for k in NAMED}, "V08": "YYY"})
        with pytest.raises(ValueError) as exc:
            expand(packet)
        assert "states.V08" in str(exc.value)

    def test_duplicate_support_ref_is_rejected(self):
        entry = {"ref": "V08.VS01", "reason_en": "a", "reason_id": "b", "quote": None}
        with pytest.raises(ValueError) as exc:
            expand(wire(support=[entry, dict(entry)]))
        assert "duplicate support ref" in str(exc.value)

    def test_unknown_support_ref_is_rejected(self):
        entry = {"ref": "V42.VS01", "reason_en": "a", "reason_id": "b", "quote": None}
        with pytest.raises(ValueError) as exc:
            expand(wire(support=[entry]))
        assert "unknown support ref" in str(exc.value)

    def test_all_negative_wire_matches_the_canonical_record(self):
        compact = validate_compact_phase1(wire(), SOURCE, CACHE)
        canonical = validate_contextual_phase1(canonical_packet(), SOURCE, CACHE)
        for key in ("status", "active", "assessment", "publication_allowed", "phase2_plan"):
            assert compact[key] == canonical[key]

    def test_money_politics_wire_matches_the_canonical_record(self):
        canonical_raw, compact_raw = money_politics()
        compact = validate_compact_phase1(compact_raw, SOURCE, CACHE)
        canonical = validate_contextual_phase1(canonical_raw, SOURCE, CACHE)
        assert compact["assessment"]["screening"] == canonical["assessment"]["screening"]
        assert compact["assessment"]["possible_types"] == ["V08"]
        assert compact["assessment"]["screening_evidence"] == canonical["assessment"]["screening_evidence"]
        assert compact["phase2_plan"] == canonical["phase2_plan"]

    def test_wire_answer_is_much_smaller_than_the_canonical_one(self):
        canonical_raw, compact_raw = money_politics()
        compact = len(json.dumps(compact_raw, ensure_ascii=False))
        full = len(json.dumps(canonical_raw, ensure_ascii=False))
        assert compact < full * 0.1

    def test_missing_information_stays_explicit(self):
        result = validate_compact_phase1(wire(), SOURCE, CACHE)
        context = result["context"]
        assert context["locations"] == [] and context["activities"] == []
        assert context["incident_date"] is None and context["event_anchor"] is None
        assert result["assessment"]["possible_types"] == []
        assert result["assessment"]["context_review_types"] == []


class TestEvidence:
    """V2-01: a quote that differs only in whitespace discarded the whole post."""

    def test_whitespace_difference_is_located_and_stored_exactly(self):
        source = "Kegiatan kampanye\npemilu di Jakarta diduga membagikan uang."
        packet = canonical_packet()
        packet["assessment"]["relevance"]["ER01"] = answer("YES", "Kegiatan kampanye pemilu")
        diagnostics = []
        result = validate_contextual_phase1(packet, source, CACHE, tolerant=True,
                                            diagnostics=diagnostics)
        assert result["assessment"]["relevance"]["relevance"] == "RELEVANT"
        assert diagnostics and diagnostics[0]["code"] == "QUOTE_WHITESPACE_NORMALISED"
        stored = packet["assessment"]["relevance"]["ER01"]["quote"]
        assert stored in source

    def test_invented_quote_never_supports_a_yes(self):
        packet = canonical_packet()
        packet["assessment"]["relevance"]["ER01"] = answer("YES", "teks yang tidak ada di sumber")
        diagnostics = []
        result = validate_contextual_phase1(packet, SOURCE, CACHE, tolerant=True,
                                            diagnostics=diagnostics)
        assert result["assessment"]["relevance"]["relevance"] != "RELEVANT"
        assert result["assessment"]["relevance"]["criteria"]["ER01"] == "UNDETERMINED"
        assert {d["code"] for d in diagnostics} >= {"QUOTE_NOT_IN_SOURCE",
                                                    "YES_DOWNGRADED_TO_UNDETERMINED"}
        assert packet["assessment"]["relevance"]["ER01"]["quote"] is None

    def test_strict_mode_still_rejects_an_invented_quote(self):
        packet = canonical_packet()
        packet["assessment"]["relevance"]["ER01"] = answer("YES", "teks yang tidak ada di sumber")
        with pytest.raises(ValueError) as exc:
            validate_contextual_phase1(packet, SOURCE, CACHE)
        assert "ER01" in str(exc.value)

    def test_one_bad_context_entry_no_longer_discards_the_rest(self):
        """V2-03: an unsupported contextual proposal discarded a usable post.

        The packet answers ER01 YES, so the post is in electoral scope and an incident
        place may be recorded at all; an irrelevant post no longer keeps one (see
        ``test_ai_test_set_v3_replay.TestV305OutOfScopeContext``).
        """
        context = empty_context()
        context["locations"] = [{"mention": "Jakarta", "quote": "Jakarta",
                                 "role": "INCIDENT", "province": ""}]
        context["activities"] = [{"mention": "membagikan uang",
                                  "quote": "membagikan uang",
                                  "activity_type": "CAMPAIGN_EVENT", "activity_quote": "uang"}]
        relevance = {**{k: answer() for k in CRITERIA},
                     "ER01": answer("YES", "pemilu")}
        packet = canonical_packet(relevance=relevance, context=context)
        diagnostics = []
        result = validate_contextual_phase1(packet, SOURCE, CACHE, tolerant=True,
                                            diagnostics=diagnostics)
        assert [row["mention"] for row in result["context"]["locations"]] == ["Jakarta"]
        assert result["context"]["activities"] == []
        assert {"CONTEXT_ENTRY_REJECTED", "CONTEXT_ENTRIES_DROPPED"} & {
            d["code"] for d in diagnostics}

    def test_strict_mode_still_rejects_the_unsupported_context(self):
        context = empty_context()
        context["activities"] = [{"mention": "membagikan uang", "quote": "membagikan uang",
                                  "activity_type": "CAMPAIGN_EVENT", "activity_quote": "uang"}]
        with pytest.raises(ValueError) as exc:
            validate_contextual_phase1(canonical_packet(context=context), SOURCE, CACHE)
        assert "Unsupported contextual proposal" in str(exc.value)


class TestTruncation:
    """V2-04: the answer was cut at the output-token limit and read as bad JSON."""

    def test_length_finish_reason_is_a_technical_failure(self):
        calls = []

        def send(messages):
            calls.append(messages)
            return {"choices": [{"message": {"content": '{"contract": "PHASE1'},
                                 "finish_reason": "length"}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 16000}}

        out = layer1.run_layer1(SOURCE, send)
        assert out["ok"] is False
        assert out["error"] == "TRUNCATED_OUTPUT"
        assert len(calls) == 1, "a truncated answer must not be re-asked"
        assert "output-token limit" in out["detail"]

    def test_truncation_is_inferred_when_the_provider_omits_the_reason(self, monkeypatch):
        monkeypatch.setattr(layer1.ai_provider_config, "max_output_tokens", lambda: 16000)

        def send(messages):
            return {"choices": [{"message": {"content": '{"contract": "PHASE1'}}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 16000}}

        out = layer1.run_layer1(SOURCE, send)
        assert out["error"] == "TRUNCATED_OUTPUT"

    def test_short_bad_json_stays_a_parse_error(self):
        def send(messages):
            return {"choices": [{"message": {"content": "not json"}}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5}}

        out = layer1.run_layer1(SOURCE, send)
        assert out["error"] == "JSONDecodeError"


class TestCompactRun:
    def test_compact_round_trip_through_run_layer1(self, monkeypatch):
        monkeypatch.setattr(layer1, "COMPACT", True)
        payload = json.dumps(money_politics()[1])

        def send(messages):
            assert COMPACT_CONTRACT in messages[1]["content"]
            return {"choices": [{"message": {"content": payload}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5}}

        out = layer1.run_layer1(SOURCE, send)
        assert out["ok"] is True
        assert out["result"]["assessment"]["possible_types"] == ["V08"]
        assert out["layer"]["scope"]["violation"]["status"] == "POSSIBLE"
        assert out["diagnostics"] == []


class TestVersionIdentifiers:
    def test_each_mode_names_its_own_contract_and_prompt(self):
        full = layer1.identifiers(False)
        compact = layer1.identifiers(True)
        assert full == ("LAYER1_20261209_DRAFT_1", "LAYER1_PROMPT_20261223_2")
        assert compact == ("LAYER1_20261223_COMPACT_2", "LAYER1_PROMPT_20261223_5")
        assert full != compact, "a run record must be able to tell the two apart"

    def test_the_switch_selects_the_identifiers_it_names(self, monkeypatch):
        monkeypatch.setenv("BAWASLU_LAYER1_COMPACT_CONTRACT", "1")
        assert layer1.identifiers() == layer1.identifiers(True)
        monkeypatch.setenv("BAWASLU_LAYER1_COMPACT_CONTRACT", "0")
        assert layer1.identifiers() == layer1.identifiers(False)
        monkeypatch.delenv("BAWASLU_LAYER1_COMPACT_CONTRACT")
        assert layer1.identifiers() == layer1.identifiers(False), \
            "the switch is off unless it is explicitly enabled"
