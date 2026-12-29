"""End-to-end unified C4 assessment on three real posts and their recorded provider answers.

The posts are real V5 calibration posts from the committed dataset. The C4 wire answer beside
each one is the complete JSON a paid provider returned for that same post, copied from the
durable diagnostics store (see the fixture's own provenance block). Each pair is driven
through the real runner - :func:`assessment_layer1_c4_20261225.run`, the same function a paid
round calls - with only the provider call replaced, so the prompt assembly, the wire
validation, the deterministic corrections, the candidate block, the screening fold, the
outcome, the HR01-HR03 recommendation and the Phase 2 plan are all the production code paths.

What a pass shows: the pipeline runs on real post text and produces the components the
milestone requires. What it does not show: model accuracy, or a comparison against a frozen
reference. No provider request is made, nothing is written to the database, and no frozen
reference is read or changed.
"""
import json

import pytest

from app import assessment_c4_replay_20261229 as replay
from app import assessment_candidate_involvement_20261229 as involvement
from app import assessment_context_c4_20261225 as c4
from app import assessment_unified_c4_20261229 as unified
from app import benchmark_private_20261229 as benchmark
from app.assessment_methodology_20261207 import BR, ER, VIOLATIONS
from app.candidate_identity_v13 import CandidateResolver
from app.geography import REGENCIES

# The recorded paid answers and the real post text are private evaluation records: the tracked
# fixture file and dataset file carry neither any more. Both are read through the restricted
# benchmark store, and a checkout without it skips the module.
try:
    PAYLOAD = replay.load()
    TEXTS = replay.dataset_texts()
except benchmark.PrivateBenchmarkUnavailable as exc:  # pragma: no cover - environment
    pytest.skip("private benchmark store unavailable: %s" % exc, allow_module_level=True)
ENTRIES = replay.entries(PAYLOAD)
REGISTRY = PAYLOAD["registry"]
KEYS = sorted(ENTRIES)
RUNS = replay.replay_all(PAYLOAD)


def test_every_fixture_entry_is_the_real_post_pair_it_claims_to_be():
    assert PAYLOAD["evidence_status"] == "RECORDED_PAID_PROVIDER_OUTPUT_NOT_GROUND_TRUTH"
    assert PAYLOAD["provenance"]["paid_requests_made_for_this_fixture"] == 0
    assert KEYS == ["V5-043", "V5-096", "V5-103"]
    for key in KEYS:
        entry = ENTRIES[key]
        text = TEXTS[key]
        assert len(text) == entry["post_chars"]
        assert entry["answer"]["contract"] == c4.WIRE_CONTRACT
        assert entry["run_contract"] == "LAYER1_20261225_COMPACT_5"
        assert set(entry["answer"]["states"]) >= set(ER + BR)


@pytest.mark.parametrize("key", KEYS)
def test_each_real_post_runs_end_to_end_through_the_runner(key):
    out = RUNS[key]
    assert out["ok"] is True, out.get("detail") or out.get("error")
    assert out["schema_mode"] == replay.SCHEMA_MODE
    assert out["unified_error"] is None
    record = out["unified"]
    assert record["contract"] == unified.CONTRACT
    assert record["status"] == "DRAFT_OFFLINE_ONLY"
    assert record["active"] is False
    assert record["publication_allowed"] is False
    assert record["violation_established"] is False
    assert record["human_verification_required"] is True

    # The twelve Phase 1 criteria, each with the kind of statement that carried it.
    assert set(record["relevance"]["criteria"]) == set(ER + BR)
    for code, row in record["relevance"]["criteria"].items():
        assert row["state"] in ("YES", "NO", "UNDETERMINED")
        assert row["evidence_kind"] in unified.EVIDENCE_KINDS
        if row["quote"]:
            assert row["quote"] in TEXTS[key]

    # Every violation type keeps its own state, and the fold names one status.
    assert set(record["screening"]["types"]) == set(VIOLATIONS)
    assert record["screening"]["status"] in ("POSSIBLE", "NEEDS_CONTEXT", "NONE")
    assert record["screening"]["taxonomy"]["named_types"] == len(VIOLATIONS) - 1

    # Geography, event, candidates, outcome, review and Phase 2 are all present.
    assert record["geography"]["provinces"], "no province resolved for a post that names one"
    assert record["event"]["anchor_status"]
    assert record["candidates"]["contract"] == involvement.CONTRACT
    assert record["candidates"]["registry_row_count"] == len(REGISTRY)
    assert record["outcome"]["status"] in ("SUPPORTED", "PARTIAL", "UNRESOLVED",
                                           "CONFLICTING", "NOT_APPLICABLE")
    assert record["review"]["taxonomy_source"] == "BAWASLU-AIA-FRAMEWORK-20261221"
    assert record["review"]["automatic_referral"] is False
    assert record["review"]["review_task_created"] is False
    assert record["review"]["human_review_module_touched"] is False
    assert record["phase2"]["status"] in ("SKIPPED", "DEFERRED", "ELIGIBLE")
    assert record["phase2"]["provider_calls_executed"] == 0
    for trigger in record["phase2"]["triggers"]:
        # A trigger may say a continuation would need a provider call; none is executed here.
        assert trigger["execution_allowed"] is False
        assert isinstance(trigger["provider_calls_required"], bool)


