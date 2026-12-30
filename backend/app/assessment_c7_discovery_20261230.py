"""C7 authoritative-source discovery: bounded, allowlisted, event-specific, and mockable.

C7 could retrieve a page but it could not find one: the retrieval adapter required the caller to
supply the candidate URLs, so an assessment could never answer "which official record covers this
hearing?" on its own. This module is that missing step, and it is deliberately the narrowest one
that works.

A discovery request is built from the assessment, not from the raw post: the subject the gap is
about, the entities the post names, the event date the record carries, the fact that is missing and
the domains that are permitted to answer it. The query is composed from exactly those parts, so the
same record always produces the same request.

Execution is injected. :func:`channel` takes a ``search(query, domains) -> rows`` transport, so a
fixture can stand in for a provider and the production transport is an adapter that refuses to run
unless it is separately authorized. Nothing here crawls: a bounded number of queries, a bounded
number of results, one attempt per query, no retry, and no fallback to an unapproved domain.

What discovery does *not* do is decide reliability. A candidate is a URL with a title and a
snippet; whether it is evidence about *this* event is settled by validation
(``assessment_c7_enrichment_20261230``), which rejects an official page that describes the
institution instead of the event.

``C7_DISCOVERY_20261230_1``.
"""
from datetime import datetime, timezone
from urllib.parse import urlsplit

from . import assessment_c7_contract_20261230 as c7
from . import assessment_c7_retrieval_20261230 as retrieval
from .unified_ai import web

VERSION = "C7_DISCOVERY_20261230_1"

# Bounded work. A query budget is separate from the retrieval budget: discovery spends searches,
# retrieval spends page reads, and neither can borrow from the other.
MAX_QUERIES = 2
QUERY_CEILING = 6
MAX_RESULTS = 4
RESULT_CEILING = 8
MAX_QUERY_CHARS = 200

DISCOVERED = "DISCOVERED"
NO_ALLOWLISTED_SOURCE = "NO_ALLOWLISTED_SOURCE"
NO_SEARCH_CHANNEL = "NO_SEARCH_CHANNEL"
NOT_AUTHORIZED = "NOT_AUTHORIZED"
SEARCH_FAILED = "SEARCH_FAILED"
BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
NOT_STARTED = "NOT_STARTED"
STATUSES = (DISCOVERED, NO_ALLOWLISTED_SOURCE, NO_SEARCH_CHANNEL, NOT_AUTHORIZED, SEARCH_FAILED,
            BUDGET_EXHAUSTED, NOT_STARTED, c7.NO_TARGETS)

RULE = ("discovery finds candidates inside an authorized allowlist and nothing else; it never "
        "crawls, never retries and never treats a candidate as evidence")


