"""Offline checks for C3 execution integration. No provider, database or network IO.

These tests exercise the C3 request assembly, schema, validator, canonical expansion,
geographic resolution, date attribution, unsupported-field handling, reporting
compatibility and persistence with recorded posts and synthetic C3 answers. They are
integration checks, not independent evidence of model accuracy: the answers are fixtures,
so a pass says the wiring is correct, never that the model extracts geography well.
"""
import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import ai_test_set_v1 as testset
from app import assessment_context_c3_20261225 as c3
from app import assessment_layer1_20261209 as layer1
from app import assessment_layer1_c3_20261225 as c3l
from app import benchmark_private_20261229 as benchmark
from app import geography_resolution_20261225 as geo
from app.assessment_layer1_compact_20261223 import CRITERIA, NAMED, validate_strict_schema
from app.assessment_registry_cache_20261207 import DraftRegistryCache
from app.db import Base
from app.models import AITestSetRun

BACKEND = Path(__file__).resolve().parents[1]
FIXTURE = BACKEND / "tests" / "fixtures" / "v4_01_c3_answer_20261225.json"
# The tracked V4 file is a public manifest: keys, groups and fingerprints only. The V4-01 post
# text and its proposal live in the restricted private benchmark store, and there is no public
# copy to fall back to, so a checkout without the store skips the module.
try:
    V4_DATASET = benchmark.load_dataset("BAWASLU_AI_TEST_SET_V4")
except benchmark.PrivateBenchmarkUnavailable as exc:  # pragma: no cover - environment
    pytest.skip("private benchmark store unavailable: %s" % exc, allow_module_level=True)


def v4_01_source():
    return next(t for t in V4_DATASET["tests"]
                if t["key"] == "V4-01")["snapshot"]["text_content"]


def v4_01_answer():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def answer(context, relevant=True, quote=""):
    states = {code: "N" for code in CRITERIA}
    states.update({code: "NNNN" for code in NAMED})
    support = []
    if relevant:
        states["ER01"] = "Y"
        support.append({"ref": "ER01", "reason_en": "Electoral supervision",
                        "reason_id": "Pengawasan pemilu", "quote": quote})
    return {"contract": c3.WIRE_CONTRACT, "states": states, "others": "NNN",
            "support": support, "context": context}


def context_of(locations, dates=None, anchor=None, summary="A post."):
    return {"locations": locations, "activities": [], "dates": dates or [],
            "event_anchor": anchor, "summary_en": summary, "summary_id": "Ringkasan.",
            "clues": []}


def place(mention, quote, role, province=""):
    return {"mention": mention, "quote": quote, "role": role, "province": province}


def fake_send(payload):
    """A provider stand-in that returns one recorded wire answer."""
    body = json.dumps(payload)

    def send(messages):
        send.last_status = 200
        return {"usage": {"prompt_tokens": 800, "completion_tokens": 300},
                "choices": [{"message": {"content": body}}]}

    send.last_status = None
    return send


# --- loaded identifiers and schema ---------------------------------------------------

def test_the_loaded_execution_pair_is_c3():
    report = c3l.preflight()
    assert report["problems"] == []
    assert report["loaded"]["contract"] == "LAYER1_20261225_COMPACT_4"
    assert report["loaded"]["prompt_version"] == "LAYER1_PROMPT_20261225_7"
    assert report["loaded"]["wire_contract"] == "PHASE1_CONTEXT_20261225_C3"
    assert report["loaded"]["resolver"] == "BAWASLU_GEO_RESOLVER_20261225_1"
    assert report["loaded"]["schema_contract"] == ["PHASE1_CONTEXT_20261225_C3"]
    assert report["loaded"]["prompt_contract_line"] is True
    assert report["loaded"]["prompt_has_role_note"] is True
    assert report["loaded"]["prompt_has_date_note"] is True
    assert report["loaded"]["prompt_has_province_note"] is True