def test_v5_103_resolves_kabupaten_bulukumba_through_the_registry():
    record = RUNS["V5-103"]["unified"]
    provinces = record["geography"]["provinces"]
    assert [row["province_code"] for row in provinces] == ["73"]
    assert provinces[0]["basis"] == "REGISTRY_DERIVED"
    assert provinces[0]["province_name_id"] == "Sulawesi Selatan"
    incident = [row for row in record["geography"]["locations"]
                if row["mention"] == "kantor Bawaslu Kabupaten Bulukumba"]
    assert incident and incident[0]["regency_city_code"] == "73.02"
    assert incident[0]["role"] == "INCIDENT_LOCATION"
    # The bundled registry really does carry the row the answer's place resolves to.
    row = [item for item in REGENCIES if item["code"] == "73.02"][0]
    assert row["name"] == "Kabupaten Bulukumba"
    assert row["province_code"] == "73"


def test_v5_103_is_relevant_with_allegation_evidence_and_an_unresolved_category():
    record = RUNS["V5-103"]["unified"]
    relevance = record["relevance"]
    assert relevance["label"] == "RELEVANT"
    assert (relevance["er"], relevance["br"]) == ("YES", "NO")
    assert relevance["evidence_kind_counts"][unified.ALLEGATION] == 4
    assert record["screening"]["status"] == "NEEDS_CONTEXT"
    assert record["screening"]["possible_types"] == []
    assert record["screening"]["counts"]["UNDETERMINED"] == 1
    assert record["screening"]["violation_established"] is False
    assert record["outcome"]["status"] == "UNRESOLVED"
    assert record["outcome"]["leading_areas"] == ["screening"]
    # No shortlisted type means no potential-violation review can be authorized.
    assert record["review"]["reasons"] == []
    assert record["review"]["pending_authorization"] == []
    assert [row["field"] for row in record["critical_missing"]] == ["screening.types.V21"]


def test_v5_043_is_the_complete_non_violation_example():
    record = RUNS["V5-043"]["unified"]
    assert record["relevance"]["label"] == "RELEVANT"
    assert record["screening"]["status"] == "NONE"
    assert record["screening"]["possible_types"] == []
    assert record["screening"]["no_category_reason"]
    assert record["outcome"]["status"] == "SUPPORTED"
    assert record["review"]["reasons"] == []
    assert record["review"]["pending_authorization"] == []
    assert record["critical_missing"] == []
    province = record["geography"]["provinces"][0]
    assert (province["province_code"], province["basis"]) == ("33", "REGISTRY_DERIVED")
    assert record["phase2"]["status"] == "SKIPPED"


def test_v5_096_shortlists_a_category_and_holds_the_referral_for_authorization():
    record = RUNS["V5-096"]["unified"]
    screening = record["screening"]
    assert screening["status"] == "POSSIBLE"
    assert screening["possible_types"] == ["V10"]
    row = screening["types"]["V10"]
    assert row["evidence"] and row["evidence"] in TEXTS["V5-096"]
    assert row["claim_status"] in ("REPORTED_ALLEGATION", "REPORTED_FINDING",
                                   "REPORTED_EVENT")
    assert screening["violation_established"] is False
    # Automated referral stays disabled until an authorization is established.
    assert [item["code"] for item in record["review"]["pending_authorization"]] == ["HR02"]
    assert record["review"]["reasons"] == []
    assert record["phase2"]["status"] == "ELIGIBLE"
    assert record["phase2"]["eligible"] == ["P203"]
    assert {row["province_code"] for row in record["geography"]["provinces"]} == {"31", "61"}


