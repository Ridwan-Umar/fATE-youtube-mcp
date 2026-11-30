"""Compare distinct, currently visible playlist additions within explicit UTC intervals."""

from datetime import UTC
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, model_validator

from youtube_mcp.models import PlaylistItem


class Period(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def ordered(self):
        if self.start.astimezone(UTC) >= self.end.astimezone(UTC):
            raise ValueError("A period must have positive length.")
        return self

    def contains(self, timestamp):
        return self.start.astimezone(UTC) <= timestamp.astimezone(UTC) < self.end.astimezone(UTC)


class Periods(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    earlier: Period
    later: Period

    @model_validator(mode="after")
    def disjoint(self):
        if self.earlier.end.astimezone(UTC) > self.later.start.astimezone(UTC):
            raise ValueError("Put the earlier period first and supply non-overlapping intervals.")
        return self


class PeriodComparison(BaseModel):
    periods: Periods
    status: Literal["compared", "insufficient_history"]
    dated_rows: int
    undated_rows: int
    earlier_unique_videos: int
    later_unique_videos: int
    change_in_unique_videos: int | None
    explanation: str
    limitation: str = (
        "Counts cover playlist additions among currently visible items only. "
        "Removed or deleted items are absent. Likes and subscriptions have no event dates here."
    )


def compare_periods(
    periods: Periods, entries: tuple[PlaylistItem, ...], eligible: set[str]
) -> PeriodComparison:
    earlier, later = set(), set()
    dated = undated = 0
    for item in entries:
        if item.video_id not in eligible:
            continue
        if item.added_at is None:
            undated += 1
            continue
        dated += 1
        if periods.earlier.contains(item.added_at):
            earlier.add(item.video_id)
        elif periods.later.contains(item.added_at):
            later.add(item.video_id)
    supported = bool(earlier and later)
    return PeriodComparison(
        periods=periods,
        status="compared" if supported else "insufficient_history",
        dated_rows=dated,
        undated_rows=undated,
        earlier_unique_videos=len(earlier),
        later_unique_videos=len(later),
        change_in_unique_videos=len(later) - len(earlier) if supported else None,
        explanation=(
            "Later minus earlier unique observed videos. Counts cover each entire "
            "requested interval and are not normalised by interval length."
            if supported
            else "At least one period has no dated eligible playlist addition. "
            "Choose intervals with evidence in both to compare."
        ),
    )
