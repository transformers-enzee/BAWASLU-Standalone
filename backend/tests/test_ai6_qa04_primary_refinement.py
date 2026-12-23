"""AI6 national Pemilu QA-04 refinement: actual primary law and case selection.

Fixtures simulate parsed official material. No real external HTTP requests, no
legal claim is considered established merely because a URL or title exists.
"""
from app.ai5 import engine, web as ai5_web
from app.ai6 import law_sources, presentation, procedure, quality
from app.ai6.research import collect_public


QA04 = (
    "Jelaskan bagaimana Bawaslu menangani laporan dugaan pelanggaran "
    "Pemilu dari tahap penerimaan hingga tindak lanjut. "
    "Sertakan dasar hukum dan contoh kasus."
)

IDENTITY = (
    "PERATURAN BADAN PENGAWAS PEMILIHAN UMUM REPUBLIK INDONESIA "
    "NOMOR 7 TAHUN 2022 TENTANG PENANGANAN TEMUAN DAN LAPORAN "
    "PELANGGARAN PEMILIHAN UMUM"
)

PROVISIONS = (
    "Pasal 15 (1) Bawaslu menyusun kajian awal terhadap Laporan. "
    "(2) Kajian awal meneliti syarat formal dan syarat materiel Laporan "
    "dan jenis dugaan pelanggaran. "
    "Pasal 16 (1) Hasil kajian awal adalah kesimpulan apakah Laporan memenuhi "
    "syarat formal dan materiel. (2) Hasil kajian awal diputuskan melalui "
    "rapat pleno. "
    "Pasal 17 (1) Hasil kajian awal yang memenuhi syarat dicatatkan dalam "
    "buku register Laporan dan diberi nomor registrasi Laporan. "
    "(2) Laporan dinyatakan diterima setelah dicatatkan dalam buku register. "
    "Pasal 18 (1) Penanganan Pelanggaran Administratif Pemilu."
)


def primary():
    return {
        "id": law_sources.SOURCE_ID,
        "type": "PUBLIC_OFFICIAL", "read_status": "READ",
        "title": "Perbawaslu Nomor 7 Tahun 2022 — Pasal 15-17",
        "url": law_sources.OFFICIAL_PDF,
        "resolved_url": law_sources.OFFICIAL_PDF,
        "excerpt": PROVISIONS[:PROVISIONS.index("Pasal 18")],
        "document_type": "PDF_VERIFIED_SELECTED_ARTICLE_PAGES",
    }


def case(*, kind="READ", variant="PEMILU"):
    if variant == "PEMILU":
        url = ("https://sumenep.bawaslu.go.id/index.php/berita/"
               "bawaslu-sumenep-teruskan-laporan-dugaaan-tindak-pidana-"
               "pemilu-ke-tingkat-penyidik-di")
        description = (
            "Bawaslu Kabupaten Sumenep meneruskan laporan dugaan tindak "
            "pidana Pemilu 2024 ke Polres Sumenep setelah pembahasan "
            "Sentra Gakkumdu bersama kepolisian dan kejaksaan. "
            "Klarifikasi pelapor dan saksi dilakukan sebelum penerusan. "
        ) * 2
    else:
        url = "https://kudus.bawaslu.go.id/berita/pilkada"
        description = (
            "Bawaslu Kudus memeriksa laporan kampanye pada Pemilihan Bupati "
            "dan Wakil Bupati 2024. Perkara Pilkada tidak cukup bukti "
            "dan dihentikan. "
        ) * 3
    return {"id": "WEB-CASE-FIXTURE", "type": "PUBLIC_OFFICIAL",
            "read_status": kind, "url": url,
            "title": "Sumber resmi Bawaslu", "excerpt": description}


