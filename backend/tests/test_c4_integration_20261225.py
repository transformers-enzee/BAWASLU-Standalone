"""Offline integration checks for the C4 execution path. No provider, database or network IO.

These checks exercise the isolated C4 route end to end on recorded posts and hand-written
C4 answers: request assembly, the strict schema, the loaded-configuration guard, canonical
expansion, the event-anchor checks, geographic resolution, date attribution, persistence,
cache isolation and diagnostic reporting. They are wiring checks, not independent evidence
of model accuracy - every answer here is a fixture, so a pass says the path behaves as
specified and never that the model extracts events or geography well.
"""
import copy
import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import ai_test_set_c4_20261225 as route
from app import ai_test_set_v1 as testset
from app import ai_test_set_v5_20261225 as v5
from app import benchmark_private_20261229 as benchmark
from app import assessment_context_c3_20261225 as c3
from app import assessment_context_c4_20261225 as c4
from app import assessment_layer1_c3_20261225 as c3l
from app import assessment_layer1_c4_20261225 as c4l
from app.assessment_layer1_compact_20261223 import (
    CRITERIA, NAMED, validate_strict_schema, wire_schema as c1_wire_schema,
)
from app.db import Base
from app.models import AITestSetRun

BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND / "tests" / "fixtures" / "c4_event_anchor_regression_20261225.json"
# The tracked V5 file stays the record of what the repository publishes; a review round must
# never write to it.
V5_MANIFEST = BACKEND / "app" / "ai_test_set_v5_dataset.json"
# The tracked V5 file is a public manifest: keys, strata and fingerprints only. The post text
# and the recorded V5-079 answer live in the restricted private benchmark store, and there is
# no public copy to fall back to, so a checkout without the store skips the module.
try:
    DATASET = benchmark.load_dataset("BAWASLU_AI_TEST_SET_V5")
    V5_079_ANSWER = benchmark.artifact_json(
        "fixtures/v5_079_c4_offline_answer_20261225.json")
except benchmark.PrivateBenchmarkUnavailable as exc:  # pragma: no cover - environment
    pytest.skip("private benchmark store unavailable: %s" % exc, allow_module_level=True)


def load_cases():
    return json.loads(FIXTURES.read_text(encoding="utf-8"))["cases"]


CASES = load_cases()
BY_KEY = {case["key"]: case for case in CASES}


def dataset():
    """A fresh copy of the hydrated dataset, so a test may edit it without touching others."""
    return copy.deepcopy(DATASET)


def v5_079_post():
    return next(test for test in dataset()["tests"]
                if test["key"] == "V5-079")["snapshot"]["text_content"]


def v5_079_answer():
    """The recorded offline fixture answer, with the assessment states filled in."""
    body = copy.deepcopy(V5_079_ANSWER["answer"])
    states = {code: "N" for code in CRITERIA}
    states.update({code: "NNNN" for code in NAMED})
    states["ER01"] = "Y"
    body["states"] = states
    return body


def answer(context, post):
    """A minimal valid C4 wire answer around a context block."""
    states = {code: "N" for code in CRITERIA}
    states.update({code: "NNNN" for code in NAMED})
    states["ER01"] = "Y"
    return {"contract": c4.WIRE_CONTRACT, "states": states, "others": "NNN",
            "support": [{"ref": "ER01", "reason_en": "Electoral supervision",
                         "reason_id": "Pengawasan pemilu", "quote": post[:15]}],
            "context": context}


def validated(case):
    return c4.validate_phase1_c4(answer(case["context"], case["post"]), case["post"])


def validated_with_diagnostics(case):
    diagnostics = []
    result = c4.validate_phase1_c4(answer(case["context"], case["post"]), case["post"],
                                   None, diagnostics)
    return result, codes(diagnostics)


def fake_send(payload, calls=None):
    """A provider stand-in that returns one recorded wire answer and counts its calls."""
    body = json.dumps(payload)
    seen = calls if calls is not None else []

    def send(messages):
        seen.append(messages)
        send.last_status = 200
        return {"usage": {"prompt_tokens": 900, "completion_tokens": 320},
                "choices": [{"message": {"content": body}}]}

    send.last_status = None
    send.calls = seen
    return send


