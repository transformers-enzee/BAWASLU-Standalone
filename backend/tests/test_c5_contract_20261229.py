"""The C5 contract, its two adapters and its preflight. No provider, no post, no paid request."""
import copy
import json

import pytest

from app import assessment_c5_contract_20261229 as c5c
from app import assessment_context_c4_20261225 as c4
from app import assessment_layer1_c4_20261225 as c4_layer
from app import assessment_layer1_c5_20261229 as c5_layer
from app.assessment_layer1_compact_20261223 import validate_strict_schema
from app.assessment_methodology_20261207 import VIOLATIONS

POST = ("Calon Wali Kota Surabaya Budi Santoso diduga membagikan uang kepada warga di "
        "Kelurahan Rungkut pada 12 Desember 2026.")
CONFIDENCE = {"relevance": "HIGH", "geography": "HIGH", "screening": "MEDIUM",
              "actors": "MEDIUM"}


def c4_answer(post=POST):
    """A minimal C4 answer that the frozen validator accepts, for the adapter tests."""
    from app.assessment_methodology_20261207 import BR, ER
    from app.assessment_phase1_contract_20261207 import NAMED

    states = {code: "N" for code in ER + BR}
    states.update({"ER01": "Y", "ER04": "Y"})
    states.update({code: "NNNN" for code in NAMED})
    states["V08"] = "YYYN"
    return {"contract": c4.WIRE_CONTRACT, "states": states,
            "support": [
                {"ref": "ER01", "reason_en": "r", "reason_id": "r",
                 "quote": "Calon Wali Kota Surabaya Budi Santoso"},
                {"ref": "ER04", "reason_en": "r", "reason_id": "r",
                 "quote": "diduga membagikan uang kepada warga"},
                {"ref": "V08.VS01", "reason_en": "r", "reason_id": "r",
                 "quote": "Budi Santoso diduga membagikan uang kepada warga"},
                {"ref": "V08.VS02", "reason_en": "r", "reason_id": "r",
                 "quote": "Calon Wali Kota Surabaya"},
                {"ref": "V08.VS03", "reason_en": "r", "reason_id": "r",
                 "quote": "diduga membagikan uang"}],
            "others": "NNN",
            "context": {"locations": [], "activities": [], "dates": [],
                        "event_anchor": {"value": "diduga membagikan uang",
                                         "quote": "Budi Santoso diduga membagikan uang kepada warga",
                                         "anchor_class": "REPORTED_ALLEGED_CONDUCT",
                                         "reported_via": ""},
                        "anchor_status": "ANCHORED", "anchor_note": "reported allegation",
                        "summary_en": "A report of alleged money distribution.",
                        "summary_id": "Laporan dugaan pembagian uang.", "clues": []}}


def c5_answer(**overrides):
    payload = dict(c4_answer(), contract=c5c.CONTRACT,
                   actors=[{"mention": "Budi Santoso",
                            "quote": "Calon Wali Kota Surabaya Budi Santoso",
                            "identity_hint": "Calon Wali Kota Surabaya",
                            "relationship": "ALLEGATION_SUBJECT",
                            "event_ref": "diduga membagikan uang",
                            "confidence": "MEDIUM"}],
                   type_claims=[{"code": "V08", "claim_nature": "ALLEGATION",
                                 "quote": "Budi Santoso diduga membagikan uang kepada warga",
                                 "reported_act": "membagikan uang kepada warga",
                                 "event_ref": "diduga membagikan uang",
                                 "actors": ["Budi Santoso"]}],
                   confidence=dict(CONFIDENCE))
    payload.update(overrides)
    return payload


def test_the_contract_versions_are_named_and_supersede_c4():
    assert c5c.CONTRACT == "PHASE1_CONTEXT_20261229_C5"
    assert c5c.CONTRACT_VERSION == "C5_CONTRACT_20261229_3"
    assert c5c.PROMPT_VERSION == "LAYER1_PROMPT_20261229_12"
    assert c5c.SUPERSEDES == c4.WIRE_CONTRACT == "PHASE1_CONTEXT_20261225_C4"
    assert c5c.ADAPTER_VERSION == "C5_TO_C4_ADAPTER_20261229_3"
    assert c5c.C4_COMPATIBILITY_VERSION == "C4_TO_C5_COMPATIBILITY_20261229_1"


