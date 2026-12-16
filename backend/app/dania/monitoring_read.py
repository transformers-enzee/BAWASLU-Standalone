"""DANIA read-only evidence projection, independent of UI/media hydration.

Uses the existing monitoring authorization and candidate identity contracts.
No provider calls, assessment runs, evidence writes, or schema creation.
"""
from types import SimpleNamespace
from sqlalchemy import and_, or_, func
from app.access import allowed, has
from app.models import MonitoringCampaign, CampaignEvidence, SocialListeningResult, SourceAccount
from app.socialcrawl import _result_in_scope

_FIELDS = ("id", "run_id", "platform", "content_type", "observed_handle",
           "author_name", "text_content", "canonical_url", "provider_result_id",
           "provider", "published_at", "review_state")


def _projected(query):
    return (SimpleNamespace(**dict(zip(_FIELDS, row)))
            for row in query.with_entities(*(getattr(SocialListeningResult, key) for key in _FIELDS)).yield_per(200))


def project_posts(db, grant, ident, *, topic="", start="", end="", limit=50):
    """Same project membership and source-run scope as Captured Posts."""
    campaign = db.get(MonitoringCampaign, int(ident)) if str(ident).isdigit() else None
    if not has(grant, "view_intelligence") or not campaign or not allowed(grant, campaign):
        raise PermissionError("Project unavailable")
    post = SocialListeningResult
    query = db.query(post).join(CampaignEvidence, CampaignEvidence.result_id == post.id).filter(
        CampaignEvidence.campaign_id == campaign.id, CampaignEvidence.match_method != "WATCHLIST_ACCOUNT")
    if start:
        query = query.filter(func.substr(post.published_at, 1, 10) >= start)
    if end:
        query = query.filter(func.substr(post.published_at, 1, 10) != "", func.substr(post.published_at, 1, 10) <= end)
    scope, rows, total = {}, [], 0
    needle = topic.casefold()
    for row in _projected(query.order_by(post.published_at.desc(), post.id.desc())):
        if row.run_id not in scope:
            scope[row.run_id] = _result_in_scope(db, grant, row)
        if not scope[row.run_id]:
            continue
        if needle and not (any(needle in str(v or "").casefold() for v in
                               (row.text_content, row.author_name, row.observed_handle, row.canonical_url))
                           or needle == str(row.id)):
            continue
        total += 1
        if len(rows) < limit:
            rows.append({"id": str(row.id), "platform": row.platform, "text_content": row.text_content,
                         "canonical_url": row.canonical_url, "published_at": row.published_at,
                         "review_state": row.review_state, "sentiment": "UNKNOWN"})
    return {"total": total, "evidence": rows, "paid_provider_called": False}


def candidate_posts(db, grant, ident, *, start="", end="", limit=50):
    """Use the independent watchlist identity, source-group and scope rules.
    Counts and samples are separate by relation, including explicit date filters.
    """
    from app.watchlist_independent import authorized_candidate, names_for, scoped_source, saved_candidate_leads
    from app.watchlist_independent_contract import relation, source_key
    from app.watchlist_coverage_v13 import scope_key
    from app.watchlist_auto import identity
    from app.candidate_identity_v13 import normalize_name
    w = authorized_candidate(db, grant, ident)
    names = names_for(w)
    accounts = {}
    for a in db.query(SourceAccount).filter_by(watchlist_id=w.id).all():
        if allowed(grant, a) and scope_key(a) == scope_key(w):
            key = identity(a)
            if all(key):
                accounts[key] = a
    # Saved AI signals are discovery leads only. If optional assessment storage
    # is unavailable, keep confirmed account/name matching and disclose omission.
    warnings = []
    try:
        with db.begin_nested():
            leads = saved_candidate_leads(db, grant, w, names)
    except Exception:
        leads = {}
        warnings.append("Optional saved candidate assessment signals unavailable; only saved account and name matches were retrieved.")
    post = SocialListeningResult
    conditions = []
    for name in names:
        tokens = normalize_name(name).split()
        if tokens:
            token = max(tokens, key=len).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            conditions.append(post.text_content.ilike("%" + token + "%", escape="\\"))
    for (platform, handle) in accounts:
        platforms = ["x", "twitter", "twitter-ai-search"] if platform == "x" else [platform]
        conditions.append(and_(func.lower(post.platform).in_(platforms),
                               func.lower(func.trim(post.observed_handle)).in_([handle, "@" + handle])))
    if leads:
        conditions.append(post.id.in_(list(leads)))
    totals = {"OWN_POST": 0, "THIRD_PARTY_MENTION": 0}
    samples = {key: [] for key in totals}
    if conditions:
        query = db.query(post).filter(or_(*conditions))
        if start:
            query = query.filter(func.substr(post.published_at, 1, 10) >= start)
        if end:
            query = query.filter(func.substr(post.published_at, 1, 10) != "", func.substr(post.published_at, 1, 10) <= end)
        scopes, seen = {}, set()
        for row in _projected(query.order_by(post.published_at.desc(), post.id.desc())):
            if row.run_id not in scopes:
                scopes[row.run_id] = scoped_source(db, grant, w, row)
            if not scopes[row.run_id]:
                continue
            role = relation(row, accounts, names)
            if not role and row.id in leads:
                role = "THIRD_PARTY_MENTION"
            if role not in totals:
                continue
            key = (source_key(row), role)
            if key in seen:
                continue
            seen.add(key)
            totals[role] += 1
            if len(samples[role]) < limit:
                samples[role].append({"id": str(row.id), "relation": role, "text": row.text_content,
                    "url": row.canonical_url, "platform": row.platform, "published_at": row.published_at,
                    "identity_status": "REGISTERED_HANDLE_MATCH_NOT_PERSONAL_AUTHORSHIP" if role == "OWN_POST" else "NAME_OR_SAVED_SIGNAL_MATCH_UNVERIFIED",
                    "match_method": "AUTHORIZED_SAVED_SOURCE_GROUP"})
    return {"totals": totals, "samples": samples, "warnings": warnings, "paid_provider_called": False}
