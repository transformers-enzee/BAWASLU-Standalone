"""QA-04B plenary follow-up: retain authorized public context and read later law.

Offline regression only; this does NOT represent a live Render acceptance run.
"""
from app.ai5 import engine as ai5_engine, web as ai5_web
from app.ai6 import context, law_sources, presentation, procedure
from app.ai6.research import collect_public

QA04 = (
    "Jelaskan bagaimana Bawaslu menangani laporan dugaan pelanggaran Pemilu "
    "dari tahap penerimaan hingga tindak lanjut. "
    "Sertakan dasar hukum dan contoh kasus."
)
QA04B = (
    "Berdasarkan penjelasan sebelumnya, apa perbedaan antara rapat pleno hasil "
    "kajian awal dan rapat pleno hasil pemeriksaan? Jelaskan fungsi, waktu "
    "pelaksanaan, dan hasil masing-masing tahap berdasarkan Perbawaslu "
    "Nomor 7 Tahun 2022."
)
IDENTITY = (
    "PERATURAN BADAN PENGAWAS PEMILIHAN UMUM REPUBLIK INDONESIA "
    "NOMOR 7 TAHUN 2022 TENTANG PENANGANAN TEMUAN DAN LAPORAN "
    "PELANGGARAN PEMILIHAN UMUM"
)
LATE_ARTICLES = (
    "Pasal 35\n(1) Tim klarifikasi ditetapkan dalam keputusan.\n"
    "Pasal 36\n(1) Kajian dugaan pelanggaran memuat kasus posisi, "
    "daftar bukti, fakta dan analisis, kesimpulan dan rekomendasi. "
    "(2) Kajian dituangkan dalam Formulir Model B.13. "
    "(3) Kajian sebagaimana dimaksud pada ayat (1) diputuskan "
    "dalam rapat pleno Bawaslu.\n"
    "Pasal 37\n(1) Hasil kajian terhadap dugaan Pelanggaran Pemilu "
    "dikategorikan sebagai Pelanggaran Pemilu atau bukan Pelanggaran Pemilu. "
    "(2) Pelanggaran Kode Etik, Administratif, dan Tindak Pidana Pemilu. "
    "(3) Bukan Pelanggaran Pemilu meliputi Temuan atau Laporan tidak "
    "terbukti sebagai Pelanggaran Pemilu atau pelanggaran lainnya.\n"
    "Pasal 38\n(1) Laporan memenuhi syarat dapat dilimpahkan.\n"
    "Pasal 47\n(1) Tindak pidana diteruskan kepada penyidik.\n"
    "Pasal 48\n(1) Temuan atau Laporan tidak terbukti dihentikan. "
    "(2) Penghentian Temuan atau Laporan dugaan pelanggaran "
    "diputuskan dalam rapat pleno.\n"
    "Pasal 49\n(1) Bawaslu merekomendasikan dugaan pelanggaran "
    "peraturan perundang-undangan lainnya kepada pihak berwenang. "
    "(2) Rekomendasi dugaan pelanggaran peraturan perundang-undangan "
    "diputuskan dalam rapat pleno Bawaslu.\n"
    "Pasal 50\n(1) Status penanganan diumumkan.\n"
)


def early():
    return {
        "id": law_sources.SOURCE_ID, "read_status": "READ",
        "type": "PUBLIC_OFFICIAL", "url": law_sources.OFFICIAL_PDF,
        "resolved_url": law_sources.OFFICIAL_PDF,
        "title": "Perbawaslu Nomor 7 Tahun 2022 — Pasal 15-17",
        "document_type": "PDF_VERIFIED_SELECTED_ARTICLE_PAGES",
        "basis": "LIVE_PRIMARY_PDF_PROVISION_READ",
        "excerpt": (
            "Perbawaslu 7 Tahun 2022. Pasal 15 kajian awal atas Laporan "
            "meneliti syarat formal dan materiil. Pasal 16 hasil kajian awal "
            "diputuskan melalui rapat pleno. Pasal 17 buku register Laporan "
            "dan diberi nomor registrasi. "
        ),
    }


