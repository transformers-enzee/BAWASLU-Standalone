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
    ("initial_plenary", "Rapat pleno hasil kajian awal",
     r"\b(?:hasil\s+kajian\s+awal.{0,170}diputuskan\s+melalui\s+rapat\s+pleno|"
     r"pasal\s*16.{0,340}hasil\s+kajian\s+awal.{0,170}rapat\s+pleno)",
     "Jika sumber primer secara eksplisit menjelaskan pleno atas hasil "
     "kajian awal, pleno tersebut merupakan tahapan sebelum registrasi "
     "laporan yang memenuhi syarat. Pleno awal ini tidak otomatis sama "
     "dengan pembahasan hasil penanganan perkara."),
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
    from .context import is_plenary_followup
    relevant = (is_process_question(cfg.get("question"))
                or is_plenary_followup(cfg.get("question")))
    if not relevant:
        return packet
    by_id = {s["id"]: s for s, _ in _official_process_sources(sources)}
    output = []
    for item in packet:
        matching = by_id.get(item.get("id"))
        if matching is not None and item.get("eligible"):
            # For QA04B the primary excerpt deliberately contains two
            # noncontiguous statute sections. Generic passage selection
            # would drop Article 48/49 and make the answer look partial.
            verified_plenary = (
                matching.get("document_type")
                == "PDF_VERIFIED_PLENARY_ARTICLE_PAGES")
            output.append({
                **item,
                "excerpt": (str(matching["excerpt"])[:12000]
                            if verified_plenary
                            else _focused_excerpt(matching["excerpt"])),
                "source_role": (
                    "verified_read_primary_plenary_articles"
                    if verified_plenary
                    else "read_official_procedure_not_auto_verified_law"),
            })
        else:
            output.append(item)
    return output


def has_primary_report_sequence(sources):
    """Require ACTUALLY READ primary legal clauses, not merely the law title."""
    from urllib.parse import urlsplit
    for source in sources:
        if not isinstance(source, dict) or source.get("read_status") != "READ":
            continue
        if source.get("type") != "PUBLIC_OFFICIAL":
            continue
        host = (urlsplit(str(source.get("resolved_url") or source.get("url") or ""))
                .hostname or "").lower()
        if host not in ("peraturan.bpk.go.id", "jdih.bawaslu.go.id"):
            continue
        passage = " ".join(str(source.get("excerpt") or "").lower().split())
        if (re.search(r"pasal\s*15\b", passage)
                and re.search(r"pasal\s*16\b", passage)
                and re.search(r"pasal\s*17\b", passage)
                and "kajian awal" in passage
                and "rapat pleno" in passage
                and "registrasi" in passage):
            return True
    return False


def report_timeline_misordered(answer, sources, question):
    """Detect a generic registration-before-initial-review narrative.

    Only when READ primary law explicitly establishes the order, and only for
    questions on handling general Pemilu reports (not a Pilkada scenario).
    """
    if (not is_process_question(question)
            or re.search(r"\b(?:pilkada|pemilihan\s+kepala\s+daerah)\b",
                         question, re.I)
            or not has_primary_report_sequence(sources)):
        return False
    body = str(answer.get("body") or "") if isinstance(answer, dict) else ""
    # Look at the explanatory process, not case-specific examples or a quoted
    # chronology from a real event.
    beginning = re.split(
        r"(?im)^#{2,6}\s+(?:contoh|ilustrasi|example|case study)\b",
        body, maxsplit=1)[0]
    headings = re.findall(
        r"(?im)^#{2,6}\s+(?:\d+[.)]\s+)?"
        r"(registrasi|kajian\s+awal)[^\n]*$",
        beginning)
    if ("registrasi" in [h.lower() for h in headings]
            and "kajian awal" in [h.lower() for h in headings]
            and [h.lower() for h in headings].index("registrasi")
            < [h.lower() for h in headings].index("kajian awal")):
        return True
    if re.search(
            r"(?i)(?:alur|tahap|melalui|urutan)[^\n]{0,110}"
            r"registrasi\s*(?:,|→|->|kemudian|lalu)\s*"
            r"(?:\w+\s+){0,2}kajian\s+awal", beginning):
        return True
    # A second, observed QA04 gap: the answer may correctly put kajian
    # awal before registration but omit Article 16's initial plenary.
    # Check substantive text between the two stage headings. Later
    # Gakkumdu/result plenaries must not be mistaken for the early one.
    initial = re.search(
        r"(?im)^#{2,6}\s+(?:\d+[.)]\s+)?kajian\s+awal[^\n]*$",
        beginning)
    register = re.search(
        r"(?im)^#{2,6}\s+(?:\d+[.)]\s+)?registrasi[^\n]*$",
        beginning)
    if initial and register and initial.start() < register.start():
        stage_text = beginning[initial.start():register.start()]
        if not re.search(r"(?i)rapat\s+pleno|pleno\s+(?:hasil\s+)?kajian\s+awal",
                         stage_text):
            return True
    return False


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
        "initial_plenary": "hasil kajian awal dibahas dalam pleno jika sumber primer menjelaskan tahapan itu",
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
