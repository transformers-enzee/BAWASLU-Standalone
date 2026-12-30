"""C7 authorized retrieval: bounded, allowlisted, fail-closed, and mockable end to end.

``unified_ai/web.py`` already reads public pages safely, and most of it is reusable exactly as it
stands: the official-domain list, :func:`safe_url`, and the HTML/PDF parsers are pure and are used
here unchanged. Two things made it unsuitable as it was for an assessment path, and both are
additions rather than rewrites:

* :func:`web.read_page` resolves DNS itself, so it cannot be exercised offline. This adapter takes
  the resolver and the HTTP client as arguments, which is what lets a fixture stand in for the
  network without a single real request;
* it treats any reachable page as a source. Enrichment needs the opposite default: a page is only
  usable when an authorization names its domain, its publication date is fresh enough for the
  event, and its text is long enough to quote.

Nothing here retries. One attempt per request id, one request id per target, and the budget counts
every network operation. A failure is a status with a reason, never an exception and never a second
try: an unreachable reference is recorded as unavailable and the assessment stands.

Live transport is refused unless the authorization carries ``live_retrieval_authorized``. This
milestone never sets it, so every test here runs against an injected client.

``C7_RETRIEVAL_20261230_1``.
"""
import ipaddress
import time
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

from . import assessment_c7_contract_20261230 as c7
from .unified_ai import web

VERSION = "C7_RETRIEVAL_20261230_1"

MAX_BYTES = 400_000
MAX_REDIRECTS = 3
DEFAULT_TIMEOUT = 8.0
DEFAULT_MAX_REQUESTS = 3
REQUEST_CEILING = 6

# How stale a reference may be for the event it is meant to establish.
MAX_REFERENCE_AGE_DAYS = 730

# Who publishes a domain. Provenance a reader can check, not a guess from the URL.
PUBLISHERS = {
    "mkri.id": "Mahkamah Konstitusi Republik Indonesia",
    "bawaslu.go.id": "Badan Pengawas Pemilu",
    "kpu.go.id": "Komisi Pemilihan Umum",
    "dkpp.go.id": "Dewan Kehormatan Penyelenggara Pemilu",
    "mahkamahagung.go.id": "Mahkamah Agung Republik Indonesia",
    "peraturan.bpk.go.id": "Badan Pemeriksa Keuangan - JDIH",
    "jdihn.go.id": "Jaringan Dokumentasi dan Informasi Hukum Nasional",
    "setneg.go.id": "Kementerian Sekretariat Negara",
    "kemendagri.go.id": "Kementerian Dalam Negeri",
    "mpr.go.id": "Majelis Permusyawaratan Rakyat",
}