def later():
    text = law_sources._extract_verified_followup_articles(
        IDENTITY, LATE_ARTICLES)
    assert text is not None
    return {
        "id": law_sources.FOLLOWUP_SOURCE_ID, "read_status": "READ",
        "type": "PUBLIC_OFFICIAL", "url": law_sources.JDIH_PDF,
        "resolved_url": law_sources.JDIH_PDF,
        "title": "Perbawaslu 7/2022 Pasal 36,37,48,49",
        "document_type": "PDF_VERIFIED_PLENARY_ARTICLE_PAGES",
        "basis": "LIVE_PRIMARY_PDF_PROVISION_READ",
        "excerpt": text,
    }


def test_qa04b_exact_indonesian_question_recognized():
    assert context.is_plenary_followup(QA04B)
    old = {"question": QA04, "sources": [early()]}
    query, anchor = context.research_query(QA04B, [old])
    assert anchor is old
    assert QA04B in query
    assert "Bawaslu election supervision in Indonesia" in query
    assert QA04 not in query  # prior question never becomes public search text
    assert context.append_prior_public_sources([later()], anchor)[1]["id"] == (
        law_sources.SOURCE_ID)


def test_qa04b_unrelated_prior_topic_does_not_leak():
    unrelated = {"question": "How do bank loans work?",
                 "sources": [early()]}
    query, anchor = context.research_query(QA04B, [unrelated])
    assert query == QA04B and anchor is None
    switched = [{"question": QA04, "sources": [early()]},
                {"question": "Explain software deployments", "sources": []}]
    query, anchor = context.research_query(QA04B, switched)
    assert anchor is None and query == QA04B


def test_qa04b_individual_stage_questions_do_not_force_comparison():
    for question in (
        "Jelaskan hasil kajian awal berdasarkan Perbawaslu Nomor 7 Tahun 2022.",
        "Jelaskan pleno kajian awal berdasarkan Perbawaslu Nomor 7 Tahun 2022.",
        "How does Bawaslu monitor social media?",
    ):
        assert not context.is_plenary_followup(question)


def test_qa04b_official_article_extraction_validates_four_provisions():
    excerpt = law_sources._extract_verified_followup_articles(
        IDENTITY, LATE_ARTICLES)
    assert excerpt is not None
    assert all("Pasal " + str(n) in excerpt
               for n in (36, 37, 48, 49))
    assert "Pasal 35" not in excerpt
    assert "Pasal 38" not in excerpt
    assert "Pasal 47" not in excerpt
    assert "Pasal 50" not in excerpt
    assert law_sources._extract_verified_followup_articles(
        IDENTITY.replace("7 TAHUN 2022", "7 TAHUN 2018"),
        LATE_ARTICLES) is None
    assert law_sources._extract_verified_followup_articles(
        IDENTITY, LATE_ARTICLES.replace(
            "diputuskan dalam rapat pleno Bawaslu.\nPasal 37",
            "ditetapkan melalui diskusi.\nPasal 37")) is None
    assert law_sources._extract_verified_followup_articles(
        IDENTITY, LATE_ARTICLES.replace(
            "Pasal 49\n", "Rujukan Pasal 49 di bagian lain.\n")) is None
    assert law_sources._extract_verified_followup_articles(
        IDENTITY, "Peraturan Bawaslu Pasal 36 Pasal 37 Pasal 48 Pasal 49"
    ) is None


def test_qa04b_verified_primary_reader_preserves_source_url(monkeypatch):
    attempts = []
    def fetch(url):
        attempts.append(url)
        return None if url == law_sources.OFFICIAL_PDF else b"%PDF-fake"
    monkeypatch.setattr(law_sources, "_fetch_pdf_bytes", fetch)
    monkeypatch.setattr(law_sources, "_pdf_followup_page_text",
                        lambda raw: (IDENTITY, LATE_ARTICLES))
    source = law_sources.read_primary_plenary_provisions()
    assert source is not None
    assert attempts == [law_sources.OFFICIAL_PDF, law_sources.JDIH_PDF]
    assert source["url"] == law_sources.JDIH_PDF
    assert source["read_status"] == "READ"
    assert source["id"] == law_sources.FOLLOWUP_SOURCE_ID
    assert "Pasal 49" in source["excerpt"]


