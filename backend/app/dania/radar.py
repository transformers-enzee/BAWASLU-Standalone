"""DANIA-only analysis of authorized saved Social Listening and Watchlist records.

Reuse current read-only selectors with the authenticated grant. No provider
collection, AI assessment jobs, writes, or change to the shared AI-5 selector.
"""
from collections import Counter
import hashlib
import re
from app.unified_ai.saved import make, score, terms, SOCIAL_IDS, FORMAL_IDS
from app.unified_ai.contract import window

# Bounded cumulative scan. The actual coverage is always disclosed if capped
# or an authorized selector is unavailable. Model receives computed summaries
# of the whole matched scan plus representative traceable original records.
MAX_PAGES = 240
MAX_EXAMPLES = 24
GENERIC = set("""smart radar smartradar social listening project projects watchlist watchlists
monitoring pemantauan pantauan records data findings temuan record rekod saved available tersedia
analyse analyze analysis analisis analisa main key penting utama summarize ringkasan rangkum
patterns pola recurring berulang trends trend tren issues issue isu masalah emerging public
sentiment sentimen masyarakat mention mentions percakapan keywords keyword kata kunci violation
violations pelanggaran potensi potential election elections pemilihan pengawasan oversight
identify identifikasi group kelompokkan relevant relevan semua seluruh all evidence bukti sumber
find berikan jelaskan explain assess check verify verification human manusia perlu apakah non
list compare bandingkan results hasil terbaru current last days hari minggu bulan tahun
source sources records laporan report reports from based basedon dengan berdasarkan dalam
frequently frequency often frequent common paling sering terbanyak terbukti dugaan allegations alleged
dasar hukum legal law rules regulation regulations peraturan resmi official konteks context
perlu further dinginkan verify distinct duplicates duplicate duplikat berbeda terkait mengenai
tolong saya ingin give me provide please review summary overall dataset population actual
yang dan untuk pada tentang apa bagaimana most often paling selalu show detail""".split())


def _norm(value):
    return " ".join(re.findall(r"\w+", str(value or "").casefold()))


def _labels(value):
    if not isinstance(value, list):
        return []
    out = []
    for item in value:
        if isinstance(item, dict):
            item = next((item[k] for k in ("category_name", "category", "label", "topic", "name", "type", "signal_type")
                         if isinstance(item.get(k), str) and item[k]), "")
        if isinstance(item, str) and item.strip():
            out.append(item.strip()[:120])
    return list(dict.fromkeys(out))


def _safe_id(row):
    value = str(row.get("id") or "")
    return value if value.isdigit() else ""


def _scan(fetch, rows_key, budget, warnings, name, *, cursor=False, size=100):
    page, token, seen = 1, None, set()
    while budget[0] > 0:
        budget[0] -= 1
        args = {"page_size": size, **({"paged": True, "cursor": token} if cursor else {"page": page})}
        try:
            result = fetch(args)
            rows = result.get(rows_key)
            if not isinstance(rows, list):
                raise ValueError("Unexpected saved-source response")
            yield from (r for r in rows if isinstance(r, dict))
            if cursor:
                pagination = result.get("pagination") or {}
                more = pagination.get("has_more")
                next_token = pagination.get("next_cursor")
                if more is False:
                    return
                if more is not True or not next_token or next_token in seen:
                    raise ValueError("Incomplete cursor")
                seen.add(next_token)
                token = next_token
            else:
                total = result.get("total")
                more = result.get("has_more")
                if more is False or (isinstance(total, int) and page * size >= total):
                    return
                if more is not True and not isinstance(total, int):
                    raise ValueError("Missing page coverage")
                if not rows:
                    raise ValueError("Missing page")
                page += 1
        except Exception:
            warnings.append(name + ": saved records could not be fully read.")
            return
    warnings.append(name + ": retrieval page limit reached; coverage is partial.")


