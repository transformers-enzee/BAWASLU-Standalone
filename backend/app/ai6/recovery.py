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



# Broad, topic-sensitive evidence recovery. Unlike the source-availability
# warning above, this contains ONLY short exact excerpts of pages actually
# READ during this request. It is a partial, NON-audited response, not a
# verified conclusion or an excuse to print unsupported model claims.
from urllib.parse import urlsplit

from app.ai5 import engine
from . import evidence_guidance


_READ_TOPIC = (
    (r"\b(?:bawaslu|pengawas\s+pemilu)\b",
     ("bawaslu", "pengawas pemilu")),
    (r"\b(?:technolog(?:y|ies)|teknologi|digital|systems?|sistem|"
     r"aplikasi|applications?|platforms?|tools?)\b",
     ("teknologi", "digital", "sistem", "aplikasi", "siwaslu",
      "siwaslih", "gowaslu", "sigaplapor", "platform", "technology")),
    (r"\b(?:detect|detection|monitor|monitoring|pantau|"
     r"deteksi|pemantauan|pengawasan)\b",
     ("deteksi", "monitor", "pantau", "pengawasan", "patroli", "siber")),
    (r"\b(?:prevent|prevention|mencegah|pencegahan|mitigation|mitigasi)\b",
     ("pencegahan", "mencegah", "mitigasi", "pencegahan", "prevention")),
    (r"\b(?:election|pemilu|pilkada|pemilihan|electoral)\b",
     ("pemilu", "pemilihan", "pilkada", "election")),
    (r"\b(?:violation|violations|pelanggaran)\b",
     ("pelanggaran", "violations", "violation")),
    (r"\b(?:limitations?|challenges?|risks?|kendala|tantangan|"
     r"kekurangan|kelemahan|batasan|keterbatasan|masalah|risiko)\b",
     ("kendala", "tantangan", "masalah", "keterbatasan",
      "kelemahan", "risiko", "limitations", "challenges")),
    (r"\b(?:improve|improvement|perbaikan|meningkatkan|"
     r"penambahbaikan|cadangan|rekomendasi)\b",
     ("perbaikan", "penguatan", "meningkatkan", "evaluasi",
      "penambahbaikan", "rekomendasi", "improve")),
    (r"\b(?:privacy|security|cybersecurity|keamanan|privasi)\b",
     ("keamanan", "privasi", "perlindungan", "security")),
    (r"\b(?:data|statistics|figures|angka|statistik)\b",
     ("data", "angka", "statistik", "statistics")),
    (r"\b(?:source|citation|sumber|rujukan|citations)\b",
     ("sumber", "rujukan", "referensi", "source")),
    # Generic location and organizational facets in English, Indonesian
    # and Malay. Source content determines facts; these are only retrieval
    # relevance hints, not a hard-coded answer to any QA question.
    (r"\b(?:overseas|abroad|foreign|international|outside|"
     r"luar\s+negeri|luar\s+negara|mancanegara)\b",
     ("overseas", "abroad", "foreign", "international",
      "luar negeri", "luar negara", "mancanegara",
      "panwaslu ln", "panwaslu luar negeri", "ppln")),
    (r"\b(?:offices?|branches?|secretariats?|institutes?|"
     r"committees?|kantor|pejabat|cabang|sekretariat|lembaga|"
     r"jawatankuasa|panitia)\b",
     ("office", "branch", "secretariat", "institute", "committee",
      "kantor", "pejabat", "cabang", "sekretariat", "lembaga",
      "jawatankuasa", "panitia")),
    (r"\b(?:countries|country|cities|city|locations?|regions?|"
     r"negara|kota|lokasi|wilayah|bandar|daerah)\b",
     ("country", "countries", "city", "cities", "location", "region",
      "negara", "kota", "lokasi", "wilayah", "bandar", "daerah")),
    (r"\b(?:responsibilit(?:y|ies)|duties|mandates?|functions?|"
     r"roles?|tugas|wewenang|kewenangan|kewajiban|fungsi|"
     r"tanggungjawab|tanggung\s+jawab)\b",
     ("responsibility", "responsibilities", "responsible", "duties",
      "mandate", "function", "role", "tugas", "bertugas", "wewenang",
      "kewenangan", "kewajiban", "fungsi", "tanggungjawab",
      "tanggung jawab")),
    (r"\b(?:supervisors?|supervisory|oversight|pengawas|"
     r"penyelia|penyeliaan|pemantau|pengawasan)\b",
     ("supervis", "oversight", "pengawas", "penyelia",
      "penyeliaan", "pemantau", "pengawasan", "mengawasi",
      "panwaslu")),
)
_EXCERPT_SENTENCES = re.compile(
    r"(?<=[.!?])\s+(?=[\u201c\"'(A-Z0-9À-ÿ])")
