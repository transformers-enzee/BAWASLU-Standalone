"""QA-03: AI6 case-lifecycle depth and source-safe recovery regressions.

All tests are offline and use synthetic evidence. They do NOT establish
the currency of actual election-law deadlines or validate live answers.
"""
import re

from app.ai6.presentation import build_contract, repair_after_evidence_removal
from app.ai6.verification import prune_disputed_lines


FOLLOWUP = (
    "Can you explain how Bawaslu handles an alleged election violation "
    "from the initial report until the final decision? Include a practical example."
)


def _answer(body):
    return {
        "title": "Hypothetical Bawaslu report lifecycle",
        "body": body,
        "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [],
        "source_ids": ["WEB-QA03-A", "WEB-QA03-B"],
    }


def test_qa03_lifecycle_followup_requires_supported_procedural_depth():
    contract = build_contract(FOLLOWUP, history=[
        {"question": "What are Bawaslu's responsibilities?"}
    ])
    assert contract["case_lifecycle"] is True
    assert contract["depth"] == "substantial"
    instructions = " ".join(contract["instructions"])
    for term in ("registration", "evidence examination", "classification",
                 "follow-up", "Gakkumdu", "DKPP", "court",
                 "readable evidence", "primary legal text", "hypothetical",
                 "Pemilu", "Pilkada"):
        assert term.lower() in instructions.lower()


def test_qa03_lifecycle_detection_not_forced_on_unrelated_questions():
    for question in (
        "What is the weather in Kuala Lumpur?",
        "How can AI improve detection of social media misinformation?",
        "What are Bawaslu's main responsibilities under Indonesian election law?",
        "Explain the difference between Indonesia and Malaysia.",
    ):
        assert build_contract(question)["case_lifecycle"] is False


def test_qa03_numbering_after_verified_line_removal_preserves_evidence():
    # The disputed second step must be DELETED, never rewritten as fact.
    unsafe = "2. Bawaslu automatically convicts every suspect. [[WEB-QA03-A]]"
    original = _answer(
        "### Practical example: hypothetical case\n\n"
        "1. Report received with testimony. [[WEB-QA03-A]]\n"
        + unsafe + "\n"
        "3. Officers examine available records. [[WEB-QA03-B]]\n"
        "4. Competent authority determines the outcome. [[WEB-QA03-B]]"
    )
    issues = {"status": "UNSUPPORTED_CLAIMS",
              "issues": [{"line_index": 1,
                          "statement": unsafe,
                          "reason": "No source supports automatic convictions."}]}
    pruned = prune_disputed_lines(original, issues)
    assert pruned is not None
    partial, removed = pruned
    assert removed == 1
    repaired = repair_after_evidence_removal(
        partial, original=original, language="English")
    body = repaired["body"]
    assert "**Illustration limitation:**" in body
    assert "only the supported parts" in body
    assert "automatically convicts" not in body
    assert re.findall(r"(?m)^\d+\. ", body) == ["1. ", "2. ", "3. "]
    assert "2. Officers examine available records. [[WEB-QA03-B]]" in body
    assert "3. Competent authority determines the outcome. [[WEB-QA03-B]]" in body
    assert repaired["source_ids"] == ["WEB-QA03-A", "WEB-QA03-B"]
    assert original["body"].count("automatically convicts") == 1


def test_qa03_four_surviving_steps_are_renumbered_without_inventing_missing_steps():
    original = _answer(
        "### Practical example\n\n"
        "2. Initial review. [[WEB-QA03-A]]\n"
        "4. Classification. [[WEB-QA03-A]]\n"
        "5. Conditional referral. [[WEB-QA03-B]]\n"
        "6. Documented follow-up. [[WEB-QA03-B]]"
    )
    fixed = repair_after_evidence_removal(original)
    assert [int(x) for x in re.findall(r"(?m)^(\d+)\. ", fixed["body"])] == [1, 2, 3, 4]
    assert "Initial review" in fixed["body"] and "Documented follow-up" in fixed["body"]
    assert fixed["source_ids"] == original["source_ids"]


def test_qa03_untouched_response_is_not_rewritten_or_expanded():
    original = _answer(
        "### 1. Evidence\n\n"
        "Bawaslu reviews documented evidence. [[WEB-QA03-A]]\n\n"
        "### 2. Referral\n\n"
        "The competent institution determines the applicable process. [[WEB-QA03-B]]"
    )
    fixed = repair_after_evidence_removal(original)
    assert fixed == original


def test_qa03_fenced_code_and_legal_articles_not_modified():
    fenced = _answer("Example:\n\n```text\n2. Preserve literal wording\n4. Preserve literal numbering\n```")
    assert repair_after_evidence_removal(fenced)["body"] == fenced["body"]
    articles = _answer(
        "Article 15 describes a requirement. [[WEB-QA03-A]]\n\n"
        "### 2. Formal examination\n\n"
        "Article 26 has distinct conditions. [[WEB-QA03-B]]"
    )
    assert repair_after_evidence_removal(articles)["body"] == articles["body"]


def test_qa03_direct_case_handling_uses_full_lifecycle_contract():
    for question in (
        "How does Bawaslu handle suspected election violations?",
        "How does Bawaslu handle a report of an election violation?",
        "Bagaimana Bawaslu menangani laporan dugaan pelanggaran pemilu?",
    ):
        contract = build_contract(question)
        assert contract["case_lifecycle"] is True
        assert contract["depth"] == "substantial"


def test_qa03_partial_example_note_follows_question_language():
    original = _answer(
        "### Practical example: alleged violation\n\n"
        "1. Received report. [[WEB-QA03-A]]\n"
        "2. Unverified conviction. [[WEB-QA03-B]]\n"
        "3. Documented follow-up. [[WEB-QA03-A]]"
    )
    surviving = _answer(
        "### Practical example: alleged violation\n\n"
        "1. Received report. [[WEB-QA03-A]]\n"
        "3. Documented follow-up. [[WEB-QA03-A]]"
    )
    for language, expected in (
        ("English", "**Illustration limitation:**"),
        ("Indonesian", "**Batasan ilustrasi:**"),
        ("Malay", "**Had ilustrasi:**"),
    ):
        fixed = repair_after_evidence_removal(
            surviving, original=original, language=language)
        assert expected in fixed["body"]
        assert "Unverified conviction" not in fixed["body"]
        assert "2. Documented follow-up. [[WEB-QA03-A]]" in fixed["body"]
        assert fixed["source_ids"] == surviving["source_ids"]


def test_qa03_unrelated_prune_does_not_warn_about_complete_example():
    original = _answer(
        "2. Unsupported fact outside the example. [[WEB-QA03-A]]\n\n"
        "### Practical example\n\n"
        "1. Intake. [[WEB-QA03-A]]\n"
        "2. Review. [[WEB-QA03-B]]"
    )
    surviving = _answer(
        "### Practical example\n\n"
        "1. Intake. [[WEB-QA03-A]]\n"
        "2. Review. [[WEB-QA03-B]]"
    )
    repaired = repair_after_evidence_removal(
        surviving, original=original, language="English")
    assert "**Illustration limitation:**" not in repaired["body"]
    assert repaired["source_ids"] == original["source_ids"]


def test_qa03_no_prune_preserves_original_even_with_source_draft():
    original = _answer(
        "### Practical example\n\n"
        "1. Report. [[WEB-QA03-A]]\n"
        "2. Review. [[WEB-QA03-B]]"
    )
    assert repair_after_evidence_removal(
        original, original=original, language="English") == original