def test_an_authorized_matter_turns_the_pending_referral_into_hr02():
    out = replay.replay("V5-096", PAYLOAD,
                        authorized_review={"matter_id": "QA-V5-096",
                                           "kind": "POTENTIAL_VIOLATION",
                                           "approved_by": "qa-review"})
    record = out["unified"]
    assert [row["code"] for row in record["review"]["reasons"]] == ["HR02"]
    assert record["review"]["authorized_matter"]["matter_id"] == "QA-V5-096"
    assert record["review"]["automatic_referral"] is False
    assert record["review"]["review_task_created"] is False


def test_the_replay_sender_refuses_an_answer_that_is_not_the_c4_contract():
    with pytest.raises(ValueError):
        replay.replay_sender({"contract": "PHASE1_CONTEXT_20261225_C3"})
    sender = replay.replay_sender(ENTRIES["V5-043"]["answer"])
    with pytest.raises(ValueError):
        sender([{"role": "system", "content": "another prompt"},
                {"role": "user", "content": "no contract line"}])


def test_the_candidate_block_explains_an_empty_result_instead_of_hiding_it():
    for key in KEYS:
        block = RUNS[key]["unified"]["candidates"]
        assert block["status"] == "NO_CANDIDATE"
        assert block["candidate_count"] == 0
        assert block["registry_row_count"] == len(REGISTRY)
        assert block["registry_provenance"] == involvement.PROVENANCE
        assert block["status_basis"] == "no registered candidate is named in the post"
        assert block["unregistered_person_extraction"] == "NOT_IMPLEMENTED"
        assert block["involvement_legally_verified"] is False


def test_registered_candidates_are_identified_in_real_posts_that_name_them():
    """The identity half on real source text: these posts are not fixtures either."""
    resolver = CandidateResolver(tuple(REGISTRY))
    expected = {"V5-001": "Gibran Rakabuming Raka", "V5-004": "Prabowo Subianto",
                "V5-006": "Jokowi", "V5-007": "Dedi Mulyadi"}
    for key, canonical in expected.items():
        identity = resolver.resolve(TEXTS[key], (), None)
        assert identity["status"] == "MATCHED", key
        names = [row["canonical_name"] for row in identity["candidates"]]
        assert canonical in names, key
        for row in identity["candidates"]:
            assert row["candidate_id"]
            for reference in row["references"]:
                assert reference["mention"] in TEXTS[key]
    # A post that names no registered candidate stays empty rather than guessing.
    assert resolver.resolve(TEXTS["V5-103"], (), None)["status"] == "NO_CANDIDATE"


def test_the_unified_record_carries_every_version_it_was_built_under():
    record = RUNS["V5-103"]["unified"]
    versions = record["versions"]
    assert versions["unified"] == unified.CONTRACT
    assert versions["c4_wire"] == c4.WIRE_CONTRACT
    assert versions["candidate_involvement"] == involvement.INVOLVEMENT_VERSION
    assert versions["framework"] == "BAWASLU-AIA-FRAMEWORK-20261221"
    assert versions["screening_derivation"] == unified.FOLD_VERSION
    assert json.dumps(record["framework"]) and record["framework"]["status"] == "FINALIZED"


def test_the_runner_attaches_the_record_to_the_reconciliation_layer():
    out = RUNS["V5-096"]
    assert out["layer"]["candidates"] == out["unified"]["candidates"]["candidates"]
    assert out["layer"]["critical_missing"] == out["unified"]["critical_missing"]


def test_the_fixture_ships_no_post_text_of_its_own():
    """Post text is read from the dataset, so the fixture cannot drift from it."""
    raw = benchmark.artifact_json("fixtures/c4_real_provider_answers_20261229.json")
    for entry in raw["posts"]:
        assert "text" not in entry
        assert entry["post_sha256"]