def codes(rows):
    return [row.get("code") for row in rows or []]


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
def user():
    class User:
        id = 1
        email = "developer@example.test"

    return User()


# --- 1. request and schema assembly -----------------------------------------------------

def test_the_loaded_configuration_is_the_frozen_c4_pair():
    report = route.preflight()
    assert report["problems"] == []
    loaded = report["loaded"]
    assert loaded["contract"] == "LAYER1_20261225_COMPACT_5"
    assert loaded["prompt_version"] == "LAYER1_PROMPT_20261225_10"
    assert loaded["wire_contract"] == "PHASE1_CONTEXT_20261225_C4"
    assert loaded["resolver"] == "BAWASLU_GEO_RESOLVER_20261225_1"
    assert loaded["anchor_vocabulary"] == "C4_EVENT_ANCHOR_20261225_1"
    identity = loaded["cache_identity"]
    assert identity["contract"] == loaded["contract"]
    assert identity["prompt_version"] == loaded["prompt_version"]
    assert identity["wire_contract"] == loaded["wire_contract"]
    assert identity["resolver"] == loaded["resolver"]


def test_the_prompt_and_schema_assembly_is_the_c4_request():
    messages = c4l.build_messages("preflight probe")
    assert [row["role"] for row in messages] == ["system", "user"]
    user = messages[1]["content"]
    assert "contract: PHASE1_CONTEXT_20261225_C4" in user
    for marker in (c4.ANCHOR_NOTE, c4.ROLE_NOTE, c4.DATE_NOTE, c4.PROVINCE_NOTE):
        assert marker.splitlines()[0] in user
    schema = c4l.layer1_schema()
    assert schema["properties"]["contract"]["enum"] == [c4.WIRE_CONTRACT]
    context = schema["properties"]["context"]["properties"]
    assert context["event_anchor"]["anyOf"][0]["properties"]["anchor_class"]["enum"] == \
        sorted(c4.ANCHORABLE_CLASSES)
    assert context["anchor_status"]["enum"] == sorted(c4.ANCHOR_STATUSES)
    assert "incident_date" not in context


def test_the_strict_schema_is_provider_valid_and_carries_the_anchor_vocabulary():
    strict = c4l.strict_layer1_schema()
    assert validate_strict_schema(strict) == []
    context = strict["properties"]["context"]["properties"]
    assert context["event_anchor"]["anyOf"][0]["properties"]["anchor_class"]["enum"] == \
        sorted(c4.ANCHORABLE_CLASSES)
    assert set(context["dates"]["items"]["properties"]["kind"]["enum"]) == set(c4.DATE_KINDS)


# --- 2. the loaded-version guard, with deliberately wrong loads ---------------------------

def _refuses_to_send(monkeypatch, db, user):
    """A wrong load raises before the sender is called; the sender counts its calls."""
    calls = []
    sender = fake_send(v5_079_answer(), calls)
    with pytest.raises(route.LoadedConfigurationError):
        route.require_loaded_configuration()
    with pytest.raises(route.LoadedConfigurationError):
        route.run(db, user, keys=["V5-079"], send_factory=lambda: sender)
    assert calls == []


def test_a_stale_schema_load_aborts_before_any_request(monkeypatch, db, user):
    monkeypatch.setattr(c4l, "wire_schema", lambda strict=False: c1_wire_schema(strict))
    monkeypatch.setattr(c4l, "strict_wire_schema",
                        lambda: c1_wire_schema(True))
    problems = route.preflight()["problems"]
    assert any("schema enum" in problem for problem in problems)
    assert any("anchor classes" in problem for problem in problems)
    _refuses_to_send(monkeypatch, db, user)


def test_a_stale_prompt_load_aborts_before_any_request(monkeypatch, db, user):
    monkeypatch.setattr(c4l, "context_prompt", lambda base="": c3.system_prompt(base))
    problems = route.preflight()["problems"]
    assert any("anchor note missing" in problem for problem in problems)
    _refuses_to_send(monkeypatch, db, user)


