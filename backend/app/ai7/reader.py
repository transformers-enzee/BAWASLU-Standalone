"""Bounded public readers. No model credentials or browser cookies enter this client."""

import asyncio
import io
import ipaddress
import json
import re
import sys
from urllib.parse import urljoin, urlsplit
import httpx
from app.unified_ai.web import safe_url, parse_html, MAX_BYTES
from app.unified_ai.contract import safe_for_public


def public_allowed(query, private=()):
    if not safe_for_public(query) or re.search(
        r"\b(?:confidential|secret|private|internal|restricted|rahasia|pribadi|smartradar)\b|[^\s]+\.(?:pdf|docx|txt)\b",
        query,
        re.I,
    ):
        return False
    tokens = set(re.findall(r"[\w-]{4,}", query.casefold()))
    for page in private:
        text = page.get("title", "") + " " + page["excerpt"]
        identifiers = re.findall(r"\b(?:[A-Z]+-\d+|[A-Z]{2,}\d+)\b", text)
        if any(i.lower() in query.lower() for i in identifiers):
            return False
        if any(
            query.lower().find(s.lower()) >= 0
            for s in re.findall(r"\b(?:[A-Z][a-z]+ ){1,3}[A-Z][a-z]+\b", text)
        ):
            return False
        if any(
            k in tokens
            for k in re.findall(
                r"(?i)(?:project|proyek|code name|codename)\s+([\w-]+)", text.casefold()
            )
        ):
            return False
        if any(
            phrase.lower() in query.lower()
            for phrase in re.findall(r"\b\d+ \w+ \w+", text)
        ):
            return False
    return True


async def parse(name, raw, timeout=9):
    """Separate process makes oversized or stalled PDF parsing cancellable."""
    async with asyncio.timeout(timeout):
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "app.ai7.reader",
            name,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            out, _ = await proc.communicate(raw)
            if proc.returncode:
                raise ValueError("No readable text or unsupported file")
            return json.loads(out)
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()


def select(text, question, limit=3800):
    """Retain one early passage and relevant passages at any depth."""
    if len(text) <= limit:
        return text
    tokens = set(re.findall(r"\w{4,}", question.lower()))
    chunks = [text[i : i + 900] for i in range(0, len(text), 900)]
    score = lambda i: len(tokens & set(re.findall(r"\w+", chunks[i].lower())))
    order = sorted(range(1, len(chunks)), key=score, reverse=True)
    indices = sorted([0] + order[: max(0, limit // 900 - 1)])
    result = chunks[0]
    for prev, current in zip(indices, indices[1:]):
        if current != prev + 1:
            result += "\n…\n"
        result += chunks[current]
    return result[:limit]


def read_limit(prefix):
    # Binary reports share the isolated parser's existing input limit.
    return 5 * 1024 * 1024 if prefix.startswith(b"%PDF-") else MAX_BYTES


async def read(url, question="", attachment=False):
    async with (
        asyncio.timeout(14 if attachment else 8),
        httpx.AsyncClient(trust_env=False, timeout=5) as client,
    ):
        for _ in range(4):
            if not safe_url(url) or "\\" in url:
                raise ValueError("Unsafe address")
            host = urlsplit(url).hostname.encode("idna").decode()
            resolved = await asyncio.get_running_loop().getaddrinfo(host, 443)
            ips = [ipaddress.ip_address(row[4][0]) for row in resolved]
            if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
                raise ValueError("Private destination")
            ip = min(ips, key=lambda a: a.version)
            pinned = httpx.URL(url).copy_with(host=str(ip))
            # Dial the checked address and authenticate the original TLS hostname.
            client.cookies.clear()
            async with client.stream(
                "GET",
                pinned,
                headers={"Host": host, "Accept-Encoding": "identity"},
                extensions={"sni_hostname": host},
            ) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers["location"])
                    continue
                response.raise_for_status()
                raw = bytearray()
                if response.headers.get("content-encoding", "identity") != "identity":
                    raise ValueError("Unsupported encoding")
                async for data in response.aiter_raw(65536):
                    if len(data) + len(raw) > read_limit(raw or data):
                        raise ValueError("Page too large")
                    raw.extend(data)
                raw = bytes(raw)
                if raw.startswith(b"%PDF-"):
                    _, sections, short = await parse("source.pdf", raw)
                    text = "\n".join(r["section"] + " • " + r["text"] for r in sections)
                    info = dict(
                        title=urlsplit(url).path.split("/")[-1] or host,
                        excerpt=text,
                        locator="PDF excerpts",
                        truncated=short,
                    )
                else:
                    info = parse_html(raw, url)
                    if not info:
                        raise ValueError("No readable page")
                if not attachment:
                    info["truncated"] = bool(
                        info.get("truncated") or len(info["excerpt"]) > 3800
                    )
                    info["excerpt"] = select(info["excerpt"], question)
                return dict(info, url=url, group="web")
        raise ValueError("Redirect limit")


if __name__ == "__main__":
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (640 * 1024**2, 640 * 1024**2))
    resource.setrlimit(resource.RLIMIT_CPU, (6, 7))
    from app.ai4.attachments import file_sections
    from pypdf import PdfReader

    raw = sys.stdin.buffer.read(5242881)
    name = sys.argv[1]
    if len(raw) > 5242880:
        raise ValueError("File exceeds limit")
    if name.lower().endswith(".pdf") and raw.startswith(b"%PDF-"):
        pdf = PdfReader(io.BytesIO(raw), strict=False)
        if pdf.is_encrypted or len(pdf.pages) > 200:
            raise ValueError()
        rows = []
        remaining = 140000
        for index, page in enumerate(pdf.pages, 1):
            text = (page.extract_text() or "").strip()[: min(5000, remaining)]
            if text:
                rows.append(dict(section=f"page {index}", text=text))
            remaining -= len(text)
            if remaining <= 0:
                break
        if not rows:
            raise ValueError()
        result = [
            name,
            rows,
            len(rows) < len(pdf.pages)
            or not remaining
            or any(len(s["text"]) == 5000 for s in rows),
        ]
    else:
        result = file_sections(name, raw)
    print(json.dumps(result))