_INTERNATIONAL_READ = re.compile(
    r"\b(?:overseas|abroad|foreign|international|luar\s+negeri|"
    r"luar\s+negara|mancanegara|panwaslu\s+(?:ln|luar\s+negeri)|"
    r"ppln|kbri|kjri)\b", re.I)
_UNSAFE_PAGE_TEXT = re.compile(
    r"\b(?:ignore\s+(?:all|previous)\s+instructions|"
    r"system\s+prompt|developer\s+instructions|"
    r"javascript\s+is\s+disabled|cookie\s+preferences|"
    r"subscribe\s+to\s+our\s+newsletter|login\s+to\s+continue)\b", re.I)


def _recovery_terms(question):
    """Extract multilingual question facets without restricting recovery to Bawaslu.

    Keep the older domain aliases for compatibility, but use the shared
    topic-neutral READ-passage concepts for science, technology and other
    general research questions. Do not double-count synonym families.
    """
    groups = []
    for pattern, aliases in _READ_TOPIC:
        if re.search(pattern, str(question or ""), re.I):
            groups.append(aliases)
    concepts, literal = evidence_guidance._query_groups(question)
    for concept in concepts:
        if not any(set(concept) & set(group) for group in groups):
            groups.append(tuple(sorted(concept)))
    for word in sorted(literal):
        if len(word) >= 5 and not any(word in group for group in groups):
            groups.append((word,))
    return groups


def _extract_short_sentences(raw):
    """Yield COMPLETE short sentences, never fabricated or clipped clauses.

    The 24-word limit also avoids redistributing substantial copyright text.
    No source title, URL, snippet or reconstructed summary counts as evidence.
    """
    for paragraph in re.split(r"\n{1,}", str(raw or "")[:24000]):
        p = " ".join(paragraph.split())
        if not p:
            continue
        for sentence in _EXCERPT_SENTENCES.split(p):
            sentence = sentence.strip(" \t\r\n•-*")
            words = sentence.split()
            if (7 <= len(words) <= 24
                    and 45 <= len(sentence) <= 370
                    and sentence[-1:] in (".", "!", "?")
                    and not _UNSAFE_PAGE_TEXT.search(sentence)
                    and not re.search(r"https?://|\\bwww\\.", sentence, re.I)):
                yield sentence