def _group(records, row, label, collection, *, assessed=False):
    rid = _safe_id(row)
    text = str(row.get("text_content") or row.get("text") or "").strip()
    if not rid or not text:
        return
    # Same original record across projects and watchlists: preserve all
    # provenance and assessment disagreements. Exact URL+text repeats are
    # grouped later, not merged by fuzzy similarity or by allegation.
    entry = records.setdefault(rid, {"id": rid, "text": text, "url": row.get("canonical_url") or row.get("url") or "",
        "date": str(row.get("published_at") or ""), "platform": str(row.get("platform") or ""),
        "contexts": set(), "projects": set(), "watchlists": set(), "relations": set(), "sentiments": set(),
        "topics": set(), "issues": set(), "reviews": set(), "relevant": False, "flagged": False,
        "captures": {rid}})
    entry["contexts"].add(label)
    entry["projects" if collection == "project" else "watchlists"].add(label)
    if row.get("relation"):
        entry["relations"].add(str(row["relation"]))
    assessments = [row] if assessed else row.get("saved_assessments") or []
    if not isinstance(assessments, list):
        assessments = []
    for item in [row, *[x for x in assessments if isinstance(x, dict)]]:
        sentiment = str(item.get("sentiment") or "").upper()
        if sentiment in {"POSITIVE", "NEGATIVE", "NEUTRAL"}:
            entry["sentiments"].add(sentiment)
        if str(item.get("relevance_label") or item.get("relevance") or "").upper() in {"RELEVANT", "HIGHLY_RELEVANT"}:
            entry["relevant"] = True
        entry["topics"].update(_labels(item.get("topic_labels")))
        review = str(item.get("flag_review_status") or item.get("review_status") or "").upper()
        if review:
            entry["reviews"].add(review[:100])
        if item.get("is_flagged") is True and review != "FLAG_DISMISSED":
            entry["flagged"] = True
            entry["issues"].update(_labels(item.get("potential_issues")))


def _deduplicate(records):
    groups = {}
    for row in records:
        # Same canonical URL AND identical normalized text only. Different
        # texts or URLs remain distinct evidence, even for the same issue.
        key = (str(row["url"]).split("#")[0], _norm(row["text"])) if row["url"] else ("", row["id"])
        if key not in groups:
            groups[key] = row
            continue
        original = groups[key]
        for field in ("contexts", "projects", "watchlists", "relations", "sentiments", "topics", "issues", "reviews", "captures"):
            original[field].update(row[field])
        original["relevant"] |= row["relevant"]
        original["flagged"] |= row["flagged"]
    return list(groups.values())


def _joined(values, cap=12):
    return "; ".join(sorted(values)[:cap])


def _source(row):
    context = _joined(row["contexts"])
    text = (row["text"][:1400] + "\nSaved context: " + context +
        "\nRelation: " + (_joined(row["relations"]) or "project capture") +
        "; recorded sentiment: " + (_joined(row["sentiments"]) or "unclassified") +
        "; review: " + (_joined(row["reviews"]) or "not established") +
        "; preliminary flagged issues: " + (_joined(row["issues"]) or ("flagged, category unspecified" if row["flagged"] else "none recorded; not a finding of no violation")) +
        "; source record IDs: " + ", ".join(sorted(row["captures"])[:20]))
    source = make("SOCIAL-" + row["id"], "SAVED_SOCIAL", "Saved post " + row["id"] + " · " + row["platform"],
                  text, row["url"], row["date"], review="MONITORING_EVIDENCE_NOT_LEGAL_DETERMINATION")
    source["section"] = context[:500]
    source["reason"] = ("Authorized saved source; repeated captures are not independent evidence. Original record IDs: "
                        + ", ".join(sorted(row["captures"])[:20]))
    return source


def _summary(rows, scanned, warnings, question, projects, watchlists):
    sentiments, topics, issues, affiliations = Counter(), Counter(), Counter(), Counter()
    for r in rows:
        sentiment = next(iter(r["sentiments"])) if len(r["sentiments"]) == 1 else "CONFLICTING" if r["sentiments"] else "UNCLASSIFIED"
        sentiments[sentiment] += 1
        topics.update(r["topics"])
        if r["flagged"]:
            issues.update(r["issues"] or {"Flagged; category unspecified"})
        affiliations.update(r["contexts"])
    def top(counter):
        return ", ".join(f"{k}: {v}" for k, v in counter.most_common(8)) or "none recorded"
    dates = sorted(r["date"][:10] for r in rows if re.match(r"\d{4}-\d{2}-\d{2}", r["date"]))
    text = (f"Coverage: {'partial' if warnings else 'completed within available selectors'}; "
            f"{projects} project(s), {watchlists} watchlist(s) checked; {scanned} distinct saved record IDs scanned. "
            f"{len(rows)} matched source groups after exact-repeat grouping; {sum(len(r['captures'])-1 for r in rows)} additional matching captures grouped. "
            f"Publication dates: {dates[0]+' to '+dates[-1] if dates else 'not established'}. "
            f"Recorded sentiment distribution (matched source groups, not public-opinion polling): {top(sentiments)}. "
            f"{sum(r['flagged'] for r in rows)} groups carry preliminary flags; "
            f"{sum(r['flagged'] and not r['reviews'].intersection({'FLAG_CONFIRMED','FLAG_DISMISSED','FURTHER_INVESTIGATION'}) for r in rows)} flagged groups have no recorded officer triage decision; "
            f"{sum('FURTHER_INVESTIGATION' in r['reviews'] for r in rows)} marked for further investigation; "
            f"{sum('FLAG_DISMISSED' in r['reviews'] for r in rows)} have dismissed flags in at least one scope; "
            f"{sum(not r['flagged'] for r in rows)} have no current recorded flag, not a finding of no violation. "
            "Flags, flag confirmations and dismissals are review states, not legal determinations. "
            f"Recurring saved topics: {top(topics)}. Flagged issue labels: {top(issues)}. "
            f"Project/watchlist associations (overlapping): {top(affiliations)}. "
            "Counts describe retrieved matching saved records, not unique incidents, confirmed violations or nationwide trends.")
    # Unique query snapshot ID; no user identifiers or private content in ID.
    ident = hashlib.sha256((question + "|" + str(len(rows))).encode()).hexdigest()[:12].upper()
    source = make("RADAR-SUMMARY-" + ident, "SAVED_RADAR_SUMMARY",
                  "SmartRadar · matched saved-record analysis", text)
    source["reason"] = "Computed from authorized saved records; counts are not legal decisions. See original cited records for examples."
    return source


