"""C4 dateline versus PUBLISHER: the evidence-based publisher tie and its warning. Offline only.

Sixteen synthetic Indonesian posts (fourteen numbered cases from the approved proposal, DL-09
carrying two variants, plus the institutional-office control) run through the frozen C4
validator, the frozen geographic resolver and ``C4_GEO_CHECKS_20261228_3``. No provider,
database or network IO.

**These fixtures are not evidence of model accuracy.** Every post is synthetic and every context
block is written by hand. A pass says the checks report what they are meant to report and that
no role, province or bucket is changed by them - nothing about how well a model reads a post.

The V5-096 control at the end reads the private Batch 1 artifacts when they are mounted and
skips otherwise: it asserts that the stored model answer keeps its ``PUBLISHER`` role, that the
new check reports the dateline, and that the replay still scores 6 of 7.
"""
import importlib.util
import json
from pathlib import Path

import pytest

from app import assessment_context_c3_20261225 as c3
from app import assessment_context_c4_20261225 as c4
from app import assessment_layer1_c4_20261225 as c4l
from app import ai_test_set_c4_20261225 as testset
from app import c4_calibration_20261228 as calibration

BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND / "tests" / "fixtures"
DATELINES = FIXTURES / "c4_dateline_role_fixtures_20261228.json"
REPLAY_SCRIPT = BACKEND / "scripts" / "c4_replay_batch1.py"

# Outside the repository: the frozen Batch 1 dataset, the stored paid answers and the durable
# diagnostics live in the private uploads tree, so a checkout without them skips that control.
BATCH1_DATASET = Path("/data/uploads/v5-review/c4-calibration-20261228-frozen/"
                      "v5_frozen_C4_BATCH1_20261228.json")
BATCH1_RESULTS = Path("/data/uploads/v5-review/c4-calibration-20261228-batch1")
BATCH1_HISTORY = Path("/data/uploads/history/ai_assessment_diagnostics.jsonl")

SUMMARY = {"summary_en": "Synthetic fixture summary.",
           "summary_id": "Ringkasan fixture sintetis."}
GEO_VERSION = "C4_GEO_CHECKS_20261228_3"
PROMPT_VERSION = "LAYER1_PROMPT_20261225_10"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


CASES = load(DATELINES)["cases"]
BY_KEY = {case["key"]: case for case in CASES}


def context_of(case, locations=None):
    """The case's context, optionally with different location rows."""
    context = case["context"]
    return {"locations": locations if locations is not None else context["locations"],
            "activities": context.get("activities") or [],
            "dates": context.get("dates") or [],
            "event_anchor": context.get("event_anchor"),
            "anchor_status": context.get("anchor_status", "NO_QUALIFYING_SUBSTANTIVE_EVENT"),
            "anchor_note": context.get("anchor_note") or "", **SUMMARY}


def validated(case, locations=None):
    """(context, diagnostics) for one fixture, offline."""
    diagnostics = []
    out = c4.validate_context_c4(context_of(case, locations), case["post"], True, diagnostics)
    return out, diagnostics


def place(mention, quote, role):
    return {"mention": mention, "quote": quote, "role": role, "province": ""}


def geo_codes(context):
    return [row["code"] for row in context["geo_checks"]]


def dateline_of(context):
    for row in context["geo_checks"]:
        if row.get("dateline_form"):
            return row["mention"], row["dateline_form"], row["dateline_scope"]
    return None


# --- fixture hygiene ---------------------------------------------------------------------

def test_the_fixture_set_is_synthetic_versioned_and_unique():
    header = load(DATELINES)
    assert header["fixture_version"] == "C4_DATELINE_FIXTURES_20261228_1"
    assert header["evidence_status"] == "SYNTHETIC_FIXTURE_NOT_ACCURACY_EVIDENCE"
    assert header["geo_checks"] == GEO_VERSION
    assert header["contract"] == c4.WIRE_CONTRACT
    assert header["resolver"] == c4.RESOLVER_VERSION
    keys = [case["key"] for case in CASES]
    assert len(keys) == len(set(keys)) == 16
    assert {case["kind"] for case in CASES} <= {"DETERMINISTIC", "SEMANTIC"}


