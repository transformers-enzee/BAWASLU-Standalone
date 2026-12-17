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
FOLLOWUP = re.compile(r"\b(?:mentions?|own posts?|compare|what about|bagaimana dengan|bandingkan|lanjutkan|supporting|sources?|evidence|explain further|elaborate|bukti|sumber)\b", re.I)
# Evidence/citation words alone are not continuation instructions.
CONTINUATION = re.compile(r"^\s*(?:what about|how about|and what about|and the|and those|compare (?:them|both|the two)|show (?:me )?(?:the|those|their) (?:original |supporting )?(?:posts|sources|evidence)|(?:explain|elaborate)(?: on)? (?:further|that|those|your previous)|bagaimana dengan|lanjutkan|bandingkan keduanya|tunjukkan (?:bukti|sumber))\b", re.I)
SOCIAL_MODULE = re.compile(r"\b(?:social listening|monitoring projects?|proyek|projek|projects?)\b", re.I)
CANDIDATE_MODULE = re.compile(r"\b(?:candidate (?:listening|tracking)|watchlist|own(?:[- ]account)?[- ](?:posts?|matches)|registered[- ]account[- ]posts?|unggahan sendiri|postingan sendiri)\b", re.I)
BOTH_MODULES = re.compile(r"\b(?:both (?:monitoring )?modules|all monitoring modules|kedua modul|kedua-dua modul)\b", re.I)
MAX_PROJECTS = 4
MAX_PROFILES = 3
PAGE_SIZE = 50
MAX_POSTS = 8  # legacy mixed-source allowance
SMART_DIRECT_LIMIT = 24
SMART_CORPUS_LIMIT = 800


def exhaustive_request(question):
    """Full review and broad corpus summaries, not simple inventory/count questions."""
    return bool(re.search(r"\b(?:all|every|each|entire|complete|full|semua|seluruh|setiap|keseluruhan|lengkap)\b", question, re.I)
        or (re.search(r"\b(?:analy[sz]e|analysis|summari[sz]e|summary|analisis|ringkas|ringkasan|report|laporan)\b", question, re.I)
            and re.search(r"\b(?:project|social listening|candidate listening|monitoring|public conversations|own.account posts|related mentions)\b", question, re.I)))


def requested_relations(question):
    own = bool(re.search(r"\b(?:own(?:[- ]account)?[- ](?:posts?|matches)|registered[- ]account[- ]posts?|unggahan sendiri|postingan sendiri)\b", question, re.I))
    related = bool(re.search(r"\b(?:related (?:saved )?(?:posts?|mentions?)|third[- ]party (?:posts?|mentions?)|mentions?|sebutan|pihak ketiga)\b", question, re.I))
    # "public posts and related mentions" is an inclusive request, not a
    # third-party-only request. Keep both streams in combined-module summaries.
    inclusive_posts = bool(re.search(r"\b(?:public|saved|collected|captured)\s+posts?\s*(?:,?\s*(?:and|plus|as well as)|,)\s*(?:the\s+)?(?:related|third[- ]party)\b|\b(?:postingan|unggahan)\s+(?:publik|tersimpan)\s+dan\s+(?:sebutan|mention)", question, re.I))
    if own and not related:
        return {"OWN_POST"}
    if related and not own and not inclusive_posts:
        return {"THIRD_PARTY_MENTION"}
    return {"OWN_POST", "THIRD_PARTY_MENTION"}


def _scope_coverage(row, total, retrieved):
    row["monitoring_coverage"] = {"total": total, "retrieved": retrieved}
    return row


def project_inventory_request(question):
    """Narrow inventory requests; never use this for post analysis."""
    q = question.casefold()
    return bool(re.search(r"\b(?:projects?|proyek|projek)\b", q)
        and re.search(r"\b(?:how many|what are|list|names?|berapa|daftar|nama|senarai|jumlah)\b", q)
        and not re.search(r"\b(?:posts?|mentions?|watchlist|candidate|kandidat|calon|unggahan|postingan|sentiment|sentimen|trend|compare|bandingkan|analys[ei]s|analisis|summari[sz]e|ringkas)\b", q)
        and not re.search(r"\b(?:project|proyek|projek)\s+[\x22\x27“]", q))


