from datetime import date, datetime, timezone
from app.monitoring_overview import canonical_platform, percent_change, summary_from_groups, window


def test_platform_aliases_are_canonical():
    assert canonical_platform("twitter") == "X"
    assert canonical_platform("online_news") == "Online News"
    assert canonical_platform("TikTok") == "TikTok"
    assert canonical_platform("unexpected-provider") == "Other"


def test_percentage_change_compares_counts_not_share():
    assert percent_change(120, 100) == 20
    assert percent_change(45, 50) == -10
    assert percent_change(0, 0) == 0
    assert percent_change(2, 0) is None


def test_two_hour_buckets_use_wib_collected_timestamp():
    # December 17 07:00 UTC is 14:00 WIB, not the published date.
    now = datetime(2026, 12, 17, 9, 30, tzinfo=timezone.utc)
    grouped = [(date(2026, 12, 17), 7, "facebook", 3),
               (date(2026, 12, 17), 7, "instagram", 2),
               (date(2026, 12, 16), 7, "facebook", 4)]
    result = summary_from_groups(grouped, "1d", now)
    assert len(result["points"]) == 12
    assert result["points"][7]["count"] == 5
    assert result["points"][7]["label"] == "14:00"
    assert result["total_posts"] == 5
    assert result["previous_total_posts"] == 4
    assert result["change_pct"] == 25.0


def test_empty_and_string_date_groups():
    now = datetime(2026, 12, 17, 9, 30, tzinfo=timezone.utc)
    zero = summary_from_groups([], "7d", now)
    assert len(zero["points"]) == 7
    assert zero["total_posts"] == 0
    result = summary_from_groups([("2026-12-17", 1, "news", 7)], "7d", now)
    assert result["total_posts"] == 7
    assert result["platforms"][0]["platform"] == "Online News"


def test_window_is_midnight_wib_and_prior_is_same_elapsed_span():
    start, prior, prior_end, now, points = window("1d", datetime(2026, 12, 17, 9, 30, tzinfo=timezone.utc))
    assert start.hour == 0
    assert start.date().isoformat() == "2026-12-17"
    assert prior.date().isoformat() == "2026-12-16"
    assert prior_end.hour == 16
    assert len(points) == 12
