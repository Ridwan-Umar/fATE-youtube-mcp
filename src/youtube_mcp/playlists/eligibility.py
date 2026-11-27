"""Resolve duplicate IDs and check hard constraints before ranking candidates."""

from collections import defaultdict
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from youtube_mcp.config import MAX_CANDIDATE_VIDEOS
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import Availability, LiveStatus, Video
from youtube_mcp.playlists.constraints import PlaylistConstraints, normalize_audio_language

type ExclusionReason = Literal[
    "duplicate",
    "conflicting_metadata",
    "seed",
    "unavailable",
    "unknown_availability",
    "live_or_upcoming",
    "unknown_live_status",
    "unknown_duration",
    "video_too_short",
    "video_too_long",
    "unknown_audio_language",
    "audio_language_mismatch",
    "no_topic_overlap",
    "unscored_metadata",
    "total_duration_limit",
    "total_duration_range",
    "item_limit",
]


class Exclusion(BaseModel):
    """One reason for omitting an ID. Count includes repeated rows with that reason."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    video_id: str
    reason: ExclusionReason
    count: int = Field(default=1, gt=0)


def _metadata_exclusion(request: PlaylistConstraints, video: Video) -> ExclusionReason | None:
    if request.seed is not None and video.id == request.seed.id:
        return "seed"
    if video.availability != Availability.AVAILABLE:
        return (
            "unavailable"
            if video.availability == Availability.UNAVAILABLE
            else "unknown_availability"
        )
    if video.live_status != LiveStatus.NOT_LIVE:
        return (
            "unknown_live_status" if video.live_status == LiveStatus.UNKNOWN else "live_or_upcoming"
        )
    duration = video.duration_seconds
    if duration is None:
        return "unknown_duration"
    if request.min_video_seconds is not None and duration < request.min_video_seconds:
        return "video_too_short"
    if duration > request.max_video_seconds:
        return "video_too_long"
    if duration > request.max_total_seconds:
        return "total_duration_limit"
    if request.audio_language is not None:
        declared = normalize_audio_language(video.declared_audio_language)
        if declared is None:
            return "unknown_audio_language"
        if declared != request.audio_language and not declared.startswith(
            request.audio_language + "-"
        ):
            return "audio_language_mismatch"
    return None


def filter_candidates(
    request: PlaylistConstraints, candidates: Sequence[Video]
) -> tuple[tuple[Video, ...], tuple[Exclusion, ...]]:
    """Check at most 100 raw rows and return eligible records in canonical ID order."""
    if (
        not isinstance(candidates, Sequence)
        or isinstance(candidates, (str, bytes))
        or len(candidates) > MAX_CANDIDATE_VIDEOS
    ):
        raise YouTubeMcpError(
            ErrorCategory.INVALID_INPUT,
            f"Supply a sequence of at most {MAX_CANDIDATE_VIDEOS} video records.",
            "Bound candidate retrieval before selecting a playlist.",
        )

    groups: dict[str, list[Video]] = defaultdict(list)
    for video in candidates:
        if not isinstance(video, Video) or not video.id.strip() or video.id != video.id.strip():
            raise YouTubeMcpError(
                ErrorCategory.INVALID_INPUT,
                "Each candidate needs a shared Video record with a nonblank, unpadded ID.",
                "Resolve candidate metadata and canonical IDs before selection.",
            )
        groups[video.id].append(video)

    eligible = []
    exclusions = []
    for video_id in sorted(groups):
        first, *repeats = groups[video_id]
        if repeats:
            exclusions.append(Exclusion(video_id=video_id, reason="duplicate", count=len(repeats)))
        if any(other != first for other in repeats):
            reason = "conflicting_metadata"
        else:
            reason = _metadata_exclusion(request, first)
        if reason is None:
            eligible.append(first)
        else:
            exclusions.append(Exclusion(video_id=video_id, reason=reason))
    return tuple(eligible), tuple(exclusions)
