"""Offline recommendation orchestration over separately supplied candidate metadata."""

from collections.abc import Sequence
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict

from youtube_mcp.config import MAX_CANDIDATE_VIDEOS, MAX_DISCOVERY_RESULTS
from youtube_mcp.discovery.contracts import MetadataScorer
from youtube_mcp.discovery.text import video_to_document
from youtube_mcp.errors import ErrorCategory, ErrorInfo, YouTubeMcpError
from youtube_mcp.models import AccountContext, Availability, Coverage, Video
from youtube_mcp.personalisation.profiles import build_profile
from youtube_mcp.personalisation.sources import SourceSnapshot


class Recommendation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    rank: int
    video: Video
    url: str
    score: float
    reason: str


class CandidateCoverage(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    supplied: int
    duplicates: int
    excluded_source: int
    excluded_unavailable: int
    eligible: int
    omitted_by_cap: int
    scored: int
    zero_overlap: int
    unscored: int
    omitted_by_result_limit: int


class RecommendationResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    account_id: str
    items: tuple[Recommendation, ...]
    source_coverage: Coverage
    candidate_coverage: CandidateCoverage
    guidance: str | None = None
    error: ErrorInfo | None = None


def recommend_videos(
    account: AccountContext,
    snapshot: SourceSnapshot,
    candidates: Sequence[Video],
    scorer: MetadataScorer,
    *,
    limit: int = MAX_DISCOVERY_RESULTS,
    unavailable_candidate_ids: frozenset[str] = frozenset(),
) -> RecommendationResult:
    """Return positive lexical matches; no provider, cache, OAuth or candidate search."""
    profile = build_profile(account, snapshot)
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= MAX_DISCOVERY_RESULTS
    ):
        raise YouTubeMcpError(
            ErrorCategory.INVALID_INPUT,
            f"Result limit must be between 1 and {MAX_DISCOVERY_RESULTS}.",
            "Choose a supported result limit.",
        )

    unavailable = (
        profile.unavailable_video_ids
        | unavailable_candidate_ids
        | frozenset(v.id for v in candidates if v.availability == Availability.UNAVAILABLE)
    )
    unique = {}
    for video in candidates:
        unique.setdefault(video.id, video)
    source_excluded = 0
    unavailable_excluded = 0
    eligible = []
    for video in unique.values():
        if video.id in profile.source_video_ids:
            source_excluded += 1
        elif video.id in unavailable:
            unavailable_excluded += 1
        else:
            eligible.append(video)
    selected = eligible[:MAX_CANDIDATE_VIDEOS]
    coverage = dict(
        supplied=len(candidates),
        duplicates=len(candidates) - len(unique),
        excluded_source=source_excluded,
        excluded_unavailable=unavailable_excluded,
        eligible=len(eligible),
        omitted_by_cap=max(0, len(eligible) - len(selected)),
        scored=0,
        zero_overlap=0,
        unscored=0,
        omitted_by_result_limit=0,
    )

    def result(items=(), guidance=None, error=None):
        return RecommendationResult(
            account_id=account.account_id,
            items=items,
            source_coverage=profile.coverage,
            candidate_coverage=CandidateCoverage(**coverage),
            guidance=guidance,
            error=error,
        )

    if not profile.text:
        return result(guidance=profile.guidance)
    if not selected:
        return result(guidance="No eligible candidates remain. Supply a different candidate set.")
    documents = tuple(video_to_document(video) for video in selected)
    try:
        scores = scorer.score(profile.text, documents)
    except YouTubeMcpError as exc:
        if exc.info.category != ErrorCategory.INSUFFICIENT_DATA:
            raise
        return result(
            guidance="Available interests contain no usable terms. Supply a seed video or topic.",
            error=exc.info,
        )

    coverage["scored"] = len(scores)
    coverage["zero_overlap"] = sum(s.score == 0 for s in scores)
    coverage["unscored"] = sum(s.score is None for s in scores)
    relevant = [s for s in scores if s.score is not None and s.score > 0]
    coverage["omitted_by_result_limit"] = max(0, len(relevant) - limit)
    by_id = {video.id: video for video in selected}
    items = tuple(
        Recommendation(
            rank=rank,
            video=by_id[score.item_id],
            url=f"https://www.youtube.com/watch?v={quote(score.item_id, safe='')}",
            score=score.score,
            reason=score.reason,
        )
        for rank, score in enumerate(relevant[:limit], start=1)
    )
    return result(
        items=items,
        guidance=None
        if items
        else ("No candidates have positive metadata overlap. Try another topic or candidate set."),
    )
