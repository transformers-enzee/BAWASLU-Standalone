"""AI6-only bounded reader for the actual Perbawaslu 7/2022 provisions.

The general WWW PDF reader extracts only the first eight PDF pages. Pasal
15-17 appear later. This reader requests ONE fixed official PDF, pins a public
IP, rejects redirects, bounds size, verifies document identity, and extracts
only the relevant article text. No metadata, search lead, title or failed read
is promoted to legal evidence. It does not modify the shared AI5/DANIA reader.
"""
import io
import re
from urllib.parse import urlsplit

import httpx

OFFICIAL_PDF = (
    "https://peraturan.bpk.go.id/Download/311279/perbawaslu_2022_7.pdf"
)
JDIH_PDF = (
    "https://jdih.bawaslu.go.id/peraturan/download?"
    "id=perbawaslu_2022_1_salinanperaturanbawaslunomor7tahun2022.pdf"
)
PRIMARY_PDF_URLS = (OFFICIAL_PDF, JDIH_PDF)
MAX_PDF_BYTES = 8_000_000
SOURCE_ID = "WEB-AI6-PERBAWASLU-7-2022-ARTICLES-15-17"
FOLLOWUP_SOURCE_ID = "WEB-AI6-PERBAWASLU-7-2022-ARTICLES-36-37-48-49"
_ARTICLE = lambda number: re.compile(r"\bpasal\s*" + str(number) + r"\b", re.I)


def _fetch_pdf_bytes(source_url=OFFICIAL_PDF):
    """Fetch one EXACT allowlisted official PDF, with guarded public-IP DNS."""
    from app.unified_ai.web import addresses, safe_url

    if source_url not in PRIMARY_PDF_URLS or not safe_url(source_url):
        return None
    parsed = urlsplit(source_url)
    # Both exact URLs were independently confirmed as official copies.
    # No redirects or arbitrary URL changes are accepted.
    if parsed.hostname not in ("peraturan.bpk.go.id", "jdih.bawaslu.go.id"):
        return None
    ips = addresses(parsed.hostname)
    if not ips:
        return None
    # Several official hosts publish multiple public DNS addresses.
    # Trying at most two *already validated public* IPs prevents a single
    # inaccessible CDN endpoint from turning a readable law into NO_SOURCE.
    for address in ips[:2]:
        authority = "[" + address + "]" if ":" in address else address
        pinned = ("https://" + authority + parsed.path
                  + (("?" + parsed.query) if parsed.query else ""))
        try:
            with httpx.Client(
                    timeout=httpx.Timeout(18, connect=5),
                    trust_env=False, follow_redirects=False) as client:
                request = client.build_request(
                    "GET", pinned,
                    headers={
                        "Host": parsed.hostname,
                        "Accept": "application/pdf,application/octet-stream",
                        "User-Agent": "SmartRadar-AI6-PrimaryLaw/1.0",
                    },
                    extensions={"sni_hostname": parsed.hostname},
                )
                response = client.send(request, stream=True, follow_redirects=False)
                try:
                    if response.status_code != 200:
                        continue
                    mime = response.headers.get("content-type", "").lower()
                    # Some official download handlers send octet-stream for
                    # a PDF. Permit only PDF/octet-stream and verify magic
                    # bytes before allowing an answer to cite the content.
                    if not ("pdf" in mime or "octet-stream" in mime):
                        continue
                    try:
                        length = int(response.headers.get("content-length", "0"))
                    except ValueError:
                        length = 0
                    if length > MAX_PDF_BYTES:
                        continue
                    data = bytearray()
                    for chunk in response.iter_bytes(chunk_size=8192):
                        data.extend(chunk)
                        if len(data) > MAX_PDF_BYTES:
                            break
                    if len(data) <= MAX_PDF_BYTES and data.startswith(b"%PDF-"):
                        return bytes(data)
                finally:
                    response.close()
        except (httpx.HTTPError, OSError, ValueError, UnicodeError):
            continue
    return None

def _pdf_page_text(raw):
    """Read document identity plus only pages near the target provisions."""
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw), strict=False)
        if not 11 <= len(reader.pages) <= 220:
            return None
        identity = reader.pages[0].extract_text() or ""
        # Official BPK and JDIH copies may have different cover-page
        # offsets. Never assume Pasal 15-18 fit on PDF indexes 7..14.
        # Select bounded candidate pages, then validate ACTUAL article
        # headings and enacted clauses in _extract_verified_articles.
        provisions = "\n".join(
            (reader.pages[i].extract_text() or "")
            for i in range(4, min(len(reader.pages), 34)))
        if len(provisions) > 300_000:
            return None
        return identity, provisions
    except Exception:
        return None