def test_every_quote_is_a_verbatim_part_of_its_own_post():
    for case in CASES:
        for row in case["context"]["locations"]:
            assert row["mention"] in row["quote"], case["key"]
            assert row["quote"] in case["post"], case["key"]
            assert row["role"] in c3.ROLE_ORDER, case["key"]


def test_the_brief_scenarios_are_all_covered():
    scenarios = " ".join(case["scenario"].lower() for case in CASES)
    for phrase in ("bare uppercase news dateline", "biographical", "headquarters", "address",
                   "account base", "reporting location", "incident venue", "hearing venue",
                   "institutional jurisdiction", "same city", "different roles", "syndicated",
                   "insufficient", "generic publisher word", "institution's own office"):
        assert phrase in scenarios, phrase


# --- the fixtures ------------------------------------------------------------------------

@pytest.mark.parametrize("case", CASES, ids=[case["key"] for case in CASES])
def test_each_fixture_reports_the_expected_findings(case):
    context, diagnostics = validated(case)
    expect = case["expect"]
    assert {row["mention"]: row["role"] for row in context["locations"]} == expect["roles"]
    assert geo_codes(context) == expect["geo_codes"]
    if expect["dateline"]:
        assert dateline_of(context) == (expect["dateline"]["mention"],
                                        expect["dateline"]["dateline_form"],
                                        expect["dateline"]["dateline_scope"])
    else:
        assert dateline_of(context) is None
    assert [d.get("code") for d in diagnostics
            if str(d.get("code", "")).startswith("C4_GEO")] == [
        "C4_GEO_" + code for code in expect["geo_codes"]]
    geography = context["geography"]
    assert [row["province_code"] for row in geography["provinces"]] == \
        expect["geography"]["provinces"]
    for bucket in ("event", "affected", "activity", "jurisdiction"):
        assert geography[bucket + "_provinces"] == expect["geography"][bucket], bucket


@pytest.mark.parametrize("case", CASES, ids=[case["key"] for case in CASES])
def test_no_finding_changes_a_role(case):
    """Warning only: the answer's role is the validated role, on every row of every case."""
    context, _ = validated(case)
    for row in context["locations"]:
        assert row["role_raw"] == row["role"], case["key"]
    for finding in context["geo_checks"]:
        assert finding["result"] == c4.WARN, case["key"]
        assert finding["role_raw"] == finding["role"], case["key"]


def test_the_dateline_variant_changes_no_geography():
    """DL-09 and DL-09B differ only in the dateline's role, and nothing else moves."""
    first, _ = validated(BY_KEY["DL-09"])
    second, _ = validated(BY_KEY["DL-09B"])
    assert geo_codes(first) == [] and geo_codes(second) == ["DATELINE_AS_PUBLISHER"]

    def view(context):
        geography = context["geography"]
        return {"provinces": [row["province_code"] for row in geography["provinces"]],
                "basis": [row["basis"] for row in geography["provinces"]],
                "buckets": {name: geography[name + "_provinces"]
                            for name in ("event", "affected", "activity", "jurisdiction")}}

    assert view(first) == view(second)
    assert {row["mention"]: row["role"] for row in first["locations"]} != \
        {row["mention"]: row["role"] for row in second["locations"]}


# --- the three behaviours the old word list got wrong ------------------------------------

def test_the_newsroom_address_false_positive_is_gone():
    """Old list: "Kantor redaksi kami berada di ... Jakarta Pusat" had no cue word and warned.

    The sentence contains none of the old publisher cues, so the old check reported
    ``ROLE_UNSUPPORTED`` on a correct ``PUBLISHER`` row. The tie is a relation, so it is found.
    """
    case = BY_KEY["DL-03"]
    sentence = "Kantor redaksi kami berada di Jalan Wahid Hasyim, Jakarta Pusat"
    assert not c4._has(sentence, ("akun", "berbasis", "penerbit", "media", "unggahan",
                                  "instagram", "tiktok", "youtube", "facebook", "twitter", "@"))
    assert c4.publisher_tie(case["post"], "Jakarta Pusat") is True
    context, diagnostics = validated(case)
    assert geo_codes(context) == [] and diagnostics == []
    assert context["locations"][0]["role"] == "PUBLISHER"


