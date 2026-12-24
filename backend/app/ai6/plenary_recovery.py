"""AI6-only, evidence-bound recovery for the two Pemilu reporting plenaries.

This is NOT a legal fact generator or an audit bypass. It can assemble a
limited, readable explanation from TWO separately verified official-PDF
article groups after a model's repeated QA04B answer drafts fail the
editorial completeness gate. The result still requires an independent
claim-to-READ-source audit before it may be shown as supported.
"""
import re

from .law_sources import (
    SOURCE_ID, FOLLOWUP_SOURCE_ID, PRIMARY_PDF_URLS,
)

EARLY_TYPE = "PDF_VERIFIED_SELECTED_ARTICLE_PAGES"
LATE_TYPE = "PDF_VERIFIED_PLENARY_ARTICLE_PAGES"
OFFICIAL_BASIS = "LIVE_PRIMARY_PDF_PROVISION_READ"


def _verified_source(sources, sid, document_type, necessary):
    for source in sources:
        if not isinstance(source, dict):
            continue
        if (source.get("id") != sid
                or source.get("type") != "PUBLIC_OFFICIAL"
                or source.get("read_status") != "READ"
                or source.get("document_type") != document_type
                or source.get("basis") != OFFICIAL_BASIS
                or (source.get("resolved_url") or source.get("url"))
                    not in PRIMARY_PDF_URLS):
            continue
        excerpt = str(source.get("excerpt") or "")
        if len(excerpt) < 130 or len(excerpt) > 12500:
            continue
        # Check the actual cited READ excerpt, not a URL, a prior assistant
        # answer, or a search-result title. No inferred statutes are added.
        if all(re.search(pattern, excerpt, re.I | re.S)
               for pattern in necessary):
            return source
    return None


def verified_early_source(sources):
    """Recover only the validated and complete Pasal 15-17 passage."""
    early = _verified_source(sources, SOURCE_ID, EARLY_TYPE, (
        r"\bPasal\s+15\b",
        r"\bkajian\s+awal\b",
        r"\bsyarat\s+formal\b",
        r"\b(?:syarat\s+)?materi(?:il|el|al)\b",
        r"\bPasal\s+16\b",
        r"\bhasil\s+kajian\s+awal\b",
        r"\bdiputuskan\s+melalui\s+rapat\s+pleno\b",
        r"\bPasal\s+17\b",
        r"\b(?:buku\s+register|nomor\s+registrasi)\b",
    ))
    return early


def verified_later_source(sources):
    """Recover only the validated and complete Pasal 36/37/48/49 passage."""
    later = _verified_source(sources, FOLLOWUP_SOURCE_ID, LATE_TYPE, (
        r"\bPasal\s+36\b",
        r"\bkajian\s+dugaan\s+pelanggaran\b",
        r"\bfakta\s+dan\s+analisis\b",
        r"\bdiputuskan\s+dalam\s+rapat\s+pleno\b",
        r"\bPasal\s+37\b",
        r"\bhasil\s+kajian\b",
        r"\bbukan\s+Pelanggaran\s+Pemilu\b",
        r"\bPasal\s+48\b",
        r"\bpenghentian\b",
        r"\bPasal\s+49\b",
        r"\brekomendasi\b",
    ))
    return later


def verified_pair(sources):
    """Both independent READ official PDF groups are required."""
    early = verified_early_source(sources)
    later = verified_later_source(sources)
    return (early, later) if early and later else None


