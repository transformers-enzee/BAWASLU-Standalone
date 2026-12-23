"""Offline checks that precede the strict-schema canary. No provider request is sent.

Pins the four things that must be true before one paid request is authorized:

* the strict schema uses only constructs a strict mode accepts (Task 1)
* the prompt and the schema ask for the same codes (Task 1)
* the event-reference diagnostic moves no accepted value for V2-03 or V3-03 (Task 2)
* the fallback category is not a state key, is answered by ``others``, and cannot change
  an accepted classification (Task 3)
* the paid ceiling is six when six is requested (Task 4)
"""
import copy
import importlib.util
import json
import re
from datetime import datetime
from pathlib import Path

import httpx
import pytest

from app import ai_test_set_v1 as testset
from app import assessment_layer1_20261209 as layer1
import app.assessment_contextual_phase1_20261207 as contextual
from app.assessment_contextual_phase1_20261207 import (
    note_reference_without_conduct, validate_contextual_phase1,
)
from app.assessment_layer1_compact_20261223 import (
    COMPACT_CONTRACT, expand, strict_wire_schema, validate_compact_phase1,
    validate_strict_schema, wire_schema,
)
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import NAMED
from app.assessment_registry_cache_20261207 import DraftRegistryCache

CRITERIA = ER + BR
CACHE = DraftRegistryCache()
TEXT = "Teks uji untuk kontrak penilaian."
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ai_test_set_v3_recorded_round1.json"
CANARY = Path(__file__).resolve().parents[1] / "scripts" / "strict_schema_canary.py"


def states(**overrides):
    return {**{k: "N" for k in CRITERIA}, **{k: "NNNN" for k in NAMED}, **overrides}


def empty_context():
    return {"locations": [], "activities": [], "incident_date": None, "event_anchor": None,
            "summary_en": "Synthetic post.", "summary_id": "Pos sintetis.", "clues": []}


def wire(states_value=None, support=None, context=None, others="NNN"):
    return {"contract": COMPACT_CONTRACT, "states": states_value or states(),
            "others": others, "support": support or [],
            "context": context if context is not None else empty_context()}


def codes(diagnostics):
    return [d["code"] for d in diagnostics or []]