def test_a_mismatched_prompt_version_aborts_before_any_request(monkeypatch, db, user):
    monkeypatch.setattr(c4l, "PROMPT_VERSION", "LAYER1_PROMPT_20261225_7")
    problems = route.preflight()["problems"]
    assert any("prompt LAYER1_PROMPT_20261225_7" in problem for problem in problems)
    assert any("cache identity prompt_version" in problem for problem in problems)
    _refuses_to_send(monkeypatch, db, user)


def test_a_mismatched_resolver_aborts_before_any_request(monkeypatch, db, user):
    monkeypatch.setattr(c4l, "RESOLVER_VERSION", "BAWASLU_GEO_RESOLVER_20261224_0")
    problems = route.preflight()["problems"]
    assert any("resolver BAWASLU_GEO_RESOLVER_20261224_0" in problem for problem in problems)
    assert any("cache identity resolver" in problem for problem in problems)
    _refuses_to_send(monkeypatch, db, user)


def test_a_mismatched_anchor_vocabulary_aborts_before_any_request(monkeypatch, db, user):
    monkeypatch.setattr(c4l, "ANCHOR_VOCABULARY", "C4_EVENT_ANCHOR_20261224_0")
    problems = route.preflight()["problems"]
    assert any("anchor vocabulary C4_EVENT_ANCHOR_20261224_0" in problem
               for problem in problems)
    _refuses_to_send(monkeypatch, db, user)


# --- 3. canonical expansion ---------------------------------------------------------------

def test_a_c4_answer_becomes_the_canonical_record():
    case = BY_KEY["EA-01"]
    payload = answer(case["context"], case["post"])
    canonical = c4.expand_c4(payload)
    assert canonical["contract"] == c4.WIRE_CONTRACT
    assert canonical["context"] == payload["context"]
    assert set(canonical["assessment"]) == {"contract", "relevance", "named_screening", "others"}
    assert canonical["assessment"]["relevance"]["ER01"]["state"] == "YES"
    result = c4.validate_phase1_c4(payload, case["post"])
    assert result["assessment"]["relevance"]["relevance"] == "RELEVANT"
    assert result["contract"] == c4.WIRE_CONTRACT
    assert result["status"] == "DRAFT_OFFLINE_ONLY" and result["active"] is False
    assert result["phase2_enabled"] is False and result["phase2_plan"] is None


# --- 4. event-anchor semantics ------------------------------------------------------------

def test_a_reporting_activity_cannot_become_the_substantive_anchor():
    case = BY_KEY["EA-08"]
    result = validated(case)
    context = result["context"]
    assert context["event_anchor"] is None
    assert context["anchor_status"] == "UNRESOLVED"
    rejected = context["rejected_unsupported"][0]
    assert rejected["field"] == "event_anchor"
    assert "NOT_A_COMMUNICATION_ACTIVITY" in rejected["checks"]
    # The activity that reported the matter is still recorded as an activity.
    assert [row["mention"] for row in context["activities"]] == ["konferensi pers"]


def test_a_reporting_activity_anchors_the_matter_it_reports():
    case = BY_KEY["EA-01"]
    result = validated(case)
    anchor = result["context"]["event_anchor"]
    assert anchor["anchor_class"] == "PROPOSED_ELECTORAL_ACTION"
    assert anchor["reported_via"] == "jumpa pers"
    assert [row["activity_type"] for row in result["context"]["activities"]] == \
        ["PUBLIC_STATEMENT"]


def test_a_named_electoral_event_stays_a_reference_and_suggests_no_misconduct():
    case = BY_KEY["EA-09"]
    result = validated(case)
    assert result["context"]["event_anchor"]["anchor_class"] == \
        "NAMED_ELECTORAL_EVENT_REFERENCE"
    assert result["assessment"]["possible_types"] == []
    assert result["context"]["geography"]["event_provinces"] == []