def project_post_count_request(question):
    """Only an unfiltered, explicit project post-count question."""
    q = question.casefold()
    return bool(re.search(r"\b(?:how many|number of|count of|berapa|jumlah)\b", q)
        and re.search(r"\b(?:posts?|postingan|unggahan)\b", q)
        and re.search(r"\b(?:project|proyek|projek)\b", q)
        and not re.search(r"\b(?:candidate|kandidat|calon|watchlist|mentions?|about|regarding|concerning|tentang|mengenai|terkait|last|past|previous|today|yesterday|week|month|year|hari|minggu|bulan|tahun|since|between|from|during|before|after|positive|negative|neutral|sentiment|platform|tiktok|instagram|facebook|youtube|twitter|compare|bandingkan|summari[sz]e|ringkas|show|list)\b|\d{4}-\d{2}-\d{2}", q))


def project_count_answer(question, sources, language="English"):
    if not project_post_count_request(question):
        return None
    rows = [s for s in sources if s.get("read_status") == "SAVED_SNAPSHOT"
            and isinstance(s.get("project_post_count"), dict)]
    localized = {
        "English": ("Captured posts", "Captured posts available in ", "The requested project's count could not be verified. Specify one authorized project or retry. Missing data is not zero."),
        "Indonesian": ("Postingan yang dikumpulkan", "Jumlah postingan yang tersedia dalam ", "Jumlah postingan proyek belum dapat diverifikasi. Tentukan satu proyek yang dapat diakses atau coba lagi. Data yang tidak tersedia bukan berarti nol."),
        "Malay": ("Siaran yang dikumpulkan", "Jumlah siaran yang tersedia dalam ", "Jumlah siaran projek belum dapat disahkan. Nyatakan satu projek yang dibenarkan atau cuba lagi. Data yang tidak tersedia bukan bermakna sifar.")
    }
    title, prefix, unavailable = localized.get(language, localized["English"])
    ids = []
    body = unavailable
    if len(rows) == 1:
        row = rows[0]
        count = row["project_post_count"]
        body = prefix + count["name"] + ": **" + str(count["total"]) + "**. [[" + row["id"] + "]]"
        ids = [row["id"]]
    return {"title": title, "body": body, "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [], "follow_up_suggestions": [], "source_ids": ids}


def inventory_answer(question, sources, language="English"):
    """Grounded project inventory, independent of model availability."""
    if not project_inventory_request(question):
        return project_count_answer(question, sources, language)
    row = next((s for s in sources if s.get("id") == "SL-PROJECTS"
                and s.get("read_status") == "SAVED_SNAPSHOT"
                and isinstance(s.get("inventory"), dict)), None)
    localized = {
        "English": ("Social Listening projects", "Available authorized Social Listening projects: ", "No authorized projects are currently visible.", "The project list could not be retrieved. This is not a zero count. Please retry or contact the administrator.", "Only the returned project list is available; the complete total is not verified."),
        "Indonesian": ("Proyek Social Listening", "Proyek Social Listening yang dapat diakses: ", "Tidak ada proyek yang dapat diakses saat ini.", "Daftar proyek tidak dapat diambil. Ini bukan berarti jumlahnya nol. Coba lagi atau hubungi administrator.", "Hanya daftar yang dikembalikan tersedia; jumlah keseluruhan belum terverifikasi."),
        "Malay": ("Projek Social Listening", "Projek Social Listening yang boleh diakses: ", "Tiada projek yang boleh diakses buat masa ini.", "Senarai projek tidak dapat diperoleh. Ini bukan bermaksud jumlahnya sifar. Cuba lagi atau hubungi pentadbir.", "Hanya senarai yang dikembalikan tersedia; jumlah keseluruhan belum disahkan.")
    }
    title, prefix, empty, unavailable, incomplete = localized.get(language, localized["English"])
    ids = []
    if row is None:
        body = unavailable
    else:
        inv = row["inventory"]
        names = inv["names"]
        ids = [row["id"]]
        body = prefix + str(len(names)) + ". [[SL-PROJECTS]]"
        if names:
            body += "\n\n" + "\n".join(str(i) + ". " + name for i, name in enumerate(names, 1))
        elif inv["complete"]:
            body += "\n\n" + empty
        if not inv["complete"]:
            body += "\n\n" + incomplete
    return {"title": title, "body": body, "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [], "follow_up_suggestions": [], "source_ids": ids}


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
    return bool(p.get("id")) and not (p.get("candidate_project") or p.get("hidden") is True or p.get("archived") is True or str(p.get("status") or "").casefold() == "archived")


def collect(db, grant, question, *, today="", prior_question="", force=False, batch_mixed=False):
    """Return (sources, warnings, handled). All selectors use the caller grant."""
    from app.campaigns import campaign_action
    from app.registry import registry_action
    from sqlalchemy.orm import Session
    from . import monitoring_read
    direct_read = (force or batch_mixed) and isinstance(db, Session)

    warnings, scope_rows, posts = [], [], []
    projects, profiles, accounts = [], [], []
    projects_available = profiles_available = False
    project_list_complete = False
    query = question
    inherit = False
    if not force and prior_question and FOLLOWUP.search(question):
        query = question + "\n" + prior_question
        inherit = True
    explicit = bool(MONITORING.search(query))
    try:
        directory = campaign_action(db, grant, "listCampaigns", {})
        raw_projects = directory["campaigns"]
        if not isinstance(raw_projects, list):
            raise ValueError("Invalid project list response")
        projects = [r for r in raw_projects if _eligible_project(r)]
        project_list_complete = directory.get("total", len(raw_projects)) == len(raw_projects)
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
    if force:
        current_profiles = [p for p in profiles if any(_contains(question,n) for n in [p.get("name"), *(p.get("candidate_aliases") or [])])]
        current_projects = [p for p in projects if _contains(question,p.get("name"))]
        # A newly specified scope supersedes the earlier question. Only a genuine
        # dependent follow-up may inherit the previous subject and date range.
        inherit = bool(prior_question and CONTINUATION.search(question) and not current_profiles and not current_projects and not SOCIAL_MODULE.search(question) and not re.search(r"\b(?:candidate listening|candidate tracking|watchlist)\b",question,re.I) and not BOTH_MODULES.search(question))
        if inherit:
            query = question + "\n" + prior_question
    named_profiles = [p for p in profiles if any(_contains(query, n) for n in [p.get("name"), *(p.get("candidate_aliases") or [])])]
    named_projects = [p for p in projects if _contains(query, p.get("name"))]
    handled = force or explicit or bool(named_profiles) or bool(named_projects and PROJECT.search(query))
    if not handled:
        return [], [], False

    start, end = _window(question, today)
    if not start and inherit:
        start, end = _window(prior_question, today)
    period = (start + " to " + end) if start else "all stored dates (no date filter)"
    topic_match = re.search(r"\b(?:about|regarding|concerning|tentang|mengenai|terkait)\s+([^?\n]{1,120})", question, re.I)
    topic = topic_match.group(1).strip(" .;,:\x22\x27") if topic_match else ""
    if topic:
        topic = re.split(r"\s+(?:in the last|over the past|during the last|from \d{4}|dalam \d+|selama \d+)\b", topic, maxsplit=1, flags=re.I)[0].strip()
        # Do not mistake a date or named project/profile for a content phrase.
        if any(_contains(topic, p.get("name")) for p in named_projects) or (not SOCIAL_MODULE.search(question) and any(_contains(topic,p.get("name")) for p in named_profiles)):
            topic = ""
    full = (force and exhaustive_request(question) or batch_mixed) and not project_inventory_request(question) and not project_post_count_request(question)
    read_limit = SMART_CORPUS_LIMIT if full else PAGE_SIZE
    relations = requested_relations(question) if (force or batch_mixed) else {"OWN_POST", "THIRD_PARTY_MENTION"}
    warnings.append("Monitoring counts are permission-scoped stored records, not a measure of public opinion. " + ("Full review requested; coverage is checked against the matching records." if full else "Posts retrieved are bounded evidence samples, not an exhaustive corpus analysis."))
    candidate_requested = bool(named_profiles or CANDIDATE.search(query))
    project_requested = bool(PROJECT.search(query) or named_projects)
    if force or batch_mixed:
        social_scope = bool(SOCIAL_MODULE.search(query))
        candidate_scope = bool(CANDIDATE_MODULE.search(query))
        both_scope = bool(BOTH_MODULES.search(question))
        if social_scope and not candidate_scope and not both_scope:
            # A candidate name inside a project topic is not a request to read the watchlist.
            candidate_requested, project_requested = False, True
            named_profiles = []
        elif candidate_scope and not social_scope and not both_scope:
            candidate_requested, project_requested = True, False
            named_projects = []
        elif both_scope or (social_scope and candidate_scope):
            candidate_requested = project_requested = True
        elif named_profiles and not named_projects:
            candidate_requested, project_requested = True, False
        elif named_projects and not named_profiles:
            candidate_requested, project_requested = False, True
    selected_projects = named_projects or projects
    selected_profiles = named_profiles
    broad_watchlist = bool(BOTH_MODULES.search(question) or re.search(r"\b(?:all|every|each|semua|setiap)\s+(?:registered\s+|monitored\s+)?(?:candidates?|profiles?|watchlist|kandidat|calon|profil)\b|\bboth (?:monitoring )?modules\b|\b(?:social listening\s+and\s+candidate listening|candidate listening\s+and\s+social listening)\b", question, re.I))
    if not named_profiles and broad_watchlist and not re.search(r"\b(?:list|who|siapa|daftar|how many|berapa)\b", question, re.I):
        selected_profiles = profiles
        candidate_requested = True
    # Do not retrieve individual feeds merely because a name was unknown or a
    # generic watchlist/monitoring question was asked. A list can be answered
    # from registry metadata; individual evidence needs a resolved profile.
    if candidate_requested and not selected_profiles and not re.search(r"\b(?:list|who|siapa|daftar|how many|berapa|watchlist)\b", question, re.I):
        warnings.append("No uniquely named authorized watchlist profile matched; specify a registered profile or alias for individual post evidence.")
    # Multiple ambiguous name matches must not silently become one identity.
    if len(named_profiles) > 1 and not broad_watchlist:
        warnings.append("Multiple authorized watchlist profiles matched the name/alias; distinguish them by profile ID or exact name before attributing any post.")
        selected_profiles = []
    if candidate_requested or not project_requested:
        if profiles_available:
            scope_rows.append(_snapshot("CL-REGISTRY", "Candidate Listening · authorized watchlist",
                "Visible watchlist profiles: " + str(len(profiles)) + ". Names: " + ", ".join(str(p.get("name") or "") for p in profiles[:30]) + ". A watchlist registration does not establish formal electoral candidacy."))
        if len(selected_profiles) > MAX_PROFILES and not full:
            warnings.append("Candidate post retrieval is limited to " + str(MAX_PROFILES) + " profiles; specify a profile for fuller coverage.")
        # Listing the registry does not require pulling unrelated individual feeds.
        if not named_profiles and re.search(r"\b(?:list|who|siapa|daftar|how many|berapa)\b", question, re.I):
            selected_profiles = []
        for profile in (selected_profiles if full else selected_profiles[:MAX_PROFILES]):
            ident = str(profile["id"])
            name = str(profile.get("name") or ident)
            linked = [a for a in accounts if str(a.get("watchlist_id")) == ident]
            scope_rows.append(_snapshot("CL-PROFILE-" + ident, "Candidate Listening · " + name,
                "Authorized watchlist profile. Aliases: " + ", ".join(profile.get("candidate_aliases") or []) +
                ". Registered accounts: " + str(len(linked)) + ". Platforms: " + ", ".join(sorted({str(a.get("platform") or "") for a in linked})) +
                ". Status: " + str(profile.get("status") or "") + ". No legal or electoral-status determination."))
            try:
                # Match the current independent Candidate Listening UI contract.
                # Related posts are not restricted to one Social Listening project.
                lean = monitoring_read.candidate_posts(db, grant, ident, start=start, end=end, limit=read_limit) if direct_read else None
                if lean is not None:
                    warnings.extend(lean["warnings"])
                for relation, label, count_key, prefix in (
                    ("OWN_POST", "own-account matches", "own_posts", "CL-OWN-"),
                    ("THIRD_PARTY_MENTION", "related saved posts", "related_posts", "CL-MENTIONS-"),
                ):
                    if relation not in relations:
                        continue
                    if lean is not None:
                        feed = {count_key: lean["totals"][relation], "posts": lean["samples"][relation]}
                    else:
                        feed = registry_action(db, grant, "independentWatchlistFeed",
                            {"page": 1, "page_size": PAGE_SIZE, "relation": relation, "sort": "latest"}, ident)
                    sample = feed.get("posts", [])
                    if start and lean is None:
                        sample = [row for row in sample if start <= str(row.get("published_at") or "")[:10] <= end]
                        warnings.append("Candidate feed date filtering covers the retrieved sample only; all-time totals are separate, not date-range totals.")
                    scope_rows.append(_scope_coverage(_snapshot(prefix + ident, name + " · " + label,
                        (("Selected period: " + period) if lean is not None and start else "All saved dates") + ": " + str(feed[count_key]) + " authorized source groups. " +
                        "Evidence sample for " + period + ": " + str(len(sample)) +
                        ". Registered account match is not proof of personal authorship; a related post is not confirmed attribution or a legal finding."), feed[count_key], len(sample)))
                    for row in sample:
                        if row.get("relation") != relation or not row.get("id"):
                            continue
                        status = str(row.get("identity_status") or "UNVERIFIED") + "; " + str(row.get("match_method") or "") + "; not a legal finding"
                        post_prefix = "CL-" if relation == "OWN_POST" else "CL-M-"
                        evidence = _post(post_prefix + ident + "-" + str(row["id"]), name + " · " + label + " · " + str(row.get("platform") or ""),
                            row.get("text"), row.get("url"), row.get("published_at"), status)
                        evidence["monitoring_scope_id"] = prefix + ident
                        evidence["monitoring_relation"] = relation
                        evidence["monitoring_match_method"] = row.get("match_method") or "UNKNOWN"
                        posts.append(evidence)
            except Exception:
                db.rollback()
                LOG.exception("DANIA_MONITORING_CANDIDATE_FEED_UNAVAILABLE")
                warnings.append("One or more authorized candidate feeds could not be retrieved; missing data is not zero.")
    if project_requested or not candidate_requested:
        if projects_available:
            directory_source = _snapshot("SL-PROJECTS", "Social Listening · authorized projects",
                "Projects returned by authorized list: " + str(len(projects)) + ". Names: " + ", ".join(str(p.get("name") or "") for p in projects[:30]) + ". Per-project counts may overlap.")
            directory_source["inventory"] = {"names": [str(p.get("name") or p["id"]) for p in projects], "complete": project_list_complete}
            scope_rows.append(directory_source)
        if project_inventory_request(question):
            selected_projects = []
        exact_count = force and project_post_count_request(question) and not start and not topic
        if exact_count:
            # Never substitute another project or sum potentially overlapping projects.
            selected_projects = named_projects if len(named_projects) == 1 else []
        if len(selected_projects) > MAX_PROJECTS and not full:
            warnings.append("Post retrieval is limited to " + str(MAX_PROJECTS) + " projects; specify a project for fuller coverage.")
        # A quoted project name which did not resolve is not a request to
        # inspect other projects. Do not imply that it exists or is accessible.
        if not named_projects and re.search(r"\b(?:project|proyek|projek)\s+[\x22\x27“]", question, re.I):
            selected_projects = []
            warnings.append("The named project was not found among authorized projects; no unrelated project was substituted.")
        for project in (selected_projects if full else selected_projects[:MAX_PROJECTS]):
            cid = str(project["id"])
            name = str(project.get("name") or cid)
            try:
                # Project cards already expose the authorized all-time captured-post
                # count. Read it directly, without hydrating post/media payloads.
                total = project.get("evidence_count")
                if exact_count and type(total) is int and total >= 0:
                    row = _snapshot("SL-PROJECT-" + cid, "Social Listening · " + name + " · captured post count",
                        "Captured post count (all stored dates, authorized project records): " + str(total))
                    row["project_post_count"] = {"name": name, "total": total}
                    scope_rows.append(row)
                    continue
                if direct_read:
                    result = monitoring_read.project_posts(db, grant, cid, topic=topic, start=start, end=end, limit=read_limit)
                else:
                    result = campaign_action(db, grant, "campaignCapturedPosts", {
                        "page": 1, "page_size": PAGE_SIZE,
                        "search": {"mode": "standard", "query": topic, "sort": "newest", "from": start, "to": end}}, cid)
                row = _snapshot("SL-PROJECT-" + cid, "Social Listening · " + name,
                    "Period: " + period + ". Literal topic filter: " + (topic or "none") + ". Captured post count for this project and filters: " + str(result["total"]) +
                    ". Returned evidence sample: " + str(len(result.get("evidence", []))) + ". Project search mode: " + str(project.get("search_mode") or ""))
                if exact_count and type(result["total"]) is int and result["total"] >= 0:
                    row["project_post_count"] = {"name": name, "total": result["total"]}
                if "sentiment_counts" in result:
                    row["sentiment_summary"] = {"counts":result["sentiment_counts"],"labelled_scope":"retrieved project records only","available":result["sentiment_available"],"complete":result["sentiment_available"] and len(result.get("evidence", []))==result["total"]}
                    row["excerpt"] += ". Stored sentiment labels (officer correction, then latest saved AI): " + ", ".join(k+": "+str(v) for k,v in result["sentiment_counts"].items()) + (". All matching records covered." if row["sentiment_summary"]["complete"] else ". Partial or unavailable label coverage; do not extrapolate.")
                scope_rows.append(_scope_coverage(row, result["total"], len(result.get("evidence", []))))
                for row in result.get("evidence", []):
                    if not row.get("id"):
                        continue
                    evidence = _post("SL-" + cid + "-" + str(row["id"]), name + " · saved post · " + str(row.get("platform") or ""),
                        row.get("text_content"), row.get("canonical_url"), row.get("published_at"), "SAVED_POST_NOT_LEGAL_FINDING; sentiment: " + str(row.get("sentiment") or "UNKNOWN"))
                    evidence["monitoring_scope_id"] = "SL-PROJECT-" + cid
                    posts.append(evidence)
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
    # Registry/count snapshots are not duplicate posts. Keep source provenance
    # by module and relation, even when the same public URL appears in both.
    scope = [r for r in unique if r["type"] == "SAVED_MONITORING_SCOPE"]
    evidence = []
    for family in ("SL-", "CL-", "CL-M-"):
        group = [r for r in unique if r["type"] == "SAVED_SOCIAL" and r["id"].startswith(family)
                 and not (family == "CL-" and r["id"].startswith("CL-M-"))]
        evidence.extend(r for r in dedupe(group) if not r.get("duplicate_of"))
    # Round-robin evidence from each requested module/relation, not only the
    # highest-scoring family; overlap is not independent corroboration.
    pools = [[r for r in evidence if r["id"].startswith(prefix) and not (prefix == "CL-" and r["id"].startswith("CL-M-"))]
             for prefix in ("SL-", "CL-", "CL-M-")]
    budget = SMART_CORPUS_LIMIT if full else SMART_DIRECT_LIMIT if force else MAX_POSTS
    evidence = [pool[i] for i in range(budget) for pool in pools if i < len(pool)]
    if len([p for p in pools if p]) > 1:
        warnings.append("A source may appear in both modules or relations; overlapping records are not independent corroboration.")
    if len(scope) > 8:
        warnings.append("Some project/profile scope summaries are omitted from the model evidence budget; narrow the request.")
    if force or batch_mixed:
        # Full reviews keep distinct saved record IDs, even if URLs/text overlap.
        # Duplicate captures are not independent corroboration.
        if full:
            all_posts = [{**r, "duplicate_of": ""} for r in unique if r["type"] == "SAVED_SOCIAL"]
            if batch_mixed:
                # Exact duplicate content in the same scope is one evidence item.
                # Retain cross-scope or materially different records as distinct.
                canonical={}
                for item in all_posts:
                    key=(item.get("monitoring_scope_id"),str(item.get("url") or "").split("#")[0],
                         " ".join(str(item.get("excerpt") or "").casefold().split()))
                    if key[1] and key[2] and key in canonical:
                        item["duplicate_of"]=canonical[key]
                    else:canonical[key]=item["id"]
                if any(r.get("duplicate_of") for r in all_posts):
                    warnings.append("Exact duplicate captures are linked to their original evidence and not independently counted as corroboration.")
            # Each input is a distinct authorized record or source group from the
            # underlying selector. URL overlap must not erase a requested item.
            if len(all_posts) > budget:
                warnings.append("Full review exceeds the per-request record budget; analysis will be partial. Narrow the project or date range.")
            # Share the bounded request budget across scopes rather than letting a
            # large project starve all later projects or candidate relations.
            buckets = {}
            for item in all_posts:
                buckets.setdefault(item.get("monitoring_scope_id", ""), []).append(item)
            evidence = [bucket[i] for i in range(max(map(len,buckets.values()),default=0)) for bucket in buckets.values() if i < len(bucket)]
        selected = evidence[:budget]
        if len(scope) > 8:
            warnings.append("Some scope descriptions are outside the direct synthesis packet; coverage is retained per returned scope.")
        return scope + selected, list(dict.fromkeys(warnings)), True
    return scope[:8] + evidence[:MAX_POSTS], list(dict.fromkeys(warnings)), True
