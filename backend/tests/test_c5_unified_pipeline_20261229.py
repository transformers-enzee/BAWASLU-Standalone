"""End-to-end offline tests of the C5 pipeline: actors, claims, review, Phase 2, persistence.

Each case is a synthetic post (or the C4 pipeline fixture's synthetic post, reused by key) plus
a mocked C5 answer. The answer goes through
:func:`assessment_layer1_c5_20261229.run` - the function a paid round would call - with only the
provider call replaced, so prompt assembly, the C5 contract validation, the frozen C4 validator,
deterministic corrections, registry identity resolution, claim interpretation, the merged
screening view, HR01-HR03, the Phase 2 plan, the unified C5 record and the evaluation store are
all production code paths.

What a pass shows: the pipeline represents what an answer says, and refuses what the contract and
the evidence do not support. It is **not** evidence of model accuracy, and no provider request is
made.
"""
import json
from pathlib import Path

import pytest

from app import assessment_c5_contract_20261229 as c5c
from app import assessment_c5_persistence_20261229 as store
from app import assessment_layer1_c5_20261229 as layer
from app import assessment_unified_c5_20261229 as unified
from app.assessment_context_c4_20261225 import WIRE_CONTRACT as C4_WIRE
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import NAMED, SCREEN_QUESTIONS

BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND / "tests" / "fixtures"
C5_FIXTURE = json.loads((FIXTURES / "c5_pipeline_fixtures_20261229.json").read_text(
    encoding="utf-8"))
PIPE_FIXTURE = json.loads(
    (FIXTURES / "c4_unified_pipeline_fixtures_20261229.json").read_text(encoding="utf-8"))
CASES = C5_FIXTURE["cases"]
BY_KEY = {case["key"]: case for case in CASES}
PIPE = {case["key"]: case for case in PIPE_FIXTURE["cases"]}
ROWS = PIPE_FIXTURE["candidates"]
AUTHORIZATION = {"matter_id": "MATTER-OFFLINE-C5-1", "kind": "POTENTIAL_VIOLATION",
                 "approved_by": "OFFLINE_TEST_AUTHORIZATION"}
P203_SCOPE = {"matter_id": "MATTER-OFFLINE-C5-P203", "approved_by": "OFFLINE_TEST_AUTHORIZATION"}
CLASSIFICATION = {"matter_id": "MATTER-OFFLINE-C5-CLASS", "approved_by": "OFFLINE_TEST_AUTHORIZATION"}


def base(case):
    """The post and C4 answer a C5 case stands on."""
    return PIPE[case["pipeline_key"]] if case.get("pipeline_key") else case


def wire(case):
    """The C4 wire answer for the case's post, in the frozen contract's own shape."""
    source = base(case)
    states, support = {}, []
    for code in ER + BR:
        spec = (source.get("relevance") or {}).get(code)
        states[code] = spec["state"] if spec else "N"
        if spec and spec.get("quote"):
            support.append({"ref": code, "reason_en": "Authored fixture reason.",
                            "reason_id": "Alasan fixture.", "quote": spec["quote"]})
    for code in NAMED:
        spec = (source.get("screening") or {}).get(code)
        states[code] = spec["letters"] if spec else "NNNN"
        for question in SCREEN_QUESTIONS:
            quote = (spec.get("quotes") or {}).get(question) if spec else None
            if quote:
                support.append({"ref": code + "." + question,
                                "reason_en": "Authored fixture reason.",
                                "reason_id": "Alasan fixture.", "quote": quote})
    return {"contract": C4_WIRE, "states": states, "support": support,
            "others": source.get("others", "NNN"), "context": source["context"]}


def answer(case):
    """The mocked C5 answer: the C4 answer plus the fixture's C5 blocks."""
    payload = dict(wire(case), contract=c5c.CONTRACT)
    payload.update(case["c5"])
    return payload


def run(case, **kwargs):
    out = layer.run(base(case)["post"], layer.replay_sender(answer(case),
                                                            candidate_rows=ROWS, **kwargs))
    assert out["ok"] is True, out.get("detail") or out.get("error")
    return out["record"]


