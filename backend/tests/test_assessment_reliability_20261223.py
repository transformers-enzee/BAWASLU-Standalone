"""Offline reliability suite for the Phase 1 engine. No provider call, no paid request.

Every paid round so far surfaced a different technical failure, so the categories are
pinned here once, as synthetic malformed answers plus the recorded V3 round 1 responses:

* missing and unexpected keys (including the registry's fallback category, V99)
* invalid status formatting
* truncated output
* unsupported evidence
* unsupported incident dates and locations
* an opinion classified as an allegation
* non-electoral content producing electoral context

Each case keeps the model's own claim (raw) and the validated record apart, so a
validator correction is never counted as model quality. Cases the deterministic layer
cannot decide - an opinion answered as an allegation - are pinned as what they are: the
record keeps the claim and the comparison against a human expectation flags it.
"""
import json
from pathlib import Path

import httpx
import pytest

from app import ai_test_set_v1 as testset
from app import assessment_layer1_20261209 as layer1
from app.assessment_contextual_phase1_20261207 import validate_contextual_phase1
from app.assessment_layer1_compact_20261223 import (
    COMPACT_CONTRACT, expand, strict_wire_schema, validate_compact_phase1, wire_schema,
)
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import NAMED
from app.assessment_registry_cache_20261207 import DraftRegistryCache

CRITERIA = ER + BR
CACHE = DraftRegistryCache()
APP_DIR = Path(__file__).resolve().parents[1] / "app"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ai_test_set_v3_recorded_round1.json"
TEXT = "Teks uji untuk kontrak penilaian."


def states(**overrides):
    return {**{k: "N" for k in CRITERIA}, **{k: "NNNN" for k in NAMED}, **overrides}


def empty_context():
    return {"locations": [], "activities": [], "incident_date": None, "event_anchor": None,
            "summary_en": "Synthetic post.", "summary_id": "Pos sintetis.", "clues": []}


def wire(states_value=None, support=None, context=None, **extra):
    packet = {"contract": COMPACT_CONTRACT,
              "states": states_value or states(),
              "others": "NNN", "support": support or [],
              "context": context if context is not None else empty_context()}
    packet.update(extra)
    return packet