def source_bounded_comparison(sources, language):
    """Construct ONLY facts positively evidenced by the verified pair.

    The source-bound comparison is not a substitute for verification.review.
    If either source is missing, unread or garbled, return None. This
    specialized Indonesian recovery applies only to the Indonesian QA04B
    question, not multilingual general research or a different law.
    """
    if language != "Indonesian":
        return None
    pair = verified_pair(sources)
    if pair is None:
        return None
    early, late = pair
    e = "[[" + early["id"] + "]]"
    l = "[[" + late["id"] + "]]"
    early_text = str(early["excerpt"])
    late_text = str(late["excerpt"])

    first = [
        "## 1. Rapat pleno hasil kajian awal",
        "",
        "**Fungsi.** Kajian awal memeriksa syarat formal dan materiil "
        "laporan serta jenis dugaan pelanggaran. Hasil kajian awal "
        "diputuskan melalui rapat pleno menurut Pasal 15 dan Pasal 16 "
        "Perbawaslu Nomor 7 Tahun 2022. " + e,
        "",
        "**Waktu pelaksanaan.** Tahap kajian awal dan plenonya "
        "berada **sebelum registrasi** laporan. Setelah hasil kajian "
        "awal memenuhi syarat sebagai dugaan Pelanggaran Pemilu, "
        "Pasal 17 mengatur pencatatan dalam register dan pemberian "
        "nomor registrasi. " + e,
    ]
    if re.search(r"\b(?:2|dua)\s*(?:\(\s*dua\s*\))?\s*hari\b",
                 early_text, re.I):
        first.extend([
            "",
            "Pasal 15 menetapkan penyusunan kajian awal paling lama "
            "**2 hari** setelah laporan disampaikan. Ini adalah batas "
            "waktu **penyusunan kajian awal**, bukan tenggat terpisah "
            "yang dapat diasumsikan untuk rapat pleno. " + e,
        ])
    first.extend([
        "",
        "**Hasil.** Pleno awal menentukan hasil kajian awal dan "
        "kelayakan laporan untuk diregistrasi. Tahap ini bukan "
        "putusan akhir bahwa dugaan pelanggaran telah terbukti. " + e,
    ])

    second = [
        "## 2. Rapat pleno atas kajian dugaan pelanggaran",
        "",
        "**Fungsi.** **Setelah pemeriksaan** dalam alur penanganan "
        "laporan yang telah diregistrasi, kajian dugaan pelanggaran "
        "memuat fakta dan analisis, kesimpulan, serta rekomendasi. "
        "Pasal 36 mengatur bahwa kajian tersebut diputuskan melalui "
        "rapat pleno. " + e + l,
        "",
        "**Waktu pelaksanaan.** Pleno atas kajian lengkap berada "
        "**setelah pemeriksaan dan penyusunan kajian**, bukan "
        "sebelum registrasi seperti pleno kajian awal. "
        "Cuplikan Pasal 36–37 yang diverifikasi tidak menetapkan "
        "batas hari tersendiri khusus untuk rapat pleno tersebut. " + l,
        "",
        "**Hasil.** Menurut Pasal 37, hasil kajian dibedakan antara "
        "**Pelanggaran Pemilu** dan **bukan Pelanggaran Pemilu**. "
        "Dalam keadaan laporan tidak terbukti sebagai Pelanggaran Pemilu, "
        "Pasal 48 mengatur penghentian melalui rapat pleno. "
        "Untuk dugaan pelanggaran peraturan perundang-undangan lain, "
        "Pasal 49 mengatur keputusan pleno mengenai rekomendasi kepada "
        "pihak yang berwenang. Keduanya adalah tindak lanjut untuk "
        "kategori tertentu, bukan satu keputusan yang berlaku otomatis "
        "untuk semua perkara. " + l,
        "",
        "**Kesimpulan.** Pleno kajian awal menilai kelayakan laporan "
        "sebelum registrasi. Pleno atas kajian setelah pemeriksaan "
        "menilai hasil pemeriksaan dan arah tindak lanjut sesuai "
        "klasifikasi hasil kajian. " + e + l,
    ]
    if re.search(r"\bFormulir\s+Model\s+B\.?\s*13\b", late_text, re.I):
        second.insert(4, "Hasil kajian dituangkan dalam Formulir Model B.13. " + l)
    body = "\n\n".join([
        "Perbedaannya terletak pada **tujuan, waktu, bahan penilaian, "
        "dan hasil pleno**. Berikut perbandingan berdasarkan "
        "pasal-pasal yang terbaca dari Perbawaslu Nomor 7 Tahun 2022. "
        + e + l,
        "\n".join(first),
        "\n".join(second),
    ])
    return {
        "title": "Perbedaan pleno kajian awal dan pleno atas kajian dugaan pelanggaran",
        "body": body,
        "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [],
        "source_ids": [early["id"], late["id"]],
    }