def test_qa04b_incomplete_pdf_cannot_be_marked_read(monkeypatch):
    monkeypatch.setattr(law_sources, "_fetch_pdf_bytes",
                        lambda url: b"%PDF-fake")
    monkeypatch.setattr(law_sources, "_pdf_followup_page_text",
                        lambda raw: (IDENTITY, LATE_ARTICLES.replace(
                            "Pasal 48\n", "A reference mentions Pasal 48.\n")))
    assert law_sources.read_primary_plenary_provisions() is None


def test_qa04b_research_gets_both_read_primary_sources(monkeypatch):
    monkeypatch.setattr(ai5_web, "research",
                        lambda *args: {"status": "NO_READABLE_PAGES",
                                       "sources": []})
    monkeypatch.setattr(ai5_web, "fill_answer_gaps",
                        lambda *args: {"sources": [], "attempts": []})
    monkeypatch.setattr(law_sources, "read_primary_process_provisions", early)
    monkeypatch.setattr(law_sources, "read_primary_plenary_provisions", later)
    result = collect_public(
        QA04B, as_of="2026-12-23", key="test", model="offline",
        base="https://example.invalid/v1")
    assert result["ai6_direct_primary_pdf_read"] == "READ"
    assert result["ai6_direct_later_plenary_pdf_read"] == "READ"
    assert [s["id"] for s in result["sources"]][:2] == [
        law_sources.FOLLOWUP_SOURCE_ID, law_sources.SOURCE_ID]
    assert result["read_count"] == 2


def test_qa04b_injected_provider_is_never_online(monkeypatch):
    monkeypatch.setattr(
        law_sources, "read_primary_plenary_provisions",
        lambda: (_ for _ in ()).throw(
            AssertionError("Injected provider must remain offline")))
    data = collect_public(
        QA04B, as_of="2026-12-23", key="test", model="offline",
        base="https://example.invalid/v1",
        provider=lambda *args: {"sources": [], "status": "NO_READABLE_PAGES"},
        gap_filler=lambda *args: {"sources": [], "attempts": []})
    assert data["sources"] == []
    assert data["ai6_direct_later_plenary_pdf_read"] == "NOT_NEEDED"


def test_qa04b_model_packet_keeps_all_four_actual_provisions():
    sources = [later(), early()]
    packet = procedure.enrich_model_packet(
        {"question": QA04B},
        sources, ai5_engine.model_sources({"question": QA04B}, sources))
    late_packet = next(row for row in packet
                       if row["id"] == law_sources.FOLLOWUP_SOURCE_ID)
    assert late_packet["source_role"] == "verified_read_primary_plenary_articles"
    assert "Pasal 36" in late_packet["excerpt"]
    assert "Pasal 37" in late_packet["excerpt"]
    assert "Pasal 48" in late_packet["excerpt"]
    assert "Pasal 49" in late_packet["excerpt"]
    guide = " ".join(presentation.build_contract(
        QA04B, history=[{"question": QA04}])["instructions"]).lower()
    assert "article 36" in guide
    assert "49(2)" in guide
    assert "both stages" in guide


def test_qa04b_historical_2022_law_is_not_current_news():
    assert context.is_stable_plenary_law_followup(QA04B)
    for query in (
        QA04B + " Apakah ada perubahan terbaru?",
        QA04B + " What is the latest amendment?",
        QA04B.replace("2022", "2026"),
    ):
        assert not context.is_stable_plenary_law_followup(query)


def test_qa04b_same_primary_pdf_url_preserves_distinct_article_passages():
    old = early()
    new = later()
    old["url"] = law_sources.JDIH_PDF
    old["resolved_url"] = law_sources.JDIH_PDF
    current = [new]
    merged = context.append_prior_public_sources(
        current, {"question": QA04, "sources": [old]})
    assert [row["id"] for row in merged] == [
        law_sources.FOLLOWUP_SOURCE_ID, law_sources.SOURCE_ID]
    assert "Pasal 17" in merged[1]["excerpt"]
    assert "Pasal 49" in merged[0]["excerpt"]
    # The exception must be narrow. Generic duplicate URL cases stay deduped.
    duplicate = {**old, "id": "WEB-UNRELATED-DUPLICATE"}
    assert context.append_prior_public_sources(
        current, {"question": QA04, "sources": [duplicate]}) == current