def test_a_proposed_action_is_not_a_completed_event():
    case = BY_KEY["EA-07"]
    result, diagnostics = validated_with_diagnostics(case)
    context = result["context"]
    assert context["event_anchor"]["anchor_class"] == "PROPOSED_ELECTORAL_ACTION"
    roles = {row["mention"]: row["role"] for row in context["locations"]}
    assert roles["TPS 03 Kelurahan Joyosuran"] == "AFFECTED_LOCATION"
    assert context["incident_dates"] == []
    assert context["dates"][0]["kind"] == "STATEMENT_DATE"
    assert {"C4_PROPOSED_ACTION_INCIDENT_LOCATION", "C4_STATEMENT_DATE_AS_INCIDENT"} <= \
        set(diagnostics)
    # The place and the date are kept, not deleted: only their claim about the incident goes.
    assert "TPS 03 Kelurahan Joyosuran" in roles
    assert context["dates"][0]["demoted_from"] == "INCIDENT_DATE"


def test_a_formal_administration_event_is_distinguishable_from_a_violation():
    case = BY_KEY["EA-03"]
    result = validated(case)
    assert result["context"]["event_anchor"]["anchor_class"] == "FORMAL_ELECTORAL_ADMIN_EVENT"
    assert result["assessment"]["possible_types"] == []
    assert result["context"]["incident_dates"] == []


def test_general_criticism_generates_no_unsupported_incident():
    case = BY_KEY["EA-04"]
    result = validated(case)
    assert result["context"]["event_anchor"] is None
    assert result["context"]["anchor_status"] == "NO_QUALIFYING_SUBSTANTIVE_EVENT"
    assert result["context"]["locations"] == []
    assert result["context"]["dates"] == []


def test_a_source_attributed_allegation_remains_an_allegation():
    case = BY_KEY["EA-10"]
    result = validated(case)
    anchor = result["context"]["event_anchor"]
    assert anchor["anchor_class"] == "REPORTED_ALLEGED_CONDUCT"
    # The conduct is dated as the incident; the ruling is a hearing date, never an incident.
    kinds = {row["value"]: row["kind"] for row in result["context"]["dates"]}
    assert kinds == {"7/9/2023": "HEARING_DATE", "12 April 2023": "INCIDENT_DATE"}
    assert [row["iso"] for row in result["context"]["incident_dates"]] == ["2023-04-12"]


def test_an_ambiguous_anchor_is_kept_with_a_warning_not_silently_discarded():
    post = ("Bawaslu Kota Bogor menyampaikan keterangan bahwa pihaknya mencatat adanya "
            "laporan masyarakat terkait dugaan pelanggaran di Kecamatan Tanah Sareal.")
    anchor = {"value": "Kecamatan Tanah Sareal",
              "quote": "laporan masyarakat terkait dugaan pelanggaran di Kecamatan Tanah Sareal",
              "anchor_class": "REPORTED_ALLEGED_CONDUCT", "reported_via": ""}
    context = {"locations": [], "activities": [], "dates": [], "event_anchor": anchor,
               "anchor_status": "ANCHORED", "anchor_note": "",
               "summary_en": "A report.", "summary_id": "Sebuah laporan.", "clues": []}
    result = c4.validate_phase1_c4(answer(context, post), post)
    checks = {row["code"]: row["result"] for row in result["context"]["anchor_checks"]}
    # The class cue sits in the quote rather than the value: a warning, not a rejection.
    assert checks["CLASS_SUPPORTED_BY_EVIDENCE"] == "WARN"
    assert result["context"]["event_anchor"] is not None
    assert result["context"]["anchor_status"] == "ANCHORED"


# --- 5. geographic intelligence survives the anchor checks --------------------------------

def test_geography_is_the_c3_resolver_and_keeps_every_role():
    result = validated(BY_KEY["EA-01"])
    geography = result["context"]["geography"]
    assert geography["resolver_version"] == "BAWASLU_GEO_RESOLVER_20261225_1"
    assert geography["event_provinces"] == []
    assert geography["affected_provinces"] == ["13"]
    assert geography["activity_provinces"] == ["13"]
    assert geography["jurisdiction_provinces"] == ["13"]