def test_the_frozen_c4_contract_and_prompt_are_untouched():
    assert c4.PROMPT_VERSION == "LAYER1_PROMPT_20261225_10"
    assert c4_layer.EXPECTED_PROMPT == "LAYER1_PROMPT_20261225_10"
    assert c4_layer.preflight()["problems"] == []
    # The C5 request adds blocks; it does not change one C4 field or note.
    c4_schema = c4.wire_schema()
    c5_schema = c5c.wire_schema()
    assert c5_schema["properties"]["states"] == c4_schema["properties"]["states"]
    assert c5_schema["properties"]["others"] == c4_schema["properties"]["others"]
    assert c5_schema["properties"]["support"] == c4_schema["properties"]["support"]
    assert c5_schema["properties"]["context"] == c4_schema["properties"]["context"]


def test_the_schema_is_c4_plus_three_closed_blocks():
    schema = c5c.wire_schema()
    assert set(schema["properties"]) - set(c4.wire_schema()["properties"]) == {
        "actors", "type_claims", "confidence"}
    assert schema["properties"]["contract"]["enum"] == [c5c.CONTRACT]
    actors = schema["properties"]["actors"]["items"]
    assert set(actors["properties"]) == set(c5c.ACTOR_KEYS)
    assert actors["additionalProperties"] is False
    claims = schema["properties"]["type_claims"]["items"]
    assert set(claims["properties"]) == set(c5c.TYPE_CLAIM_KEYS_V3)
    assert set(c5c.TYPE_CLAIM_KEYS_V3) - set(c5c.TYPE_CLAIM_KEYS) == {"taxonomy_gap"}
    assert claims["properties"]["code"]["enum"] == list(VIOLATIONS)
    assert claims["properties"]["claim_nature"]["enum"] == list(c5c.CLAIM_NATURES)
    assert set(schema["properties"]["confidence"]["properties"]) == set(c5c.CONFIDENCE_KEYS)
    assert c5c.additions()["actors"]["maxItems"] == c5c.MAX_ACTORS


def test_the_strict_schema_uses_only_supported_constructs():
    strict = c5c.strict_wire_schema()
    assert validate_strict_schema(strict) == []
    assert strict["properties"]["contract"]["enum"] == [c5c.CONTRACT]
    assert set(strict["required"]) == set(strict["properties"])


def test_validate_c5_accepts_a_supported_answer():
    blocks = c5c.validate_c5(c5_answer(), POST)
    assert blocks["actors"][0]["involvement"] == "SUBJECT_OF_ALLEGATION"
    assert blocks["type_claims"][0]["claim_nature"] == "ALLEGATION"
    assert blocks["confidence"] == CONFIDENCE


@pytest.mark.parametrize("mutate,reason", [
    (lambda a: a["actors"][0].update({"quote": "not in the post"}), "source excerpt"),
    (lambda a: a["actors"][0].update({"mention": "Siti Aminah"}), "own quote"),
    (lambda a: a["actors"][0].update({"relationship": "KINGMAKER"}), "relationship"),
    (lambda a: a["actors"][0].update({"confidence": "CERTAIN"}), "confidence"),
    (lambda a: a["actors"][0].pop("event_ref"), "exactly"),
    (lambda a: a["type_claims"][0].update({"code": "V77"}), "registry identity"),
    (lambda a: a["type_claims"][0].update({"quote": "not in the post"}), "source excerpt"),
    (lambda a: a["type_claims"][0].update({"claim_nature": "RUMOUR"}), "claim nature"),
    (lambda a: a["type_claims"][0].update({"reported_act": ""}), "non-empty"),
    (lambda a: a["confidence"].pop("actors"), "confidence needs exactly"),
])
def test_validate_c5_refuses_what_the_contract_does_not_support(mutate, reason):
    payload = copy.deepcopy(c5_answer())
    mutate(payload)
    with pytest.raises(ValueError) as exc:
        c5c.validate_c5(payload, POST)
    assert reason in str(exc.value)


def test_an_actor_count_and_claim_count_are_bounded():
    payload = c5_answer()
    payload["actors"] = payload["actors"] * (c5c.MAX_ACTORS + 1)
    with pytest.raises(ValueError):
        c5c.validate_c5(payload, POST)
    payload = c5_answer()
    payload["type_claims"] = payload["type_claims"] * (c5c.MAX_TYPE_CLAIMS + 1)
    with pytest.raises(ValueError):
        c5c.validate_c5(payload, POST)


def test_an_unknown_claim_mention_is_dropped_with_a_diagnostic():
    diagnostics = []
    payload = c5_answer()
    payload["type_claims"][0]["actors"] = ["Budi Santoso", "Someone Else"]
    blocks = c5c.validate_c5(payload, POST, diagnostics)
    assert blocks["type_claims"][0]["actors"] == ["Budi Santoso"]
    assert any(row["code"] == "C5_CLAIM_ACTOR_NOT_IN_BLOCK" for row in diagnostics)


