"""AI6-only source-bound recovery for Indonesian election-violation procedures.

Use actually READ official passages, never a URL/title/snippet as evidence.
This is a conservative explanatory fallback, not an adjudicated legal finding,
an audit bypass, or a replacement for enacted laws and claim-level verification.
"""
import re

from app.ai5 import engine
from .legal import _read_official


QUESTION = re.compile(
    r"\b(?:bawaslu|pengawas\s+pemilu)\b", re.I)
CASE = re.compile(
    r"\b(?:laporan|temuan|dugaan|pelanggaran|reports?|alleged|violation|case)\b",
    re.I)
PROCESS = re.compile(
    r"\b(?:penanganan|menangani|ditangani|tindak\s+lanjut|proses|alur|tahap|"
    r"handle|handling|process|workflow|procedure|from|dari)\b", re.I)
SOURCE_TOPIC = re.compile(
    r"\b(?:pelanggaran|laporan|temuan)\b", re.I)
LEGAL_BASIS = re.compile(
    r"\b(?:perbawaslu|peraturan\s+badan\s+pengawas\s+pemilihan\s+umum)\s*"
    r"(?:nomor|no\.?)\s*7\s*(?:tahun|/)\s*2022\b", re.I)
LAW_BASIS = re.compile(
    r"\b(?:undang[\s-]*undang|uu)\s*(?:nomor|no\.?)\s*7\s*"
    r"(?:tahun|/)\s*2017\b", re.I)

# Every stage must be triggered by an actual procedural phrase in readable
# official text. Illustrative prose is limited to the modest claim expressed
# by the matched passage, and is not an assertion of a universal legal route.
STAGES = (
    ("intake", "Penerimaan laporan atau temuan",
     r"\b(?:laporan.{0,55}dugaan\s+pelanggaran|"
     r"temuan.{0,60}pelanggaran|"
     r"(?:penerimaan|penyampaian)\s+(?:informasi\s+awal|laporan)|"
     r"laporan\s+masyarakat|temuan\s+atau\s+laporan)\b",
     "Sumber resmi menjelaskan bahwa dugaan pelanggaran dapat masuk melalui "
     "laporan atau temuan pengawasan. Penerimaan informasi merupakan awal "
     "penanganan, bukan penetapan bahwa pelanggaran telah terbukti."),
    ("initial", "Kajian awal dan persyaratan laporan",
     r"\b(?:kajian\s+awal|syarat\s+(?:formil|formal|materi[aei]l)|"
     r"persyaratan\s+(?:formil|formal|materi[aei]l)|"
     r"kelengkapan\s+laporan)\b",
     "Sumber resmi menyebut kajian awal atau pemeriksaan persyaratan laporan. "
     "Pada bagian ini perlu dibedakan antara informasi yang diajukan, "
     "kelengkapan yang dinilai, dan keputusan apakah laporan dapat diproses."),
    ("register", "Registrasi",
     r"\b(?:registrasi|diregistrasi|nomor\s+registrasi|nomor\s+register)\b",
     "Sumber menjelaskan langkah registrasi. Nomor atau status registrasi "
     "menandai penanganan prosedural; hal itu sendiri tidak membuktikan "
     "terlapor telah melakukan pelanggaran."),
    ("examine", "Pemeriksaan atau klarifikasi",
     r"\b(?:klarifikasi|pemeriksaan\s+(?:terhadap|atas|para|pihak)|"
     r"memanggil\s+pihak|mengumpulkan\s+(?:alat\s+)?bukti|"
     r"pemeriksaan\s+dengan\s+memanggil)\b",
     "Sumber menerangkan adanya pemeriksaan atau klarifikasi. Keterangan "
     "pihak terkait dan bukti yang tersedia perlu ditelaah sebelum suatu "
     "kesimpulan faktual maupun tindakan lebih lanjut dibuat."),
    ("plenary", "Pembahasan hasil pemeriksaan",
     r"\b(?:rapat\s+pleno|pembahasan\s+(?:dalam\s+)?pleno)\b",
     "Sumber memuat pembahasan melalui rapat pleno. Tahap dan jenis "
     "keputusan pleno harus dibaca sesuai konteks aturan yang berlaku; "
     "tidak setiap perkara memiliki susunan pleno yang sama."),
    ("decision", "Hasil: putusan atau rekomendasi",
     r"\b(?:putusan\s+(?:dan|atau)\s+rekomendasi|"
     r"putusan\s+atau\s+rekomendasi|"
     r"(?:menerbitkan|menetapkan|mengeluarkan)\s+putusan|"
     r"(?:memberikan|menyampaikan)\s+rekomendasi)\b",
     "Berdasarkan jenis perkara dan kewenangan yang relevan, sumber resmi "
     "menggambarkan hasil berupa putusan atau rekomendasi. Jangan "
     "menganggap semua jenis dugaan berakhir dengan putusan Bawaslu sendiri."),
    ("followup", "Tindak lanjut",
     r"\b(?:tindak\s+lanjut|ditindaklanjuti|menindaklanjuti|"
     r"pelaksanaan\s+(?:putusan|rekomendasi))\b",
     "Sumber membahas tindak lanjut dari hasil penanganan. Pihak yang "
     "melaksanakan tindakan serta prosedur keberatan atau upaya hukum "
     "harus diperiksa menurut jalur perkara yang bersangkutan."),
)


