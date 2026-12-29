"""Real post text through the production C4 runner, with candidates, screening and geography.

The committed dataset's own post text is the input. Each post is paired with a C4 wire answer
authored for this test (``AUTHORED_FOR_TEST_NOT_PROVIDER_OUTPUT`` in the fixture) and driven
through :func:`assessment_layer1_c4_20261225.run` - the same function a paid round calls - with
only the provider call replaced. So prompt assembly, wire validation, deterministic
corrections, candidate identity and involvement, screening fold, geography resolution, outcome,
HR01-HR03 and the Phase 2 plan are all production code paths.

What this adds to the synthetic corpus: the posts are real, so the demonstration the milestone
asks for - real text producing nonempty candidate results instead of a default empty array -
rests on real wording rather than a constructed sentence. Candidate identity stays
deterministic (officer-approved registry matching); the authored answer only supplies what a
C4 answer says, and the fixture says so in its own provenance block.

No provider request is made, nothing is written, and no frozen reference is read or changed.
"""
import json
from pathlib import Path

import pytest

from app import assessment_c4_replay_20261229 as replay
from app import assessment_context_c4_20261225 as c4
from app import benchmark_private_20261229 as benchmark
from app import assessment_layer1_c4_20261225 as layer
from app import assessment_unified_c4_20261229 as unified
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import NAMED, SCREEN_QUESTIONS

BACKEND = Path(__file__).resolve().parents[1]
# The fixture pairs real calibration post text with an authored answer, so it lives in the
# restricted private benchmark store. Without that store this module skips: there is no public
# copy to fall back to.
try:
    FIXTURE = benchmark.artifact_json(
        "fixtures/c4_real_text_candidate_fixtures_20261229.json")
    TEXTS = replay.dataset_texts()
    RECORDED = replay.load()
except benchmark.PrivateBenchmarkUnavailable as exc:  # pragma: no cover - environment
    pytest.skip("private benchmark store unavailable: %s" % exc, allow_module_level=True)
CASES = FIXTURE["cases"]
BY_KEY = {case["key"]: case for case in CASES}
BASE_REGISTRY = RECORDED["registry"]
AUTHORIZATION = {"matter_id": "MATTER-OFFLINE-REALTEXT-1", "kind": "POTENTIAL_VIOLATION",
                 "approved_by": "OFFLINE_TEST_AUTHORIZATION"}


def _calibration_keys():
    """The dataset's own calibration split, so a holdout post cannot slip into the fixture."""
    import json as _json

    from app import ai_test_set_v5_20261225 as v5

    dataset = _json.loads((BACKEND / "app" / "ai_test_set_v5_dataset.json")
                          .read_text(encoding="utf-8"))
    return set(v5.split(dataset)["calibration"])


CALIBRATION = _calibration_keys()


def wire(case):
    """The C4 wire answer the fixture describes, in the contract's own shape."""
    states = {}
    support = []
    for code in ER + BR:
        spec = (case.get("relevance") or {}).get(code)
        states[code] = spec["state"] if spec else "N"
        if spec and spec.get("quote"):
            support.append({"ref": code, "reason_en": "Authored fixture reason.",
                            "reason_id": "Alasan fixture.", "quote": spec["quote"]})
    for code in NAMED:
        spec = (case.get("screening") or {}).get(code)
        states[code] = spec["letters"] if spec else "NNNN"
        for question in SCREEN_QUESTIONS:
            quote = (spec.get("quotes") or {}).get(question) if spec else None
            if quote:
                support.append({"ref": code + "." + question,
                                "reason_en": "Authored fixture reason.",
                                "reason_id": "Alasan fixture.", "quote": quote})
    return {"contract": c4.WIRE_CONTRACT, "states": states, "support": support,
            "others": case.get("others", "NNN"), "context": case["context"]}


def registry(case):
    """The recorded registry snapshot, plus the fixture's documented alias addition."""
    rows = [dict(row, aliases=list(row.get("aliases") or [])) for row in BASE_REGISTRY]
    if case.get("use_alias_registry"):
        for row in rows:
            extra = FIXTURE["alias_additions"].get(row["name"]) or []
            row["aliases"] = sorted(set(row["aliases"]) | set(extra))
    return rows


class _Authored:
    """A sender that returns the fixture's authored answer. No network, no key, no model."""

    last_status = 200
    last_schema_mode = "AUTHORED_FIXTURE"

    def __init__(self, answer):
        self.content = json.dumps(answer, ensure_ascii=False)

    def __call__(self, messages):
        assert [row["role"] for row in messages] == ["system", "user"]
        return {"choices": [{"message": {"content": self.content}}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0}}