def _now(now=None):
    moment = now or datetime.now(timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def publisher_of(url, allowlist=None):
    """The publisher a domain belongs to, by the longest approved suffix that matches."""
    host = (urlsplit(str(url or "")).hostname or "").lower().rstrip(".")
    domains = list(PUBLISHERS) + [str(row) for row in (allowlist or []) if str(row) not in PUBLISHERS]
    matches = [domain for domain in domains if host == domain or host.endswith("." + domain)]
    if not matches:
        return host
    best = max(matches, key=len)
    return PUBLISHERS.get(best, best)


def authorization_block(authorization):
    """The retrieval authorization, normalized. Anything missing leaves it unestablished."""
    auth = authorization or {}
    matter = str(auth.get("matter_id") or "").strip()
    approver = str(auth.get("approved_by") or "").strip()
    requested = bool(auth.get("retrieval_authorized"))
    requested_domains = [str(row).strip().lower() for row in (auth.get("allowlist") or [])
                         if str(row).strip()]
    approved = tuple(row for row in requested_domains if web.official("https://" + row))
    rejected_domains = [row for row in requested_domains if row not in approved]
    allowlist = approved or web.OFFICIAL
    try:
        maximum = int(auth.get("max_requests") or DEFAULT_MAX_REQUESTS)
    except (TypeError, ValueError):
        maximum = DEFAULT_MAX_REQUESTS
    try:
        timeout = float(auth.get("timeout_s") or DEFAULT_TIMEOUT)
    except (TypeError, ValueError):
        timeout = DEFAULT_TIMEOUT
    established = bool(matter and approver and requested)
    return {
        "established": established,
        "matter_id": matter or None,
        "approved_by": approver or None,
        "retrieval_authorized": requested,
        "allowlist": list(allowlist),
        "rejected_domains": rejected_domains,
        "max_requests": max(0, min(maximum, REQUEST_CEILING)),
        "timeout_s": timeout,
        "live_retrieval_authorized": bool(auth.get("live_retrieval_authorized")),
        "paid_provider_request_authorized": False,
        "reason": ("" if established else
                   "a retrieval needs matter_id, approved_by and retrieval_authorized"),
    }


def allowed(url, allowlist):
    """True when the URL's host is inside the approved list."""
    host = (urlsplit(str(url or "")).hostname or "").lower().rstrip(".")
    return bool(host) and any(host == domain or host.endswith("." + domain)
                              for domain in allowlist or web.OFFICIAL)


def _record(url, *, now=None):
    return {"status": c7.UNAVAILABLE, "url": str(url or ""), "resolved_url": "",
            "publisher": publisher_of(url), "title": "", "published_at": "", "updated_at": "",
            "retrieved_at": _now(now), "excerpt": "", "digest": "", "document_type": "",
            "bytes": 0, "attempts": 1, "redirects": 0, "reason": "", "elapsed_s": 0.0}


def fetch_reference(url, *, client_factory, resolver=None, allowlist=None, timeout_s=None,
                    max_bytes=MAX_BYTES, now=None):
    """Read one allowlisted public page. Bounded, pinned and fail-closed.

    The DNS answer and the HTTP client are both injected, so the same code path runs against a
    fixture and against the network; only the arguments differ. A resolution that returns a
    non-public address, a redirect that leaves the allowlist, an oversized or unreadable document
    and an exhausted timeout all end in ``UNAVAILABLE`` with the reason kept.
    """
    started = time.monotonic()
    allowlist = tuple(allowlist or web.OFFICIAL)
    timeout = float(timeout_s or DEFAULT_TIMEOUT)
    record = _record(url, now=now)
    current = str(url or "")
    if not web.safe_url(current) or not allowed(current, allowlist):
        record["reason"] = "SOURCE_NOT_ALLOWLISTED_OR_UNSAFE"
        return record
    resolve = resolver or web.addresses
    for hop in range(MAX_REDIRECTS + 1):
        record["redirects"] = hop
        if not web.safe_url(current) or not allowed(current, allowlist):
            record["reason"] = "REDIRECT_OUTSIDE_ALLOWLIST"
            break
        parsed = urlsplit(current)
        host = parsed.hostname or ""
        try:
            addresses = [str(row) for row in (resolve(host) or [])]
        except (OSError, ValueError, TypeError):
            addresses = []
        if not addresses:
            record["reason"] = "PUBLIC_DNS_RESOLUTION_FAILED"
            break
        try:
            address = sorted(addresses)[0]
            if not ipaddress.ip_address(address).is_global:
                record["reason"] = "RESOLVED_TO_NON_PUBLIC_ADDRESS"
                break
        except ValueError:
            record["reason"] = "RESOLVED_TO_NON_PUBLIC_ADDRESS"
            break
        authority = ("[" + address + "]") if ":" in address else address
        pinned = ("https://" + authority + (parsed.path or "/")
                  + ("?" + parsed.query if parsed.query else ""))
        try:
            with client_factory() as client:
                request = client.build_request("GET", pinned, headers={
                    "Host": host, "Accept": "text/html,application/xhtml+xml,application/pdf",
                    "User-Agent": "SmartRadar-BAWASLU-C7/1.0"},
                    extensions={"sni_hostname": host})
                response = client.send(request, stream=True, follow_redirects=False)
                try:
                    if response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get("location")
                        if not location:
                            record["reason"] = "REDIRECT_WITHOUT_TARGET"
                            break
                        current = urljoin(current, location)
                        record["reason"] = "EXCEEDED_REDIRECT_LIMIT"
                        continue
                    if response.status_code != 200:
                        record["reason"] = "HTTP_%s" % response.status_code
                        break
                    kind = str(response.headers.get("content-type", "")).lower()
                    if not any(token in kind for token in ("html", "pdf")):
                        record["reason"] = "UNSUPPORTED_SOURCE_FORMAT"
                        break
                    data = bytearray()
                    for chunk in response.iter_bytes(chunk_size=8192):
                        data.extend(chunk)
                        if len(data) > max_bytes:
                            raise ValueError("source too large")
                    content = (web.parse_pdf(bytes(data), current) if "pdf" in kind
                               else web.parse_html(bytes(data), current))
                    if not content:
                        record["reason"] = "NO_READABLE_SOURCE_TEXT"
                        break
                    record.update({
                        "status": c7.RETRIEVED, "resolved_url": current,
                        "publisher": publisher_of(current, allowlist),
                        "title": content.get("title") or "",
                        "published_at": content.get("published_at") or "",
                        "updated_at": content.get("updated_at") or "",
                        "excerpt": content.get("excerpt") or "",
                        "digest": c7.digest(content.get("excerpt") or ""),
                        "document_type": content.get("document_type") or "",
                        "bytes": len(data), "reason": "SOURCE_CONTENT_RETRIEVED",
                        "document_allowlisted": True})
                    break
                finally:
                    response.close()
        except (OSError, ValueError, TypeError, RuntimeError):
            record["reason"] = "PUBLIC_PAGE_REQUEST_FAILED"
            break
    record["elapsed_s"] = round(time.monotonic() - started, 3)
    if record["elapsed_s"] > timeout:
        record.update(status=c7.UNAVAILABLE, excerpt="", digest="", reason="RETRIEVAL_TIMEOUT")
    return record


def _live_fetch(url, authorization, *, now=None):
    """The network transport, reachable only when the authorization grants it."""
    if not authorization.get("live_retrieval_authorized"):
        record = _record(url, now=now)
        record["reason"] = "LIVE_RETRIEVAL_NOT_AUTHORIZED"
        return record
    import httpx

    def factory():
        return httpx.Client(timeout=httpx.Timeout(authorization.get("timeout_s") or DEFAULT_TIMEOUT,
                                                  connect=3),
                            trust_env=False, follow_redirects=False)

    return fetch_reference(url, client_factory=factory,
                           allowlist=authorization.get("allowlist"),
                           timeout_s=authorization.get("timeout_s"), now=now)


def fresh(published_at, reference_date, *, max_age_days=MAX_REFERENCE_AGE_DAYS):
    """Whether a reference is close enough in time to the event it is meant to establish."""
    if not published_at:
        return False, "REFERENCE_UNDATED"
    try:
        published = datetime.strptime(str(published_at)[:10], "%Y-%m-%d").date()
    except ValueError:
        return False, "REFERENCE_DATE_UNREADABLE"
    if not reference_date:
        return True, ""
    try:
        anchor = datetime.strptime(str(reference_date)[:10], "%Y-%m-%d").date()
    except ValueError:
        return True, ""
    if (published - anchor).days > 30:
        return False, "REFERENCE_PREDATES_EVENT"
    if (anchor - published).days > max_age_days:
        return False, "REFERENCE_TOO_OLD_FOR_EVENT"
    return True, ""


def retrieve(plan_block, *, authorization, discovery=None, fetch=None, cache=None,
             reference_date="", diagnostics=None, now=None):
    """Run the plan's eligible targets against authorized retrieval. One attempt each.

    ``discovery(query)`` returns candidate ``{url, title, snippet}`` rows and ``fetch(url)``
    returns a retrieval record. Both are injected so a fixture can stand in for the network. With
    neither supplied the run fails closed: no candidates, no finding, the assessment stands.
    """
    diagnostics = diagnostics if diagnostics is not None else []
    cache = cache if cache is not None else {}
    auth = authorization
    block = {"authorization": auth, "requests": [],
             "budget": {"max_requests": auth.get("max_requests", 0), "spent": 0,
                        "ceiling": REQUEST_CEILING}}
    if not auth.get("established"):
        return {"status": c7.NOT_AUTHORIZED, "reason": auth.get("reason"), **block}
    targets = [row for row in (plan_block.get("targets") or [])
               if row.get("status") == c7.ELIGIBLE]
    if not targets:
        return {"status": c7.NO_TARGETS, "reason": "no contextual gap is eligible", **block}
    for target in targets:
        request_id = c7.digest({"matter": auth.get("matter_id"), "field": target["field"],
                                "query": target.get("query") or ""})[:16]
        row = {"request_id": request_id, "target": target["target"], "field": target["field"],
               "query": target.get("query") or "", "anchor_tokens": target.get("anchor_tokens") or [],
               "status": c7.UNAVAILABLE, "reason": "", "attempts": 1, "reference": None}
        if request_id in cache:
            row.update(status=c7.CACHED, reason="CACHED_RESULT",
                       reference=cache[request_id])
            block["requests"].append(row)
            diagnostics.append({"code": "C7_RETRIEVAL_CACHED", "field": target["field"],
                                "request_id": request_id})
            continue
        if block["budget"]["spent"] >= auth.get("max_requests", 0):
            row.update(status=c7.UNAVAILABLE, reason="BUDGET_EXHAUSTED")
            block["requests"].append(row)
            diagnostics.append({"code": "C7_RETRIEVAL_BUDGET_EXHAUSTED",
                                "field": target["field"]})
            continue
        if discovery is None:
            row.update(reason="NO_DISCOVERY_CHANNEL")
            block["requests"].append(row)
            diagnostics.append({"code": "C7_RETRIEVAL_NO_DISCOVERY",
                                "field": target["field"]})
            continue
        block["budget"]["spent"] += 1
        try:
            candidates = list(discovery(target.get("query") or "") or [])
        except (OSError, ValueError, TypeError, RuntimeError):
            candidates = []
        usable = [item for item in candidates
                  if web.safe_url(item.get("url")) and allowed(item.get("url"), auth.get("allowlist"))]
        if not usable:
            row.update(reason="NO_ALLOWLISTED_SOURCE")
            block["requests"].append(row)
            diagnostics.append({"code": "C7_RETRIEVAL_NO_ALLOWLISTED_SOURCE",
                                "field": target["field"], "candidates": len(candidates)})
            continue
        if block["budget"]["spent"] >= auth.get("max_requests", 0):
            row.update(reason="BUDGET_EXHAUSTED_AFTER_DISCOVERY")
            block["requests"].append(row)
            continue
        block["budget"]["spent"] += 1
        source = usable[0]
        try:
            record = (fetch or (lambda link: _live_fetch(link, auth, now=now)))(source["url"])
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            record = _record(source["url"], now=now)
            record["reason"] = "RETRIEVAL_FAILED_%s" % type(exc).__name__
        record["subject"] = target.get("query") or ""
        record["target"] = target["target"]
        record["field"] = target["field"]
        record["discovered_title"] = str(source.get("title") or "")[:170]
        record["discovered_snippet"] = str(source.get("snippet") or "")[:300]
        if record.get("status") == c7.RETRIEVED:
            ok, why = fresh(record.get("published_at"), reference_date)
            if not ok:
                record.update(status=c7.UNAVAILABLE, reason=why, excerpt="", digest="")
        row.update(status=c7.RETRIEVED if record.get("status") == c7.RETRIEVED else c7.UNAVAILABLE,
                   reason=record.get("reason") or "", reference=record)
        cache[request_id] = record
        block["requests"].append(row)
        diagnostics.append({"code": "C7_RETRIEVAL_%s" % (row["status"],),
                            "field": target["field"], "request_id": request_id,
                            "digest": record.get("digest") or "",
                            "publisher": record.get("publisher") or "",
                            "reason": row["reason"]})
    retrieved = [row for row in block["requests"] if row["status"] in (c7.RETRIEVED, c7.CACHED)]
    block["status"] = c7.RETRIEVED if retrieved else c7.UNAVAILABLE
    block["retrieved_count"] = len(retrieved)
    block["reason"] = "" if retrieved else "no authorized reference was retrieved"
    return block