def test_a_rejected_anchor_never_erases_affected_or_jurisdiction_geography():
    result = validated(BY_KEY["EA-08"])
    geography = result["context"]["geography"]
    assert result["context"]["event_anchor"] is None
    assert geography["jurisdiction_provinces"] == ["32"]
    assert geography["activity_provinces"] == ["32"]
    assert [row["mention"] for row in result["context"]["locations"]] == \
        ["Kantor Bawaslu Kabupaten Bogor", "Kabupaten Bogor"]


def test_two_provinces_and_their_roles_are_preserved_for_the_real_v5_post():
    post = v5_079_post()
    result = c4.validate_phase1_c4(v5_079_answer(), post)
    geography = result["context"]["geography"]
    assert [(row["province_code"], row["basis"]) for row in geography["provinces"]] == \
        [("31", "EXPLICIT"), ("35", "EXPLICIT")]
    assert geography["multi_province"] is True
    assert geography["jurisdiction_provinces"] == ["31"]
    assert geography["affected_provinces"] == ["35"]
    assert geography["event_provinces"] == []
    assert geography["unknown_locations"] == []


def test_an_unknown_place_stays_unknown_and_is_never_guessed():
    post = ("Bawaslu mencatat laporan dugaan pelanggaran di sebuah lokasi yang tidak "
            "disebutkan namanya.")
    context = {"locations": [{"mention": "sebuah lokasi yang tidak disebutkan namanya",
                              "quote": "sebuah lokasi yang tidak disebutkan namanya",
                              "role": "MENTION_ONLY", "province": ""}],
               "activities": [], "dates": [], "event_anchor": None,
               "anchor_status": "NO_QUALIFYING_SUBSTANTIVE_EVENT", "anchor_note": "",
               "summary_en": "A report.", "summary_id": "Sebuah laporan.", "clues": []}
    result = c4.validate_phase1_c4(answer(context, post), post)
    geography = result["context"]["geography"]
    assert geography["provinces"] == []
    assert geography["unknown_locations"] == ["sebuah lokasi yang tidak disebutkan namanya"]


# --- 6. date attribution ------------------------------------------------------------------

def test_a_statement_date_never_becomes_the_incident_date():
    result = validated(BY_KEY["EA-01"])
    assert result["context"]["incident_dates"] == []
    assert result["context"]["dates"][0]["kind"] == "STATEMENT_DATE"


def test_an_incident_date_is_kept_when_the_post_dates_the_incident():
    result = validated(BY_KEY["EA-06"])
    assert [row["iso"] for row in result["context"]["incident_dates"]] == ["2023-04-12"]
    kinds = {row["value"]: row["kind"] for row in result["context"]["dates"]}
    assert kinds["7/9/2023"] == "HEARING_DATE"


def test_a_future_election_year_is_never_an_incident_date():
    result = validated(BY_KEY["EA-05"])
    assert result["context"]["incident_dates"] == []
    assert result["context"]["dates"][0]["kind"] == "OTHER_DATE"


def test_the_v5_post_dates_the_decision_and_never_claims_an_incident_date():
    result = c4.validate_phase1_c4(v5_079_answer(), v5_079_post())
    assert result["context"]["incident_dates"] == []
    assert [(row["value"], row["kind"]) for row in result["context"]["dates"]] == \
        [("20 Maret 2024", "EVENT_DATE")]


# --- 7. persistence, cache isolation and reporting ----------------------------------------