def test_qa04b_later_plenary_provisions_survive_saved_chat_truncation():
    from app.ai6 import history

    source = later()
    # Earlier 2,800-character history limit would silently drop Article 49.
    source["excerpt"] = (
        "Pasal 36 " + "Bukti pemeriksaan dan analisis. " * 135
        + "Pasal 37 Hasil kajian dapat dibuktikan atau tidak. "
        + "Pasal 48 Pleno memutuskan penghentian. "
        + "Pasal 49 Rekomendasi undang-undang lain diputuskan pleno.")
    stored = history._public_sources([source])
    assert len(stored) == 1
    assert "Pasal 49" in stored[0]["excerpt"]
    assert stored[0]["document_type"] == "PDF_VERIFIED_PLENARY_ARTICLE_PAGES"
    assert len(stored[0]["excerpt"]) > 2800
    generic = {**source, "id": "WEB-GENERIC",
               "document_type": "HTML"}
    assert len(history._public_sources([generic])[0]["excerpt"]) == 2800



def test_qa04b_saved_history_keeps_both_complete_primary_law_groups():
    from app.ai6 import history

    old = early()
    late = later()
    old["excerpt"] = (
        "Pasal 15 " + "Kajian awal beserta syarat formal dan materiil. " * 95
        + "Pasal 16 hasil kajian awal diputuskan melalui rapat pleno. "
        + "Pasal 17 buku register dan nomor registrasi."
    )
    assert len(old["excerpt"]) > 2800
    retained = history._public_sources([old, late])
    assert len(retained) == 2
    assert retained[0]["excerpt"].endswith(
        "Pasal 17 buku register dan nomor registrasi.")
    assert retained[0]["basis"] == "LIVE_PRIMARY_PDF_PROVISION_READ"
    assert "Pasal 49" in retained[1]["excerpt"]
    assert history._public_sources([{**old, "basis": "SEARCH_SNIPPET"}])[0][
        "excerpt"] == old["excerpt"][:2800]


def test_qa04b_html_mentions_do_not_block_actual_primary_pdf_read(monkeypatch):
    from app.ai6 import plenary_recovery
    fake_legal_page = {
        "id": "WEB-DISCOVERY-1",
        "type": "PUBLIC_OFFICIAL",
        "read_status": "READ",
        "url": law_sources.OFFICIAL_PDF,
        "title": "Official link summary",
        "excerpt": (
            "Pasal 15 kajian awal. Pasal 16 hasil kajian awal "
            "diputuskan dalam rapat pleno. Pasal 17 proses registrasi. "
            "This is a summary, not the enacted article text."),
    }
    assert procedure.has_primary_report_sequence([fake_legal_page])
    monkeypatch.setattr(ai5_web, "research", lambda *a: {
        "status": "READ_SOURCES_AVAILABLE", "sources": [fake_legal_page]})
    monkeypatch.setattr(ai5_web, "fill_answer_gaps", lambda *a: {
        "sources": [], "attempts": []})
    calls = []
    def fetch_early():
        calls.append("EARLY")
        return early()
    def fetch_later():
        calls.append("LATER")
        return later()
    monkeypatch.setattr(law_sources, "read_primary_process_provisions",
                        fetch_early)
    monkeypatch.setattr(law_sources, "read_primary_plenary_provisions",
                        fetch_later)
    result = collect_public(QA04B, as_of="2026-12-24",
                            key="synthetic", model="offline",
                            base="https://example.invalid")
    assert calls == ["EARLY", "LATER"]
    assert result["ai6_primary_evidence_groups"] == {
        "early": "VERIFIED_READ", "later": "VERIFIED_READ"}
    assert result["ai6_direct_primary_pdf_read"] == "READ"
    assert result["ai6_direct_later_plenary_pdf_read"] == "READ"
    assert plenary_recovery.verified_pair(result["sources"]) is not None