def test_the_strict_schema_is_provider_valid_and_carries_the_six_roles():
    strict = c3l.strict_layer1_schema()
    assert validate_strict_schema(strict) == []
    assert strict["properties"]["contract"]["enum"] == ["PHASE1_CONTEXT_20261225_C3"]
    properties = strict["properties"]["context"]["properties"]
    assert "incident_date" not in properties
    assert properties["locations"]["items"]["properties"]["role"]["enum"] == sorted(c3.ROLE_ORDER)
    assert "dates" in properties and "dates" in strict["properties"]["context"]["required"]


def test_build_messages_assembles_the_c3_request():
    messages = c3l.build_messages("Contoh pos elektoral.")
    assert messages[0]["role"] == "system" and messages[1]["role"] == "user"
    assert c3l.C3_SYSTEM_MARKER in messages[0]["content"]
    assert "incident_date or event_anchor" not in messages[0]["content"]
    user = messages[1]["content"]
    assert "contract: PHASE1_CONTEXT_20261225_C3" in user
    assert c3.ROLE_NOTE.splitlines()[0] in user
    assert c3.DATE_NOTE.splitlines()[0] in user
    assert c3.PROVINCE_NOTE.splitlines()[0] in user
    assert "PHASE1_CONTEXT_20261225_C3" in user and "PHASE1_CONTEXT_20261223_C2" not in user


def test_the_c1_and_c2_identifiers_are_untouched():
    """C3 is a separate module; the shared layer still names C1 and C2 exactly as before."""
    assert layer1.identifiers(True, True) == ("LAYER1_20261223_COMPACT_3",
                                              "LAYER1_PROMPT_20261223_6")
    assert layer1.identifiers(True, False) == ("LAYER1_20261223_COMPACT_2",
                                               "LAYER1_PROMPT_20261223_5")
    assert layer1.identifiers(False, False) == ("LAYER1_20261209_DRAFT_1",
                                                "LAYER1_PROMPT_20261223_2")


# --- canonical expansion, geography and dates ----------------------------------------

def test_a_c3_answer_becomes_the_canonical_record():
    out = c3l.run(v4_01_source(), fake_send(v4_01_answer()), max_attempts=1)
    assert out["ok"] is True
    assert out["contract"] == "LAYER1_20261225_COMPACT_4"
    assert out["prompt_version"] == "LAYER1_PROMPT_20261225_7"
    result = out["result"]
    assert result["contract"] == "PHASE1_CONTEXT_20261225_C3"
    assert result["status"] == "DRAFT_OFFLINE_ONLY" and result["active"] is False
    assert result["phase2_plan"] is None and result["phase2_enabled"] is False
    context = result["context"]
    assert "geography" in context and "dates" in context and "incident_dates" in context
    assert result["registry_version"] and result["registry_digest"]


def test_registry_derives_province_and_keeps_an_unresolved_place_separate():
    source = "Kota Surakarta dan Kota Denpasar disebut, juga Nagari Pauh Kambar."
    context = context_of([
        place("Kota Surakarta", "Kota Surakarta", "AFFECTED_LOCATION"),
        place("Kota Denpasar", "Kota Denpasar", "ACTIVITY_LOCATION"),
        place("Nagari Pauh Kambar", "Nagari Pauh Kambar", "MENTION_ONLY"),
    ])
    result = c3l.run(source, fake_send(answer(context, quote="Kota")), max_attempts=1)
    geography = result["result"]["context"]["geography"]
    assert {row["province_code"] for row in geography["provinces"]} == {"33", "51"}
    surakarta = next(row for row in geography["locations"]
                     if row["mention"] == "Kota Surakarta")
    assert surakarta["basis"] == geo.REGISTRY_DERIVED
    assert surakarta["regency_city_code"] == "33.72"
    assert geography["affected_provinces"] == ["33"]
    assert geography["activity_provinces"] == ["51"]
    # The unresolved village does not remove the provinces the post does support.
    assert "Nagari Pauh Kambar" in geography["unknown_locations"]


