"""Saved-interest statistics over the same bounded, deduplicated population as ranking."""

from bisect import bisect_left
from collections import Counter
from statistics import median
from typing import Literal

from pydantic import BaseModel

from youtube_mcp.models import AccountContext, Coverage
from youtube_mcp.personalisation.periods import PeriodComparison, Periods, compare_periods
from youtube_mcp.personalisation.profiles import saved_interests
from youtube_mcp.personalisation.sources import SourceSnapshot


class RankedCount(BaseModel):
    id: str
    name: str | None
    unique_videos: int


class EngagementReport(BaseModel):
    status: Literal["available", "partial", "no_data"]
    coverage: Coverage
    collection_rows: int | None
    unique_video_count: int
    subscription_count: int
    channels: list[RankedCount]
    categories: list[RankedCount]
    unknown_category_count: int
    known_duration_count: int
    unknown_duration_count: int
    median_duration_seconds: float | None
    duration_bins: dict[str, int]
    comparison: PeriodComparison | None
    guidance: str | None
    measure: str = "Available saved interests. Video counts and durations do not measure viewing."


def _rank(counts, names):
    return [
        RankedCount(id=key, name=names.get(key), unique_videos=count)
        for key, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]


def analyse_snapshot(
    account: AccountContext, snapshot: SourceSnapshot, periods: Periods | None = None
) -> EngagementReport:
    interests = saved_interests(account, snapshot)
    channels, categories = Counter(), Counter()
    names = {}
    durations = []
    labels = ("0_to_5_minutes", "over_5_to_20_minutes", "over_20_to_60_minutes", "over_60_minutes")
    bins = dict.fromkeys(labels, 0)
    for video in interests.videos.values():
        channels[video.channel_id] += 1
        if video.channel_name:
            names.setdefault(video.channel_id, video.channel_name)
        if video.category_id:
            categories[video.category_id] += 1
        if video.duration_seconds is not None:
            durations.append(video.duration_seconds)
            bins[labels[bisect_left((300, 1200, 3600), video.duration_seconds)]] += 1
    total = len(interests.videos)
    coverage = interests.coverage
    status, guidance = "available", None
    if coverage.unavailable_sources or coverage.truncated_sources:
        status, guidance = (
            "partial",
            "Counts cover only the available subset. Inspect source coverage.",
        )
    if not total:
        guidance = "No usable saved videos were collected. Check source access or add saved items."
        if not interests.channels and status != "partial":
            status = "no_data"
    return EngagementReport(
        status=status,
        coverage=coverage,
        collection_rows=(
            snapshot.collection_item_count
            if "collection_item_count" in snapshot.model_fields_set
            else None
        ),
        unique_video_count=total,
        subscription_count=len(interests.channels),
        channels=_rank(channels, names),
        categories=_rank(categories, {}),
        unknown_category_count=total - categories.total(),
        known_duration_count=len(durations),
        unknown_duration_count=total - len(durations),
        median_duration_seconds=median(durations) if durations else None,
        duration_bins=bins,
        comparison=compare_periods(periods, snapshot.playlist_entries, set(interests.videos))
        if periods
        else None,
        guidance=guidance,
    )