def sender(payload, finish_reason="stop", calls=None):
    def send(messages):
        if calls is not None:
            calls.append(messages)
        return {"choices": [{"message": {"content": json.dumps(payload)},
                             "finish_reason": finish_reason}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
    return send


def codes(diagnostics):
    return [d["code"] for d in diagnostics or []]


class TestMissingAndUnexpectedKeys:
    """A key problem is named, never filled and never silently accepted."""

    def test_a_missing_code_is_named_and_never_filled(self):
        packet = wire()
        del packet["states"]["V12"]
        with pytest.raises(ValueError) as exc:
            expand(packet)
        assert "missing V12" in str(exc.value)
        assert "V12" not in packet["states"]

    def test_an_unknown_code_is_named_with_its_value(self):
        packet = wire()
        packet["states"]["V25"] = "NNNN"
        with pytest.raises(ValueError) as exc:
            expand(packet)
        assert 'unexpected V25="NNNN"' in str(exc.value)

    def test_an_extra_top_level_key_is_rejected(self):
        with pytest.raises(ValueError) as exc:
            expand(wire(confidence="high"))
        assert 'unexpected confidence="high"' in str(exc.value)

    def test_the_fallback_category_is_ignored_instead_of_costing_the_post(self):
        """V99 is answered by ``others``; a stale entry is named, never read."""
        diagnostics = []
        packet = wire()
        packet["states"]["V99"] = "YYYN"
        expanded = expand(packet, diagnostics)
        assert "V99" not in expanded["assessment"]["named_screening"]
        assert expanded["assessment"]["named_screening"]["V01"]["VS01"]["state"] == "NO"
        entry = next(d for d in diagnostics if d["code"] == "UNEXPECTED_KEY_IGNORED")
        assert entry["path"] == "states.V99" and entry["value"] == '"YYYN"'

    def test_the_fallback_entry_cannot_change_the_accepted_answer(self):
        plain = validate_compact_phase1(wire(), TEXT, CACHE)
        with_fallback = validate_compact_phase1(
            {**wire(), "states": {**states(), "V99": "YYYY"}}, TEXT, CACHE)
        assert with_fallback["assessment"] == plain["assessment"]
        assert with_fallback["context"] == plain["context"]

    def test_the_recorded_v99_answer_now_validates(self):
        """The V3-01 shape that lost a post: every code plus V99."""
        packet = wire(states_value={**states(), "V99": "NNNN"})
        result = validate_compact_phase1(packet, TEXT, CACHE)
        assert result["assessment"]["relevance"]["relevance"] == "IRRELEVANT"


class TestStatusFormatting:
    """Harmless formatting is normalised and recorded; anything else is rejected."""

    @pytest.mark.parametrize("value", ["y y y n", "YYY N", "Y\tY\nY N", " yyy n "])
    def test_whitespace_and_case_carry_no_meaning(self, value):
        diagnostics = []
        expanded = expand(wire(states_value=states(V22=value)), diagnostics)
        answers = expanded["assessment"]["named_screening"]["V22"]
        assert [answers[q]["state"] for q in ("VS01", "VS02", "VS03", "VS04")] == \
            ["YES", "YES", "YES", "NO"]
        assert "LETTERS_NORMALISED" in codes(diagnostics)

    def test_a_criterion_letter_is_normalised_the_same_way(self):
        diagnostics = []
        expanded = expand(wire(states_value={**states(), ER[0]: " y "}), diagnostics)
        assert expanded["assessment"]["relevance"][ER[0]]["state"] == "YES"
        assert "LETTERS_NORMALISED" in codes(diagnostics)

    @pytest.mark.parametrize("value", ["YES", "Y", "YYY", "YYYNN", "YYYX", "Y,Y,Y,N", 1])
    def test_a_word_short_or_unknown_pattern_is_still_rejected(self, value):
        with pytest.raises(ValueError) as exc:
            expand(wire(states_value=states(V22=value)))
        assert str(exc.value).startswith("states.V22: expected 4 letter(s)")

    def test_an_unparseable_status_is_rejected_not_read_as_no(self):
        with pytest.raises(ValueError):
            expand(wire(states_value=states(V22=None)))


class TestTruncatedOutput:
    """A cut answer is a technical failure: it is not parsed and not re-asked."""

    def test_a_length_finish_reason_is_a_technical_failure(self, monkeypatch):
        monkeypatch.setattr(layer1, "COMPACT", True)
        calls = []
        out = layer1.run_layer1(TEXT, sender(wire(), finish_reason="length", calls=calls),
                                max_attempts=2)
        assert out["ok"] is False and out["error"] == "TRUNCATED_OUTPUT"
        assert out["attempts"] == 1 and len(calls) == 1

    def test_a_fenced_answer_is_parsed_and_the_wrapper_is_recorded(self, monkeypatch):
        monkeypatch.setattr(layer1, "COMPACT", True)

        def send(messages):
            return {"choices": [{"message": {"content": "```json\n" + json.dumps(wire())
                                             + "\n```"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1}}

        out = layer1.run_layer1(TEXT, send, max_attempts=1)
        assert out["ok"] is True
        assert "JSON_WRAPPER_STRIPPED" in codes(out["diagnostics"])

    def test_a_preamble_is_removed_and_nothing_else_is_repaired(self, monkeypatch):
        monkeypatch.setattr(layer1, "COMPACT", True)

        def send(messages):
            return {"choices": [{"message": {
                "content": "Here is the answer:\n" + json.dumps(wire())},
                "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1}}

        assert layer1.run_layer1(TEXT, send, max_attempts=1)["ok"] is True

    def test_a_truncated_object_is_not_answered_as_success(self, monkeypatch):
        monkeypatch.setattr(layer1, "COMPACT", True)

        def send(messages):
            return {"choices": [{"message": {"content": '{"contract": "x", "states": {'},
                                 "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1}}

        out = layer1.run_layer1(TEXT, send, max_attempts=1)
        assert out["ok"] is False


class TestUnsupportedEvidence:
    """A quote the post does not contain never supports an answer."""

    def test_a_yes_with_an_invented_quote_becomes_undetermined(self):
        packet = wire(states_value=states(V08="YNNN"),
                      support=[{"ref": "V08.VS01", "reason_en": "x", "reason_id": "y",
                                "quote": "kalimat yang tidak ada di unggahan"}])
        diagnostics = []
        raw = expand(packet)
        validate_contextual_phase1(raw, TEXT, CACHE, tolerant=True, diagnostics=diagnostics)
        answer = raw["assessment"]["named_screening"]["V08"]["VS01"]
        assert answer["state"] == "UNDETERMINED" and answer["quote"] is None
        assert "YES_DOWNGRADED_TO_UNDETERMINED" in codes(diagnostics)

    def test_a_real_quote_is_kept_and_marks_the_evidence_supported(self):
        packet = wire(states_value=states(V08="YNNN"),
                      support=[{"ref": "V08.VS01", "reason_en": "x", "reason_id": "y",
                                "quote": "Teks uji"}])
        result = validate_compact_phase1(packet, TEXT, CACHE)
        assert result["assessment"]["screening_evidence"]["V08"] == "Teks uji"

    def test_a_context_quote_outside_the_post_is_dropped(self):
        context = {**empty_context(),
                   "activities": [{"mention": "rapat", "quote": "rapat rapat rapat",
                                   "activity_type": "MEETING",
                                   "activity_quote": "rapat rapat rapat"}]}
        diagnostics = []
        result = validate_compact_phase1(wire(context=context), TEXT, CACHE, diagnostics)
        assert result["context"]["activities"] == []
        assert "CONTEXT_ENTRY_REJECTED" in codes(diagnostics)


class TestUnsupportedDateAndLocation:
    """A date or a place must be a literal source span, and a place must have a role."""

    def test_an_impossible_date_is_dropped(self):
        text = "Rapat digelar 31 Februari 2026 di Jakarta."
        context = {**empty_context(),
                   "incident_date": {"value": "31 Februari 2026",
                                     "quote": "31 Februari 2026"}}
        result = validate_compact_phase1(wire(context=context), text, CACHE)
        assert result["context"]["incident_date"] is None

    def test_a_location_that_is_not_in_the_post_is_dropped(self):
        context = {**empty_context(),
                   "locations": [{"mention": "Bandung", "quote": "Bandung",
                                  "role": "INCIDENT", "province": ""}]}
        result = validate_compact_phase1(wire(context=context), TEXT, CACHE)
        assert result["context"]["locations"] == []

    def test_a_non_incident_role_never_establishes_incident_geography(self):
        text = "Laporan dari Jakarta tentang pemilu."
        context = {**empty_context(),
                   "locations": [{"mention": "Jakarta", "quote": "Jakarta",
                                  "role": "PUBLISHER", "province": ""}]}
        packet = wire(states_value={**states(), ER[0]: "Y"},
                      support=[{"ref": ER[0], "reason_en": "x", "reason_id": "y",
                                "quote": "pemilu"}], context=context)
        result = validate_compact_phase1(packet, text, CACHE)
        assert result["context"]["incident_geography"] is None
        assert [row["role"] for row in result["context"]["locations"]] == ["PUBLISHER"]

    def test_a_quoted_date_without_an_indicated_conduct_is_a_reference(self):
        """The distinction the V3-05 post needed: an event reference is not an incident."""
        text = "Rapat tahunan bank sentral membahas inflasi 2026."
        context = {**empty_context(),
                   "event_anchor": {"value": "Rapat tahunan bank sentral",
                                    "quote": "Rapat tahunan bank sentral"}}
        packet = wire(states_value={**states(), ER[0]: "Y"},
                      support=[{"ref": ER[0], "reason_en": "x", "reason_id": "y",
                                "quote": "inflasi"}], context=context)
        diagnostics = []
        result = validate_compact_phase1(packet, text, CACHE, diagnostics)
        assert result["context"]["event_anchor"] is not None
        assert "INCIDENT_REFERENCE_WITHOUT_CONDUCT" in codes(diagnostics)


class TestOpinionAsAllegation:
    """The model's own error: the deterministic layer records it, it cannot overrule it."""

    TEXT = "Menurut saya penyelenggara pemilu tidak becus mengurus logistik."

    def packet(self):
        quote = "penyelenggara pemilu tidak becus"
        return wire(states_value=states(V05="YYYN"),
                    support=[{"ref": "V05.VS01", "reason_en": "x", "reason_id": "y",
                              "quote": quote},
                             {"ref": "V05.VS02", "reason_en": "x", "reason_id": "y",
                              "quote": quote},
                             {"ref": "V05.VS03", "reason_en": "x", "reason_id": "y",
                              "quote": quote}])

    def test_the_claim_is_kept_and_named_as_a_possible_type(self):
        result = validate_compact_phase1(self.packet(), self.TEXT, CACHE)
        assert result["assessment"]["possible_types"] == ["V05"]
        assert result["assessment"]["screening_evidence"]["V05"] in self.TEXT

    def test_the_raw_and_validated_views_agree_that_it_is_a_reasoning_error(self):
        packet = self.packet()
        raw = testset._actual(testset._raw_payload(packet, self.TEXT), self.TEXT,
                              guarded=False)
        validated = testset._actual(validate_compact_phase1(packet, self.TEXT, CACHE),
                                    self.TEXT)
        assert raw["violation"] == validated["violation"] == "POSSIBLE"
        assert raw["evidence"] == validated["evidence"] == "SUPPORTED"


class TestNonElectoralContent:
    """An ordinary economic event must not become an electoral incident."""

    TEXT = "Bank Indonesia (Pertemuan Tahunan BI 2026) melihat ketidakpastian global."

    def packet(self):
        context = {**empty_context(),
                   "locations": [{"mention": "Indonesia", "quote": "Indonesia",
                                  "role": "MENTION_ONLY", "province": ""}],
                   "event_anchor": {"value": "Pertemuan Tahunan BI 2026",
                                    "quote": "Pertemuan Tahunan BI 2026"}}
        return wire(context=context)

    def test_the_raw_view_keeps_the_claim_and_the_validated_view_rejects_it(self):
        packet = self.packet()
        raw = testset._actual(testset._raw_payload(packet, self.TEXT), self.TEXT,
                              guarded=False)
        validated = testset._actual(validate_compact_phase1(packet, self.TEXT, CACHE),
                                    self.TEXT)
        assert raw["incident"] == "ASSERTED" and raw["geography"] == "REPORTED"
        assert validated["incident"] == "NOT_ASSERTED" and validated["geography"] == "NONE"
        assert {item["field"] for item in validated["unsupported_context"]} == \
            {"event_anchor", "locations"}

    def test_the_recorded_round_still_replays_the_same_way(self):
        recorded = json.loads(FIXTURE.read_text(encoding="utf-8"))
        dataset = json.loads((APP_DIR / "ai_test_set_v3_dataset.json").read_text(encoding="utf-8"))
        text = next(t["snapshot"]["text_content"] for t in dataset["tests"]
                    if t["key"] == "V3-05")
        actual = testset._actual(recorded["posts"]["V3-05"], text)
        assert actual["incident"] == "NOT_ASSERTED"


class TestPromptAndSchemaAgree:
    """The prompt must not offer a code the schema does not ask for."""

    def test_the_prompt_no_longer_lists_the_fallback_category(self):
        messages = layer1.build_messages(TEXT)
        assert "V99" not in messages[1]["content"]
        assert "V24" in messages[1]["content"]

    def test_the_schema_states_block_matches_the_prompt_list(self):
        properties = wire_schema()["properties"]["states"]["properties"]
        assert list(properties) == list(CRITERIA + NAMED)
        assert "V99" not in properties

    def test_the_prompt_version_records_the_change(self):
        assert layer1.identifiers(compact=True)[1] == "LAYER1_PROMPT_20261223_5"

    def test_the_strict_schema_is_closed_and_complete(self):
        strict = strict_wire_schema()

        def walk(node, path=""):
            if isinstance(node, dict):
                if node.get("type") == "object":
                    assert node.get("additionalProperties") is False, path
                    assert sorted(node.get("required") or []) == sorted(node["properties"]), path
                assert "pattern" not in node, path
                for key, value in node.items():
                    walk(value, path + "/" + key)
            elif isinstance(node, list):
                for item in node:
                    walk(item, path)

        walk(strict)
        states_block = strict["properties"]["states"]
        assert len(states_block["required"]) == len(CRITERIA) + len(NAMED)
        assert "V99" not in states_block["required"]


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
    """Records every request body the sender would have sent."""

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


class TestStrictSchemaRequest:
    """Provider-enforced schema is a switch, and a refusal is reported, not worked around."""

    def test_object_mode_is_the_default(self, provider, monkeypatch):
        monkeypatch.delenv("BAWASLU_LAYER1_STRICT_SCHEMA", raising=False)
        layer1.layer_sender()(layer1.build_messages(TEXT))
        assert provider.calls[0]["response_format"] == {"type": "json_object"}

    def test_the_switch_asks_for_the_enforced_schema(self, provider, monkeypatch):
        monkeypatch.setenv("BAWASLU_LAYER1_STRICT_SCHEMA", "1")
        layer1.layer_sender()(layer1.build_messages(TEXT))
        format_ = provider.calls[0]["response_format"]
        assert format_["type"] == "json_schema"
        assert format_["json_schema"]["strict"] is True
        assert format_["json_schema"]["schema"] == strict_wire_schema()

    def test_a_provider_refusal_is_reported_and_never_switches_mode(
            self, provider, monkeypatch):
        """Strict mode does not degrade: the refusal is the answer, and it is not retried."""
        monkeypatch.setenv("BAWASLU_LAYER1_STRICT_SCHEMA", "1")
        provider.script = [_Response(status=400,
                                     text='{"error":{"message":"json_schema unsupported"}}')]
        with pytest.raises(layer1.ProviderRejection) as exc:
            layer1.layer_sender()(layer1.build_messages(TEXT))
        assert exc.value.status == 400
        assert "json_schema unsupported" in exc.value.body
        assert len(provider.calls) == 1
        assert provider.calls[0]["response_format"]["type"] == "json_schema"


class TestPaidCeiling:
    """A deployment value may lower the paid ceiling; it can never raise it."""

    @pytest.mark.parametrize("configured,effective,capped", [
        ("20", 20, False), ("30", 30, False), ("2", 2, False), ("0", 0, False),
        ("999", 30, True), ("nonsense", 0, False)])
    def test_the_ceiling_is_thirty(self, monkeypatch, configured, effective, capped):
        monkeypatch.setenv("BAWASLU_AI_TEST_SET_DAILY_RUN_LIMIT", configured)
        limits = testset.limits()
        assert limits["daily_runs"] == effective
        assert limits["daily_runs_capped"] is capped

    def test_the_default_stays_conservative(self, monkeypatch):
        monkeypatch.delenv("BAWASLU_AI_TEST_SET_DAILY_RUN_LIMIT", raising=False)
        assert testset.limits()["daily_runs"] == 3

    def test_the_lifetime_call_ceiling_is_retained(self, monkeypatch):
        monkeypatch.delenv("BAWASLU_AI_TEST_SET_TOTAL_CALL_LIMIT", raising=False)
        assert testset.limits()["total_calls"] == 60