def test_contextual_geography_never_becomes_incident_geography():
    source = "Saran perbaikan untuk TPS 05 di Kota Surakarta disampaikan Selasa."
    context = context_of([
        place("Kota Surakarta", "Kota Surakarta", "AFFECTED_LOCATION"),
        place("Kota Surakarta", "Kota Surakarta", "MENTION_ONLY"),
    ])
    out = c3l.run(source, fake_send(answer(context, quote="Saran")), max_attempts=1)
    geography = out["result"]["context"]["geography"]
    assert geography["event_provinces"] == []
    assert geography["affected_provinces"] == ["33"]
    assert out["layer"]["location"] is None


def test_an_incident_location_sets_the_reconciliation_location():
    source = "Peristiwa itu terjadi di Kota Surakarta pada 1 Maret 2026."
    context = context_of(
        [place("Kota Surakarta", "Kota Surakarta", "INCIDENT_LOCATION")],
        dates=[{"value": "1 Maret 2026", "quote": "pada 1 Maret 2026", "kind": "INCIDENT_DATE"}])
    out = c3l.run(source, fake_send(answer(context, quote="Peristiwa")), max_attempts=1)
    assert out["result"]["context"]["geography"]["event_provinces"] == ["33"]
    assert out["layer"]["location"] == {"province_code": "33", "regency_code": "33.72"}


def test_a_press_conference_date_is_an_event_date_never_an_incident_date():
    """V4-01: the administrative activity is dated, the alleged action is not."""
    out = c3l.run(v4_01_source(), fake_send(v4_01_answer()), max_attempts=1)
    context = out["result"]["context"]
    assert [(row["kind"], row["iso"]) for row in context["dates"]] == [
        ("EVENT_DATE", "2024-02-20")]
    assert context["incident_dates"] == []
    assert context["event_anchor"]["value"].startswith("potensi untuk di lakukan")


def test_an_incident_date_is_kept_when_the_post_dates_the_incident():
    source = "Dugaan pelanggaran terjadi pada 1 Maret 2026 di Kota Surakarta."
    context = context_of(
        [place("Kota Surakarta", "Kota Surakarta", "INCIDENT_LOCATION")],
        dates=[{"value": "1 Maret 2026", "quote": "pada 1 Maret 2026", "kind": "INCIDENT_DATE"}])
    out = c3l.run(source, fake_send(answer(context, quote="Dugaan")), max_attempts=1)
    assert [row["iso"] for row in out["result"]["context"]["incident_dates"]] == ["2026-03-01"]


def test_unsupported_fields_are_dropped_with_their_reason():
    source = "Bawaslu Kota Surakarta menggelar rapat pada 3 Maret 2026."
    context = context_of(
        [place("Kota Surakarta", "Kota Surakarta", "ACTIVITY_LOCATION"),
         {"mention": "Kota Surakarta", "quote": "Kota Surakarta", "role": "ACTIVITY_LOCATION",
          "province": "", "confidence": "high"}],
        dates=[{"value": "3 Maret 2026", "quote": "rapat pada 3 Maret 2026", "kind": "EVENT_DATE"},
               {"value": "3 Maret 2026", "quote": "tidak ada di sumber", "kind": "EVENT_DATE"}])
    out = c3l.run(source, fake_send(answer(context, quote="Bawaslu")), max_attempts=1)
    assert out["ok"] is True
    context_out = out["result"]["context"]
    assert len(context_out["locations"]) == 1
    assert len(context_out["dates"]) == 1
    codes = {item.get("code") for item in out["diagnostics"]}
    assert "C3_LOCATION_REJECTED" in codes
    assert "C3_DATE_REJECTED" in codes


# --- reporting, cache isolation and persistence --------------------------------------

def test_the_c3_result_reports_through_the_existing_comparison():
    case = next(t for t in V4_DATASET["tests"] if t["key"] == "V4-01")
    out = c3l.run(v4_01_source(), fake_send(v4_01_answer()), max_attempts=1)
    comparison = testset.compare(case, case["proposed_expected"], out["result"])
    status = {row["dimension"]: row["status"] for row in comparison["dimensions"]}
    assert status["relevance"] == "MATCH" and status["incident"] == "MATCH"
    raw = testset._raw_comparison(case, case["proposed_expected"], out["raw"], v4_01_source())
    assert raw["status"] == "COMPARED"
    assert "event_anchor" in raw["context_claims"]
    extraction = testset._extraction_comparison(case, out["result"], out["raw"])
    assert set(extraction) == {"accepted", "raw"}