def test_an_offline_round_persists_its_identifiers_geography_and_evidence_status(db, user):
    sender = fake_send(v5_079_answer())
    out = route.run(db, user, keys=["V5-079"], send_factory=lambda: sender,
                    expectations={"V5-079": {"relevance": ["RELEVANT"]}})
    assert out["dataset_id"] == route.OFFLINE_DATASET_ID
    assert out["contract"] == "LAYER1_20261225_COMPACT_5"
    assert out["prompt_version"] == "LAYER1_PROMPT_20261225_10"
    assert out["wire_contract"] == "PHASE1_CONTEXT_20261225_C4"
    assert out["anchor_vocabulary"] == "C4_EVENT_ANCHOR_20261225_1"
    assert out["requests_used"] == 0 and out["cache_hits"] == 0
    assert out["status"] == "COMPLETED"
    assert out["report"]["evidence"] == route.OFFLINE_EVIDENCE
    assert out["report"]["identifiers"]["resolver"] == "BAWASLU_GEO_RESOLVER_20261225_1"
    anchor = out["report"]["anchors"][0]
    assert anchor["test_key"] == "V5-079"
    assert anchor["validated"]["anchor_class"] == "REPORTED_ALLEGED_CONDUCT"
    assert anchor["changed_by_validator"] is False
    run = db.query(AITestSetRun).one()
    assert run.dataset_id == route.OFFLINE_DATASET_ID
    assert run.contract == "LAYER1_20261225_COMPACT_5"
    assert run.prompt_version == "LAYER1_PROMPT_20261225_10"
    assert run.requests_used == 0
    stored = json.loads(run.results_json)[0]
    assert stored["result"]["contract"] == "PHASE1_CONTEXT_20261225_C4"
    assert [row["province_code"] for row in
            stored["result"]["context"]["geography"]["provinces"]] == ["31", "35"]
    assert stored["cache_key"] == route.cache_key(
        route.adapt(next(t for t in dataset()["tests"] if t["key"] == "V5-079")),
        run.model, "OFFLINE_FIXTURE")


def test_the_cache_identity_isolates_c4_and_its_answer_source():
    test = route.adapt(next(t for t in dataset()["tests"] if t["key"] == "V5-079"))
    provider = route.cache_key(test, "model-x", "PROVIDER")
    offline = route.cache_key(test, "model-x", "OFFLINE_FIXTURE")
    c1 = testset._cache_key(test, "model-x", testset.CONTRACT, testset.PROMPT_VERSION)
    c3_key = testset._cache_key(test, "model-x", c3l.CONTRACT, c3l.PROMPT_VERSION)
    assert len({provider, offline, c1, c3_key}) == 4
    with pytest.raises(ValueError):
        route.cache_key(test, "model-x", "SOMETHING_ELSE")


def test_a_holdout_post_is_refused_by_the_router():
    holdout = v5.split(dataset())["holdout"][0]
    with pytest.raises(ValueError, match="holdout"):
        route.run(object(), None, keys=[holdout], send_factory=lambda: fake_send({}))


def test_a_paid_round_is_refused_without_a_frozen_ground_truth(db, user):
    with pytest.raises(ValueError, match="frozen two-reviewer ground truth"):
        route.run(db, user, keys=["V5-079"], source="PROVIDER")


def test_a_rejected_anchor_is_reported_as_a_candidate_false_rejection(db, user):
    case = BY_KEY["EA-08"]
    document = copy.deepcopy(dataset())
    for test in document["tests"]:
        if test["key"] == "V5-079":
            test["snapshot"] = dict(test["snapshot"], text_content=case["post"])
    out = route.run(db, user, keys=["V5-079"], dataset=document,
                    send_factory=lambda: fake_send(answer(case["context"], case["post"])))
    anchor = out["report"]["anchors"][0]
    assert anchor["raw"]["anchor_class"] == "FORMAL_ELECTORAL_ADMIN_EVENT"
    assert anchor["validated"]["value"] is None
    assert anchor["rejected"][0]["reason"] == "ANCHOR_CHECK_FAILED"
    assert "NOT_A_COMMUNICATION_ACTIVITY" in anchor["rejected"][0]["checks"]
    summary = out["report"]["anchor_summary"]
    assert summary["rejected"][0]["checks"]
    assert summary["changed_by_validator"] == ["V5-079"]
    # The answer itself is kept on the result row, so the rejection is never invisible.
    assert out["results"][0]["raw_answer"]["context"]["event_anchor"]["anchor_class"] == \
        "FORMAL_ELECTORAL_ADMIN_EVENT"