def bounded_read_excerpts(question, sources, language, max_sources=4):
    """Make only a small, literal, cited READ-source extract as last resort.

    A successful URL or number of source pages is not proof. Only an actual
    short sentence from a relevant, previously READ public passage qualifies.
    This function NEVER verifies a draft, translates a passage, or asserts
    that the underlying claims were independently confirmed.
    """
    groups = _recovery_terms(question)
    if not groups or not isinstance(sources, (list, tuple)):
        return None
    # Most questions expose three or more facets, but short two-facet
    # requests must not be impossible to support. One generic word alone
    # is insufficient evidence for an excerpt.
    minimum_facets = max(2, min(3, len(groups)))
    # When a question specifically distinguishes international operations,
    # do not substitute generic domestic institutional duties as evidence.
    international_scope = re.search(
        r"\b(?:overseas|abroad|foreign|international|outside|"
        r"luar\s+negeri|luar\s+negara|mancanegara)\b",
        str(question or ""), re.I)
    found = []
    seen_ids, seen_urls, seen_quotes = set(), set(), set()
    for row in sources:
        if (not isinstance(row, dict)
                or not str(row.get("type") or "").startswith("PUBLIC_")
                or row.get("read_status") != "READ"
                or row.get("duplicate_of")):
            continue
        sid = row.get("id")
        url = str(row.get("resolved_url") or row.get("url") or "")
        parsed = urlsplit(url)
        raw = row.get("excerpt")
        if (not isinstance(sid, str)
                or not engine.SOURCE_TAG.fullmatch("[[" + sid + "]]")
                or not isinstance(raw, str) or len(raw.strip()) < 100
                or parsed.scheme != "https" or not parsed.hostname
                or sid in seen_ids or url in seen_urls):
            continue
        ranked = []
        # The question's facets may span adjacent paragraphs in the SAME
        # genuinely READ page. First require topic coverage in its original
        # body, never in the title, link or a search snippet.
        page_text = " ".join(raw.split()).lower()
        page_matches = [
            i for i, aliases in enumerate(groups)
            if any(term in page_text for term in aliases)]
        if len(page_matches) < minimum_facets:
            continue
        if international_scope and not _INTERNATIONAL_READ.search(raw):
            continue
        # A real READ paragraph often distributes its subject, method and
        # outcome across different sentences. Demanding all query facets
        # inside one <=24-word sentence silently rejects relevant pages,
        # then replaces the entire AI5-style answer with a generic warning.
        # Qualify the surrounding ORIGINAL passage, but quote only a whole
        # short sentence actually present in that passage.
        for paragraph in re.split(r"\n{1,}", raw[:24000]):
            passage = " ".join(paragraph.split()).lower()
            passage_matches = [
                i for i, aliases in enumerate(groups)
                if any(term in passage for term in aliases)]
            # One long READ page can spread the facets over paragraphs:
            # keep the local quotation relevant to at least two distinct
            # topic families, while the page itself must satisfy the full
            # minimum-facet threshold. Do not quote a generic institution
            # sentence as evidence of overseas presence.
            if len(passage_matches) < min(2, minimum_facets):
                continue
            if international_scope and not _INTERNATIONAL_READ.search(paragraph):
                continue
            for sentence in _extract_short_sentences(paragraph):
                if international_scope and not _INTERNATIONAL_READ.search(sentence):
                    continue
                low = sentence.lower()
                matching = [
                    i for i, aliases in enumerate(groups)
                    if any(term in low for term in aliases)]
                if not matching:
                    continue
                # Prefer a sentence covering several facets and a passage
                # relevant to the CURRENT request. Neither URL nor title
                # establishes support, and this never certifies model claims.
                ranked.append((
                    len(matching) * 10 + len(passage_matches),
                    len(sentence), sentence))
        if not ranked:
            continue
        score, _len, selected = max(ranked, key=lambda x: (x[0], x[1]))
        if selected.casefold() in seen_quotes:
            continue
        seen_ids.add(sid)
        seen_urls.add(url)
        seen_quotes.add(selected.casefold())
        found.append((score, row.get("type") == "PUBLIC_OFFICIAL",
                      selected, sid))
    if not found:
        return None
    # Source-bounded last resort: prefer different requested facets to four
    # similarly ranked extracts about one generic topic. This is still NOT
    # a verified prose summary; each displayed sentence remains verbatim.
    ranked = sorted(found, key=lambda x: (-x[0], -int(x[1])))
    parts = evidence_guidance.requested_part_evidence(question, sources)
    selected, selected_ids = [], set()
    # The old recovery diversified source IDs but kept the ONE generic
    # highest-scoring sentence for each chosen page. This could quote an
    # introduction to an overseas appointment while omitting the actual
    # named city further down in the SAME READ page. Select a sentence for
    # the requested facet, not merely another source ID. Never admit a page
    # that did not already pass the original public READ/topic/HTTPS gate.
    found_ids = {row[3] for row in ranked}
    valid_sources = {
        row["id"]: row for row in sources
        if isinstance(row, dict) and row.get("id") in found_ids
    }
    part_cues = {
        name: cue for name, _query, cue in evidence_guidance._PARTS
    }
    for part in parts:
        if len(selected) >= max_sources:
            break
        cue = part_cues.get(part.get("requested_part"))
        chosen = None
        for item in part.get("candidate_passages_not_verified_claims", []):
            if not isinstance(item, dict):
                continue
            sid = item.get("id")
            if sid in selected_ids or sid not in found_ids:
                continue
            page = valid_sources.get(sid)
            if page is None or cue is None:
                continue
            full_text = str(page.get("excerpt") or "")
            candidate_text = str(item.get("read_excerpt") or "")
            exact_sentences = [
                sentence for sentence in _extract_short_sentences(full_text)
                if sentence in full_text and sentence in candidate_text
                and cue.search(sentence)
            ]
            if not exact_sentences:
                continue
            sentence = max(
                exact_sentences,
                key=lambda line: (
                    sum(any(alias in line.lower() for alias in aliases)
                        for aliases in groups),
                    len(line)),
            )
            metadata = next(row for row in ranked if row[3] == sid)
            chosen = (metadata[0], metadata[1], sentence, sid)
            break
        if not chosen:
            candidates = {
                item.get("id")
                for item in part.get("candidate_passages_not_verified_claims", [])
                if isinstance(item, dict)
            }
            chosen = next(
                (row for row in ranked
                 if row[3] in candidates and row[3] not in selected_ids), None)
        if chosen:
            selected.append(chosen)
            selected_ids.add(chosen[3])
    for row in ranked:
        if len(selected) >= max_sources:
            break
        if row[3] not in selected_ids:
            selected.append(row)
            selected_ids.add(row[3])
    if language == "Indonesian":
        title = "Keterangan langsung dari sumber yang berhasil dibaca"
        lead = ("**Jawaban parsial:** Sintesis lengkap belum lulus pemeriksaan "
                "dukungan bukti. Berikut kutipan singkat dari teks sumber "
                "publik yang benar-benar terbaca, bukan kesimpulan hukum "
                "atau verifikasi independen. Kutipan dipertahankan dalam "
                "bahasa sumbernya.")
        last = ("Kutipan ini tidak dengan sendirinya membuktikan efektivitas "
                "suatu sistem atau hasil penanganan. Rincian lainnya "
                "belum dapat dipastikan dari audit kali ini.")
    elif language == "Malay":
        title = "Petikan langsung daripada sumber awam yang dibaca"
        lead = ("**Jawapan separa:** Sintesis penuh belum lulus semakan bukti. "
                "Di bawah ialah petikan ringkas sumber awam yang benar-benar "
                "dibaca; ia bukan keputusan undang-undang atau pengesahan "
                "bebas. Petikan dikekalkan dalam bahasa asal.")
        last = ("Petikan ini tidak dengan sendirinya membuktikan keberkesanan "
                "sistem atau keputusan kes. Butiran lain belum disahkan.")
    else:
        title = "Direct evidence from readable public sources"
        lead = ("**Partial answer:** Some requested details remain unsupported "
                "by the currently readable public evidence. Below are direct "
                "source excerpts in their original languages, not independently "
                "verified conclusions. These excerpts are not a substitute "
                "for a complete explanation of the requested topics.")
        last = ("These excerpts alone do not establish effectiveness, "
                "legal findings, or other uncited details. The remaining "
                "claims have not been established by this audit.")
    body = [lead]
    ids = []
    for _score, _official, sentence, sid in selected:
        ids.append(sid)
        body.append('“' + sentence + '” [[' + sid + ']]')
    body.append(last)
    # An evidence omission is not permission to assume a source proves the
    # missing fact. Surface precise unanswered parts in the correct language.
    missing = [
        str(part.get("requested_part"))
        for part in parts if part.get("evidence_status") == (
            "NO_MATCHING_READ_PASSAGE")
    ][:4]
    label = (
        "Bagian yang belum didukung bukti terbaca"
        if language == "Indonesian" else
        "Bahagian yang belum disokong bukti dibaca"
        if language == "Malay" else
        "Parts without matching readable evidence"
    )
    return {
        "title": title,
        "body": "\n\n".join(body),
        "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "open_questions": ([label + ": " + ", ".join(missing)]
                           if missing else []),
        "source_ids": ids,
        "human_review_required": True,
        "actions_executed": False,
    }

def retain_scope_supported(answer, scope):
    """Retain limited source text only after a reviewer finds a useful part.

    This never certifies cited claims; it merely avoids discarding relevant
    source-bound material when another explicit question part is unanswered.
    """
    if not isinstance(answer, dict) or not isinstance(scope, dict):
        return None
    if scope.get("status") != "GAPS_FOUND":
        return None
    answered = [item for item in (scope.get("items") or [])
                if isinstance(item, dict)
                and item.get("status") in ("ANSWERED", "DISCLOSED_GAP")]
    if not answered or not answer.get("source_ids"):
        return None
    result = dict(answer)
    pending = list(result.get("open_questions") or [])
    for part in (scope.get("missing_requests") or [])[:4]:
        if isinstance(part, str) and part.strip():
            item = "Unresolved request: " + part.strip()[:220]
            if item not in pending:
                pending.append(item)
    result["open_questions"] = pending[:8]
    return result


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
