"""Read-only, permission-scoped monitoring activity for the staging overview.

Counts use distinct saved SocialListeningResult IDs and their collected_at time.
Published-date trends, provider result estimates and collection-run counts are
intentionally NOT substituted for newly saved posts.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone, time
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, union, func, distinct, extract, text
from sqlalchemy.orm import Session

from .access import allowed, has, profile
from .auth import current_user
from .db import get_db
from .models import (User, MonitoringCampaign, WatchlistItem, SourceAccount,
                     CampaignEvidence, WatchlistAccountEvidence,
                     SocialListeningResult)

router = APIRouter(prefix="/api/monitoring", tags=["monitoring"])
WIB = ZoneInfo("Asia/Jakarta")
ORDER = ("Facebook", "Instagram", "TikTok", "X", "YouTube", "Threads", "Online News", "Other")
ALIASES = {
    "facebook": "Facebook", "fb": "Facebook",
    "instagram": "Instagram", "ig": "Instagram",
    "tiktok": "TikTok", "tik_tok": "TikTok",
    "twitter": "X", "x": "X", "twitter-ai-search": "X",
    "youtube": "YouTube", "yt": "YouTube",
    "threads": "Threads",
    "online_news": "Online News", "news": "Online News",
    "google_news": "Online News", "online news": "Online News",
}


def canonical_platform(raw):
    return ALIASES.get(str(raw or "").strip().lower(), "Other")


def percent_change(current, previous):
    if previous <= 0:
        return 0.0 if current == 0 else None
    return round((current - previous) * 100 / previous, 1)


def window(period, now=None):
    now = (now or datetime.now(timezone.utc)).astimezone(WIB)
    days = {"1d": 1, "7d": 7, "30d": 30}[period]
    today = datetime.combine(now.date(), time.min, WIB)
    start = today - timedelta(days=days - 1)
    previous_start = start - timedelta(days=days)
    previous_end = previous_start + (now - start)
    count = 12 if period == "1d" else days
    points = []
    for i in range(count):
        tick = start + (timedelta(hours=2*i) if period == "1d" else timedelta(days=i))
        points.append({"label": tick.strftime("%H:%M" if period == "1d" else "%d %b"),
                       "date": tick.isoformat(), "count": 0})
    return start, previous_start, previous_end, now, points


def summary_from_groups(grouped, period, now=None):
    start, previous_start, previous_end, end, points = window(period, now)
    current = defaultdict(int)
    previous = defaultdict(int)
    for day, hour, platform, volume in grouped:
        if day is None:
            continue
        if isinstance(day, str):
            day = date.fromisoformat(day)
        instant = datetime.combine(day, time(hour=int(hour), tzinfo=timezone.utc)).astimezone(WIB)
        # Database aggregation groups by UTC hour, so first/last hours have
        # already been restricted to the exact collection-time window in SQL.
        amount = max(0, int(volume or 0))
        name = canonical_platform(platform)
        if instant >= start and instant <= end:
            current[name] += amount
            idx = (instant.hour // 2 if period == "1d" else (instant.date() - start.date()).days)
            if 0 <= idx < len(points):
                points[idx]["count"] += amount
        elif previous_start <= instant <= previous_end:
            previous[name] += amount
    # Future two-hour windows are not observed zero-volume collections.
    if period == "1d":
        points = points[:(end.hour // 2) + 1]
    rows = [{"platform": name, "posts": current[name], "previous_posts": previous[name],
             "change_pct": percent_change(current[name], previous[name])}
            for name in ORDER if current[name] or previous[name]]
    total = sum(current.values())
    prior_total = sum(previous.values())
    return {"period": period, "timezone": "Asia/Jakarta", "points": points,
            "total_posts": total, "previous_total_posts": prior_total,
            "change_pct": percent_change(total, prior_total),
            "platforms": rows, "platform_count": len([r for r in rows if r["posts"] > 0]),
            "comparison": "same elapsed time in the preceding equivalent calendar period",
            "counts_are": "distinct saved posts by collected_at; not published-post activity"}


def _authorized_result_ids(db, p, scope, earliest):
    campaigns = db.query(MonitoringCampaign).filter(MonitoringCampaign.status != "DELETED").all()
    visible_campaigns = [c for c in campaigns if allowed(p, c)]
    candidate_links = {}
    from .candidate_projects_v13 import provisioned
    if provisioned(db):
        links = db.execute(text(
            "SELECT campaign_id, watchlist_id FROM dev1_candidate_projects WHERE retired_at IS NULL"
        )).all()
        candidate_links = {int(cid): int(wid) for cid, wid in links}
    watched = db.query(WatchlistItem).filter(func.lower(WatchlistItem.type) == "candidate").all()
    allowed_watch_ids = {int(w.id) for w in watched if allowed(p, w)}
    social_ids = [c.id for c in visible_campaigns if c.id not in candidate_links]
    candidate_ids = [c.id for c in visible_campaigns
                     if c.id in candidate_links and candidate_links[c.id] in allowed_watch_ids]
    selected_ids = (social_ids if scope == "social" else candidate_ids if scope == "candidate"
                    else social_ids + candidate_ids)
    selects = []
    if selected_ids:
        campaign = (select(CampaignEvidence.result_id.label("result_id"))
                    .join(SocialListeningResult, CampaignEvidence.result_id == SocialListeningResult.id)
                    .where(CampaignEvidence.campaign_id.in_(selected_ids),
                           SocialListeningResult.collected_at >= earliest))
        if p.get("geographic_scope") != "Nationwide":
            # Same run-level regional restriction as Campaign Captured Posts.
            from .socialcrawl import _result_in_scope
            runs = db.execute(
                select(distinct(SocialListeningResult.run_id))
                .join(CampaignEvidence, CampaignEvidence.result_id == SocialListeningResult.id)
                .where(CampaignEvidence.campaign_id.in_(selected_ids),
                       SocialListeningResult.collected_at >= earliest)
            ).scalars().all()
            run_ids = [rid for rid in runs if _result_in_scope(db, p, SimpleNamespace(run_id=rid))]
            if run_ids:
                campaign = campaign.where(SocialListeningResult.run_id.in_(run_ids))
            else:
                campaign = campaign.where(False)
        selects.append(campaign)
    if scope in ("candidate", "all") and allowed_watch_ids:
        # Registered-account evidence is scoped by the authorized candidate
        # profile rather than by a campaign search's region.
        selects.append(
            select(WatchlistAccountEvidence.result_id.label("result_id"))
            .join(SourceAccount, WatchlistAccountEvidence.account_id == SourceAccount.id)
            .join(SocialListeningResult, WatchlistAccountEvidence.result_id == SocialListeningResult.id)
            .where(SourceAccount.watchlist_id.in_(allowed_watch_ids),
                   SocialListeningResult.collected_at >= earliest)
        )
    if not selects:
        return None
    return (selects[0].distinct() if len(selects) == 1 else union(*selects)).subquery()


@router.get("/overview")
def monitoring_overview(
    period: str = Query("1d", pattern="^(1d|7d|30d)$"),
    scope: str = Query("all", pattern="^(all|social|candidate)$"),
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    p = profile(db, user)
    if not has(p, "view_intelligence"):
        raise HTTPException(403, "Not authorized to view monitoring")
    start, earliest, previous_end, now, unused = window(period)
    earliest_utc = earliest.astimezone(timezone.utc).replace(tzinfo=None)
    as_of_utc = now.astimezone(timezone.utc).replace(tzinfo=None)
    ids = _authorized_result_ids(db, p, scope, earliest_utc)
    grouped = []
    if ids is not None:
        date_part = func.date(SocialListeningResult.collected_at)
        hour_part = extract("hour", SocialListeningResult.collected_at)
        grouped = db.execute(
            select(date_part, hour_part, SocialListeningResult.platform,
                   func.count(distinct(SocialListeningResult.id)))
            .join(ids, ids.c.result_id == SocialListeningResult.id)
            .where(SocialListeningResult.collected_at >= earliest_utc,
                   SocialListeningResult.collected_at <= as_of_utc)
            .group_by(date_part, hour_part, SocialListeningResult.platform)
        ).all()
    result = summary_from_groups(grouped, period, now.astimezone(timezone.utc))
    result["scope"] = scope
    result["generated_at"] = now.isoformat()
    # Staging campaign_scheduler.py explicitly disables automatic paid runs.
    # Do not derive a fake countdown by adding 120 minutes to a stored date.
    result["scheduler"] = {
        "enabled": False,
        "next_run_at": None,
        "status": "NOT_CONFIGURED",
        "detail": "Automatic scheduled paid collection is not enabled in this deployment",
    }
    return result