def collect(db, grant, question, selected, date_window=None):
    if not selected.get("smartRadar"):
        return [], []
    from app.access import has
    if not has(grant,"view_intelligence"):
        return [], ["SmartRadar access is not authorized."]
    from app.campaigns import campaign_action
    from app.registry import registry_action
    from app.domain import list_intelligence
    warnings, records = [], {}
    budget = [MAX_PAGES]
    projects, watchlists = [], []
    try:
        listing = campaign_action(db, grant, "listCampaigns", {})
        projects = [x for x in listing.get("campaigns", []) if _safe_id(x) and str(x.get("status") or "").upper() not in {"DELETED", "RETIRED"}]
        if isinstance(listing.get("total"), int) and listing["total"] > len(listing.get("campaigns", [])):
            warnings.append("Project directory is bounded by the existing authorized selector.")
    except Exception:
        warnings.append("Social Listening project directory unavailable.")
    try:
        listing = registry_action(db, grant, "list", {})
        watchlists = [x for x in listing.get("items", []) if _safe_id(x)]
    except Exception:
        warnings.append("Watchlist directory unavailable.")

    # Enumerate projects and watchlists, not a single recent inbox page or only
    # two named candidates. Prioritize explicitly named scopes before scan.
    def named(item):
        label = _norm(item.get("name"))
        return bool(label and (label not in {"bawaslu", "pemilu", "pilkada"} or re.search(r"\b(?:project|proyek|projek|watchlist|daftar pantauan)\b", question, re.I)) and re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", _norm(question)))
    project_ids=set(re.findall(r"\b(?:project|campaign|proyek|projek)\s*(?:id\s*|#\s*)?(\d+)\b",question,re.I))
    watchlist_ids=set(re.findall(r"\bwatchlist\s*(?:id\s*|#\s*)?(\d+)\b",question,re.I))
    projects.sort(key=lambda x: not (named(x) or str(x["id"]) in project_ids))
    watchlists.sort(key=lambda x: not (named(x) or str(x["id"]) in watchlist_ids))
    # Read Watchlists first, including independent candidate related/own feed,
    # so a large project corpus cannot silently starve the watchlist scan.
    checked_watchlists = checked_projects = 0
    for item in watchlists:
        if not budget[0]:
            warnings.append("Not all authorized watchlists were scanned.")
            break
        label = "Watchlist: " + str(item.get("name") or item["id"])
        action = "independentWatchlistFeed" if item.get("type") == "Candidate" else "watchlistCapturedFeed"
        for row in _scan(lambda args: registry_action(db, grant, action, {**args, **({"sort": "latest"} if action == "independentWatchlistFeed" else {})}, item["id"]),
                         "posts", budget, warnings, label, size=50):
            _group(records, row, label, "watchlist")
        checked_watchlists += 1
    for item in projects:
        if not budget[0]:
            warnings.append("Not all authorized projects were scanned.")
            break
        label = "Project: " + str(item.get("name") or item["id"])
        # Saved assessments identify potential issues and officer review state.
        for row in _scan(lambda args: campaign_action(db, grant, "campaignIntelligenceInbox", {**args, "campaign_id": str(item["id"])}),
                         "findings", budget, warnings, label + " assessed inbox", cursor=True, size=100):
            _group(records, row, label, "project", assessed=True)
        # Include saved captures not yet in the assessed-relevant Inbox.
        for row in _scan(lambda args: campaign_action(db, grant, "campaignCapturedPosts", args, item["id"]),
                         "evidence", budget, warnings, label + " captures", size=200):
            _group(records, row, label, "project")
        checked_projects += 1

    explicit_ids = set(SOCIAL_IDS.findall(question))
    requested_formal = {x.upper() for x in FORMAL_IDS.findall(question)}
    period = date_window or window(question)
    search_terms = {t for t in terms(question) - GENERIC if not t.isdigit()}
    search_terms.update(t.casefold() for t in re.findall(r"\b(?:ASN|TPS|DPT|KPU|PKD|KPPS|PPK)\b",question,re.I))
    selected_contexts = {"Project: " + str(x.get("name") or x["id"]) for x in projects if named(x) or str(x["id"]) in project_ids}
    selected_contexts |= {"Watchlist: " + str(x.get("name") or x["id"]) for x in watchlists if named(x) or str(x["id"]) in watchlist_ids}
    missing_scope=bool(project_ids-{str(x["id"]) for x in projects} or watchlist_ids-{str(x["id"]) for x in watchlists})
    if missing_scope:
        warnings.append("One or more named project or watchlist IDs are unavailable within authorized scope.")
    # A name explicitly selected by the user scopes the matched records; the
    # other feeds are still inspected for overlapping source provenance.
    for label in selected_contexts:
        search_terms -= terms(label)
    matched = []
    for r in records.values():
        if missing_scope and not selected_contexts and not explicit_ids:
            continue
        if requested_formal and not explicit_ids:
            continue
        if explicit_ids and r["id"] not in explicit_ids:
            continue
        if selected_contexts and not selected_contexts.intersection(r["contexts"]) and not explicit_ids:
            continue
        if period and not (period["start"] <= r["date"][:10] <= period["end"]):
            continue
        hay = _norm(r["text"] + " " + _joined(r["topics"] | r["issues"] | r["contexts"]))
        if not explicit_ids and search_terms and not any(re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", hay) for t in search_terms):
            continue
        if not explicit_ids and not search_terms and not selected_contexts and not (r["relevant"] or r["watchlists"] or r["flagged"]):
            continue
        matched.append(r)
    matched = _deduplicate(matched)
    matched.sort(key=lambda r: (score(question, r["text"] + " " + _joined(r["topics"] | r["issues"])), r["flagged"], r["date"]), reverse=True)
    if explicit_ids - set(records):
        warnings.append("One or more named social records are unavailable in the authorized scan.")
    # Diversify representative evidence rather than allowing the largest feed
    # or most repeated topic to exhaust the entire model context.
    chosen, seen_ids, seen_topics = [], set(), set()
    for row in matched:
        keys = row["contexts"] | row["topics"] | row["issues"]
        if keys - seen_topics and len(chosen) < MAX_EXAMPLES // 2:
            chosen.append(row); seen_ids.add(row["id"]); seen_topics.update(keys)
    for row in matched:
        if len(chosen) >= MAX_EXAMPLES:
            break
        if row["id"] not in seen_ids:
            chosen.append(row); seen_ids.add(row["id"])
    rows = [_source(r) for r in chosen]
    if matched:
        rows.insert(0, _summary(matched, len(records), warnings, question, checked_projects, checked_watchlists))
        # Context and representative IDs preserve traceability. A keyword list
        # is a configured monitoring query, not proof a post matches it.
        keyword_groups=[]
        for project in projects:
            label="Project: "+str(project.get("name") or project["id"])
            if not any(label in row["projects"] for row in chosen):continue
            keywords=_labels(project.get("primary_keywords"))+_labels(project.get("secondary_keywords"))
            if keywords:keyword_groups.append(label+": "+", ".join(keywords[:6]))
        if keyword_groups:
            rows[0]["section"]=("Configured monitoring keywords (not verified findings): "+"; ".join(keyword_groups))[:500]
    else:
        warnings.append("No matching saved Social Listening or Watchlist evidence was established in this scan.")
    # Preserve existing officer-reviewed intelligence support; never silently
    # use old legal-library pages for a question without a KD reference.
    try:
        formal = []
        for item in list_intelligence(db, grant):
            rid = str(getattr(item, "intelligence_id", "") or "")
            content = str(getattr(item, "original_content", "") or "")
            title = str(getattr(item, "title", "") or "")
            rank = score(question, title + " " + content)
            if rid and (rid.upper() in requested_formal or (not requested_formal and not explicit_ids and rank)):
                formal.append((rank, make(rid, "SAVED_INTELLIGENCE", title or rid, content or title,
                    getattr(item, "source_url", ""), getattr(item, "publication_datetime", "") or getattr(item, "publication_date", ""),
                    review=getattr(item, "verification_status", "") or getattr(item, "review_status", ""))))
        rows.extend(s for _, s in sorted(formal, key=lambda pair: pair[0], reverse=True)[:8])
    except Exception:
        warnings.append("Authorized reviewed intelligence could not be read.")
    return rows, list(dict.fromkeys(warnings))