class _Authored:
    """A sender that returns a given payload for the real C5 prompt. No network, no model."""

    last_status = 200
    last_schema_mode = "AUTHORED_FIXTURE"

    def __init__(self, payload, **kwargs):
        self.content = json.dumps(payload, ensure_ascii=False)
        self.c5_kwargs = dict(kwargs)

    def __call__(self, messages):
        assert messages[0]["content"] == layer.SYSTEM_PROMPT
        assert ("contract: %s" % c5c.CONTRACT) in messages[1]["content"]
        return {"choices": [{"message": {"content": self.content}}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0}}


def run_c4_answer(case):
    """A stored C4 answer through the C5 runner: the explicit compatibility path."""
    out = layer.run(case["post"], _Authored(wire(case), candidate_rows=ROWS))
    assert out["ok"] is True, out.get("detail") or out.get("error")
    return out["record"]


def test_the_fixture_is_synthetic_or_reused_and_never_real_provider_output():
    assert C5_FIXTURE["fixture_version"] == "C5_PIPELINE_FIXTURES_20261229_1"
    assert C5_FIXTURE["provenance"]["answers"] == "AUTHORED_FOR_TEST_NOT_PROVIDER_OUTPUT"
    assert C5_FIXTURE["provenance"]["provider_requests_made"] == 0
    assert C5_FIXTURE["provenance"]["holdout_posts_used"] == 0
    scenarios = [case["scenario"] for case in CASES]
    assert len(scenarios) == len(set(scenarios))
    for case in CASES:
        if case.get("pipeline_key"):
            assert case["pipeline_key"] in PIPE
        else:
            assert case["post"].strip()
        for actor in case["c5"]["actors"]:
            post = base(case)["post"]
            assert actor["quote"] in post, actor["mention"]
            assert actor["mention"] in actor["quote"], actor["mention"]
        for claim in case["c5"]["type_claims"]:
            assert claim["quote"] in base(case)["post"], claim["code"]


@pytest.mark.parametrize("case", [c for c in CASES if "expect" in c], ids=lambda c: c["key"])
def test_case_runs_end_to_end(case):
    record = run(case)
    expect = case["expect"]
    assert record["contract"] == unified.CONTRACT
    assert record["status"] == "DRAFT_OFFLINE_ONLY"
    assert record["c5_status"] == unified.ASSESSED
    assert record["source"]["text"] == base(case)["post"]
    actors = {row["mention"]: row for row in record["actors"]["actors"]}
    for mention, roles in (expect.get("actor_roles") or {}).items():
        assert mention in actors, mention
        # Roles are ordered highest-first by the shared involvement order.
        assert sorted(item["role"] for item in actors[mention]["roles"]) == sorted(roles), \
            mention
    for mention, identity in (expect.get("actor_identity") or {}).items():
        assert actors[mention]["identity_status"] == identity, mention
    for mention, count in (expect.get("ambiguous_possible_ids") or {}).items():
        assert len(actors[mention]["possible_candidate_ids"]) == count, mention
    for mention, event_id in (expect.get("actor_events") or {}).items():
        assert actors[mention]["event"]["id"] == event_id, mention
    for mention, code in (expect.get("downgrades") or {}).items():
        assert any(item["code"] == code and item.get("value") == mention
                   for item in record["diagnostics"]), mention
    claims = {row["code"]: row for row in record["violation_claims"]["proposals"]}
    for code, status in (expect.get("claims") or {}).items():
        assert claims[code]["status"] == status, code
    for code, nature in (expect.get("claim_natures") or {}).items():
        assert claims[code]["claim_nature"] == nature, code
    for code, failures in (expect.get("claim_failures") or {}).items():
        assert claims[code]["support"]["failures"] == failures, code
    for code in expect.get("independent") or []:
        assert claims[code]["independent"] is True, code
    for code in expect.get("not_independent") or []:
        assert claims[code]["independent"] is False, code
    assert record["screening_merged"]["status"] == expect["merged_status"]
    assert record["screening_merged"]["possible_types"] == expect["merged_possible"]
    assert [row["code"] for row in record["review"]["reasons"]] == expect["review"]
    assert [row["code"] for row in record["review"]["pending_authorization"]] == \
        expect["pending"]
    assert record["phase2"]["status"] == expect["phase2"]
    assert record["phase2"]["executable_triggers"] == expect["executable_triggers"]
    for field in expect.get("unknown_essential") or []:
        assert any(item["field"].startswith(field) and item["essentiality"] == "ESSENTIAL"
                   for item in record["unknowns"]), field
    if "involvement_events" in expect:
        assert record["involvement"]["counts"]["events"] == expect["involvement_events"]
    if expect.get("scope_conflict"):
        assert record["violation_claims"]["scope_conflict"] is True
    if expect.get("injection_suspected"):
        assert record["source"]["instruction_injection"]["suspected"] is True


