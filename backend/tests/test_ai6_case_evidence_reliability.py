"""Cross-case QA: preserve real official source evidence without guessing.

Cases are fictional fixture rows modeled on the shape of official Bawaslu
reports; the original laws and live source verification require staging QA.
No web or LLM calls and no writes to AI5/DANIA.
"""
from app.ai6 import case_evidence


def tegal():
    return {
        "id": "WEB-TEGAL-1",
        "url": "https://tegalkab.bawaslu.go.id/berita/persidangan-pemilu",
        "type": "PUBLIC_OFFICIAL", "read_status": "READ",
        "title": "Bawaslu Kabupaten Tegal Bedah Putusan Pidana Pemilu",
        "excerpt": (
            "Bawaslu Kabupaten Tegal menjelaskan perkara bersumber dari "
            "Temuan dugaan tindak pidana Pemilu tahun 2024. "
            "Dugaan tersebut diregistrasi dengan Nomor Registrasi "
            "002/Reg/TM/PP/Kab/14.32/II/2024 pada Februari 2024. "
            "Perkara ini dilanjutkan hingga proses persidangan. "
            "Terdapat putusan dari Pengadilan Negeri yang telah berkekuatan "
            "hukum tetap: pidana penjara 10 (sepuluh) bulan dan denda "
            "Rp10.000.000,00 untuk masing-masing terdakwa."
        )
    }


def laporan_other_region():
    return {
        "id": "WEB-REPORT-CASE-8",
        "url": "https://kabupatencontoh.bawaslu.go.id/berita/laporan",
        "type": "PUBLIC_OFFICIAL", "read_status": "READ",
        "title": "Bawaslu Kabupaten Contoh Teruskan Laporan Kasus Pemilu",
        "excerpt": (
            "Bawaslu Kabupaten Contoh menindaklanjuti Laporan dugaan "
            "tindak pidana Pemilu pada tahun 2024. Laporan tercatat dengan "
            "Nomor Registrasi 007/Reg/LP/PP/Kab/XX/II/2024 dan telah "
            "diteruskan kepada penyidik untuk ditangani sesuai prosedur. "
            "Tidak ada keterangan putusan akhir pengadilan dalam berita ini."
        )
    }


def test_registry_based_case_kind_and_final_outcome_are_source_bounded():
    case = case_evidence.recognized_case(tegal())
    assert case is not None
    assert case["kind"] == "Temuan"
    assert case["case_no"] == "002/Reg/TM/PP/Kab/14.32/II/2024"
    assert case["sentence_months"] == 10
    assert case["fine"] == "10.000.000"
    rendered = case_evidence.cited_case_example(case)
    assert "Temuan pengawas" in rendered
    assert "10 bulan" in rendered
    assert "Rp10.000.000" in rendered
    assert "[[WEB-TEGAL-1]]" in rendered
    assert "Laporan masyarakat" in rendered


def test_non_tegal_report_preserved_without_inventing_conviction():
    case = case_evidence.recognized_case(laporan_other_region())
    assert case is not None
    assert case["kind"] == "Laporan"
    assert case["case_no"].startswith("007/Reg/LP/")
    assert case["sentence_months"] is None
    paragraph = case_evidence.cited_case_example(case)
    assert "diteruskan kepada pihak penyidik" in paragraph
    assert "[[WEB-REPORT-CASE-8]]" in paragraph
    assert "penjara" not in paragraph
    assert "denda" not in paragraph
    assert "Temuan pengawas" in paragraph


def test_source_roles_not_promoted_by_trusting_id_or_metadata_alone():
    valid = tegal()
    for mutation in (
        {"read_status": "SNIPPET_ONLY"},
        {"type": "PUBLIC_UNKNOWN"},
        {"url": "https://attacker.example/berita/persidangan-pemilu"},
        {"url": "http://tegalkab.bawaslu.go.id/berita/unsafe"},
        {"url": "https://jdih.bawaslu.go.id/peraturan/download?id=test"},
        {"id": "BAD-TEST-ID"},
        {"excerpt": "A headline says a real case exists."},
    ):
        item = {**valid, **mutation}
        assert case_evidence.recognized_case(item) is None


def test_neither_registry_nor_specific_outcome_can_be_fabricated():
    base = tegal()
    item = {**base, "excerpt": (
        "Bawaslu Kabupaten Tegal mengumumkan nomor registrasi "
        "002/Reg/TM/PP/Kab/14.32/II/2024 untuk Temuan dugaan tindak "
        "pidana Pemilu. Belum tersedia tindakan lanjutan yang dikonfirmasi."
    )}
    assert case_evidence.recognized_case(item) is None
    item["excerpt"] = (
        "Bawaslu Kabupaten Tegal melaporkan dugaan tindak pidana Pemilu "
        "untuk Temuan 002/Reg/TM/PP/Kab/14.32/II/2024 yang telah "
        "dilanjutkan hingga proses persidangan. Tidak ada amar putusan."
    )
    case = case_evidence.recognized_case(item)
    assert case is not None and case["sentence_months"] is None
    assert case["fine"] is None


def test_case_rank_is_based_on_evidence_not_query_specific_locality():
    examples = case_evidence.examples_from_sources(
        [laporan_other_region(), tegal(), laporan_other_region()])
    assert len(examples) == 2
    assert examples[0]["source_id"] == "WEB-TEGAL-1"
    assert examples[1]["source_id"] == "WEB-REPORT-CASE-8"


def test_no_approved_case_is_reused_outside_its_source_packet():
    assert case_evidence.examples_from_sources([]) == []
    assert case_evidence.examples_from_sources([{
        **tegal(), "read_status": "INACCESSIBLE",
    }]) == []


def test_uncompleted_or_denied_handoff_is_not_evidence_of_finished_action():
    base = laporan_other_region()
    for words in (
        "tidak diteruskan kepada penyidik",
        "belum diteruskan kepada penyidik",
        "akan diteruskan kepada penyidik",
    ):
        row = {**base, "excerpt": base["excerpt"].replace(
            "diteruskan kepada penyidik", words)}
        assert case_evidence.recognized_case(row) is None
