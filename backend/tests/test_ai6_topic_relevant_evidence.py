"""AI6 general topic relevance across EN/ID/MY and unrelated subjects.

No runtime WWW/model, source fabrication, QA-prompt-specific answers, AI5 or
DANIA changes. A literal quote may be displayed only if actually READ.
"""
import pytest

from app.ai6 import evidence_guidance, recovery


def readable(sid, passage):
    return {"id": sid, "type": "PUBLIC_OFFICIAL", "read_status": "READ",
            "url": "https://example.org/reports/" + sid,
            "excerpt": passage, "title": "Readable public report"}


EN = ("Does the election authority have supervisory offices outside "
      "Indonesia? Which countries and cities, and what are their duties?")
ID = ("Apakah ada kantor pengawas pemilu di luar negeri? "
      "Sebutkan negara dan kota serta tugas mereka.")
MY = ("Di manakah pejabat pemantauan pilihan raya di luar negara? "
      "Apakah tanggungjawabnya di bandar tersebut?")

GEO_EN = readable("WEB-GEO-1", (
    "Overseas election supervision offices coordinate checks and issue "
    "reports covering electoral procedures in foreign cities. "
    "Overseas election supervision offices coordinate checks and issue "
    "reports covering electoral procedures in foreign cities."))
GEO_ID = readable("WEB-GEO-2", (
    "Kantor pengawas pemilu di luar negeri bertugas mengawasi proses "
    "pemilihan dan melaporkan kegiatan di kota setempat. "
    "Kantor pengawas pemilu di luar negeri bertugas mengawasi proses "
    "pemilihan dan melaporkan kegiatan di kota setempat."))
GEO_MY = readable("WEB-GEO-3", (
    "Pejabat pemantauan pilihan raya luar negara menjalankan tugas "
    "penyeliaan dan menyelaras laporan di beberapa bandar. "
    "Pejabat pemantauan pilihan raya luar negara menjalankan tugas "
    "penyeliaan dan menyelaras laporan di beberapa bandar."))
DOMESTIC = readable("WEB-DOMESTIC", (
    "The election authority supervises elections in the region and "
    "performs general institutional duties throughout the process. "
    "The election authority supervises elections in the region and "
    "performs general institutional duties throughout the process."))


@pytest.mark.parametrize("question,source,language", [
    (EN, GEO_EN, "English"),
    (ID, GEO_ID, "Indonesian"),
    (MY, GEO_MY, "Malay"),
])
def test_location_question_can_use_actual_topic_relevant_read_evidence(
        question, source, language):
    result = recovery.bounded_read_excerpts(
        question, [DOMESTIC, source], language)
    assert result is not None
    assert result["source_ids"] == [source["id"]]
    assert "[[" + source["id"] + "]]" in result["body"]
    for line in result["body"].splitlines():
        if line.startswith("“"):
            quote = line.split("”")[0].lstrip("“")
            assert quote in source["excerpt"]
    assert "EVIDENCE_LIMITED" not in result["title"]


@pytest.mark.parametrize("question", [EN, ID, MY])
def test_generic_domestic_duties_cannot_replace_overseas_requested_subject(
        question):
    assert recovery.bounded_read_excerpts(
        question, [DOMESTIC], "English") is None


def test_generic_research_institute_question_not_bawaslu_specific():
    question = ("Which cities host research institutes, and "
                "what are their responsibilities?")
    source = readable("WEB-INSTITUTE", (
        "Research institutes in coastal cities conduct monitoring and "
        "are responsible for collecting environmental data. "
        "Research institutes in coastal cities conduct monitoring and "
        "are responsible for collecting environmental data."))
    result = recovery.bounded_read_excerpts(
        question, [source], "English")
    assert result is not None
    assert result["source_ids"] == ["WEB-INSTITUTE"]


def test_two_facet_question_is_not_rejected_by_fixed_three_facet_requirement():
    question = "Which cities host research institutes?"
    source = readable("WEB-TWO", (
        "The research institutes operate in coastal cities and "
        "publish regular observations for the public. "
        "The research institutes operate in coastal cities and "
        "publish regular observations for the public."))
    result = recovery.bounded_read_excerpts(
        question, [source], "English")
    assert result is not None


def test_unread_or_private_sources_never_admitted_after_improvement():
    source = {**GEO_EN, "type": "PRIVATE_INTERNAL"}
    assert recovery.bounded_read_excerpts(EN, [source], "English") is None
    source = {**GEO_EN, "read_status": "SNIPPET_ONLY"}
    assert recovery.bounded_read_excerpts(EN, [source], "English") is None


def test_guidance_ranks_scoped_evidence_above_general_statutory_page():
    rows = evidence_guidance.focus(
        EN, [DOMESTIC, GEO_EN], max_sources=2)
    assert rows
    assert rows[0]["id"] == "WEB-GEO-1"


def test_guidance_remains_evidence_only_not_ground_truth():
    rows = evidence_guidance.focus(EN, [GEO_EN])
    assert rows and rows[0]["source_role"] == (
        "READ_PUBLIC_PASSAGE_NOT_A_VERIFICATION")
    assert "countries" in evidence_guidance.general_answer_contract(
        EN, True)["latest_question"]