def canary_module():
    spec = importlib.util.spec_from_file_location("strict_schema_canary", CANARY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestStrictSchemaRules:
    """Task 1: the enforced schema is checked against the strict-mode rules."""

    def test_the_compact_schema_has_no_unsupported_construct(self):
        assert validate_strict_schema() == []

    def test_every_object_is_closed_and_fully_required(self):
        strict = strict_wire_schema()
        assert strict["additionalProperties"] is False
        assert sorted(strict["required"]) == sorted(strict["properties"])
        states_block = strict["properties"]["states"]
        assert len(states_block["required"]) == len(CRITERIA) + len(NAMED)
        assert states_block["additionalProperties"] is False

    def test_both_nullable_forms_are_present_and_accepted(self):
        strict = strict_wire_schema()
        assert strict["properties"]["support"]["items"]["properties"]["quote"]["type"] == \
            ["string", "null"]
        assert {"type": "null"} in strict["properties"]["context"]["properties"][
            "incident_date"]["anyOf"]
        assert validate_strict_schema(strict) == []

    def test_a_pattern_keyword_is_named_at_its_path(self):
        schema = strict_wire_schema()
        schema["properties"]["states"]["properties"]["V01"] = {
            "type": "string", "pattern": "^[NYU]{4}$"}
        problems = validate_strict_schema(schema)
        assert [p["path"] for p in problems] == ["/properties/states/properties/V01"]
        assert "pattern" in problems[0]["problem"]

    def test_an_open_object_is_named(self):
        schema = strict_wire_schema()
        del schema["properties"]["context"]["additionalProperties"]
        problems = validate_strict_schema(schema)
        assert [p["path"] for p in problems] == ["/properties/context"]

    def test_a_property_missing_from_required_is_named(self):
        schema = strict_wire_schema()
        schema["properties"]["states"]["required"].remove("V24")
        problems = validate_strict_schema(schema)
        assert [p["path"] for p in problems] == ["/properties/states"]

    def test_a_type_union_without_null_is_refused(self):
        schema = {"type": "object", "additionalProperties": False, "required": ["a"],
                  "properties": {"a": {"type": ["string", "integer"]}}}
        assert validate_strict_schema(schema)

    def test_the_advisory_schema_would_be_refused(self):
        """The prompt schema is not the enforced one: it carries pattern."""
        assert validate_strict_schema(wire_schema())


class TestPromptAndSchemaAgree:
    """Task 1: no contradictory field requirement between prompt and schema."""

    @pytest.fixture(autouse=True)
    def compact_mode(self, monkeypatch):
        monkeypatch.setattr(layer1, "COMPACT", True)

    def prompt(self):
        return layer1.build_messages(TEXT)[1]["content"]

    def test_every_listed_violation_type_is_a_required_state(self):
        listed = set(re.findall(r"^- (V\d{2}) ", self.prompt(), re.M))
        required = set(wire_schema()["properties"]["states"]["required"])
        assert listed and listed == {code for code in required if code.startswith("V")}

    def test_the_fallback_category_is_neither_listed_nor_required(self):
        prompt = self.prompt()
        assert "V99" not in prompt
        assert "V99" not in wire_schema()["properties"]["states"]["required"]

    def test_the_others_block_is_named_as_the_fallback(self):
        prompt = self.prompt()
        assert "answered by the others block" in prompt
        assert "others" in wire_schema()["required"]

    def test_the_criteria_in_the_prompt_are_the_states_that_are_required(self):
        listed = set(re.findall(r"^- (E?R\d{2}|BR\d{2}) ", self.prompt(), re.M))
        required = set(wire_schema()["properties"]["states"]["required"])
        assert listed == set(CRITERIA) and listed <= required


class _Response:
    def __init__(self, payload=None, status=200, text=None):
        self.status_code = status
        self._payload = payload if payload is not None else {
            "choices": [{"message": {"content": json.dumps(wire())},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1}}
        self.text = text if text is not None else json.dumps(self._payload)

    def json(self):
        return self._payload


class _Client:
    calls = []
    script = []

    def __init__(self, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def post(self, url, headers=None, json=None):
        _Client.calls.append(json)
        return _Client.script.pop(0) if _Client.script else _Response()


@pytest.fixture
def provider(monkeypatch):
    _Client.calls, _Client.script = [], []
    monkeypatch.setattr(httpx, "Client", _Client)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.example.invalid/v1")
    monkeypatch.setattr(layer1, "COMPACT", True)
    return _Client


class TestStrictModeNeverFallsBack:
    """A refused schema is reported with the provider's own error and not retried."""

    def test_a_refused_schema_stops_after_one_request(self, provider, monkeypatch):
        monkeypatch.setenv("BAWASLU_LAYER1_STRICT_SCHEMA", "1")
        provider.script = [_Response(
            status=400,
            text='{"error":{"message":"Invalid schema for response_format: pattern is not permitted"}}')]
        out = layer1.run_layer1(TEXT, layer1.layer_sender(), max_attempts=1)
        assert len(provider.calls) == 1
        assert out["ok"] is False
        assert out["schema_mode"] == "STRICT_JSON_SCHEMA"
        assert out["provider_status"] == 400
        assert "pattern is not permitted" in out["detail"]

    def test_a_seed_rejection_is_not_retried_in_strict_mode(self, provider, monkeypatch):
        monkeypatch.setenv("BAWASLU_LAYER1_STRICT_SCHEMA", "1")
        provider.script = [_Response(status=400,
                                     text='{"error":{"message":"Unsupported parameter: seed"}}')]
        out = layer1.run_layer1(TEXT, layer1.layer_sender(), max_attempts=1)
        assert len(provider.calls) == 1
        assert out["provider_status"] == 400
        assert "seed" in out["detail"]

    def test_a_contract_rejection_is_not_re_asked(self, provider, monkeypatch):
        monkeypatch.setenv("BAWASLU_LAYER1_STRICT_SCHEMA", "1")
        broken = wire()
        del broken["states"]["V12"]
        provider.script = [_Response(payload={
            "choices": [{"message": {"content": json.dumps(broken)},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1}})]
        out = layer1.run_layer1(TEXT, layer1.layer_sender(), max_attempts=1)
        assert len(provider.calls) == 1 and out["ok"] is False

    def test_object_mode_keeps_its_seed_tolerance(self, provider, monkeypatch):
        monkeypatch.delenv("BAWASLU_LAYER1_STRICT_SCHEMA", raising=False)
        provider.script = [_Response(status=400,
                                     text='{"error":{"message":"Unsupported value: seed"}}'),
                           _Response()]
        layer1.layer_sender()(layer1.build_messages(TEXT))
        assert len(provider.calls) == 2
        assert provider.calls[0]["response_format"] == {"type": "json_object"}
        assert "seed" not in provider.calls[1]

    def test_the_record_names_the_mode_the_status_and_the_duration(self, provider, monkeypatch):
        monkeypatch.setenv("BAWASLU_LAYER1_STRICT_SCHEMA", "1")
        out = layer1.run_layer1(TEXT, layer1.layer_sender(), max_attempts=1)
        assert out["ok"] is True
        assert out["schema_mode"] == "STRICT_JSON_SCHEMA"
        assert out["provider_status"] == 200
        assert isinstance(out["duration_ms"], int)
        assert out["usage"]["input_tokens"] == 1


class TestEventReferenceSemantics:
    """Task 2: the reference diagnostic moves no accepted value."""

    def packet(self):
        context = {**empty_context(),
                   "event_anchor": {"value": "Rapat tahunan bank sentral",
                                    "quote": "Rapat tahunan bank sentral"}}
        text = "Rapat tahunan bank sentral membahas inflasi 2026."
        support = [{"ref": ER[0], "reason_en": "x", "reason_id": "y", "quote": "inflasi"}]
        return wire(states_value={**states(), ER[0]: "Y"}, support=support,
                    context=context), text

    def test_v2_03_context_handling_is_byte_identical_with_and_without_the_note(
            self, monkeypatch):
        packet, text = self.packet()
        diagnostics = []
        with_note = validate_contextual_phase1(expand(copy.deepcopy(packet)), text, CACHE,
                                               tolerant=True, diagnostics=diagnostics)
        assert "INCIDENT_REFERENCE_WITHOUT_CONDUCT" in codes(diagnostics)
        monkeypatch.setattr(contextual, "note_reference_without_conduct",
                            lambda *args, **kwargs: None)
        without = validate_contextual_phase1(expand(copy.deepcopy(packet)), text, CACHE,
                                             tolerant=True)
        assert with_note == without

    def test_v3_03_recorded_record_is_not_mutated(self):
        recorded = json.loads(FIXTURE.read_text(encoding="utf-8"))["posts"]["V3-03"]
        context = copy.deepcopy(recorded["context"])
        before = copy.deepcopy(context)
        diagnostics = []
        note_reference_without_conduct(context, recorded["assessment"], diagnostics)
        assert context == before
        assert set(codes(diagnostics)) <= {"INCIDENT_REFERENCE_WITHOUT_CONDUCT"}

    def test_the_distinction_is_named_and_not_redefined(self):
        packet, text = self.packet()
        result = validate_compact_phase1(packet, text, CACHE)
        assert result["context"]["event_anchor"] is not None
        assert result["assessment"]["possible_types"] == []
        assert result["assessment"]["relevance"]["relevance"] == "RELEVANT"


class TestFallbackCategory:
    """Task 3: V99 is answered by others, is diagnosed, and changes nothing."""

    def test_the_schema_asks_for_the_named_types_only(self):
        assert len(wire_schema()["properties"]["states"]["required"]) == 36
        assert "V99" not in wire_schema()["properties"]["states"]["required"]

    def test_the_fallback_status_is_derived_from_the_others_block(self):
        not_covered = validate_compact_phase1(wire(others="NNN"), TEXT, CACHE)
        assert not_covered["assessment"]["screening"]["V99"] == "NOT_APPLICABLE"
        quote = "Teks uji"
        support = [{"ref": "others." + name, "reason_en": "x", "reason_id": "y",
                    "quote": quote} for name in ("specific_conduct", "in_scope",
                                                 "not_covered")]
        fallback = validate_compact_phase1(wire(others="YYY", support=support), TEXT, CACHE)
        assert fallback["assessment"]["screening"]["V99"] == "POSSIBLE"

    def test_a_v99_answer_is_diagnosed_and_changes_no_classification(self):
        plain = validate_compact_phase1(wire(), TEXT, CACHE)
        diagnostics = []
        with_fallback = validate_compact_phase1(
            {**wire(), "states": {**states(), "V99": "YYYN"}}, TEXT, CACHE, diagnostics)
        assert with_fallback == plain
        assert "UNEXPECTED_KEY_IGNORED" in codes(diagnostics)

    def test_every_named_type_keeps_its_screening_status(self):
        support = [{"ref": "V08." + q, "reason_en": "x", "reason_id": "y",
                    "quote": "Teks uji"} for q in ("VS01", "VS02", "VS03")]
        named = {**states(), "V08": "YYYN"}
        plain = validate_compact_phase1(wire(states_value=named, support=support), TEXT, CACHE)
        with_fallback = validate_compact_phase1(
            wire(states_value={**named, "V99": "NNNN"}, support=support), TEXT, CACHE)
        assert with_fallback["assessment"]["screening"] == plain["assessment"]["screening"]
        assert plain["assessment"]["screening"]["V08"] == "POSSIBLE"
        assert set(plain["assessment"]["screening"]) == set(NAMED) | {"V99"}


class TestPaidCeiling:
    """Task 4: thirty requested is thirty, not sixty capped at thirty."""

    def test_thirty_is_thirty_and_not_capped(self, monkeypatch):
        monkeypatch.setenv("BAWASLU_AI_TEST_SET_DAILY_RUN_LIMIT", "30")
        limits = testset.limits()
        assert limits["daily_runs"] == 30
        assert limits["daily_runs_requested"] == 30
        assert limits["daily_runs_capped"] is False

    def test_a_higher_stored_value_is_still_capped_and_named(self, monkeypatch):
        monkeypatch.setenv("BAWASLU_AI_TEST_SET_DAILY_RUN_LIMIT", "60")
        limits = testset.limits()
        assert limits["daily_runs"] == 30 and limits["daily_runs_capped"] is True

    def test_the_lifetime_call_ceiling_is_retained(self, monkeypatch):
        monkeypatch.delenv("BAWASLU_AI_TEST_SET_TOTAL_CALL_LIMIT", raising=False)
        assert testset.limits()["total_calls"] == 60


class TestCanaryPlan:
    """Task 5: the canary is prepared, and sends nothing without authorisation."""

    def test_the_plan_sends_nothing_and_names_one_request(self, monkeypatch):
        monkeypatch.setenv("BAWASLU_LAYER1_COMPACT_CONTRACT", "1")
        monkeypatch.setenv("BAWASLU_LAYER1_STRICT_SCHEMA", "1")
        monkeypatch.setattr(layer1, "COMPACT", True)
        monkeypatch.setattr(layer1, "CONTRACT", "LAYER1_20261223_COMPACT_2")
        monkeypatch.setattr(layer1, "PROMPT_VERSION", "LAYER1_PROMPT_20261223_5")
        monkeypatch.setattr(httpx, "Client", _Client)
        _Client.calls = []
        module = canary_module()
        assert module.main([]) == 0
        assert _Client.calls == []
        plan = module._prepare("V3-01")["plan"]
        assert plan["contract"] == "LAYER1_20261223_COMPACT_2"
        assert plan["prompt_version"] == "LAYER1_PROMPT_20261223_5"
        assert plan["schema_mode"] == "STRICT_JSON_SCHEMA"
        assert plan["strict_schema_problems"] == []
        assert plan["max_provider_requests"] == 1
        assert plan["fallback"] is False and plan["retries"] is False
        assert plan["phase2_enabled"] is False
        assert plan["states_required"] == 36

    def test_the_canary_refuses_to_prepare_in_object_mode(self, monkeypatch):
        monkeypatch.setenv("BAWASLU_LAYER1_STRICT_SCHEMA", "1")
        monkeypatch.setattr(layer1, "COMPACT", False)
        module = canary_module()
        with pytest.raises(SystemExit):
            module._prepare("V3-01")

    def test_an_authorized_run_records_what_was_actually_sent(self, provider, monkeypatch):
        monkeypatch.setenv("BAWASLU_LAYER1_STRICT_SCHEMA", "1")
        monkeypatch.setenv("BAWASLU_LAYER1_COMPACT_CONTRACT", "1")
        module = canary_module()
        # The reservation, ceilings and durable usage are exercised against the real
        # database; here the question is only what the single request carried.
        monkeypatch.setattr(module, "_reserve", lambda db, prepared: {
            "model": "model", "caps": {}, "daily_rounds_before": 0,
            "lifetime_calls_before": 0, "started_at": datetime.utcnow()})
        monkeypatch.setattr(module, "_log_durable",
                            lambda record, reserved: {"file": "not-written"})
        monkeypatch.setattr(testset, "_total_calls_used", lambda db: 0)
        monkeypatch.setattr(testset, "_used_today", lambda db: 0)
        record = module._run(module._prepare("V3-01"), None)
        assert record["schema_mode"] == "STRICT_JSON_SCHEMA"
        assert record["provider_status"] == 200
        assert record["ok"] is True
        assert record["phase2_execution_allowed"] is False
        assert "comparison" in record and "diagnostics" in record
        assert len(provider.calls) == 1
        assert provider.calls[0]["response_format"]["json_schema"]["strict"] is True