def test_qa04_primary_pdf_text_verified_not_title_or_metadata():
    excerpt = law_sources._extract_verified_articles(IDENTITY, PROVISIONS)
    assert excerpt is not None
    assert excerpt.startswith("Pasal 15")
    assert "Pasal 16" in excerpt and "Pasal 17" in excerpt
    assert "Pasal 18" not in excerpt
    assert law_sources._extract_verified_articles(
        IDENTITY.replace("7 TAHUN 2022", "7 TAHUN 2020"), PROVISIONS) is None
    assert law_sources._extract_verified_articles(
        IDENTITY, PROVISIONS.replace("diputuskan melalui rapat pleno",
                                     "dijelaskan dalam diskusi")) is None
    assert law_sources._extract_verified_articles(
        IDENTITY, PROVISIONS.replace("Pasal 17", "BAGIAN KETIGA")) is None
    assert law_sources._extract_verified_articles(
        IDENTITY, "Perbawaslu Nomor 7 Tahun 2022 Pasal 15 16 17 metadata") is None


def test_qa04_primary_pdf_selected_pages_are_real_read_source(monkeypatch):
    monkeypatch.setattr(law_sources, "_fetch_pdf_bytes", lambda *args: b"%PDF-synthetic")
    monkeypatch.setattr(law_sources, "_pdf_page_text",
                        lambda raw: (IDENTITY, PROVISIONS))
    row = law_sources.read_primary_process_provisions()
    assert row is not None
    assert row["read_status"] == "READ"
    assert row["type"] == "PUBLIC_OFFICIAL"
    assert row["basis"] == "LIVE_PRIMARY_PDF_PROVISION_READ"
    assert row["url"] == law_sources.OFFICIAL_PDF
    assert "Pasal 15" in row["excerpt"] and "Pasal 17" in row["excerpt"]
    assert procedure.has_primary_report_sequence([row])
    assert quality.primary_legal_evidence([row])
    packet = engine.model_sources({"question": QA04}, [row])
    assert packet[0]["eligible"]
    assert packet[0]["id"] == law_sources.SOURCE_ID
    assert "Pasal 16" in packet[0]["excerpt"]


def test_qa04_unread_or_unavailable_primary_pdf_not_admitted(monkeypatch):
    monkeypatch.setattr(law_sources, "_fetch_pdf_bytes", lambda *args: None)
    assert law_sources.read_primary_process_provisions() is None
    monkeypatch.setattr(law_sources, "_fetch_pdf_bytes", lambda *args: b"%PDF-synthetic")
    monkeypatch.setattr(law_sources, "_pdf_page_text",
                        lambda raw: (IDENTITY, "Pasal 15 hanya judul dokumen"))
    assert law_sources.read_primary_process_provisions() is None


def test_qa04_research_promotes_actual_primary_and_pemilu_case(monkeypatch):
    from app.unified_ai import web as safe_reader

    pilkada = case(variant="PILKADA")
    monkeypatch.setattr(ai5_web, "research", lambda *args: {
        "status": "READ_SOURCES_AVAILABLE", "sources": [pilkada],
    })
    monkeypatch.setattr(ai5_web, "fill_answer_gaps",
                        lambda *args: {"sources": [], "attempts": []})
    monkeypatch.setattr(law_sources, "read_primary_process_provisions", primary)

    calls = []
    def fake_reader(lead):
        calls.append(lead["url"])
        if "sumenep.bawaslu.go.id" in lead["url"]:
            return case()
        return {"read_status": "INACCESSIBLE", "type": "PUBLIC_OFFICIAL",
                "excerpt": "", "url": lead["url"]}
    monkeypatch.setattr(safe_reader, "read_page", fake_reader)
    result = collect_public(
        QA04, as_of="2026-12-23", key="offline-key", model="offline-model",
        base="https://example.invalid/v1")
    ids = [row["id"] for row in result["sources"]]
    assert ids[0] == law_sources.SOURCE_ID
    assert ids[1] == "WEB-AI6-PEMILU-CASE-1"
    assert ids[2] == pilkada["id"]
    assert result["ai6_direct_primary_pdf_read"] == "READ"
    assert result["ai6_direct_pemilu_case_read"] == "READ"
    assert result["read_count"] == 3
    assert sum("sumenep" in url for url in calls) == 1