def is_process_question(question):
    """Do not route general Bawaslu duties or unrelated research here."""
    text = str(question or "")
    return bool(QUESTION.search(text) and CASE.search(text)
                and PROCESS.search(text))


def _official_process_sources(sources):
    """Require readable Bawaslu-related procedural content, not metadata."""
    if not isinstance(sources, (list, tuple)):
        return []
    rows = []
    for source in sources:
        if not _read_official(source):
            continue
        sid = str(source.get("id") or "")
        if not engine.SOURCE_TAG.fullmatch("[[" + sid + "]]"):
            continue
        content = " ".join(str(source["excerpt"]).split())
        if (len(content) < 100 or not SOURCE_TOPIC.search(content)
                or not re.search(r"\b(?:bawaslu|pemilu|pemilihan\s+umum)\b",
                                 str(source.get("title") or "") + " " + content,
                                 re.I)):
            continue
        if not any(re.search(pattern, content, re.I)
                   for _, _, pattern, _ in STAGES):
            continue
        rows.append((source, content))
    return rows


def _supported_stages(sources):
    stages = []
    candidates = _official_process_sources(sources)
    for key, title, pattern, explanation in STAGES:
        for source, content in candidates:
            if re.search(pattern, content, re.I):
                stages.append((key, title, explanation, source["id"]))
                break
    return stages


def has_official_process(sources):
    """Is meaningful READ procedural evidence already present?"""
    keys = {row[0] for row in _supported_stages(sources)}
    return (len(keys) >= 3 and
            bool(keys.intersection({"intake", "initial", "register"})) and
            bool(keys.intersection({"examine", "plenary", "decision", "followup"})))


def _focused_excerpt(original, limit=3800):
    """Select only content from a READ passage, weighted for case stages."""
    original = str(original or "")
    if len(original) <= limit:
        return original
    starts = [0]
    for _, _, pattern, _ in STAGES:
        for m in list(re.finditer(pattern, original, re.I))[:2]:
            pos = max(0, m.start() - 130)
            if all(abs(pos - existing) >= 230 for existing in starts):
                starts.append(pos)
    pieces = []
    size = 0
    for pos in starts:
        part = original[pos:pos + 500]
        added = ("" if not pieces else " […] ") + part
        if size + len(added) <= limit:
            pieces.append(added)
            size += len(added)
    return "".join(pieces)


def enrich_model_packet(cfg, sources, packet):
    """Give existing model the real relevant READ passages, not new claims."""
    if not is_process_question(cfg.get("question")):
        return packet
    by_id = {s["id"]: s for s, _ in _official_process_sources(sources)}
    output = []
    for item in packet:
        matching = by_id.get(item.get("id"))
        if matching is not None and item.get("eligible"):
            output.append({
                **item,
                "excerpt": _focused_excerpt(matching["excerpt"]),
                "source_role": "read_official_procedure_not_auto_verified_law",
            })
        else:
            output.append(item)
    return output