def _extract_verified_articles(identity, pages):
    """Verify enacted provision headings and content, not passing references.

    The official PDF contains paragraph references to other article numbers.
    Resolve actual 'Pasal N' headings before selecting source text, so a
    mention in Pasal 14 cannot masquerade as the body of Pasal 15.
    """
    identity = " ".join(str(identity or "").split())
    pages = str(pages or "")
    if not (re.search(r"NOMOR\s+7\s+TAHUN\s+2022", identity, re.I)
            and re.search(
                r"PENANGANAN\s+TEMUAN\s+DAN\s+LAPORAN\s+PELANGGARAN",
                identity, re.I)):
        return None
    # Real PDF extraction has preserved line breaks. The compact single-line
    # fallback exists only for synthetic unit fixtures, not actual PDF pages.
    if "\n" in pages:
        matches = [
            re.search(r"(?im)^[ \t]*Pasal[ \t]+" + str(n)
                      + r"[ \t]*$", pages)
            for n in (15, 16, 17, 18)
        ]
    else:
        matches = [
            re.search(r"\bPasal\s+" + str(n) + r"\b", pages, re.I)
            for n in (15, 16, 17, 18)
        ]
    if any(match is None for match in matches):
        return None
    if not all(matches[i].start() < matches[i + 1].start()
               for i in range(len(matches) - 1)):
        return None
    art15 = pages[matches[0].end():matches[1].start()]
    art16 = pages[matches[1].end():matches[2].start()]
    art17 = pages[matches[2].end():matches[3].start()]
    if not (re.search(r"kajian\s+awal", art15, re.I)
            and re.search(r"syarat\s+formal|syarat\s+materi", art15, re.I)
            and re.search(r"hasil\s+kajian\s+awal", art16, re.I)
            and re.search(r"diputuskan\s+melalui\s+rapat\s+pleno", art16, re.I)
            and re.search(r"buku\s+register|nomor\s+registrasi", art17, re.I)):
        return None
    # Preserve the beginning of EACH independently validated article;
    # a single global character cut could silently remove Pasal 17 from
    # an otherwise valid PDF while still marking it as READ.
    pieces = (
        ("Pasal 15", art15, 5400),
        ("Pasal 16", art16, 3400),
        ("Pasal 17", art17, 3000),
    )
    passage = "\n\n".join(
        heading + "\n" + " ".join(part.split())[:limit]
        for heading, part, limit in pieces)
    if not (re.search(r"kajian\s+awal", passage, re.I)
            and re.search(r"syarat\s+formal|syarat\s+materi", passage, re.I)
            and re.search(r"hasil\s+kajian\s+awal", passage, re.I)
            and re.search(r"diputuskan\s+melalui\s+rapat\s+pleno", passage, re.I)
            and re.search(r"buku\s+register|nomor\s+registrasi", passage, re.I)):
        return None
    return passage

def read_primary_process_provisions():
    """Read and verify one of two exact official PDFs, retaining provenance."""
    for source_url in PRIMARY_PDF_URLS:
        raw = _fetch_pdf_bytes(source_url)
        if raw is None:
            continue
        page_text = _pdf_page_text(raw)
        if not page_text:
            continue
        passage = _extract_verified_articles(*page_text)
        if passage is None:
            continue
        return {
            "id": SOURCE_ID,
            "url": source_url,
            "resolved_url": source_url,
            "title": "Perbawaslu Nomor 7 Tahun 2022 — Pasal 15, 16, dan 17",
            "read_status": "READ",
            "type": "PUBLIC_OFFICIAL",
            "basis": "LIVE_PRIMARY_PDF_PROVISION_READ",
            "document_type": "PDF_VERIFIED_SELECTED_ARTICLE_PAGES",
            "excerpt": passage,
            "published_at": "",
            "updated_at": "",
            "section": "Pasal 15–17: kajian awal, pleno awal, registrasi",
            "reason": "Validated article passages directly extracted from official PDF",
            # Internal same-request flag. Consumed by the AI6 research boundary;
            # never exposed to the model as an assurance of legal validity.
            "_ai6_verified_direct_reader": True,
        }
    return None