def test_qa04_metadata_or_unread_case_does_not_replace_pilkada(monkeypatch):
    from app.unified_ai import web as safe_reader
    monkeypatch.setattr(ai5_web, "research",
                        lambda *args: {"status": "NO_READABLE_PAGES",
                                       "sources": []})
    monkeypatch.setattr(ai5_web, "fill_answer_gaps",
                        lambda *args: {"sources": [], "attempts": []})
    monkeypatch.setattr(law_sources, "read_primary_process_provisions",
                        lambda: None)
    monkeypatch.setattr(safe_reader, "read_page",
                        lambda lead: case(kind="SNIPPET_ONLY"))
    result = collect_public(
        QA04, as_of="2026-12-23", key="offline-key", model="offline-model",
        base="https://example.invalid/v1")
    assert result["sources"] == []
    assert result["ai6_direct_pemilu_case_read"] == "UNAVAILABLE"
    assert result["ai6_direct_primary_pdf_read"] == "UNAVAILABLE"


def test_qa04_injected_provider_never_makes_direct_live_requests(monkeypatch):
    def fail():
        raise AssertionError("Network fallback must not run for injected providers")
    monkeypatch.setattr(law_sources, "read_primary_process_provisions", fail)
    result = collect_public(
        QA04, as_of="2026-12-23", key="offline-key", model="offline-model",
        base="https://example.invalid/v1",
        provider=lambda *args: {"status": "NO_READABLE_PAGES", "sources": []},
        gap_filler=lambda *args: {"sources": [], "attempts": []})
    assert result["sources"] == []
    assert result["ai6_direct_primary_pdf_read"] == "NOT_NEEDED"
    assert result["ai6_direct_pemilu_case_read"] == "NOT_NEEDED"


def test_qa04_initial_plenary_must_precede_registration_if_primary_read():
    no_early_plenary = {
        "body": "### 1. Kajian awal\n\n"
                "Syarat laporan diperiksa. [[WEB-PRIMARY]]\n\n"
                "### 2. Registrasi\n\n"
                "Laporan diregistrasi. [[WEB-PRIMARY]]\n\n"
                "### 3. Rapat pleno\n\n"
                "Hasil pemeriksaan akhir dibahas. [[WEB-PRIMARY]]"
    }
    corrected = {
        "body": "### 1. Kajian awal\n\n"
                "Syarat laporan diperiksa. [[WEB-PRIMARY]]\n\n"
                "### 2. Rapat pleno hasil kajian awal\n\n"
                "Hasil kajian awal diputuskan dalam rapat pleno. [[WEB-PRIMARY]]\n\n"
                "### 3. Registrasi\n\n"
                "Laporan yang memenuhi syarat diregistrasi. [[WEB-PRIMARY]]"
    }
    assert procedure.report_timeline_misordered(
        no_early_plenary, [primary()], QA04)
    assert not procedure.report_timeline_misordered(
        corrected, [primary()], QA04)
    assert not procedure.report_timeline_misordered(
        no_early_plenary, [case()], QA04)
    contract = presentation.build_contract(QA04)
    guide = " ".join(contract["instructions"])
    assert "initial plenary" in guide.lower()
    assert "national Pemilu case" in guide


def test_qa04_pilkada_question_does_not_trigger_pemilu_primary_pdf(monkeypatch):
    from app.unified_ai import web as safe_reader
    query = ("Jelaskan bagaimana Bawaslu menangani laporan pelanggaran "
             "Pilkada dan berikan contoh kasus pemilihan kepala daerah.")
    monkeypatch.setattr(ai5_web, "research",
                        lambda *args: {"status": "READ_SOURCES_AVAILABLE",
                                       "sources": [case(variant="PILKADA")]})
    monkeypatch.setattr(ai5_web, "fill_answer_gaps",
                        lambda *args: {"sources": [], "attempts": []})
    monkeypatch.setattr(
        law_sources, "read_primary_process_provisions",
        lambda: (_ for _ in ()).throw(
            AssertionError("Pemilu primary PDF must not run for Pilkada")))
    monkeypatch.setattr(
        safe_reader, "read_page",
        lambda lead: {"read_status": "INACCESSIBLE", "url": lead["url"]})
    result = collect_public(
        query, as_of="2026-12-23", key="offline-key", model="offline-model",
        base="https://example.invalid/v1")
    assert result["ai6_direct_primary_pdf_read"] == "NOT_NEEDED"
    assert result["ai6_direct_pemilu_case_read"] == "NOT_NEEDED"
