"""AI6-only read-source case preservation for substantive legal answers.

This does not perform web retrieval or infer misconduct from a headline.
Only concrete, already READ official Bawaslu reporting may become a case
example; source IDs and explicit outcomes are never manufactured.
"""
import re
from urllib.parse import urlsplit

_CASE_ID = re.compile(
    r"\b(\d{1,4}/Reg/(?:TM|LP)/[A-Za-z0-9./-]{6,92})",
    re.I,
)
_OFFICE = re.compile(
    r"\b(Bawaslu\s+(?:Kabupaten|Kota|Provinsi)\s+"
    r"[A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+){0,2})\b"
)
_SENTENCE = re.compile(
    r"\b(\d{1,3})\s*(?:\(\s*[a-z]+\s*\))?\s*bulan\b", re.I,
)
_FINE = re.compile(r"\bRp\s*(\d{1,3}(?:\.\d{3})+)(?:,00)?\b", re.I)
_VERDICT = re.compile(
    r"\bputusan\b.{0,180}\b(?:Pengadilan|penjara|pidana)\b|"
    r"\bPengadilan\b.{0,180}\bputusan\b",
    re.I,
)
_HANDOFF = re.compile(
    r"\bditeruskan\b.{0,100}\b(?:penyidik|kepolisian|Gakkumdu)\b|"
    r"\bdilimpahkan\b.{0,100}\bpenyidik\b", re.I,
)
_TRIAL = re.compile(
    r"\bdilanjutkan\s+(?:hingga\s+)?(?:proses\s+)?persidangan\b|"
    r"\bberlanjut\s+ke\s+persidangan\b", re.I,
)
_CONTEXT = re.compile(
    r"\b(?:dugaan|perkara|kasus|laporan|temuan)\b.{0,95}"
    r"\b(?:tindak\s+pidana\s+Pemilu|Pelanggaran\s+Pemilu)\b|"
    r"\b(?:tindak\s+pidana\s+Pemilu|Pelanggaran\s+Pemilu)\b.{0,95}"
    r"\b(?:dugaan|perkara|kasus|laporan|temuan)\b", re.I,
)


