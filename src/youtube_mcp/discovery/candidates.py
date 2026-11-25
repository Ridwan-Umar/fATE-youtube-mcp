"""Bounded public candidate retrieval; no scoring, personal reads, retries or writes."""

from collections.abc import Collection, Mapping

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt

from youtube_mcp.config import MAX_CANDIDATE_VIDEOS
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import Availability, Coverage, Source, Video
from youtube_mcp.providers.base import PublicReader


class VideoCandidates(BaseModel):
    """Candidates in first-search-occurrence order, with separate retrieval evidence.

    A missing lookup coverage means no metadata request was made. Unresolved IDs
    were requested but not returned or explicitly declared unavailable. Unknown
    availability on a returned Video is preserved, not treated as playability.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    items: tuple[Video, ...]
    search_limit: int = Field(ge=1, le=MAX_CANDIDATE_VIDEOS)
    searched_ids: tuple[str, ...]
    requested_ids: tuple[str, ...]
    duplicate_count: NonNegativeInt
    excluded_ids: tuple[str, ...]
    unavailable_ids: tuple[str, ...]
    unresolved_ids: tuple[str, ...]
    search_coverage: Coverage
    lookup_coverage: Coverage | None


def _invalid(message: str, *, provider: bool = False) -> YouTubeMcpError:
    return YouTubeMcpError(
        ErrorCategory.INVALID_INPUT,
        message,
        "Correct the provider response before retrying."
        if provider
        else "Supply a nonblank topic, a valid candidate limit and a collection of nonblank IDs.",
    )


def _valid_id(item_id: object) -> bool:
    # Canonical URL/ID parsing is a separate discovery increment.
    return isinstance(item_id, str) and bool(item_id.strip())


def retrieve_video_candidates(
    query: str,
    provider: PublicReader,
    *,
    max_candidates: int = MAX_CANDIDATE_VIDEOS,
    excluded_video_ids: Collection[str] = (),
) -> VideoCandidates:
    """Search once, then resolve unique nonexcluded IDs in at most one lookup.

    max_candidates limits raw search rows before deduplication and exclusions.
    No refill or retry occurs. All provider exceptions propagate unchanged.
    The caller chooses the public topic and owns eventual live quota/access policy.
    """
    if not isinstance(query, str) or not query.strip():
        raise _invalid("A nonblank topic query is required.")
    if (
        isinstance(max_candidates, bool)
        or not isinstance(max_candidates, int)
        or not 1 <= max_candidates <= MAX_CANDIDATE_VIDEOS
    ):
        raise _invalid(f"Candidate limit must be an integer from 1 to {MAX_CANDIDATE_VIDEOS}.")
    if (
        not isinstance(excluded_video_ids, Collection)
        or isinstance(excluded_video_ids, (str, bytes, Mapping))
        or any(not _valid_id(item_id) for item_id in excluded_video_ids)
    ):
        raise _invalid("Excluded IDs must be a collection of nonblank strings.")
    exclusions = frozenset(excluded_video_ids)

    search = provider.search_video_ids(query.strip(), max_candidates)
    if len(search.items) + len(search.unavailable_ids) > max_candidates:
        raise _invalid("Provider exceeded the requested search-row limit.", provider=True)
    if any(not _valid_id(item_id) for item_id in (*search.items, *search.unavailable_ids)):
        raise _invalid("Search returned an invalid video ID.", provider=True)
    if Source.SEARCH in search.coverage.unavailable_sources and search.items:
        raise _invalid("An unavailable search source returned candidate IDs.", provider=True)

    unique_ids = tuple(dict.fromkeys(search.items))
    unavailable = set(search.unavailable_ids)
    excluded = tuple(item_id for item_id in unique_ids if item_id in exclusions)
    requested = tuple(
        item_id
        for item_id in unique_ids
        if item_id not in exclusions and item_id not in unavailable
    )
    lookup_coverage = None
    by_id: dict[str, Video] = {}
    unresolved: tuple[str, ...] = ()

    if requested:
        metadata = provider.get_videos(requested)
        lookup_coverage = metadata.coverage
        requested_set = set(requested)
        if not set(metadata.unavailable_ids) <= requested_set:
            raise _invalid("Metadata lookup reported unrequested unavailable IDs.", provider=True)
        if Source.VIDEO_LOOKUP in metadata.coverage.unavailable_sources and metadata.items:
            raise _invalid("An unavailable metadata source returned video records.", provider=True)
        unavailable.update(metadata.unavailable_ids)
        for video in metadata.items:
            if video.id not in requested_set or video.id in by_id:
                raise _invalid(
                    "Metadata lookup returned unrequested or duplicate IDs.", provider=True
                )
            by_id[video.id] = video
            if video.availability == Availability.UNAVAILABLE:
                unavailable.add(video.id)
        unresolved = tuple(
            item_id for item_id in requested if item_id not in by_id and item_id not in unavailable
        )

    return VideoCandidates(
        items=tuple(
            by_id[item_id]
            for item_id in requested
            if item_id in by_id and item_id not in unavailable
        ),
        search_limit=max_candidates,
        searched_ids=search.items,
        requested_ids=requested,
        duplicate_count=len(search.items) - len(unique_ids),
        excluded_ids=excluded,
        unavailable_ids=tuple(sorted(unavailable)),
        unresolved_ids=unresolved,
        search_coverage=search.coverage,
        lookup_coverage=lookup_coverage,
    )
