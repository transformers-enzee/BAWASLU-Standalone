"""DANIA-only read adapter for authorized, already captured monitoring data.

Never schedules a crawl, mutates evidence, or elevates the requesting officer.
Counts come from the source selectors; retrieved posts are bounded samples.
"""
import re
import logging
from datetime import date, timedelta

from app.unified_ai.saved import make, score, dedupe

LOG = logging.getLogger(__name__)
MONITORING = re.compile(r"\b(?:smart\s*radar|social listening|candidate (?:listening|tracking)|watchlist|monitor(?:ing|ed)?|pemantauan|proyek|projek|projects?|captured|collected|saved posts?|own posts?|mentions?|percakapan|unggahan|postingan|kandidat|calon)\b", re.I)
CANDIDATE = re.compile(r"\b(?:candidate|kandidat|calon|watchlist|own posts?|mentions?|unggahan|postingan)\b", re.I)
PROJECT = re.compile(r"\b(?:social listening|projects?|projek|proyek|captured posts|percakapan)\b", re.I)
FOLLOWUP = re.compile(r"\b(?:mentions?|own posts?|compare|what about|bagaimana dengan|bandingkan|lanjutkan)\b", re.I)
MAX_PROJECTS = 4
MAX_PROFILES = 3
PAGE_SIZE = 50
MAX_POSTS = 8


def _contains(text, name):
    name = str(name or "").strip().casefold()
    return bool(len(name) >= 3 and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text.casefold()))


def _window(question, today):
    """Explicit ISO dates or a bounded last-N-days range."""
    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", question)
    try:
        if len(dates) == 2:
            a, b = sorted(date.fromisoformat(v) for v in dates)
            return a.isoformat(), b.isoformat()
        if len(dates) == 1:
            d = date.fromisoformat(dates[0]).isoformat()
            return d, d
        m = re.search(r"\b(?:last|past|previous)\s+(\d{1,3})\s+days?\b|\b(\d{1,3})\s+hari\s+terakhir\b", question, re.I)
        if m:
            end = date.fromisoformat(str(today)[:10])
            days = int(m.group(1) or m.group(2))
            if 1 <= days <= 365:
                return (end - timedelta(days=days-1)).isoformat(), end.isoformat()
    except (TypeError, ValueError):
        pass
    return "", ""


def _snapshot(ident, title, excerpt):
    row = make(ident, "SAVED_MONITORING_SCOPE", title, excerpt, review="AUTHORIZED_SCOPE_SNAPSHOT")
    row["reason"] = "Authorized monitoring selector aggregate; counts are scoped to the stated project/profile and filters."
    return row


def _post(ident, title, text, url, published, review):
    row = make(ident, "SAVED_SOCIAL", title, text, url, published, review=review)
    row["reason"] = "Authorized saved public post; not independently verified or a legal finding. Source status: " + str(review or "UNKNOWN")[:200]
    return row


def _eligible_project(p):
    return bool(p.get("id")) and not (p.get("hidden") is True or p.get("archived") is True or str(p.get("status") or "").casefold() == "archived")


