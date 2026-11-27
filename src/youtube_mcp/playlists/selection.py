"""Select a read-only playlist preview from a bounded set of shared Video records."""

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field, computed_field

from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.discovery.text import video_to_document
from youtube_mcp.errors import ErrorCategory, ErrorInfo, YouTubeMcpError
from youtube_mcp.models import Video
from youtube_mcp.playlists.constraints import PlaylistConstraints
from youtube_mcp.playlists.eligibility import Exclusion, ExclusionReason, filter_candidates


class PreviewItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    video_id: str
    title: str
    duration_seconds: int = Field(gt=0)
    declared_audio_language: str | None
    score: float = Field(gt=0, le=1)
    reason: str


class SelectionResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    constraints: PlaylistConstraints
    items: tuple[PreviewItem, ...]
    total_seconds: int
    unused_seconds: int
    exclusions: tuple[Exclusion, ...]
    error: ErrorInfo | None
    language_note: str = "Declared audio language comes from metadata and may be inaccurate."

    @computed_field
    @property
    def status(self) -> str:
        return self.error.category.value if self.error else "preview"


def _reachable_durations(
    ranked: Sequence[PreviewItem], max_items: int, max_seconds: int
) -> list[list[int]]:
    """Bit t in rows[i][k] means that up to k items from ranked[i:] can total t seconds."""
    keep = (1 << (max_seconds + 1)) - 1
    rows = [[1] * (max_items + 1)]  # The empty suffix can make only zero seconds.
    for item in reversed(ranked):
        suffix = rows[-1]
        row = [1]
        for slots in range(1, max_items + 1):
            with_item = (suffix[slots - 1] << item.duration_seconds) & keep
            row.append(suffix[slots] | with_item)
        rows.append(row)
    rows.reverse()
    return rows


def _pack(
    request: PlaylistConstraints, ranked: Sequence[PreviewItem], exclusions: list[Exclusion]
) -> tuple[PreviewItem, ...]:
    minimum = request.min_total_seconds or 0
    item_limit = min(request.max_items, len(ranked))
    reachable = (
        _reachable_durations(ranked, item_limit, request.max_total_seconds) if minimum else []
    )
    selected = []
    total = 0
    for index, item in enumerate(ranked):
        slots = item_limit - len(selected)
        next_total = total + item.duration_seconds
        reason: ExclusionReason | None = None
        if slots == 0:
            reason = "item_limit"
        elif next_total > request.max_total_seconds:
            reason = "total_duration_limit"
        elif next_total < minimum:
            # Keep this rank only if the remaining slots can still reach the inclusive range.
            headroom = request.max_total_seconds - next_total
            fitting = reachable[index + 1][slots - 1] & ((1 << (headroom + 1)) - 1)
            if fitting.bit_length() - 1 < minimum - next_total:
                reason = "total_duration_range"
        if reason is None:
            selected.append(item)
            total = next_total
        else:
            exclusions.append(Exclusion(video_id=item.video_id, reason=reason))
    return tuple(selected)


def select_playlist(request: PlaylistConstraints, candidates: Sequence[Video]) -> SelectionResult:
    """Prefer the earliest feasible ranks and provide recovery guidance for empty results."""
    eligible, omitted = filter_candidates(request, candidates)
    exclusions = list(omitted)
    by_id = {video.id: video for video in eligible}
    documents = tuple(video_to_document(video) for video in eligible)
    error = None
    ranked = []
    try:
        scores = TfidfMetadataScorer().score(request.query_text, documents)
    except YouTubeMcpError as exc:
        if exc.info.category != ErrorCategory.INSUFFICIENT_DATA:
            raise
        error = exc.info
        scores = ()
    for match in scores:
        if match.score is None or match.score == 0:
            reason = "unscored_metadata" if match.score is None else "no_topic_overlap"
            exclusions.append(Exclusion(video_id=match.item_id, reason=reason))
            continue
        video = by_id[match.item_id]
        ranked.append(
            PreviewItem(
                video_id=video.id,
                title=video.title,
                duration_seconds=video.duration_seconds,
                declared_audio_language=video.declared_audio_language,
                score=match.score,
                reason=match.reason,
            )
        )
    items = _pack(request, ranked, exclusions)
    if not items and error is None:
        error = ErrorInfo(
            category=ErrorCategory.UNSATISFIED_CONSTRAINTS,
            message="No combination of the supplied videos meets all requested constraints.",
            recovery="Try other videos or revise the topic, language, item count or durations.",
        )
    total = sum(item.duration_seconds for item in items)
    return SelectionResult(
        constraints=request,
        items=items,
        total_seconds=total,
        unused_seconds=request.max_total_seconds - total,
        exclusions=tuple(sorted(exclusions, key=lambda row: (row.video_id, row.reason))),
        error=error,
    )