@pytest.mark.parametrize("case", [c for c in CASES if "expect" in c], ids=lambda c: c["key"])
def test_every_record_stays_advisory_and_offline(case):
    record = run(case)
    assert record["publication_allowed"] is False
    assert record["violation_established"] is False
    assert record["legal_status"] == "NOT_ASSESSED"
    assert record["human_verification_required"] is True
    assert record["review"]["automatic_referral"] is False
    assert record["review"]["review_task_created"] is False
    assert record["review"]["human_review_module_touched"] is False
    assert record["phase2"]["execution_allowed"] is False
    assert record["phase2"]["provider_calls_executed"] == 0
    assert record["phase2"]["phase1_repeat"] is False
    assert record["phase2"]["second_ai_verifier"] is False
    assert record["actors"]["involvement_legally_verified"] is False
    assert record["actors"]["guilt_or_legal_finding_asserted"] is False
    assert record["violation_claims"]["autonomous_enforcement"] is False
    for row in record["violation_claims"]["proposals"]:
        assert row["confirmed_finding"] is False
        assert row["legal_status"] == "NOT_ASSESSED"


@pytest.mark.parametrize("case", [c for c in CASES if "expect" in c], ids=lambda c: c["key"])
def test_every_evidence_excerpt_is_a_verbatim_source_slice(case):
    record = run(case)
    post = base(case)["post"]
    assert record["evidence"]["count"] == len(record["evidence"]["refs"])
    for ref in record["evidence"]["refs"]:
        assert ref["quote"] in post, ref["field"]
    for row in record["actors"]["actors"]:
        assert row["quote"] in post
    for row in record["violation_claims"]["proposals"]:
        assert row["quote"] in post


def test_every_record_carries_the_fifteen_sections():
    record = run(BY_KEY["C5-01"])
    for section in ("source", "relevance", "event", "geography", "candidates", "actors",
                    "involvement", "screening", "screening_merged", "violation_claims",
                    "claim_status", "dates", "evidence", "unknowns", "critical_missing",
                    "review", "phase2", "versions", "outcome"):
        assert section in record, section
    versions = record["versions"]
    assert versions["unified"] == unified.CONTRACT
    assert versions["c5_contract"] == c5c.CONTRACT_VERSION
    assert versions["c5_wire"] == c5c.CONTRACT
    assert versions["c5_prompt"] == c5c.PROMPT_VERSION
    assert versions["actor_resolution"] == "C5_ACTOR_RESOLUTION_20261229_1"
    assert versions["claim_interpretation"] == "C5_CLAIM_INTERPRETATION_20261229_1"
    assert versions["c4_wire"] == C4_WIRE
    assert versions["framework"] == "BAWASLU-AIA-FRAMEWORK-20261221"


def test_a_registry_mismatch_is_refused_rather_than_coerced():
    case = BY_KEY["C5-18"]
    out = layer.run(base(case)["post"], layer.replay_sender(answer(case), candidate_rows=ROWS))
    assert out["ok"] is False
    assert "registry identity" in out["detail"]
    assert out.get("record") is None