def test_a_duplicate_actor_row_is_dropped_with_a_diagnostic():
    diagnostics = []
    payload = c5_answer()
    payload["actors"] = payload["actors"] * 2
    blocks = c5c.validate_c5(payload, POST, diagnostics)
    assert len(blocks["actors"]) == 1
    assert any(row["code"] == "C5_DUPLICATE_ACTOR" for row in diagnostics)


def test_to_c4_restores_the_frozen_contract_and_keeps_the_blocks_apart():
    adapted = c5c.to_c4(c5_answer(), POST)
    assert adapted["answer"]["contract"] == c4.WIRE_CONTRACT
    for key in c5c.C5_ONLY_KEYS:
        assert key not in adapted["answer"]
    assert adapted["c5"]["contract"] == c5c.CONTRACT
    assert adapted["c5"]["adapter_version"] == c5c.ADAPTER_VERSION
    assert adapted["c5"]["source_contract"] == c5c.CONTRACT
    # The frozen C4 validator accepts the adapted answer unchanged.
    result = c4.validate_phase1_c4(adapted["answer"], POST, None, [])
    assert result["contract"] == c4.WIRE_CONTRACT
    assert result["assessment"]["possible_types"] == ["V08"]


def test_from_c4_marks_the_c5_blocks_not_assessed():
    adapted = c5c.from_c4(c4_answer(), POST)
    assert adapted["answer"]["contract"] == c4.WIRE_CONTRACT
    blocks = adapted["c5"]
    assert blocks["compatibility_status"] == "NOT_ASSESSED_C4_COMPATIBILITY"
    assert blocks["adapter_version"] == c5c.C4_COMPATIBILITY_VERSION
    assert blocks["actors"] == [] and blocks["type_claims"] == []
    assert set(blocks["confidence"].values()) == {"NOT_APPLICABLE"}
    assert "no actor block" in blocks["compatibility_reason"]
    with pytest.raises(ValueError):
        c5c.from_c4(c5_answer(), POST)


def test_unregistered_mentions_are_reported_with_their_evidence():
    blocks = c5c.validate_c5(c5_answer(), POST)
    rows = c5c.unregistered_mentions(blocks)
    assert rows[0]["source"] == "MODEL_ACTOR_BLOCK_C5"
    assert rows[0]["event_ref"] == "diduga membagikan uang"
    assert rows[0]["quote"] in POST


def test_the_preflight_reports_no_mismatch():
    report = c5_layer.preflight()
    assert report["problems"] == []
    loaded = report["loaded"]
    assert loaded["schema_contract"] == [c5c.CONTRACT]
    assert loaded["strict_schema_contract"] == [c5c.CONTRACT]
    assert loaded["schema_blocks"] == ["actors", "confidence", "type_claims"]
    assert loaded["prompt_has_c4_anchor_note"] and loaded["prompt_has_actor_note"]
    assert loaded["system_prompt_is_c4_plus_c5"] is True
    assert loaded["supersedes_frozen_c4"] is True


def test_the_prompt_carries_the_c4_blocks_and_the_c5_instructions():
    messages = c5_layer.build_messages("probe post")
    assert [row["role"] for row in messages] == ["system", "user"]
    system, user = messages[0]["content"], messages[1]["content"]
    for marker in ("PUBLIC PEOPLE (actors)", "POTENTIAL VIOLATION CLAIMS (type_claims)",
                   "CONFIDENCE"):
        assert marker in system
    assert c4_layer.C4_SYSTEM_MARKER in system
    for marker in ("RELEVANCE CRITERIA", "VIOLATION TYPES", "RESPONSE SCHEMA"):
        assert marker in user
    assert ("contract: %s" % c5c.CONTRACT) in user
    assert json.loads(json.dumps(c5_layer.layer1_schema())) == c5c.wire_schema()


def test_a_request_is_bounded_and_refuses_an_oversized_post():
    from app.assessment_layer1_20261209 import MAX_POST_CHARS

    with pytest.raises(ValueError):
        c5_layer.build_messages("")
    with pytest.raises(ValueError):
        c5_layer.build_messages("x" * (MAX_POST_CHARS + 1))


def test_the_replay_sender_refuses_an_answer_that_is_not_c5():
    with pytest.raises(ValueError):
        c5_layer.replay_sender(c4_answer())
    send = c5_layer.replay_sender(c5_answer())
    messages = c5_layer.build_messages("probe post")
    assert send(messages)["choices"][0]["message"]["content"]
    with pytest.raises(ValueError):
        send([{"role": "system", "content": "something else"},
              {"role": "user", "content": "contract: PHASE1_CONTEXT_20261225_C4"}])