def collect(db, grant, question, *, today="", prior_question="", force=False):
    """Return (sources, warnings, handled). All selectors use the caller grant."""
    from app.campaigns import campaign_action
    from app.registry import registry_action

    warnings, scope_rows, posts = [], [], []
    projects, profiles, accounts = [], [], []
    projects_available = profiles_available = False
    query = question
    if prior_question and FOLLOWUP.search(question):
        query = question + "\n" + prior_question
    explicit = bool(MONITORING.search(query))
    try:
        projects = [r for r in campaign_action(db, grant, "listCampaigns", {}).get("campaigns", []) if _eligible_project(r)]
        projects_available = True
    except Exception:
        db.rollback()
        LOG.exception("DANIA_MONITORING_PROJECT_LIST_UNAVAILABLE")
        warnings.append("Authorized Social Listening project list unavailable.")
    try:
        result = registry_action(db, grant, "list", {"view": "candidate_watchlist"})
        profiles = [p for p in result.get("items", []) if p.get("id") and p.get("type") == "Candidate"]
        accounts = result.get("accounts", [])
        profiles_available = True
    except Exception:
        db.rollback()
        LOG.exception("DANIA_MONITORING_PROFILE_LIST_UNAVAILABLE")
        warnings.append("Authorized Candidate Listening profile list unavailable.")
    named_profiles = [p for p in profiles if any(_contains(query, n) for n in [p.get("name"), *(p.get("candidate_aliases") or [])])]
    named_projects = [p for p in projects if _contains(query, p.get("name"))]
    handled = force or explicit or bool(named_profiles) or bool(named_projects and PROJECT.search(query))
    if not handled:
        return [], [], False

    start, end = _window(question, today)
    if not start and prior_question and FOLLOWUP.search(question):
        start, end = _window(prior_question, today)
    period = (start + " to " + end) if start else "all stored dates (no date filter)"
    warnings.append("Monitoring counts are permission-scoped stored records, not a measure of public opinion. Posts retrieved are bounded evidence samples, not an exhaustive corpus analysis.")
    candidate_requested = bool(named_profiles or CANDIDATE.search(query))
    project_requested = bool(PROJECT.search(query) or named_projects)
    selected_projects = named_projects or projects
    selected_profiles = named_profiles
    # Do not retrieve individual feeds merely because a name was unknown or a
    # generic watchlist/monitoring question was asked. A list can be answered
    # from registry metadata; individual evidence needs a resolved profile.
    if candidate_requested and not named_profiles and not re.search(r"\b(?:list|who|siapa|daftar|how many|berapa|watchlist)\b", question, re.I):
        warnings.append("No uniquely named authorized watchlist profile matched; specify a registered profile or alias for individual post evidence.")
    # Multiple ambiguous name matches must not silently become one identity.
    if len(named_profiles) > 1:
        warnings.append("Multiple authorized watchlist profiles matched the name/alias; distinguish them by profile ID or exact name before attributing any post.")
        selected_profiles = []
    if candidate_requested or not project_requested:
        if profiles_available:
            scope_rows.append(_snapshot("CL-REGISTRY", "Candidate Listening · authorized watchlist",
                "Visible watchlist profiles: " + str(len(profiles)) + ". Names: " + ", ".join(str(p.get("name") or "") for p in profiles[:30]) + ". A watchlist registration does not establish formal electoral candidacy."))
        if len(selected_profiles) > MAX_PROFILES:
            warnings.append("Candidate post retrieval is limited to " + str(MAX_PROFILES) + " profiles; specify a profile for fuller coverage.")
        # Listing the registry does not require pulling unrelated individual feeds.
        if not named_profiles and re.search(r"\b(?:list|who|siapa|daftar|how many|berapa)\b", question, re.I):
            selected_profiles = []
        for profile in selected_profiles[:MAX_PROFILES]:
            ident = str(profile["id"])
            name = str(profile.get("name") or ident)
            linked = [a for a in accounts if str(a.get("watchlist_id")) == ident]
            scope_rows.append(_snapshot("CL-PROFILE-" + ident, "Candidate Listening · " + name,
                "Authorized watchlist profile. Aliases: " + ", ".join(profile.get("candidate_aliases") or []) +
                ". Registered accounts: " + str(len(linked)) + ". Platforms: " + ", ".join(sorted({str(a.get("platform") or "") for a in linked})) +
                ". Status: " + str(profile.get("status") or "") + ". No legal or electoral-status determination."))
            try:
                opts = {"page": 1, "page_size": PAGE_SIZE, "date_from": start, "date_to": end}
                own = registry_action(db, grant, "watchlistCapturedFeed", opts, ident)
                scope_rows.append(_snapshot("CL-OWN-" + ident, name + " · saved own-account feed",
                    "Period: " + period + ". Own-account matches: " + str(own["own_posts"]) +
                    ". Returned evidence sample: " + str(len(own.get("posts", []))) + ". Authorship match method must be checked."))
                for row in own.get("posts", []):
                    if row.get("relation") != "OWN_POST" or not row.get("id"):
                        continue
                    posts.append(_post("CL-" + ident + "-" + str(row["id"]), name + " · own-account match · " + str(row.get("platform") or ""),
                        row.get("text"), row.get("url"), row.get("published_at"), str(row.get("match_method") or "UNVERIFIED") + "; not a legal finding"))
                # Third-party mentions are authorized only inside existing Social Listening projects.
                for project in selected_projects[:MAX_PROJECTS]:
                    cid = str(project["id"])
                    feed = registry_action(db, grant, "watchlistCapturedFeed", {**opts, "campaign_id": cid}, ident)
                    scope_rows.append(_snapshot("CL-MENTIONS-" + ident + "-" + cid, name + " · mentions in " + str(project.get("name") or cid),
                        "Period: " + period + ". Third-party mention matches in this project: " + str(feed["mentions_by_others"]) +
                        ". Project totals may overlap; do not sum as unique posts. Mentions are not evidence of misconduct."))
                    for row in feed.get("posts", []):
                        if row.get("relation") != "THIRD_PARTY_MENTION" or not row.get("id"):
                            continue
                        posts.append(_post("CL-M-" + ident + "-" + cid + "-" + str(row["id"]), name + " · third-party mention · " + str(project.get("name") or cid),
                            row.get("text"), row.get("url"), row.get("published_at"), "UNVERIFIED_THIRD_PARTY_MENTION; " + str(row.get("match_method") or "")))
            except Exception:
                db.rollback()
                LOG.exception("DANIA_MONITORING_CANDIDATE_FEED_UNAVAILABLE")
                warnings.append("One or more authorized candidate feeds could not be retrieved; missing data is not zero.")
    if project_requested or not candidate_requested:
        if projects_available:
            scope_rows.append(_snapshot("SL-PROJECTS", "Social Listening · authorized projects",
                "Projects returned by authorized list: " + str(len(projects)) + ". Names: " + ", ".join(str(p.get("name") or "") for p in projects[:30]) + ". Per-project counts may overlap."))
        if len(selected_projects) > MAX_PROJECTS:
            warnings.append("Post retrieval is limited to " + str(MAX_PROJECTS) + " projects; specify a project for fuller coverage.")
        # A quoted project name which did not resolve is not a request to
        # inspect other projects. Do not imply that it exists or is accessible.
        if not named_projects and re.search(r"\b(?:project|proyek|projek)\s+[\x22\x27“]", question, re.I):
            selected_projects = []
            warnings.append("The named project was not found among authorized projects; no unrelated project was substituted.")
        for project in selected_projects[:MAX_PROJECTS]:
            cid = str(project["id"])
            name = str(project.get("name") or cid)
            try:
                result = campaign_action(db, grant, "campaignCapturedPosts", {
                    "page": 1, "page_size": PAGE_SIZE,
                    "search": {"mode": "standard", "query": "", "sort": "newest", "from": start, "to": end}}, cid)
                scope_rows.append(_snapshot("SL-PROJECT-" + cid, "Social Listening · " + name,
                    "Period: " + period + ". Captured post count for this project and date filter: " + str(result["total"]) +
                    ". Returned evidence sample: " + str(len(result.get("evidence", []))) + ". Project search mode: " + str(project.get("search_mode") or "")))
                for row in result.get("evidence", []):
                    if not row.get("id"):
                        continue
                    posts.append(_post("SL-" + cid + "-" + str(row["id"]), name + " · saved post · " + str(row.get("platform") or ""),
                        row.get("text_content"), row.get("canonical_url"), row.get("published_at"), "SAVED_POST_NOT_LEGAL_FINDING; sentiment: " + str(row.get("sentiment") or "UNKNOWN")))
            except Exception:
                db.rollback()
                LOG.exception("DANIA_MONITORING_PROJECT_FEED_UNAVAILABLE")
                warnings.append("One or more authorized project feeds could not be retrieved; missing data is not zero.")

    posts.sort(key=lambda row: score(query, row.get("title", "") + " " + row.get("excerpt", "")), reverse=True)
    # IDs can recur across queries/projects; URL deduplication marks overlapping evidence.
    seen = set()
    unique = []
    for row in scope_rows + posts:
        if row["id"] not in seen:
            unique.append(row)
            seen.add(row["id"])
    unique = dedupe(unique)
    scope = [r for r in unique if r["type"] == "SAVED_MONITORING_SCOPE"]
    evidence = [r for r in unique if r["type"] == "SAVED_SOCIAL" and not r.get("duplicate_of")]
    if len(scope) > 8:
        warnings.append("Some project/profile scope summaries are omitted from the model evidence budget; narrow the request.")
    return scope[:8] + evidence[:MAX_POSTS], list(dict.fromkeys(warnings)), True
