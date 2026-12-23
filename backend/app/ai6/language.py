"""AI-6 language selection and conservative mismatch detection.

The user's current question, including an explicit translation request, controls
the reply language. BAWASLU names and Indonesian source text are not instructions
to answer an English-language question in Indonesian.
"""
import re

ENGLISH = frozenset("""
the a an and or of in on for to from with by if but what how when why where
which who should would could can does do is are was were be been as it its
this that these those we you they their them your about after before without
because report reports citizens evidence limited explain summarize please
provide sources source question answer public official information handling
verify verified steps important details compare according need must
""".split())
INDONESIAN = frozenset("""
yang dan atau untuk dengan dari pada jika apabila bagaimana apakah mengapa
kapan siapa apa ini itu tersebut adalah merupakan sebaiknya seharusnya dapat
bisa harus tidak belum sudah masih karena oleh tentang mengenai menurut
laporan bukti warga pelapor dugaan pelanggaran informasi sumber langkah
jelaskan ringkas tolong berikan periksa penanganan menangani politik uang
hanya selain sekaligus tindakan pendapat keputusan setiap perlu
""".split())


def _tokens(text):
    return re.findall(r"[a-z]+", str(text or "").lower())


def preferred_language(question):
    q = str(question or "").lower()
    if re.search(r"\b(?:in|into|to)\s+(?:the\s+)?(?:indonesian|bahasa\s+indonesia)\b", q):
        return "Indonesian"
    if re.search(r"\b(?:dalam|ke)\s+bahasa\s+indonesia\b", q):
        return "Indonesian"
    if re.search(r"\b(?:in|into|to)\s+(?:the\s+)?english\b", q):
        return "English"
    if re.search(r"\b(?:dalam|ke)\s+bahasa\s+inggris\b", q):
        return "English"
    if re.search(r"\b(?:in|into|to)\s+(?:the\s+)?(?:malay|bahasa\s+melayu|bahasa\s+malaysia)\b", q):
        return "Malay"
    if re.search(r"\b(?:dalam|ke)\s+bahasa\s+(?:melayu|malaysia)\b", q):
        return "Malay"
    tokens = _tokens(q)
    # Distinctive Malay phrases, not the country name "Malaysia".
    if (re.search(r"\b(?:pilihan\s+raya|suruhanjaya|penguatkuasaan|bagaimanakah|boleh|maklumat|kakitangan)\b", q)
            and sum(t in ENGLISH for t in tokens) < 2):
        return "Malay"
    english = sum(t in ENGLISH for t in tokens)
    indonesian = sum(t in INDONESIAN for t in tokens)
    if english >= 2 and english >= indonesian + 1:
        return "English"
    if indonesian >= 2 and indonesian >= english + 1:
        return "Indonesian"
    return "the language of the user's current question"


def strongly_mismatched(raw, target):
    """Trigger one corrective model pass only on obvious whole-answer drift."""
    if target not in ("English", "Indonesian", "Malay") or not isinstance(raw, dict):
        return False
    table = raw.get("table") or {}
    content = " ".join(str(raw.get(k) or "") for k in ("title", "body", "draft"))
    content += " " + str(table.get("title") or "")
    content += " " + " ".join(str(x) for x in table.get("columns") or [])
    content += " " + " ".join(str(x) for row in table.get("rows") or [] for x in row)
    content += " " + " ".join(str(x) for x in raw.get("open_questions") or [])
    words = _tokens(content[:12000])
    if len(words) < 35:
        return False
    en = sum(t in ENGLISH for t in words)
    idn = sum(t in INDONESIAN for t in words)
    if target == "English":
        return idn >= 8 and idn >= max(4, en * 2)
    # English-language drift is detectable for Malay; closely related
    # Malay/Indonesian wording is left to the model rather than guessed.
    if target == "Malay":
        return en >= 8 and en >= max(4, idn * 2)
    return en >= 8 and en >= max(4, idn * 2)