def test_an_unsupported_excerpt_is_dropped_with_its_code_and_unquoted_claims_are_named(db, user):
    payload = v5_079_answer()
    payload["support"][0]["quote"] = "Kalimat yang tidak ada di dalam post"
    out = route.run(db, user, keys=["V5-079"], send_factory=lambda: fake_send(payload))
    diagnostics = codes(out["results"][0]["diagnostics"])
    assert "QUOTE_NOT_IN_SOURCE" in diagnostics
    assert out["results"][0]["status"] == "OK"
    # A quote is checked against the post, so an unsupported excerpt does not survive. The
    # fields that carry no quote are the only ones that can, and the report names them.
    assert out["report"]["anchor_summary"]["unquoted_claims"][0]["fields"] == [
        "summary_en", "summary_id", "anchor_note"]


# --- 8. C1/C2/C3 regression stability -----------------------------------------------------

def test_the_other_contracts_are_untouched_by_the_c4_route():
    assert (c3l.CONTRACT, c3l.PROMPT_VERSION) == (
        "LAYER1_20261225_COMPACT_4", "LAYER1_PROMPT_20261225_7")
    assert c3.WIRE_CONTRACT == "PHASE1_CONTEXT_20261225_C3"
    assert c3l.preflight()["problems"] == []
    assert c4.WIRE_CONTRACT != c3.WIRE_CONTRACT


def test_the_c4_route_never_replaces_the_operational_engine():
    source = Path(route.__file__).read_text(encoding="utf-8")
    assert "assessment_context_c4_20261225" in source
    # The route executes only the C4 layer: it never swaps in the operational layer or the
    # C1/C2 module as its sender.
    assert "assessment_layer1_20261209" not in source
    assert "assessment_layer1_compact_20261223" not in source
    assert testset._identifiers() == (testset.CONTRACT, testset.PROMPT_VERSION)
    assert c4l.CONTRACT == "LAYER1_20261225_COMPACT_5"


def test_the_v5_079_review_packet_carries_the_whole_post_and_no_confirmed_label(tmp_path):
    from scripts import prepare_v5_review as script

    before = V5_MANIFEST.read_text(encoding="utf-8")
    output = tmp_path / "v5-079"
    assert script.main(["--key", "V5-079", "--output-dir", str(output)]) == 0
    packet = json.loads(next(output.glob("v5_review_packet_*.json")).read_text(encoding="utf-8"))
    assert packet["single_post"] == "V5-079" and packet["keys"] == ["V5-079"]
    assert packet["size"] == 1 and len(packet["rows"]) == 1
    row = packet["rows"][0]
    assert row["text"] == v5_079_post()
    assert row["source"]["canonical_url"]
    assert row["proposed_expectations"]["geography"]["provinces"] == ["31", "35"]
    assert set(row["review_sheet"]) == set(v5.ALL_REVIEW_FIELDS)
    assert "event_anchor_class" in row["review_sheet"]
    assert [slot["slot"] for slot in row["review"]["reviewers"]] == ["A", "B"]
    assert all(not slot["reviewer"] and not slot["labels"]
               for slot in row["review"]["reviewers"])
    assert packet["ground_truth_status"] == "NOT_FROZEN"
    assert V5_MANIFEST.read_text(encoding="utf-8") == before


def test_the_review_packet_refuses_a_holdout_post(tmp_path):
    from scripts import prepare_v5_review as script

    with pytest.raises(SystemExit):
        script.main(["--key", v5.split(dataset())["holdout"][0],
                     "--output-dir", str(tmp_path)])


def test_the_canary_for_the_v5_post_is_prepared_and_blocked_on_human_review():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "c4_canary_script", BACKEND / "scripts" / "c4_canary.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    prepared = module._prepare("V5-079", dataset())
    plan = prepared["plan"]
    assert plan["test_key"] == "V5-079"
    assert plan["identifier_drift"] == {}
    assert plan["preflight_problems"] == [] and plan["strict_schema_problems"] == []
    assert plan["max_provider_requests"] == 1
    assert plan["retries"] is False and plan["fallback"] is False
    assert plan["phase2_enabled"] is False
    assert prepared["ground_truth"]["frozen"] is False
    assert prepared["expected"] == {}
    assert prepared["text"] == v5_079_post()