def test_a_historical_c4_answer_is_adapted_and_never_presented_as_assessed_c5():
    record = run_c4_answer(PIPE["PL-03"])
    assert record["c5_status"] == unified.COMPATIBILITY
    assert record["actors"]["status"] == "NOT_ASSESSED"
    assert record["violation_claims"]["status"] == "NOT_ASSESSED"
    assert record["actors"]["actors"] == []
    assert record["violation_claims"]["proposals"] == []
    # The C4 findings are still there, unchanged.
    assert record["screening"]["possible_types"] == ["V08"]
    assert record["candidates"]["candidate_count"] >= 1
    assert any(item["code"] == "C5_C4_COMPATIBILITY_ADAPTER"
               for item in record["diagnostics"])


def test_c4_compatibility_uses_the_c4_fold_for_review_and_phase2():
    record = run_c4_answer(PIPE["PL-03"])
    assert record["screening_merged"]["status"] == record["screening"]["status"]
    assert [row["code"] for row in record["review"]["pending_authorization"]] == ["HR02"]
    assert record["phase2"]["status"] == "ELIGIBLE"


def test_hr03_needs_an_essential_gap_inside_an_authorized_matter():
    case = BY_KEY["C5-16"]
    unauthorized = run(case)
    assert unauthorized["review"]["reasons"] == []
    assert [row["code"] for row in unauthorized["review"]["pending_authorization"]] == ["HR02"]
    authorized = run(case, authorized_review=AUTHORIZATION)
    codes = [row["code"] for row in authorized["review"]["reasons"]]
    assert codes == ["HR02", "HR03"]
    hr03 = next(row for row in authorized["review"]["reasons"] if row["code"] == "HR03")
    assert "event.dates" in hr03["fields"]
    assert authorized["review"]["authorized_matter"]["matter_id"] == AUTHORIZATION["matter_id"]
    assert authorized["review"]["review_task_created"] is False


def test_p203_cannot_become_executable_without_the_scope_approval():
    case = BY_KEY["C5-01"]
    unauthorized = run(case)
    assert "P203" in unauthorized["phase2"]["eligible"]
    assert unauthorized["phase2"]["executable_triggers"] == []
    assert unauthorized["phase2"]["scope_authorization"]["established"] is False
    p203 = next(row for row in unauthorized["phase2"]["triggers"] if row["code"] == "P203")
    assert p203["execution_authorization_required"] == unified.P203_APPROVAL
    assert p203["execution_authorized"] is False
    assert p203["execution_allowed"] is False
    authorized = run(case, phase2_authorization=P203_SCOPE)
    assert authorized["phase2"]["executable_triggers"] == ["P203"]
    assert authorized["phase2"]["execution_allowed"] is False
    assert authorized["phase2"]["provider_calls_executed"] == 0


def test_restricted_classification_is_disabled_in_production_without_authorization():
    case = BY_KEY["C5-01"]
    blocked = run(case, classification_mode="PRODUCTION")
    claims = blocked["violation_claims"]
    assert claims["status"] == "NOT_ASSESSED_PENDING_AUTHORIZATION"
    assert claims["possible_types"] == []
    assert claims["restricted_classification"]["applied"] is False
    assert claims["proposals"][0]["status"] == "NOT_ASSESSED_PENDING_AUTHORIZATION"
    assert claims["proposals"][0]["provisional_status"] == "POSSIBLE"
    # No C5 proposal reaches the shortlist. The frozen C4 fold is untouched, so the type the
    # C4 answer itself shortlisted still holds its own pending authorization.
    assert blocked["screening_merged"]["possible_types"] == ["V08"]
    assert [row["code"] for row in blocked["review"]["pending_authorization"]] == ["HR02"]
    assert blocked["violation_claims"]["counts"]["POSSIBLE"] == 0
    allowed = run(case, classification_mode="PRODUCTION",
                  classification_authorization=CLASSIFICATION)
    assert allowed["violation_claims"]["status"] == "POSSIBLE"
    assert allowed["violation_claims"]["restricted_classification"]["applied"] is True
    assert [row["code"] for row in allowed["review"]["pending_authorization"]] == ["HR02"]


