"""AI-6 clearly-labelled evidence-limited continuation, not unsupported facts.

If repeated citation reviews reject the proposed response, keep the chat
available with a short procedural recommendation rather than exposing the
rejected model draft or claiming verification succeeded.
"""
import re


def _kind(question):
    text = str(question or "")
    if (re.search(r"\b(?:artificial intelligence|ai|kecerdasan buatan)\b", text, re.I)
            and re.search(r"\b(?:election|pemilu|pemilihan|pilihan raya)\b", text, re.I)
            and re.search(r"\b(?:social media|media sosial)\b", text, re.I)):
        return "election_ai"
    if re.search(r"\b(?:legal|laws?|regulation|article|statute|pasal|undang-undang|peraturan)\b",
                 text, re.I):
        return "legal"
    return "general"


def limited_answer(question, language, cause):
    """Suggest methods only, with no asserted findings or manufactured citations."""
    kind = _kind(question)
    if language == "Indonesian":
        title = "Jawaban terbatas — verifikasi sumber diperlukan"
        note = ("**Catatan sumber:** Sebagian klaim dalam jawaban hasil riset "
                "belum dapat diverifikasi terhadap isi sumber yang dibaca, "
                "sehingga klaim tersebut tidak ditampilkan sebagai fakta. "
                "Berikut pendekatan yang disarankan, bukan temuan resmi Bawaslu.")
        election = (
            "AI dapat digunakan sebagai **alat deteksi awal dan prioritas pemeriksaan**, "
            "bukan pengambil keputusan hukum.\n\n"
            "1. Pantau konten pemilu yang tersedia secara publik dan sesuai ketentuan.\n"
            "2. Gunakan AI untuk menemukan pola, konten serupa, dan lonjakan penyebaran.\n"
            "3. Minta petugas memeriksa konteks, autentisitas, sumber, dan unsur aturan.\n"
            "4. Simpan bukti dan kronologi secara aman, lalu rujuk dugaan sesuai kewenangan.\n"
            "5. Audit kesalahan deteksi dan berikan mekanisme koreksi.")
        legal = ("Ketentuan hukum, pasal, perubahan aturan, dan kewenangan "
                 "spesifik tidak dapat dipastikan dari sumber yang berhasil "
                 "diverifikasi pada percobaan ini. Periksa naskah peraturan "
                 "resmi sebelum mengambil keputusan.")
        general = ("Saya tidak dapat memastikan klaim faktual spesifik dari "
                   "bukti yang berhasil diverifikasi. Jawaban detail yang "
                   "belum terverifikasi tidak akan ditampilkan sebagai fakta.")
    elif language == "Malay":
        title = "Jawapan terhad — semakan sumber diperlukan"
        note = ("**Nota sumber:** Sebahagian dakwaan dalam draf tidak dapat "
                "disahkan berdasarkan petikan sumber yang dibaca. "
                "Dakwaan tersebut tidak dikemukakan sebagai fakta. "
                "Berikut ialah pendekatan yang dicadangkan, bukan keputusan rasmi.")
        election = (
            "AI boleh membantu **pengesanan awal dan keutamaan semakan**, "
            "bukan menggantikan keputusan manusia.\n\n"
            "1. Pantau kandungan pilihan raya awam yang boleh diakses secara sah.\n"
            "2. Kesan corak, hantaran seakan sama, dan peningkatan penyebaran.\n"
            "3. Semak kesahihan, konteks dan kaitan undang-undang oleh pegawai.\n"
            "4. Simpan bukti serta kronologi sebelum membuat rujukan.\n"
            "5. Audit kesilapan pengesanan dan sediakan proses pembetulan.")
        legal = ("Peruntukan undang-undang dan kuasa khusus belum dapat "
                 "disahkan daripada sumber yang dibaca. Sila rujuk teks "
                 "undang-undang rasmi sebelum bertindak.")
        general = ("Maklumat khusus tidak dapat disahkan daripada petikan "
                   "sumber yang tersedia, maka dakwaan yang belum disahkan "
                   "tidak dipaparkan sebagai fakta.")
    else:
        title = "Evidence-limited answer — source verification needed"
        note = ("**Evidence limitation:** Some detailed claims in the research "
                "draft could not be verified against the retrieved public "
                "passages, so they have been withheld. The following is a "
                "proposed approach, not a verified statement about current "
                "Bawaslu operations or a legal finding.")
        election = (
            "AI can help with **early detection and case prioritisation**, "
            "but it should not decide whether an election-law violation occurred.\n\n"
            "1. Monitor lawfully accessible, publicly available election content.\n"
            "2. Use AI to flag unusual patterns, near-duplicates and rapid spread.\n"
            "3. Have officers verify context, authenticity, sources and relevant rules.\n"
            "4. Preserve original URLs, timestamps and review decisions, then refer "
            "suspected cases to the competent authority where appropriate.\n"
            "5. Audit false positives, missed cases and reviewer corrections.")
        legal = ("I could not verify the precise legal articles, amendments or "
                 "institutional powers from the available readable evidence. "
                 "These should be checked against official enacted texts "
                 "before they are relied upon.")
        general = ("I could not substantiate the detailed factual claims in "
                   "the research draft from the available readable passages. "
                   "I have omitted them rather than present unverified "
                   "information as fact.")
    detail = {"election_ai": election, "legal": legal,
              "general": general}[kind]
    return {
        "title": title,
        "body": note + "\n\n" + detail,
        "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [],
        "source_ids": [],
        "human_review_required": True,
        "actions_executed": False,
    }


def support_note(language, removed):
    """Explain source limitations clearly without internal counts."""
    if language == "Indonesian":
        return ("**Catatan sumber:** Beberapa rincian yang belum dapat "
                "diverifikasi tidak disertakan. Penjelasan berikut "
                "mempertahankan hanya informasi yang didukung sumber "
                "serta menandai bagian yang masih memerlukan verifikasi.")
    if language == "Malay":
        return ("**Nota sumber:** Beberapa butiran yang belum dapat disahkan "
                "telah diketepikan. Penjelasan berikut mengekalkan maklumat "
                "yang tersedia dan menandakan butiran yang masih memerlukan "
                "pengesahan lanjut.")
    return ("**Source note:** Some details could not be verified and have "
            "been omitted. The explanation retains supported information "
            "and identifies details that still need verification.")