def test_qa04b_fake_exact_source_ids_are_replaced_by_verified_pdf(monkeypatch):
    spoof_early = {
        **early(), "basis": "SEARCH_SNIPPET",
        "excerpt": "Pasal 15 Pasal 16 Pasal 17 from unverified summary",
    }
    spoof_later = {
        **later(), "basis": "SEARCH_SNIPPET",
        "excerpt": "Pasal 36 Pasal 37 Pasal 48 Pasal 49",
    }
    monkeypatch.setattr(ai5_web, "research", lambda *a: {
        "status": "READ_SOURCES_AVAILABLE",
        "sources": [spoof_early, spoof_later]})
    monkeypatch.setattr(ai5_web, "fill_answer_gaps", lambda *a: {
        "sources": [], "attempts": []})
    monkeypatch.setattr(law_sources, "read_primary_process_provisions",
                        early)
    monkeypatch.setattr(law_sources, "read_primary_plenary_provisions",
                        later)
    result = collect_public(QA04B, as_of="2026-12-24",
                            key="synthetic", model="offline",
                            base="https://example.invalid")
    assert result["ai6_primary_evidence_groups"] == {
        "early": "VERIFIED_READ", "later": "VERIFIED_READ"}
    assert [s["id"] for s in result["sources"]].count(
        law_sources.SOURCE_ID) == 1
    assert [s["id"] for s in result["sources"]].count(
        law_sources.FOLLOWUP_SOURCE_ID) == 1
    assert all(s.get("basis") == "LIVE_PRIMARY_PDF_PROVISION_READ"
               for s in result["sources"]
               if s["id"] in (
                   law_sources.SOURCE_ID, law_sources.FOLLOWUP_SOURCE_ID))


def test_qa04b_dynamic_pdf_pages_do_not_depend_on_single_copy_page_offset(
        monkeypatch):
    import pypdf

    class Page:
        def __init__(self, value):
            self.value = value
        def extract_text(self):
            return self.value

    pages = [Page("") for _ in range(38)]
    pages[0] = Page(IDENTITY)
    # The original fixed 16:24 slice sees Pasal 36 but misses Pasal 50.
    pages[21] = Page(LATE_ARTICLES.split("Pasal 50")[0])
    pages[30] = Page("Pasal 50\n(1) Status penanganan diumumkan.")
    class Reader:
        def __init__(self, raw, strict=False):
            self.pages = pages
    monkeypatch.setattr(pypdf, "PdfReader", Reader)
    identity, text = law_sources._pdf_followup_page_text(b"%PDF-fixture")
    assert "Pasal 36" in text and "Pasal 50" in text
    verified = law_sources._extract_verified_followup_articles(identity, text)
    assert verified is not None
    assert "Pasal 49" in verified



def test_qa04b_primary_law_reader_accepts_other_official_pdf_page_offsets(
        monkeypatch):
    import pypdf
    class Page:
        def __init__(self, text):
            self.text = text
        def extract_text(self):
            return self.text
    pages = [Page("") for _ in range(36)]
    pages[0] = Page(IDENTITY)
    # Alternative PDF cover offset: true enacted Pasal 15-18 at indexes
    # 19 and 27, outside the old hardcoded pages 7-14.
    from test_ai6_qa04_primary_refinement import PROVISIONS
    excerpt = PROVISIONS.split("Pasal 18")[0]
    for number in (15, 16, 17):
        # A real PDF extraction preserves enacted article headings on
        # separate lines; the primary-refinement test fixture is compact.
        excerpt = excerpt.replace(
            "Pasal " + str(number) + " ",
            "\nPasal " + str(number) + "\n", 1)
    pages[19] = Page(excerpt)
    pages[27] = Page("Pasal 18\n(1) Penanganan selanjutnya.")
    class Reader:
        def __init__(self, raw, strict=False):
            self.pages = pages
    monkeypatch.setattr(pypdf, "PdfReader", Reader)
    identity, text = law_sources._pdf_page_text(b"%PDF-synthetic")
    passage = law_sources._extract_verified_articles(identity, text)
    assert passage is not None
    assert "Pasal 15" in passage and "Pasal 17" in passage
    assert "Pasal 18" not in passage


def test_qa04b_early_extraction_never_silently_truncates_article17():
    from test_ai6_qa04_primary_refinement import PROVISIONS
    start = PROVISIONS.split("Pasal 16")[0]
    rest = "Pasal 16" + PROVISIONS.split("Pasal 16")[1]
    # Under the old global 9800-character truncation, the entire
    # substantive registration article was dropped from valid evidence.
    enlarged = start + ("Kajian awal dilengkapi rincian. " * 400) + rest
    result = law_sources._extract_verified_articles(IDENTITY, enlarged)
    assert result is not None
    assert "Pasal 15" in result
    assert "Pasal 16" in result
    assert "Pasal 17" in result
    assert "buku register" in result
    assert "nomor registrasi" in result