def test_the_reporting_city_false_positive_is_gone():
    """Old list warned on the publisher's own base stated without a listed cue word."""
    case = BY_KEY["DL-05"]
    assert not c4._has("Kantor redaksi kami di Surabaya",
                       ("akun", "berbasis", "penerbit", "media"))
    assert c4.publisher_tie(case["post"], "Surabaya") is True
    context, _ = validated(case)
    assert [row["mention"] for row in context["geo_checks"]] == ["JAKARTA"]


def test_the_generic_word_false_negative_is_fixed():
    """Old list passed a dateline because the same sentence contained "media massa"."""
    case = BY_KEY["DL-14"]
    assert c4._has("JAKARTA - Kasus itu dilaporkan media massa secara luas.", ("media",))
    assert c4.publisher_tie(case["post"], "JAKARTA") is False
    context, _ = validated(case)
    assert geo_codes(context) == ["DATELINE_AS_PUBLISHER"]
    assert context["geo_checks"][0]["dateline_form"] == "EN_DASH"


def test_an_institution_office_is_never_a_publisher_tie():
    """Rule 8: "kantor" beside an institution is not the publisher's own office."""
    case = BY_KEY["DL-15"]
    assert c4.publisher_tie(case["post"], "Kota Bandung") is False
    context, _ = validated(case)
    assert geo_codes(context) == ["ROLE_UNSUPPORTED"]
    assert context["locations"][0]["role"] == "PUBLISHER"


# --- the tie and the dateline, as rules --------------------------------------------------

def test_a_publisher_tie_is_a_relation_and_never_a_word():
    post = ("Media massa melaporkan hal itu. Kantor Bawaslu Kota Bandung membuka posko. "
            "Akun @warta yang berbasis di Bandung melaporkan dugaan pelanggaran.")
    assert c4.publisher_tie(post, "Bandung") is True
    assert c4.publisher_tie("Media massa melaporkan hal itu dari Kota Bandung.", "Kota Bandung") \
        is False
    assert c4.publisher_tie("Kantor Bawaslu Kota Bandung membuka posko.", "Kota Bandung") is False
    assert c4.publisher_tie("Redaksi Warta Nusantara Jakarta menerbitkan laporan.", "Jakarta") \
        is False
    assert c4.publisher_tie("Kantor redaksi kami berkedudukan di Jakarta.", "Jakarta") is True
    assert c4.publisher_tie("Kantor pusat kami beralamat di Jalan Merdeka, Bandung.", "Bandung") \
        is True


def test_a_tie_is_not_read_across_a_clause_break():
    post = ("Kantor redaksi kami di Bandung, sedangkan dugaan pelanggaran itu terjadi di Kota "
            "Malang.")
    assert c4.publisher_tie(post, "Bandung") is True
    assert c4.publisher_tie(post, "Kota Malang") is False


def test_a_dateline_is_recognised_anywhere_and_not_only_on_the_first_line():
    post = ("DARI PENYEMIR SEPATU MENJADI KETUA. Berangkat dari keluarga sederhana.\n"
            "JAKARTA \u2013 Tidak semua perjalanan berakhir dengan kehormatan.")
    assert c4.dateline_form(post, "JAKARTA") == ("EN_DASH", "POST")
    assert c4.dateline_form("JAKARTA. Kasus itu masih ditelusuri.", "JAKARTA") == ("DOT", "POST")
    assert c4.dateline_form("JAKARTA, KOMPAS.com - Dugaan pelanggaran dilaporkan.",
                            "JAKARTA") == ("COMMA", "POST")
    assert c4.dateline_form("Warga Jakarta melaporkan dugaan pelanggaran.", "Jakarta") == ("", "")
    assert c4.dateline_form("Jakarta, Bandung, dan Surabaya ikut terdampak.", "Jakarta") == \
        ("", "")