def run(case, authorized_review=None):
    out = layer.run(TEXTS[case["dataset_key"]], _Authored(wire(case)),
                    candidates=registry(case), authorized_review=authorized_review)
    assert out["ok"] is True, out.get("detail") or out.get("error")
    assert out["unified_error"] is None
    return out["unified"]


def test_the_fixture_is_real_post_text_with_authored_answers():
    assert FIXTURE["fixture_version"] == "C4_REAL_TEXT_CANDIDATE_FIXTURES_20261229_2"
    assert FIXTURE["provenance"]["answer"] == "AUTHORED_FOR_TEST_NOT_PROVIDER_OUTPUT"
    assert FIXTURE["provenance"]["paid_requests_made_for_this_fixture"] == 0
    assert FIXTURE["provenance"]["holdout_posts_used"] == 0
    for case in CASES:
        text = TEXTS[case["dataset_key"]]
        assert len(text) > 100
        # The post is the committed dataset's own text, not a fixture sentence.
        assert text == replay.dataset_texts()[case["dataset_key"]]
        # And it is a calibration post: the holdout may not appear in a development fixture.
        assert case["dataset_key"] in CALIBRATION
        # Every authored quote is a real excerpt of that text.
        for spec in (case.get("relevance") or {}).values():
            if spec.get("quote"):
                assert spec["quote"] in text
        for spec in (case.get("screening") or {}).values():
            for quote in (spec.get("quotes") or {}).values():
                assert quote in text
        for place in case["context"]["locations"]:
            assert place["quote"] in text


@pytest.mark.parametrize("case", CASES, ids=[case["key"] for case in CASES])
def test_real_post_runs_end_to_end(case):
    record = run(case)
    expect = case["expect"]
    assert record["contract"] == unified.CONTRACT
    assert record["status"] == "DRAFT_OFFLINE_ONLY"
    assert record["source"]["text"] == TEXTS[case["dataset_key"]]
    assert record["relevance"]["label"] == expect["relevance"]
    assert record["screening"]["status"] == expect["screening"]
    assert record["screening"]["possible_types"] == expect["possible_types"]
    assert record["event"]["claim_status"]["status"] == expect["claim_status"]
    assert record["outcome"]["status"] == expect["outcome"]
    assert [row["code"] for row in record["review"]["reasons"]] == expect["review"]
    assert [row["code"] for row in record["review"]["pending_authorization"]] == expect["pending"]
    assert record["phase2"]["status"] == expect["phase2"]
    assert record["phase2"]["eligible"] == expect["phase2_eligible"]
    assert record["candidates"]["status"] == expect["candidate_status"]
    assert record["candidates"]["candidate_count"] == expect["candidate_count"]
    if "regency_codes" in expect:
        assert {row["mention"]: row["regency_city_code"]
                for row in record["geography"]["locations"]} == expect["regency_codes"]
    if "province_roles" in expect:
        assert {row["province"]: sorted(row["roles"])
                for row in record["geography"]["provinces"]} == expect["province_roles"]
    for field in expect.get("unknown_essential") or []:
        assert any(item["field"].startswith(field) and item["essentiality"] == "ESSENTIAL"
                   for item in record["unknowns"]), field
    for field in expect.get("unknown_noncritical") or []:
        assert any(item["field"].startswith(field) and item["essentiality"] == "NONCRITICAL"
                   for item in record["unknowns"]), field


@pytest.mark.parametrize("case", CASES, ids=[case["key"] for case in CASES])
def test_real_text_produces_matched_candidates_with_evidence(case):
    """The milestone's key demonstration: real wording yields candidates, never a blank list."""
    record = run(case)
    block = record["candidates"]
    post = TEXTS[case["dataset_key"]]
    assert block["candidate_count"] >= 1
    assert block["candidates"], "a real post naming a registered candidate must not be empty"
    assert block["registry_row_count"] == len(BASE_REGISTRY)
    assert block["registry_provenance"] == "OFFICER_APPROVED_REGISTRY_SNAPSHOT"
    for wanted in case["expect"]["candidates"]:
        found = [row for row in block["candidates"]
                 if row["canonical_name"] == wanted["canonical_name"]]
        assert len(found) == 1, wanted["canonical_name"]
        row = found[0]
        assert row["identity_status"] == wanted["identity_status"]
        assert row["candidate_id"]
        assert row["primary_role"] == wanted["primary_role"]
        roles = {item["role"] for item in row["roles"]}
        for role in wanted.get("roles_include") or []:
            assert role in roles
        for role in wanted.get("roles_exclude") or []:
            assert role not in roles
        for method in wanted.get("matching_methods_include") or []:
            assert method in row["matching_methods"]
        # Every role quote is a real excerpt of the real post.
        for item in row["roles"]:
            assert item["quote"] in post
            assert item["derived_by"] == "C4_CANDIDATE_INVOLVEMENT_20261229_2"
        assert row["matches"] and row["identity_evidence"]
    # No responsibility is assumed from a bare mention.
    assert block["roles_are_model_asserted"] is False
    assert block["involvement_legally_verified"] is False
    assert record["violation_established"] is False


