"""Offline transports for the C7 path: a fixture search and a fixture page fetch.

The C7 code paths take their transports as arguments so a replay can run them without a network.
This module holds the two fakes that stand in for the outside world, in one place, so the offline
replay script and the offline tests exercise the same objects:

* :class:`FixtureSearch` answers ``search(query, domains)`` from a ``{match: rows}`` mapping, and
  records every query it was asked;
* :func:`fixture_fetch` answers ``fetch(url)`` from a ``{url: page}`` mapping by running the real
  retrieval adapter against a fake HTTP client, so the DNS pinning, allowlist, redirect and parse
  code under test is the production code and only the socket is absent.

Neither object is a source of truth about the live web, and nothing here reaches it.

``C7_OFFLINE_REPLAY_20261230_1``.
"""
from urllib.parse import urlsplit

from . import assessment_c7_retrieval_20261230 as retrieval

VERSION = "C7_OFFLINE_REPLAY_20261230_1"

# A public, stable address so the retrieval adapter's public-address check passes offline.
PUBLIC_IP = "93.184.216.34"


class FixtureSearch:
    """A discovery transport that answers from fixtures and records what it was asked."""

    def __init__(self, rows):
        self.rows = dict(rows or {})
        self.calls = []

    def __call__(self, query, domains=None):
        text = str(query or "").lower()
        self.calls.append({"query": str(query or ""), "domains": list(domains or [])})
        out = []
        for match, rows in self.rows.items():
            if str(match).lower() in text:
                out.extend(rows or [])
        return out


class _Response:
    def __init__(self, status, headers, body):
        self.status_code = status
        self.headers = headers
        self._body = body
        self.closed = False

    def iter_bytes(self, chunk_size=8192):
        for start in range(0, len(self._body), chunk_size):
            yield self._body[start:start + chunk_size]

    def close(self):
        self.closed = True


class _Client:
    """The slice of ``httpx.Client`` that ``retrieval.fetch_reference`` uses."""

    def __init__(self, response):
        self.response = response

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def build_request(self, method, url, headers=None, extensions=None):
        return {"method": method, "url": url, "headers": headers or {}}

    def send(self, request, stream=True, follow_redirects=False):
        return self.response


def _page(page):
    """A fixture page. A ``published`` value becomes the page's own publication meta tag."""
    row = page if isinstance(page, dict) else {"html": str(page or "")}
    html = str(row.get("html") or "")
    published = str(row.get("published") or "")
    if published and "article:published_time" not in html:
        html = html.replace("<head>",
                            '<head>\n<meta property="article:published_time" content="%s">'
                            % published, 1)
    return {"html": html, "status": int(row.get("status") or 200),
            "published": published,
            "content_type": str(row.get("content_type") or "text/html; charset=utf-8")}


def fixture_fetch(pages, *, resolver=None, allowlist=None, default=PUBLIC_IP):
    """A ``fetch(url)`` callable that answers from fixtures through the real retrieval adapter.

    A page is matched by its path first, then by its host and path, so a fixture keyed by the URL
    discovery returned is found even though the adapter requests the pinned address. With exactly
    one page configured that page answers every request.
    """
    rows = {str(key): _page(value) for key, value in (pages or {}).items()}
    resolve = resolver or (lambda host: [default])

    def call(url):
        target = urlsplit(str(url or ""))
        page = rows.get(str(url))
        if page is None:
            page = next((row for key, row in rows.items()
                         if urlsplit(key).path.rstrip("/") == target.path.rstrip("/")), None)
        if page is None and len(rows) == 1:
            page = next(iter(rows.values()))
        page = page or {"html": "", "status": 404, "published": "",
                        "content_type": "text/html; charset=utf-8"}
        body = page["html"].encode("utf-8")
        headers = {"content-type": page["content_type"], "location": ""}
        return retrieval.fetch_reference(
            url, client_factory=lambda: _Client(_Response(page["status"], headers, body)),
            resolver=resolve, allowlist=allowlist)

    return call
