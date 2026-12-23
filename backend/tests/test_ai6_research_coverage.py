"""AI-6 Stage B: bounded per-country and legal primary-source read tests."""
from unittest.mock import Mock

from app.ai6.quality import (
    country_coverage, gaps_to_research, is_legal_request, primary_legal_evidence,
)
from app.ai6.research import collect_public

COMPARE = ("Compare the challenges of monitoring election-related social media "
           "activities in Indonesia, Malaysia, and Hong Kong. Explain differences "
           "and practical recommendations for Bawaslu.")
LEGAL = ("What are the main responsibilities of Bawaslu under Indonesian "
         "election laws? Cite the relevant legal articles.")


def page(sid, title, excerpt, url):
    return {"id": sid, "title": title, "excerpt": excerpt,
            "url": url, "type": "PUBLIC_OFFICIAL", "read_status": "READ"}


ID = page("WEB-ID", "Bawaslu election monitoring Indonesia",
          "Bawaslu conducts election cyber patrols in Indonesia.",
          "https://bawaslu.go.id/berita/election")
MY = page("WEB-MY", "Malaysia general election monitoring",
          "The Election Commission of Malaysia receives reports.",
          "https://spr.gov.my/news")
HK = page("WEB-HK", "Hong Kong Electoral Affairs Commission",
          "The Electoral Affairs Commission oversees Hong Kong election advertising.",
          "https://www.eac.hk/en/guidelines/")
PRIMARY = page("WEB-LAW", "UU Nomor 7 Tahun 2017",
               "Undang-Undang Nomor 7 Tahun 2017 Pasal 93 mengatur tugas Bawaslu.",
               "https://peraturan.bpk.go.id/Details/37644")


def run(q, provider, filler):
    return collect_public(q, as_of="2026-12-23", key="offline-only",
                          model="synthetic", base="https://example.invalid/v1",
                          provider=provider, gap_filler=filler,
                          public_guard=lambda text: True)


def test_missing_third_country_triggers_read_page_recovery():
    provider = Mock(return_value={"status": "READ_SOURCES_AVAILABLE",
                                  "sources": [ID, MY], "attempts": []})
    filler = Mock(return_value={"sources": [HK], "attempts": []})
    result = run(COMPARE, provider, filler)
    assert len(result["sources"]) == 3
    assert result["country_coverage"]["missing_read_evidence"] == []
    assert result["ai6_gap_research"] == "ATTEMPTED"
    args = filler.call_args.args
    assert "Hong Kong" in " ".join(args[1])
    assert all(s["read_status"] == "READ" for s in result["sources"])
    assert result["legal_evidence"]["requested"] is False


def test_unread_hong_kong_snippet_never_satisfies_comparison():
    unread = {**HK, "read_status": "SNIPPET_ONLY"}
    provider = Mock(return_value={"status": "READ_SOURCES_AVAILABLE",
                                  "sources": [ID, MY]})
    filler = Mock(return_value={"sources": [unread], "attempts": []})
    result = run(COMPARE, provider, filler)
    assert [x["id"] for x in result["sources"]] == ["WEB-ID", "WEB-MY"]
    assert result["country_coverage"]["missing_read_evidence"] == ["Hong Kong"]


def test_no_filler_call_when_every_country_has_readable_evidence():
    filler = Mock()
    provider = Mock(return_value={"status": "READ_SOURCES_AVAILABLE",
                                  "sources": [ID, MY, HK]})
    result = run(COMPARE, provider, filler)
    assert result["ai6_gap_research"] == "NOT_NEEDED"
    filler.assert_not_called()


def test_legal_primary_rescue_is_country_appropriate():
    provider = Mock(return_value={"status": "READ_SOURCES_AVAILABLE",
                                  "sources": [ID]})
    filler = Mock(return_value={"sources": [PRIMARY], "attempts": []})
    result = run(LEGAL, provider, filler)
    assert result["legal_evidence"]["requested"] is True
    assert result["legal_evidence"]["primary_statute_read"] is True
    assert "Pasal 93" in result["sources"][-1]["excerpt"]
    assert "Articles 93" in " ".join(filler.call_args.args[1])


def test_nonlegal_general_research_does_not_add_search_calls():
    provider = Mock(return_value={"status": "READ_SOURCES_AVAILABLE",
                                  "sources": [MY]})
    filler = Mock()
    result = run("What are the basics of weather forecasts?", provider, filler)
    assert result["ai6_gap_research"] == "NOT_NEEDED"
    filler.assert_not_called()