def test_real_post_screening_evidence_is_a_real_excerpt():
    case = BY_KEY["RT-01"]
    record = run(case)
    post = TEXTS[case["dataset_key"]]
    assert record["screening"]["possible_types"] == ["V24"]
    for code in record["screening"]["possible_types"]:
        row = record["screening"]["types"][code]
        assert row["evidence"] in post
        assert row["label"] and row["definition"]
        assert row["claim_status"] in ("REPORTED_ALLEGATION", "REPORTED_FINDING",
                                       "REPORTED_EVENT", "UNSPECIFIED")
    assert record["screening"]["counts"]["POSSIBLE"] == 1
    assert record["screening"]["legal_classification"] == "NOT_APPLICABLE"
    assert record["screening"]["violation_established"] is False


def test_authorized_review_adds_hr02_on_a_real_post():
    case = BY_KEY["RT-01"]
    unauthorized = run(case)
    assert unauthorized["review"]["reasons"] == []
    assert [row["code"] for row in unauthorized["review"]["pending_authorization"]] == ["HR02"]
    authorized = run(case, authorized_review=AUTHORIZATION)
    assert [row["code"] for row in authorized["review"]["reasons"]] == ["HR02"]
    # HR03 needs an essential gap inside the authorized matter; this post has none, so the
    # authorized review adds HR02 and nothing else. The essential-gap path is covered by the
    # synthetic pipeline suite.
    assert authorized["review"]["essential_missing"] == []
    assert authorized["review"]["authorized_matter"]["matter_id"] == \
        AUTHORIZATION["matter_id"]
    assert authorized["review"]["review_task_created"] is False
    assert authorized["review"]["human_review_module_touched"] is False
    assert authorized["review"]["automatic_referral"] is False


def test_a_partial_name_resolves_only_with_an_approved_alias():
    case = BY_KEY["RT-02"]
    without_alias = layer.run(TEXTS[case["dataset_key"]], _Authored(wire(case)),
                              candidates=BASE_REGISTRY)["unified"]
    assert without_alias["candidates"]["candidate_count"] == 0
    assert without_alias["candidates"]["status"] in ("UNIDENTIFIED", "NO_CANDIDATE")
    assert without_alias["candidates"]["status_basis"]
    with_alias = run(case)
    assert with_alias["candidates"]["candidate_count"] == 1
    assert with_alias["candidates"]["candidates"][0]["identity_status"] == "MATCHED"


def test_real_post_runs_stay_offline_and_advisory():
    for case in CASES:
        record = run(case)
        assert record["publication_allowed"] is False
        assert record["human_verification_required"] is True
        assert record["review"]["automatic_referral"] is False
        assert record["review"]["review_task_created"] is False
        assert record["phase2"]["execution_allowed"] is False
        assert record["phase2"]["provider_calls_executed"] == 0
        assert record["phase2"]["phase1_repeat"] is False
        assert record["phase2"]["second_ai_verifier"] is False
        assert record["versions"]["c4_wire"] == c4.WIRE_CONTRACT
        assert record["versions"]["candidate_involvement"] == \
            "C4_CANDIDATE_INVOLVEMENT_20261229_2"
        assert record["versions"]["review_recommendation"] == \
            "C4_REVIEW_RECOMMENDATION_20261229_2"
        assert record["versions"]["phase2_plan"] == "C4_PHASE2_PLAN_20261229_1"
        assert record["framework"]["document_id"] == "BAWASLU-AIA-FRAMEWORK-20261221"


def test_the_frozen_wire_contract_is_untouched():
    assert c4.WIRE_CONTRACT == "PHASE1_CONTEXT_20261225_C4"
    for case in CASES:
        assert wire(case)["contract"] == c4.WIRE_CONTRACT
        assert "actors" not in wire(case)