def test_a_syndicated_dateline_is_scoped_to_the_cited_outlet():
    post = "Dikutip dari Warta Nusantara: JAKARTA \u2013 Dugaan pelanggaran dilaporkan."
    assert c4.dateline_form(post, "JAKARTA") == ("EN_DASH", "SYNDICATED")


# --- the prompt --------------------------------------------------------------------------

def test_the_prompt_states_the_approved_rules():
    note = c4.GEO_NOTE
    assert ("only when the post itself connects a place to the publisher, the reporting "
            "organisation or the account") in note
    assert "a named office, a stated address, a headquarters" in note
    assert "A publication dateline alone does not establish the publisher's location" in note
    assert ("report it as MENTION_ONLY unless separate evidence gives that place another role"
            in note)
    assert "A reporting location is not publisher geography either" in note
    assert "A dateline still takes its own role" in note
    assert "when the post separately supports that role for that place" in note
    assert ("Do not infer PUBLISHER from a general word such as \"media\", \"redaksi\" or "
            "\"kantor\"") in note


def test_geo_note_occurs_once_in_its_existing_instructional_position():
    placement = calibration.prompt_placement()
    assert placement["notes"]["geo"] == {"in_system": 0, "in_user": 1,
                                         "first_line_in_system": 0, "first_line_in_user": 1}
    assert placement["geo_occurrences"] == 1
    assert placement["geo_after_criteria"] and placement["geo_before_schema"]
    assert placement["geo_before_post"]
    assert calibration.prompt_problems(placement) == []


def test_the_six_role_vocabulary_and_the_schema_are_unchanged():
    assert c3.ROLE_ORDER == ("INCIDENT_LOCATION", "AFFECTED_LOCATION", "ACTIVITY_LOCATION",
                             "INSTITUTIONAL_JURISDICTION", "MENTION_ONLY", "PUBLISHER")
    schema = c4.wire_schema()
    assert schema["properties"]["context"]["properties"]["locations"]["items"]["properties"][
        "role"]["enum"] == sorted(c3.ROLE_ORDER)
    assert c4.WIRE_CONTRACT == "PHASE1_CONTEXT_20261225_C4"
    assert c4.COMPACT_CONTRACT == "LAYER1_20261225_COMPACT_5"
    assert c4.RESOLVER_VERSION == "BAWASLU_GEO_RESOLVER_20261225_1"


def test_c3_instructions_are_untouched():
    assert c3.PROMPT_VERSION == "LAYER1_PROMPT_20261225_7"
    assert ("- PUBLISHER: the location of the account or publisher, never incident geography."
            in c3.ROLE_NOTE)
    assert "dateline" not in c3.ROLE_NOTE.lower()
    assert c3.system_prompt().count(c3.ROLE_NOTE) == 1


# --- versions and cache identity ---------------------------------------------------------

def test_the_prompt_and_geographic_checks_are_versioned_and_recorded():
    identifiers = c4.identifiers()
    assert c4.PROMPT_VERSION == PROMPT_VERSION
    assert identifiers["prompt_version"] == PROMPT_VERSION
    assert c4.GEO_CHECKS_VERSION == GEO_VERSION
    assert identifiers["geo_checks"] == GEO_VERSION
    assert identifiers["anchor_checks"] == "C4_ANCHOR_CHECKS_20261228_4"
    assert identifiers["date_checks"] == "C4_DATE_CHECKS_20261228_2"
    assert c4l.EXPECTED_PROMPT == PROMPT_VERSION
    assert c4l.EXPECTED_GEO_CHECKS == GEO_VERSION
    assert calibration.EXPECTED["prompt_version"] == PROMPT_VERSION
    assert calibration.EXPECTED["geo_checks"] == GEO_VERSION


