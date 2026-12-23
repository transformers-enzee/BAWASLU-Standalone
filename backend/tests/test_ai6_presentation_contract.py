"""AI-6 Stage C: provisional five-question QA writing contract.

These tests protect formatting and integration behaviour, NOT factual answer
correctness or a user-approved Golden Answer Quality Baseline. No paid calls.
"""
import json
from pathlib import Path

import httpx
from app.ai5 import engine
from app.ai6.language import preferred_language
from app.ai6.presentation import (
    build_contract, remove_adjacent_exact_duplicate_prose,
    repair_after_evidence_removal,
)
from app.ai6.reasoning import synthesize


FIXTURES = Path(__file__).with_name("fixtures") / "ai6_stage_c_contracts.json"


def scenarios():
    return json.loads(FIXTURES.read_text(encoding="utf-8"))


def test_all_five_phase_one_scenarios_have_stable_quality_contracts():
    tests = scenarios()
    assert len(tests) == 5
    for case in tests:
        history = [{"question": "How does Bawaslu supervise online elections?",
                    "answer": "Documented public research."}] if case["has_prior"] else ()
        contract = build_contract(case["question"], history=history)
        assert contract["kind"] == case["expected_kind"], case["id"]
        assert contract["depth"] == case["expected_depth"], case["id"]
        assert contract["is_followup"] is case["has_prior"], case["id"]
        assert preferred_language(case["question"]) == case["expected_language"]
        assert len(contract["instructions"]) >= 6
        assert not any("maximum words" in x.lower() for x in contract["instructions"])
    assert build_contract(tests[4]["question"])["compared_countries"] == [
        "Indonesia", "Malaysia", "Hong Kong"]


def test_depth_is_adaptive_without_hard_limits_or_forced_bawaslu_topic():
    concise = build_contract("Please explain climate trends briefly.")
    thorough = build_contract("Compare the detailed climate trends in Indonesia and Malaysia.")
    generic = build_contract("Explain how temperature is measured.")
    assert concise["depth"] == "concise_but_complete"
    assert thorough["depth"] == "substantial"
    assert generic["kind"] == "general_explanation"
    assert "Bawaslu" not in str(generic)
    assert "Do NOT force a word limit" in " ".join(generic["instructions"])


def test_only_adjacent_identical_long_prose_is_removed_without_losing_evidence():
    repeated = (
        "The Bawaslu officers reviewed the documented public evidence, "
        "checked the timing and jurisdiction, and distinguished the "
        "allegation from a final legal determination. [[WEB-ABC-01]]"
    )
    distinct = (
        "The related complaints were referred to the legally competent "
        "institution for additional review. [[WEB-DEF-02]]"
    )
    answer = {"title": "Election oversight", "body":
              repeated + "\n\n" + repeated + "\n\n" + distinct,
              "draft": "Detailed draft.", "source_ids": ["WEB-ABC-01","WEB-DEF-02"]}
    corrected = remove_adjacent_exact_duplicate_prose(answer)
    assert corrected["body"].count(repeated) == 1
    assert distinct in corrected["body"]
    assert corrected["source_ids"] == answer["source_ids"]
    assert corrected["draft"] == answer["draft"]
    assert answer["body"].count(repeated) == 2
    untouched = {"body": repeated + "\n\n" + distinct}
    assert remove_adjacent_exact_duplicate_prose(untouched) is untouched


def test_lists_tables_and_code_remain_unchanged_even_when_repeated():
    list_item = "- " + "A relevant point with distinct legal provenance. " * 5
    code = "```python\nprint(1)\n```"
    for body in (list_item+"\n\n"+list_item,
                 "# Heading\n\n# Heading", code+"\n\n"+code):
        original = {"body": body}
        assert remove_adjacent_exact_duplicate_prose(original) is original


def test_synthesis_receives_editorial_contract_and_preserves_research(monkeypatch):
    cases = scenarios()
    posted = []
    output = {"title": "Oversight", "body":
              "Bawaslu reviews reported violations. [[WEB-TEST-1]]",
              "draft": "", "table": {"title": "", "columns": [], "rows": []},
              "open_questions": [], "source_ids": ["WEB-TEST-1"]}

    class Response:
        status_code = 200
        def json(self):
            return {"raw": output}

    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def post(self, url, json, headers):
            posted.append(json)
            return Response()

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text", lambda payload: json.dumps(payload["raw"]))
    sources = [{"id": "WEB-TEST-1", "type": "PUBLIC_OFFICIAL",
                "read_status": "READ", "url": "https://example.org/source",
                "excerpt": "Bawaslu reviews reports of alleged election violations."}]
    cfg = {"question": cases[4]["question"], "mode": "GENERAL_RESEARCH",
           "action_mode": "OPERATIONAL", "source_mode": "WEB_ONLY",
           "today": "2026-12-23", "recent": False,
           "source_support_audit_required": False}
    result, status = synthesize(cfg, sources, "READ_SOURCES_AVAILABLE",
                                {}, "offline-key", "offline-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert result["source_ids"] == ["WEB-TEST-1"]
    assert "[[WEB-TEST-1]]" in result["body"]
    assert len(posted) == 1  # Never add an aesthetic model call by default.
    context = json.loads(posted[0]["input"][1]["content"])
    contract = context["presentation_contract"]
    assert contract["kind"] == "comparative"
    assert contract["depth"] == "substantial"
    assert "Hong Kong" in contract["compared_countries"]
    assert "evidence" in posted[0]["input"][0]["content"].lower()
    assert posted[0]["store"] is False



def test_source_pruning_reflows_qa3_section_and_preserves_citations():
    original = {"body": (
        "### 1. Finding content\n\nReviewers check public posts. [[WEB-ONE]]\n\n"
        "### 2. Detecting possible risk patterns\n\n\n"
        "AI can flag repeated posting patterns for human review.\n\n\n"
        "### 3. Empty removed section\n\n\n"
        "### 4. Evidence retention\n\nKeep original URLs and dates. [[WEB-TWO]]"
    ), "source_ids": ["WEB-ONE", "WEB-TWO"],
        "table": {"title": "", "columns": [], "rows": []}}
    repaired = repair_after_evidence_removal(original)
    assert "### 3. Empty removed section" not in repaired["body"]
    assert "### 2. Detecting possible risk patterns\n\nAI can" in repaired["body"]
    assert "\n\n\n" not in repaired["body"]
    assert "[[WEB-ONE]]" in repaired["body"]
    assert "[[WEB-TWO]]" in repaired["body"]
    assert repaired["source_ids"] == original["source_ids"]
    assert "\n\n\n" in original["body"]


def test_source_pruning_does_not_rewrite_fenced_code():
    fence = chr(96) * 3
    original = {"body": "### Example\n\n" + fence + "python\n\nprint('ok')\n" + fence,
                "source_ids": []}
    repaired = repair_after_evidence_removal(original)
    assert repaired["body"] == original["body"]
    assert repaired["source_ids"] == original["source_ids"]