def _now(now=None):
    moment = now or datetime.now(timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _domains(values):
    """The approved domains, in order, without duplicates."""
    out = []
    for row in values or []:
        text = str(row or "").strip().lower().rstrip(".")
        if text and text not in out:
            out.append(text)
    return out


def authorization_block(authorization):
    """The discovery authorization, normalized. Anything missing leaves it unestablished.

    Discovery and retrieval are authorized separately on purpose: a caller may allow a page to be
    read without allowing the engine to look for one, and the other way round. A paid provider
    search is never authorized here, whatever the caller sets.
    """
    auth = authorization or {}
    matter = str(auth.get("matter_id") or "").strip()
    approver = str(auth.get("approved_by") or "").strip()
    requested = bool(auth.get("discovery_authorized"))
    requested_domains = _domains(auth.get("allowlist"))
    approved = [row for row in requested_domains if web.official("https://" + row)]
    rejected = [row for row in requested_domains if row not in approved]
    allowlist = approved or list(web.OFFICIAL)
    try:
        maximum = int(auth.get("max_queries") or MAX_QUERIES)
    except (TypeError, ValueError):
        maximum = MAX_QUERIES
    try:
        results = int(auth.get("max_results") or MAX_RESULTS)
    except (TypeError, ValueError):
        results = MAX_RESULTS
    established = bool(matter and approver and requested)
    return {
        "established": established,
        "matter_id": matter or None,
        "approved_by": approver or None,
        "discovery_authorized": requested,
        "allowlist": allowlist,
        "rejected_domains": rejected,
        "max_queries": max(0, min(maximum, QUERY_CEILING)),
        "max_results": max(0, min(results, RESULT_CEILING)),
        "live_search_authorized": bool(auth.get("live_search_authorized")),
        "paid_provider_request_authorized": False,
        "reason": ("" if established else
                   "a discovery needs matter_id, approved_by and discovery_authorized"),
    }


def queries_for(subject, entities, event_date="", maximum=MAX_QUERIES):
    """The bounded query set for one request: the subject, then the subject with its date."""
    text = str(subject or "").strip()
    tokens = [str(row).strip() for row in entities or [] if str(row).strip()]
    base = " ".join([text] + [row for row in tokens if row.lower() not in text.lower()]).strip()
    if not base:
        return []
    queries = [base]
    date = str(event_date or "").strip()
    if date:
        queries.append(base + " " + date)
    return [row[:MAX_QUERY_CHARS] for row in queries[:max(0, maximum)]]


def request_for(target, *, event_date="", allowlist=(), max_results=MAX_RESULTS):
    """One targeted discovery request: event, entities, date, missing fact, permitted domains."""
    name = str(target.get("target") or "")
    spec = c7.TARGETS.get(name) or {}
    entities = [str(row).strip() for row in (target.get("anchor_tokens") or [])
                if str(row).strip()]
    return {
        "target": name,
        "field": spec.get("field") or target.get("field"),
        "subject": str(target.get("query") or "").strip(),
        "entities": entities,
        "event_date": str(event_date or "").strip(),
        "requested_fact": spec.get("question") or "",
        "material_when": spec.get("material_when") or "",
        "domains": _domains(allowlist),
        "queries": queries_for(target.get("query"), entities, event_date),
        "max_results": max(0, min(int(max_results or MAX_RESULTS), RESULT_CEILING)),
        "provider_calls_required": False,
    }


def _score(row, anchor_tokens):
    """Rank a candidate: an event-specific title first, an official publisher next, then URL."""
    text = (str(row.get("title") or "") + " " + str(row.get("snippet") or "")).lower()
    hits = sum(1 for token in anchor_tokens or [] if str(token).lower() in text)
    return (-hits, not web.official(row.get("url")), str(row.get("url") or ""))


def filter_candidates(rows, *, allowlist, max_results=MAX_RESULTS, anchor_tokens=()):
    """Keep the usable candidates and record why each rejected one was refused."""
    usable, rejected, seen = [], [], set()
    for row in rows or []:
        if not isinstance(row, dict):
            rejected.append({"url": "", "code": "CANDIDATE_NOT_A_RECORD"})
            continue
        url = str(row.get("url") or "").strip()
        if not web.safe_url(url):
            rejected.append({"url": url[:1800], "code": "UNSAFE_OR_INVALID_URL"})
            continue
        if not retrieval.allowed(url, allowlist):
            rejected.append({"url": url[:1800], "code": "DOMAIN_NOT_ALLOWLISTED",
                             "host": (urlsplit(url).hostname or "").lower()})
            continue
        key = web.canonical(url)
        if key in seen:
            rejected.append({"url": url[:1800], "code": "DUPLICATE_SOURCE"})
            continue
        seen.add(key)
        usable.append({"url": url, "title": str(row.get("title") or "")[:170],
                       "snippet": str(row.get("snippet") or "")[:300],
                       "published_at": str(row.get("published_at") or "")[:10],
                       "publisher": retrieval.publisher_of(url, allowlist),
                       "official": web.official(url)})
    ranked = sorted(usable, key=lambda row: _score(row, anchor_tokens))
    return ranked[:max_results], rejected


def channel(plan_block, *, authorization, search, event_date="", allowlist=None, now=None):
    """The discovery callable retrieval consumes, plus the block that records what it did.

    The callable takes one query string - the same shape ``retrieval.retrieve`` already passes - so
    the retrieval path is unchanged. Requests are built once from the plan, and a query is executed
    at most once: a second target that shares a query reuses the first answer.
    """
    auth = (authorization if isinstance(authorization, dict) and "established" in authorization
            else authorization_block(authorization))
    approved = _domains(allowlist) or list(auth.get("allowlist") or web.OFFICIAL)
    targets = [row for row in (plan_block.get("targets") or [])
               if row.get("status") == c7.ELIGIBLE]
    requests = [request_for(row, event_date=event_date, allowlist=approved,
                            max_results=auth.get("max_results") or MAX_RESULTS)
                for row in targets]
    block = {"version": VERSION, "contract": c7.CONTRACT, "authorization": auth,
             "requests": requests, "queries": [], "calls": 0, "candidates": [], "rejected": [],
             "candidate_count": 0, "status": NOT_STARTED, "reason": "", "started_at": _now(now),
             "budget": {"max_queries": auth.get("max_queries") or 0, "spent": 0,
                        "ceiling": QUERY_CEILING},
             "paid_provider_request_authorized": False, "rule": RULE}
    cache = {}
    if not auth.get("established"):
        block.update(status=NOT_AUTHORIZED, reason=auth.get("reason") or "not authorized")
    elif search is None:
        block.update(status=NO_SEARCH_CHANNEL, reason="no discovery transport was supplied")
    elif not requests:
        block.update(status=c7.NO_TARGETS, reason="no contextual gap is eligible for discovery")

    def call(query):
        text = str(query or "").strip()
        if text in cache:
            return cache[text]
        if block["status"] in (NOT_AUTHORIZED, NO_SEARCH_CHANNEL, c7.NO_TARGETS):
            cache[text] = []
            return []
        if not text:
            cache[text] = []
            return []
        if block["budget"]["spent"] >= block["budget"]["max_queries"]:
            block.update(status=BUDGET_EXHAUSTED, reason="the query budget is spent")
            cache[text] = []
            return []
        request = next((row for row in requests if text in row["queries"]), None)
        if request is None:
            request = request_for({"target": "", "query": text, "anchor_tokens": []},
                                  event_date=event_date, allowlist=approved,
                                  max_results=auth.get("max_results") or MAX_RESULTS)
        block["budget"]["spent"] += 1
        block["calls"] += 1
        row = {"query": text, "target": request.get("target"), "field": request.get("field"),
               "domains": request.get("domains") or approved, "status": NO_ALLOWLISTED_SOURCE,
               "candidates": 0, "usable": 0, "reason": ""}
        block["queries"].append(row)
        try:
            rows = list(search(text, list(row["domains"])) or [])
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            row.update(status=SEARCH_FAILED, reason=type(exc).__name__)
            block.update(status=SEARCH_FAILED, reason="the discovery transport failed")
            cache[text] = []
            return []
        usable, rejected = filter_candidates(
            rows, allowlist=approved, max_results=request.get("max_results") or MAX_RESULTS,
            anchor_tokens=request.get("entities") or [])
        row.update(candidates=len(rows), usable=len(usable),
                   status=DISCOVERED if usable else NO_ALLOWLISTED_SOURCE)
        block["candidates"].extend(usable)
        block["rejected"].extend(rejected)
        cache[text] = usable
        return usable

    return call, block


def refresh(block):
    """The block's status after execution, from the queries that actually ran."""
    if block.get("status") in (NOT_AUTHORIZED, NO_SEARCH_CHANNEL, c7.NO_TARGETS):
        return block
    statuses = [row.get("status") for row in block.get("queries") or []]
    block["candidate_count"] = len(block.get("candidates") or [])
    if not statuses:
        block["status"] = NOT_STARTED
        block["reason"] = "no query was executed"
    elif DISCOVERED in statuses:
        block["status"] = DISCOVERED
        block["reason"] = "%d allowlisted candidate(s) from %d quer(ies)" % (
            block["candidate_count"], len(statuses))
    elif SEARCH_FAILED in statuses:
        block["status"] = SEARCH_FAILED
        block["reason"] = "the discovery transport failed"
    elif BUDGET_EXHAUSTED in statuses:
        block["status"] = BUDGET_EXHAUSTED
        block["reason"] = "the query budget is spent"
    else:
        block["status"] = NO_ALLOWLISTED_SOURCE
        block["reason"] = "no query returned an allowlisted candidate"
    return block


def validate(block):
    """A discovery block may not claim a paid search, an unapproved domain or unbounded work."""
    if block.get("paid_provider_request_authorized"):
        raise ValueError("C7 discovery never authorizes a paid provider search")
    if block.get("status") not in STATUSES:
        raise ValueError("Unknown discovery status: %r" % (block.get("status"),))
    if len(block.get("queries") or []) > QUERY_CEILING:
        raise ValueError("Discovery ran more queries than its ceiling allows")
    allowlist = (block.get("authorization") or {}).get("allowlist") or []
    for row in block.get("requests") or []:
        if row.get("provider_calls_required"):
            raise ValueError("A discovery request never requires a paid provider call")
        for domain in row.get("domains") or []:
            if domain not in allowlist:
                raise ValueError("A discovery request names an unauthorized domain: %r" % (domain,))
        if len(row.get("queries") or []) > MAX_QUERIES:
            raise ValueError("A discovery request carries more queries than it may")
    for row in block.get("candidates") or []:
        if not retrieval.allowed(row.get("url"), allowlist):
            raise ValueError("A discovery candidate sits outside the allowlist")
    return block


def summary(block):
    """One reader-facing line about what discovery did."""
    status = block.get("status")
    if status == NOT_AUTHORIZED:
        return "source discovery was not authorized, so no search was performed"
    if status == NO_SEARCH_CHANNEL:
        return "no discovery transport was available, so no search was performed"
    if status == c7.NO_TARGETS:
        return "the post left no contextual gap worth researching"
    if status == DISCOVERED:
        return "%d allowlisted candidate(s) found in %d quer(ies)" % (
            block.get("candidate_count") or 0, len(block.get("queries") or []))
    if status == SEARCH_FAILED:
        return "the discovery transport failed, so no candidate was used"
    if status == BUDGET_EXHAUSTED:
        return "the discovery query budget was spent before a candidate was found"
    if status == NOT_STARTED:
        return "discovery was planned but never queried"
    return "discovery found no allowlisted candidate"