def test_the_cache_identity_carries_the_new_versions():
    identity = testset.cache_identity()
    assert testset.CACHE_IDENTITY_VERSION == "AI_TEST_SET_C4_CACHE_20261228_4"
    assert identity["prompt_version"] == PROMPT_VERSION
    assert identity["geo_checks"] == GEO_VERSION
    case = {"snapshot": {"text_content": "JAKARTA \u2013 Dugaan pelanggaran dilaporkan."}}
    provider = testset.cache_key(case, "model")
    offline = testset.cache_key(case, "model", "OFFLINE_FIXTURE")
    assert provider != offline


def test_the_validated_context_records_the_check_version():
    context, _ = validated(BY_KEY["DL-01"])
    assert context["geo_checks_version"] == GEO_VERSION


def test_the_publisher_word_list_is_gone():
    assert "PUBLISHER" not in c4.ROLE_EVIDENCE_CUES
    assert c4.PUBLISHER_OFFICE_PHRASES and c4.PUBLISHER_BASE_VERBS


# --- V5-096 against the stored paid answer ------------------------------------------------

def _replay_module():
    spec = importlib.util.spec_from_file_location("c4_replay_batch1_script", REPLAY_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BATCH1_READY = (BATCH1_DATASET.exists()
                and (BATCH1_RESULTS / "V5-096.result.json").exists()
                and BATCH1_HISTORY.exists())


@pytest.mark.skipif(not BATCH1_READY, reason="private Batch 1 artifacts are not mounted")
def test_v5_096_keeps_publisher_and_gains_a_dateline_finding():
    """The stored answer is replayed, never rewritten: the role stays, the warning is added."""
    replay = _replay_module()
    dataset = load(BATCH1_DATASET)
    record = replay.replay("V5-096", dataset, replay.RUNS["V5-096"], BATCH1_HISTORY,
                           BATCH1_RESULTS)

    assert ["JAKARTA", "PUBLISHER"] in record["raw_prediction"]["locations"]
    assert record["replay_validated"]["roles"]["JAKARTA"] == "PUBLISHER"
    assert record["reference"]["geographic_roles"]["JAKARTA"] == "MENTION_ONLY"

    findings = [row for row in record["replay_diagnostic_detail"]
                if row.get("code") == "C4_GEO_DATELINE_AS_PUBLISHER"]
    assert len(findings) == 1
    finding = findings[0]
    assert finding["mention"] == "JAKARTA"
    assert finding["role_raw"] == "PUBLISHER" and finding["role"] == "PUBLISHER"
    assert finding["dateline_form"] == "EN_DASH" and finding["dateline_scope"] == "POST"

    roles = [row for row in record["replay_comparison"] if row["field"] == "geographic_roles"]
    assert [row["status"] for row in roles] == ["MISMATCH"]
    assert record["replay_score"]["matched"] == 6
    assert record["replay_score"]["scored_fields"] == 7
    assert record["replay_validated"]["provinces"] == ["31", "61"]
    assert record["replay_validated"]["event_provinces"] == []


@pytest.mark.skipif(not BATCH1_READY, reason="private Batch 1 artifacts are not mounted")
def test_the_batch_1_aggregate_is_unchanged_by_the_warning():
    """20 of 21 comparable fields, validated and raw; the paid records are only read."""
    replay = _replay_module()
    dataset = load(BATCH1_DATASET)
    posts = [replay.replay(key, dataset, run_id, BATCH1_HISTORY, BATCH1_RESULTS)
             for key, run_id in replay.RUNS.items()]
    replay_matched = sum(row["replay_score"]["matched"] for row in posts)
    replay_scored = sum(row["replay_score"]["scored_fields"] for row in posts)
    raw_matched = sum(row["raw_score"]["matched"] for row in posts)
    original_matched = sum(int((row["original_score"] or {}).get("matched") or 0)
                           for row in posts)
    assert (replay_matched, replay_scored) == (20, 21)
    assert raw_matched == 20
    assert original_matched == 17