def test_gap_failure_uses_original_readable_sources_without_inventing():
    provider = Mock(return_value={"status": "READ_SOURCES_AVAILABLE",
                                  "sources": [ID, MY]})
    filler = Mock(side_effect=RuntimeError("sensitive token"))
    result = run(COMPARE, provider, filler)
    assert result["ai6_gap_research"] == "UNAVAILABLE"
    assert result["country_coverage"]["missing_read_evidence"] == ["Hong Kong"]
    assert "sensitive token" not in str(result)


def test_nonprimary_official_blog_is_not_statutory_primary_document():
    assert primary_legal_evidence([ID]) is False
    assert primary_legal_evidence([PRIMARY]) is True
    assert is_legal_request(LEGAL) is True
    assert country_coverage(COMPARE, [ID, MY])["missing_read_evidence"] == ["Hong Kong"]
    assert gaps_to_research(COMPARE, [ID, MY])



def test_law_metadata_page_is_not_primary_enacted_article():
    metadata = page("WEB-LAWINFO", "UU Nomor 7 Tahun 2017",
                    "This regulation concerns Indonesian general elections.",
                    "https://peraturan.bpk.go.id/Details/37644")
    assert primary_legal_evidence([metadata]) is False
    assert primary_legal_evidence([PRIMARY]) is True


def test_bawaslu_official_duties_recovery_runs_even_with_statute_metadata():
    from app.ai6.legal import has_official_duties
    overview = page("WEB-DUTIES", "Tugas, Wewenang, dan Kewajiban",
                    "Bawaslu bertugas menyusun standar tata laksana pengawasan "
                    "dan melakukan pencegahan dan penindakan pelanggaran Pemilu.",
                    "https://bawaslu.go.id/id/profil/tugas-wewenang-dan-kewajiban")
    provider = Mock(return_value={"status": "READ_SOURCES_AVAILABLE",
                                  "sources": [ID, PRIMARY], "attempts": []})
    filler = Mock(return_value={"sources": [overview], "attempts": []})
    result = run(LEGAL, provider, filler)
    assert has_official_duties(result["sources"]) is True
    assert "Tugas Wewenang dan Kewajiban" in " ".join(filler.call_args.args[1])
    assert result["ai6_gap_research"] == "ATTEMPTED"



def test_live_default_provider_reads_verified_bawaslu_profile_if_search_misses(
        monkeypatch):
    from app.ai5 import web as public_web
    from app.unified_ai import web as reader
    official = page("WEB-TEMP", "Tugas, Wewenang, dan Kewajiban Bawaslu",
                    "Bawaslu bertugas menyusun standar tata laksana pengawasan "
                    "dan melakukan pencegahan dan penindakan terhadap pelanggaran "
                    "Pemilu. Bawaslu mengawasi tahapan pemilu.",
                    "https://bawaslu.go.id/id/profil/tugas-wewenang-dan-kewajiban")
    opened = []

    monkeypatch.setattr(public_web, "research", lambda *a: {
        "status": "NO_READABLE_PAGES", "sources": [], "attempts": []})
    monkeypatch.setattr(public_web, "fill_answer_gaps", lambda *a: {
        "sources": [], "attempts": []})

    def read_page(record):
        opened.append(record["url"])
        return dict(official)

    monkeypatch.setattr(reader, "read_page", read_page)
    result = collect_public(
        LEGAL, as_of="2026-12-23", key="synthetic", model="offline",
        base="https://example.invalid/v1", public_guard=lambda x: True)
    assert result["ai6_direct_official_duties_read"] == "READ"
    assert result["status"] == "READ_SOURCES_AVAILABLE"
    assert result["sources"][0]["id"].startswith("WEB-AI6-DUTIES-")
    assert "Bawaslu bertugas" in result["sources"][0]["excerpt"]
    assert opened == ["https://bawaslu.go.id/id/profil/tugas-wewenang-dan-kewajiban"]


def test_unsafe_unread_duties_page_never_enters_evidence(monkeypatch):
    from app.ai5 import web as public_web
    from app.unified_ai import web as reader
    monkeypatch.setattr(public_web, "research", lambda *a: {
        "status": "NO_READABLE_PAGES", "sources": []})
    monkeypatch.setattr(public_web, "fill_answer_gaps", lambda *a: {
        "sources": []})
    monkeypatch.setattr(reader, "read_page", lambda *a: {
        "read_status": "SNIPPET_ONLY", "type": "PUBLIC_OFFICIAL",
        "excerpt": "Bawaslu bertugas menyusun standar tata laksana pengawasan"})
    result = collect_public(
        LEGAL, as_of="2026-12-23", key="synthetic", model="offline",
        base="https://example.invalid/v1", public_guard=lambda x: True)
    assert result["ai6_direct_official_duties_read"] == "UNAVAILABLE"
    assert result["sources"] == []
    assert result["status"] == "NO_READABLE_PAGES"