def test_evaluation_mode_is_the_offline_default():
    record = run(BY_KEY["C5-01"])
    block = record["violation_claims"]["restricted_classification"]
    assert block["mode"] == "EVALUATION"
    assert block["applied"] is True
    assert block["registry_status"] == "DRAFT_NOT_APPROVED"


def test_the_evaluation_store_persists_separable_sections_and_is_idempotent(tmp_path):
    case = BY_KEY["C5-01"]
    out = layer.run(base(case)["post"],
                    layer.replay_sender(answer(case), candidate_rows=ROWS),
                    persist=True, evaluation_directory=str(tmp_path),
                    persist_kwargs={"test_key": case["key"], "dataset_id": "C5_FIXTURE"})
    written = out["evaluation_record"]
    assert written["written"] is True
    stored = store.read(written["run_id"], str(tmp_path))
    for section in ("source_identity", "raw_model_response", "validated_output",
                    "registry_derived_additions", "candidate_identity_decisions",
                    "violation_category_proposals", "validation_diagnostics",
                    "unresolved_evidence", "versions", "human_review_recommendation_status"):
        assert section in stored, section
    assert stored["source_identity"]["text_stored"] is False
    assert stored["source_identity"]["sha256"] == out["record"]["source"]["sha256"]
    assert stored["raw_model_response"]["contract"] == c5c.CONTRACT
    assert stored["candidate_identity_decisions"]["decisions"]
    assert stored["violation_category_proposals"]["possible_types"] == ["V08"]
    # The same run saved twice rewrites nothing.
    again = store.save(out["record"], raw=answer(case), override_directory=str(tmp_path))
    assert again["written"] is False
    assert again["run_id"] == written["run_id"]
    assert len(store.list_runs(str(tmp_path))) == 1


def test_the_store_is_off_unless_enabled(monkeypatch):
    monkeypatch.delenv(store.ENABLE_ENV, raising=False)
    assert store.enabled() is False
    record = run(BY_KEY["C5-01"])
    assert store.save(record) is None
    monkeypatch.setenv(store.ENABLE_ENV, "1")
    assert store.enabled() is True


def test_a_run_identity_changes_when_the_answer_changes():
    case = BY_KEY["C5-01"]
    record = run(case)
    first = store.run_identity(record, answer(case))
    changed = dict(answer(case), confidence={"relevance": "LOW", "geography": "LOW",
                                             "screening": "LOW", "actors": "LOW"})
    assert store.run_identity(record, changed) != first


def test_the_prompt_is_the_c4_prompt_plus_the_c5_instructions():
    messages = layer.build_messages("probe post")
    system, user = messages[0]["content"], messages[1]["content"]
    assert "PUBLIC PEOPLE (actors)" in system
    assert "POTENTIAL VIOLATION CLAIMS (type_claims)" in system
    assert ("contract: %s" % c5c.CONTRACT) in user
    assert "RELEVANCE CRITERIA" in user and "VIOLATION TYPES" in user
    assert "RESPONSE SCHEMA" in user and user.rstrip().endswith("probe post")
    assert C4_WIRE not in user.split("POST")[0].split("contract:")[1][:60]
    problems = layer.preflight()
    assert problems["problems"] == []


def test_one_attempt_and_no_fallback():
    assert layer.MAX_ATTEMPTS == 1
    case = BY_KEY["C5-01"]
    calls = []

    def send(messages):
        calls.append(1)
        return {"choices": [{"message": {"content": "{not json"}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1}}

    out = layer.run(base(case)["post"], send)
    assert out["ok"] is False
    assert out["attempts"] == 1
    assert len(calls) == 1


def test_a_technical_failure_is_recorded_and_never_becomes_a_review_case():
    record = unified.failed_record("post", ValueError("contract rejected"))
    assert record["status"] == "FAILED"
    assert record["review"]["reasons"] == []
    assert record["review"]["review_task_created"] is False
    assert record["phase2"]["provider_calls_executed"] == 0
    assert record["violation_established"] is False
