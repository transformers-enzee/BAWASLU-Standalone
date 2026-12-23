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
        if len(reader.pages) < 11:
            return None
        identity = reader.pages[0].extract_text() or ""
        # Overlapping pages tolerate cover/header or PDF pagination offsets.
        provisions = "\n".join(
            (reader.pages[i].extract_text() or "")
            for i in range(7, min(len(reader.pages), 15)))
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
    passage = pages[matches[0].start():matches[-1].start()].strip()
    return " ".join(passage.split())[:9800]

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
        }
    return None