def recognized_case(row):
    """Describe only source-observable case facts; return None on ambiguity.

    Restrict this path to a READ official Bawaslu article. A legal PDF, snippet,
    provider ranking, case flag, or article title alone cannot prove a case.
    """
    if not isinstance(row, dict):
        return None
    sid = row.get("id")
    if (not isinstance(sid, str) or
            re.fullmatch(r"WEB-[A-Z0-9-]{1,95}", sid) is None or
            row.get("type") != "PUBLIC_OFFICIAL" or
            row.get("read_status") != "READ"):
        return None
    url = str(row.get("resolved_url") or row.get("url") or "")
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if not (parsed.scheme == "https"
            and (host == "bawaslu.go.id" or host.endswith(".bawaslu.go.id"))
            and ("/berita/" in parsed.path.lower()
                 or "/siaran-pers/" in parsed.path.lower())):
        return None
    body = " ".join(str(row.get("excerpt") or "").split())
    title = " ".join(str(row.get("title") or "").split())
    if not (len(body) >= 95
            and re.search(r"\bPemilu\b", body, re.I)
            and _CONTEXT.search(body)):
        return None

    registry = _CASE_ID.search(body)
    kind = None
    case_no = ""
    if registry is not None:
        case_no = registry.group(1).rstrip(".,;:")
        kind = ("Temuan" if re.search(r"/Reg/TM/", case_no, re.I)
                else "Laporan")
        # Where a registration identifier is explicit, the source must
        # independently mention the same entry category. This excludes
        # scraped lists or text mixing unrelated case identifiers.
        around = body[max(0, registry.start() - 220):registry.end() + 210]
        if not re.search(r"\b" + kind + r"\b", around, re.I):
            return None
    elif (
        re.search(r"\bLaporan\b", body, re.I)
        and not re.search(r"\bTemuan\b", body, re.I)
    ):
        kind = "Laporan"
    elif (
        re.search(r"\bTemuan\b", body, re.I)
        and not re.search(r"\bLaporan\b", body, re.I)
    ):
        kind = "Temuan"

    # Require an observed case result, not generic "Bawaslu may forward".
    # Case-number-free results additionally require a specific news headline
    # with past-tense case action; a regulation explainer cannot qualify.
    # Negative or prospective actions are not verified completed outcomes.
    # A legal explainer discussing what "will" happen cannot become a case
    # result by the presence of a positive keyword alone.
    denied_trial = bool(re.search(
        r"\b(?:tidak|belum|akan)\s+(?:di)?lanjutkan\b"
        r".{0,45}\bpersidangan\b", body, re.I))
    denied_handoff = bool(re.search(
        r"\b(?:tidak|belum|akan)\s+diteruskan\b"
        r".{0,105}\b(?:penyidik|kepolisian|Gakkumdu)\b", body, re.I))
    trial = bool(_TRIAL.search(body)) and not denied_trial
    handoff = bool(_HANDOFF.search(body)) and not denied_handoff
    # Mentioning the *absence* of a judgment is not a proven conviction.
    denied_verdict = bool(re.search(
        r"\b(?:tidak|belum)\s+(?:ada|terdapat|diketahui|ditemukan|tersedia)\b"
        r".{0,100}\bputusan\b|\bbelum\s+(?:memiliki|memperoleh)\s+putusan\b",
        body, re.I))
    has_verdict = bool(_VERDICT.search(body)) and not denied_verdict
    if not (trial or handoff or has_verdict):
        return None
    if not case_no and not (
        re.search(r"\b(?:kasus|perkara|laporan|temuan)\b", title, re.I)
        and re.search(r"\b(?:teruskan|diteruskan|putusan|tangani|ditangani|"
                      r"disidangkan|dilanjutkan)\b", title, re.I)
        and re.search(r"\b20(?:1[7-9]|2[0-9])\b", body)
        and kind is not None
    ):
        return None

    office = _OFFICE.search(body)
    source_name = office.group(1) if office else "Bawaslu"
    action = []
    if handoff:
        action.append("diteruskan kepada pihak penyidik")
    if trial:
        action.append("dilanjutkan ke persidangan")
    if has_verdict:
        action.append("memiliki putusan pengadilan yang dilaporkan sumber")
    term = _SENTENCE.search(body) if has_verdict else None
    fine = _FINE.search(body) if has_verdict else None
    return {
        "source_id": sid,
        "source_name": source_name,
        "case_no": case_no,
        "kind": kind,
        "action": action,
        "sentence_months": int(term.group(1)) if term else None,
        "fine": fine.group(1) if fine else None,
        "rank": (10 if case_no else 0) + (5 if has_verdict else 0)
                + (3 if trial else 0) + (1 if handoff else 0),
    }


def examples_from_sources(sources):
    seen = set()
    out = []
    for row in sources:
        c = recognized_case(row)
        if c is not None and c["source_id"] not in seen:
            out.append(c)
            seen.add(c["source_id"])
    return sorted(out, key=lambda c: c["rank"], reverse=True)


def cited_case_example(case):
    """Render bounded paraphrase, citing the same READ official article."""
    if not case:
        return None
    lead = ("Dalam contoh perkara nyata yang dilaporkan **"
            + case["source_name"] + "**")
    if case["kind"]:
        lead += ", terdapat **" + case["kind"] + "**"
    else:
        lead += ", terdapat perkara"
    if case["case_no"]:
        lead += " bernomor registrasi **" + case["case_no"] + "**"
    lead += ". "
    lead += "Tindak lanjut yang disebut sumber: **"
    lead += "; ".join(case["action"]) + "**. "
    if case["sentence_months"] is not None and case["fine"]:
        lead += (
            "Sumber juga mencatat pidana penjara **"
            + str(case["sentence_months"]) + " bulan** dan denda **Rp"
            + case["fine"] + "** dalam putusan perkara tersebut. "
        )
    if case["kind"] == "Temuan":
        lead += ("Ini adalah **Temuan pengawas**, bukan otomatis contoh "
                 "penerimaan Laporan masyarakat. ")
    elif case["kind"] == "Laporan":
        lead += ("Ini adalah **Laporan**, berbeda dari Temuan pengawas. ")
    return "## Contoh perkara nyata yang didokumentasikan\n\n" + lead + (
        "[[" + case["source_id"] + "]]"
    )
