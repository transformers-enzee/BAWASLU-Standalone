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
MAX_PDF_BYTES = 4_000_000
SOURCE_ID = "WEB-AI6-PERBAWASLU-7-2022-ARTICLES-15-17"
_ARTICLE = lambda number: re.compile(r"\bpasal\s*" + str(number) + r"\b", re.I)


def _fetch_pdf_bytes():
    """Fetch fixed primary PDF with the same public-IP/SNI protections as WWW."""
    from app.unified_ai.web import addresses, safe_url

    if not safe_url(OFFICIAL_PDF):
        return None
    parsed = urlsplit(OFFICIAL_PDF)
    # Hardcoded allowlist; redirects are intentionally NOT followed.
    if parsed.hostname != "peraturan.bpk.go.id" or parsed.path != (
            "/Download/311279/perbawaslu_2022_7.pdf"):
        return None
    ips = addresses(parsed.hostname)
    if not ips:
        return None
    address = ips[0]
    authority = "[" + address + "]" if ":" in address else address
    pinned = "https://" + authority + parsed.path
    try:
        with httpx.Client(
                timeout=httpx.Timeout(14, connect=4),
                trust_env=False, follow_redirects=False) as client:
            request = client.build_request(
                "GET", pinned,
                headers={
                    "Host": parsed.hostname,
                    "Accept": "application/pdf",
                    "User-Agent": "SmartRadar-AI6-PrimaryLaw/1.0",
                },
                extensions={"sni_hostname": parsed.hostname},
            )
            response = client.send(request, stream=True, follow_redirects=False)
            try:
                if response.status_code != 200:
                    return None
                if "pdf" not in response.headers.get("content-type", "").lower():
                    return None
                data = bytearray()
                for chunk in response.iter_bytes(chunk_size=8192):
                    data.extend(chunk)
                    if len(data) > MAX_PDF_BYTES:
                        return None
                return bytes(data) if data.startswith(b"%PDF-") else None
            finally:
                response.close()
    except (httpx.HTTPError, OSError, ValueError, UnicodeError):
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
        provisions = " ".join(
            (reader.pages[i].extract_text() or "")
            for i in range(8, min(len(reader.pages), 13)))
        return identity, provisions
    except Exception:
        return None


def _extract_verified_articles(identity, pages):
    """Validate identity and extract article 15-17 from actual PDF page text."""
    identity = " ".join(str(identity or "").split())
    pages = " ".join(str(pages or "").split())
    if not (re.search(r"NOMOR\s+7\s+TAHUN\s+2022", identity, re.I)
            and re.search(
                r"PENANGANAN\s+TEMUAN\s+DAN\s+LAPORAN\s+PELANGGARAN",
                identity, re.I)):
        return None
    matches = [p.search(pages) for p in map(_ARTICLE, (15, 16, 17, 18))]
    if any(match is None for match in matches):
        return None
    if not all(matches[i].start() < matches[i + 1].start()
               for i in range(len(matches) - 1)):
        return None
    passage = pages[matches[0].start():matches[-1].start()].strip()
    # Article text (not just article labels) must establish the exact order.
    if not (re.search(r"kajian\s+awal", passage, re.I)
            and re.search(r"syarat\s+formal|syarat\s+materi", passage, re.I)
            and re.search(r"diputuskan\s+melalui\s+rapat\s+pleno", passage, re.I)
            and re.search(r"buku\s+register|nomor\s+registrasi", passage, re.I)):
        return None
    return passage[:9800]


def read_primary_process_provisions():
    """Return READ source ONLY for verified official PDF clauses, else None."""
    raw = _fetch_pdf_bytes()
    if raw is None:
        return None
    page_text = _pdf_page_text(raw)
    if not page_text:
        return None
    passage = _extract_verified_articles(*page_text)
    if passage is None:
        return None
    return {
        "id": SOURCE_ID,
        "url": OFFICIAL_PDF,
        "resolved_url": OFFICIAL_PDF,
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