def read_source_process(question, sources, language):
    """Recover Indonesian QA04 from READ official passages when audits fail.

    A deterministic, labeled fallback: no new legal provisions, invented
    deadlines, criminal guilt, or claim to independent model verification.
    """
    if language != "Indonesian" or not is_process_question(question):
        return None
    stages = _supported_stages(sources)
    keys = {row[0] for row in stages}
    if (len(keys) < 2 or
            not keys.intersection({"intake", "initial", "register"}) or
            not keys.intersection({"examine", "plenary", "decision", "followup"})):
        return None

    parts = [
        "Berdasarkan **bagian sumber resmi Bawaslu yang berhasil dibaca**, "
        "penanganan dugaan pelanggaran dapat dijelaskan melalui beberapa "
        "komponen berikut. Penjelasan ini membedakan laporan awal dari "
        "hasil pemeriksaan. **Tidak semua jenis perkara mengikuti jalur "
        "yang identik**, sehingga urutan di bawah bukan pengganti prosedur "
        "resmi untuk kategori perkara tertentu."
    ]
    ids = []
    for number, (key, title, explanation, sid) in enumerate(stages, 1):
        parts.append("### " + str(number) + ". " + title +
                     "\n\n" + explanation + " [[" + sid + "]]")
        if sid not in ids:
            ids.append(sid)

    cited_basis = []
    for source, content in _official_process_sources(sources):
        for pattern, label in (
            (LEGAL_BASIS, "Perbawaslu Nomor 7 Tahun 2022"),
            (LAW_BASIS, "Undang-Undang Nomor 7 Tahun 2017"),
        ):
            if pattern.search(content) and label not in [x[0] for x in cited_basis]:
                cited_basis.append((label, source["id"]))
    if cited_basis:
        parts.append("### Rujukan hukum yang disebut sumber")
        for label, sid in cited_basis:
            parts.append(
                "Sumber resmi secara eksplisit menyebut **" + label +
                "** sebagai rujukan terkait. Nomor pasal atau perubahan "
                "terkini tidak disimpulkan hanya dari penyebutan ini. "
                "[[" + sid + "]]"
            )
            if sid not in ids:
                ids.append(sid)

    examples = []
    example_words = {
        "intake": "laporan atau informasi awal dicatat untuk ditelaah",
        "initial": "persyaratan dan isi informasi ditinjau dalam kajian awal",
        "register": "laporan yang memenuhi kondisi relevan dapat diregistrasi",
        "examine": "pihak atau bukti terkait diklarifikasi dan diperiksa",
        "plenary": "hasil pemeriksaan dapat dibahas dalam pleno sesuai jalur perkara",
        "decision": "hasilnya ditentukan menurut kewenangan dan jenis dugaan",
        "followup": "pelaksanaan putusan atau rekomendasi ditelusuri",
    }
    for key, _, _, sid in stages:
        if len(examples) == 5:
            break
        examples.append(str(len(examples) + 1) + ". " +
                        example_words[key].capitalize() + ". [[" + sid + "]]")
    parts.append(
        "### Contoh hipotetis (bukan kasus nyata)\n\n"
        "Misalnya seseorang menyampaikan dugaan pelanggaran saat kegiatan "
        "kampanye beserta informasi pendukung. Ini **hanya ilustrasi**, "
        "bukan temuan Bawaslu atau pernyataan bahwa pihak tertentu "
        "melanggar hukum.\n\n" + "\n".join(examples)
    )
    parts.append(
        "**Batasan sumber dan kewenangan:** Penjelasan ini didasarkan pada "
        "cuplikan resmi yang benar-benar terbaca, bukan verifikasi "
        "independen atas seluruh bunyi peraturan dan perubahannya. "
        "Tenggat hari kerja, pasal tertentu, klasifikasi pidana atau "
        "administratif, serta lembaga pemutus tidak ditebak jika tidak "
        "terbukti dari naskah hukum primer yang tersedia. "
        "Untuk keputusan resmi, periksa naskah hukum yang berlaku."
    )
    return {
        "title": "Penanganan Dugaan Pelanggaran Pemilu — Berdasarkan Sumber Resmi",
        "body": "\n\n".join(parts),
        "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [],
        "source_ids": ids,
        "human_review_required": True,
        "actions_executed": False,
    }