def test_cache_key_isolates_c1_c2_and_c3(monkeypatch):
    dataset = testset.load_dataset("BAWASLU_AI_TEST_SET_V4")
    test = next(t for t in dataset["tests"] if t["key"] == "V4-01")
    monkeypatch.delenv("BAWASLU_LAYER1_CONTEXT_CONTRACT", raising=False)
    key_c1 = testset._cache_key(test, "model-x", "LAYER1_20261223_COMPACT_2",
                                "LAYER1_PROMPT_20261223_5")
    key_c2 = testset._cache_key(test, "model-x", "LAYER1_20261223_COMPACT_3",
                                "LAYER1_PROMPT_20261223_6")
    assert testset._identifiers() == (testset.CONTRACT, testset.PROMPT_VERSION)
    monkeypatch.setenv("BAWASLU_LAYER1_CONTEXT_CONTRACT", "C3")
    assert testset._identifiers() == ("LAYER1_20261225_COMPACT_4", "LAYER1_PROMPT_20261225_7")
    key_c3 = testset._cache_key(test, "model-x")
    assert len({key_c1, key_c2, key_c3}) == 3


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = Session(engine)
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def admin(monkeypatch):
    monkeypatch.setattr(testset, "require_national_admin",
                        lambda db, user: {"role": "National Administrator"})
    monkeypatch.setenv("BAWASLU_AI_TEST_SET_ENABLED", "1")
    monkeypatch.setenv("BAWASLU_AI_TEST_SET_DAILY_RUN_LIMIT", "5")
    monkeypatch.setenv("BAWASLU_AI_TEST_SET_TOTAL_CALL_LIMIT", "20")

    class User:
        id = 1
        email = "developer@example.test"

    return User()


def test_a_c3_run_persists_its_identifiers_and_geography(db, admin, monkeypatch):
    monkeypatch.setenv("BAWASLU_LAYER1_CONTEXT_CONTRACT", "C3")
    testset.save_expectation(
        testset.ExpectationRequest(dataset_id="BAWASLU_AI_TEST_SET_V4", test_key="V4-01",
                                   expected={"relevance": ["RELEVANT"]}),
        user=admin, db=db)
    sender = fake_send(v4_01_answer())
    out = testset.run_test_set(
        db, admin,
        testset.RunRequest(dataset_id="BAWASLU_AI_TEST_SET_V4", confirm_ai_cost=True,
                           test_keys=["V4-01"]),
        send_factory=lambda: sender)
    assert out["contract"] == "LAYER1_20261225_COMPACT_4"
    assert out["prompt_version"] == "LAYER1_PROMPT_20261225_7"
    assert out["requests_used"] == 1 and out["status"] == "COMPLETED"
    run = db.query(AITestSetRun).one()
    assert run.contract == "LAYER1_20261225_COMPACT_4"
    assert run.prompt_version == "LAYER1_PROMPT_20261225_7"
    stored = json.loads(run.results_json)[0]
    assert stored["result"]["contract"] == "PHASE1_CONTEXT_20261225_C3"
    assert stored["result"]["context"]["geography"]["provinces"][0]["province_code"] == "13"
    assert stored["raw_answer"]["contract"] == "PHASE1_CONTEXT_20261225_C3"
    # The cache identity is the C3 pair, not the C1 pair the layer froze at import.
    dataset = testset.load_dataset("BAWASLU_AI_TEST_SET_V4")
    case = next(t for t in dataset["tests"] if t["key"] == "V4-01")
    assert stored["cache_key"] == testset._cache_key(
        case, run.model, "LAYER1_20261225_COMPACT_4", "LAYER1_PROMPT_20261225_7")
    assert stored["cache_key"] != testset._cache_key(
        case, run.model, "LAYER1_20261223_COMPACT_2", "LAYER1_PROMPT_20261223_5")