def _pdf_followup_page_text(raw):
    """Read only the enacted-law pages containing Pasal 36/37 and 48/49."""
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw), strict=False)
        if not 18 <= len(reader.pages) <= 120:
            return None
        identity = reader.pages[0].extract_text() or ""
        # The two official editions can have different cover-page offsets.
        # A fixed index 16:24 may omit the real Pasal 36 or the Pasal 50
        # closing boundary even though the PDF is valid. Search a bounded
        # slice and still require all SIX enacted article headings plus
        # explicit legal content in _extract_verified_followup_articles.
        pages = "\n".join(
            (reader.pages[i].extract_text() or "")
            for i in range(10, min(len(reader.pages), 46)))
        if len(pages) > 360_000:
            return None
        return identity, pages
    except Exception:
        return None


def _extract_verified_followup_articles(identity, pages):
    """Only actual article headings and enough enacted content are evidence.

    Reject article-number mentions in summaries, unrelated law editions,
    incomplete PDF reads, and any passage without the relevant plenary text.
    """
    identity = " ".join(str(identity or "").split())
    if not (
            re.search(r"NOMOR\s+7\s+TAHUN\s+2022", identity, re.I)
            and re.search(
                r"PENANGANAN\s+TEMUAN\s+DAN\s+LAPORAN\s+PELANGGARAN",
                identity, re.I)):
        return None
    pages = str(pages or "")
    matches = {
        n: re.search(r"(?im)^[ \t]*Pasal[ \t]+" + str(n) + r"[ \t]*$", pages)
        for n in (36, 37, 38, 48, 49, 50)
    }
    if any(match is None for match in matches.values()):
        return None
    if not all(
            matches[a].start() < matches[b].start()
            for a, b in ((36, 37), (37, 38), (38, 48),
                         (48, 49), (49, 50))):
        return None

    passages = {
        36: pages[matches[36].end():matches[37].start()],
        37: pages[matches[37].end():matches[38].start()],
        48: pages[matches[48].end():matches[49].start()],
        49: pages[matches[49].end():matches[50].start()],
    }
    normalized = {
        n: " ".join(value.split()) for n, value in passages.items()
    }
    if not (
        re.search(r"kajian\s+dugaan\s+pelanggaran", normalized[36], re.I)
        and re.search(r"fakta\s+dan\s+analisis", normalized[36], re.I)
        and re.search(r"kajian.{0,200}diputuskan\s+dalam\s+rapat\s+pleno",
                      normalized[36], re.I)
        and re.search(r"hasil\s+kajian", normalized[37], re.I)
        and re.search(r"bukan\s+Pelanggaran\s+Pemilu", normalized[37], re.I)
        and re.search(r"penghentian.{0,105}diputuskan\s+dalam\s+rapat\s+pleno",
                      normalized[48], re.I)
        and re.search(r"rekomendasi.{0,180}diputuskan\s+dalam\s+rapat\s+pleno",
                      normalized[49], re.I)
    ):
        return None

    # Preserve exact content and heading boundaries; do not interpolate law
    # numbers or statements not present in the downloaded official pages.
    return "\n\n".join(
        "Pasal " + str(n) + "\n" + normalized[n]
        for n in (36, 37, 48, 49))[:12000]


def read_primary_plenary_provisions():
    """Return a READ, citeable source only after primary-PDF validation."""
    for source_url in PRIMARY_PDF_URLS:
        raw = _fetch_pdf_bytes(source_url)
        if raw is None:
            continue
        page_text = _pdf_followup_page_text(raw)
        if not page_text:
            continue
        excerpt = _extract_verified_followup_articles(*page_text)
        if excerpt is None:
            continue
        return {
            "id": FOLLOWUP_SOURCE_ID,
            "url": source_url,
            "resolved_url": source_url,
            "title": "Perbawaslu Nomor 7 Tahun 2022 — Pasal 36, 37, 48, dan 49",
            "type": "PUBLIC_OFFICIAL",
            "read_status": "READ",
            "basis": "LIVE_PRIMARY_PDF_PROVISION_READ",
            "document_type": "PDF_VERIFIED_PLENARY_ARTICLE_PAGES",
            "excerpt": excerpt,
            "published_at": "",
            "updated_at": "",
            "section": "Pasal 36(3), 37, 48(2), 49(2): kajian dan keputusan pleno",
            "reason": "Actual primary legal passages validated against article headings",
        }
    return None
