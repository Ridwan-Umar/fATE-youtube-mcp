"""Public video workflows with complete preflight reservations and no retries."""

import re
from collections.abc import Sequence
from contextlib import ExitStack
from typing import Literal, cast

from pydantic import BaseModel, ConfigDict, Field

from youtube_mcp.config import MAX_CANDIDATE_VIDEOS, MAX_DISCOVERY_RESULTS
from youtube_mcp.discovery.candidates import VideoCandidates, retrieve_video_candidates
from youtube_mcp.discovery.contracts import MetadataScorer
from youtube_mcp.discovery.references import parse_video_reference, video_url
from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.discovery.summaries import VideoSummary, fetch_seed, summarise_metadata
from youtube_mcp.discovery.text import video_to_document
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.quota import QuotaLedger, QuotaReservation
from youtube_mcp.models import Collected, Source, Video
from youtube_mcp.providers.base import PublicReader


def _limit(value: int, maximum: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
        raise YouTubeMcpError(
            ErrorCategory.INVALID_INPUT,
            f"{name} must be an integer from 1 to {maximum}.",
            "Supply a valid integer limit.",
        )


class SimilarVideo(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    video: Video
    url: str
    score: float = Field(gt=0, le=1)
    reason: str


class SimilarVideos(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    seed: VideoSummary
    search_query: str
    items: tuple[SimilarVideo, ...]
    status: Literal[
        "ranked",
        "search_unavailable",
        "lookup_unavailable",
        "no_candidates",
        "insufficient_candidates",
        "no_matches",
    ]
    reason: str
    candidate_count: int
    scored_count: int
    unscored_count: int
    zero_overlap_count: int
    result_count: int
    retrieval: VideoCandidates
    warnings: tuple[str, ...]
    score_meaning: str = (
        "TF-IDF cosine similarity from 0 to 1 within this candidate set; "
        "not a probability, quality measure or score comparable across searches. "
        "Only positive matches are returned; exact ties use video ID."
    )


class _ReservedVideoReads:
    """The two reads used by candidate retrieval, charged conservatively by page bound.

    The provider exposes no per-page receipt. Cache hits and short/error responses may
    therefore consume fewer remote units than this local upper-bound accounting.
    """

    def __init__(
        self, provider: PublicReader, units: QuotaReservation, search: QuotaReservation | None
    ) -> None:
        self.provider, self.units, self.search = provider, units, search

    def get_videos(self, video_ids: Sequence[str]) -> Collected[Video]:
        for _ in range((len(set(video_ids)) + 49) // 50):
            self.units.charge("get_videos")
        return self.provider.get_videos(video_ids)

    def search_video_ids(self, query: str, max_results: int) -> Collected[str]:
        assert self.search is not None
        for _ in range((max_results + 49) // 50):
            self.search.charge("search_video_ids")
        return self.provider.search_video_ids(query, max_results)


class VideoDiscoveryService:
    """Uses shared project ledgers, public reads only and request-local scoring state."""

    def __init__(
        self,
        provider: PublicReader,
        ledger: QuotaLedger,
        search_ledger: QuotaLedger,
        *,
        scorer: MetadataScorer | None = None,
    ) -> None:
        self.provider = provider
        self.ledger, self.search_ledger = ledger, search_ledger
        self.scorer = scorer if scorer is not None else TfidfMetadataScorer()

    def get_video_summary(self, reference: str) -> VideoSummary:
        video_id = parse_video_reference(reference)
        with self.ledger.reserve(None, {"get_videos": 1}) as units:
            reads = cast(PublicReader, _ReservedVideoReads(self.provider, units, None))
            return summarise_metadata(*fetch_seed(video_id, reads))

    def find_similar_videos(
        self,
        reference: str,
        *,
        limit: int = MAX_DISCOVERY_RESULTS,
        max_candidates: int = MAX_CANDIDATE_VIDEOS,
    ) -> SimilarVideos:
        video_id = parse_video_reference(reference)
        _limit(limit, MAX_DISCOVERY_RESULTS, "Result limit")
        _limit(max_candidates, MAX_CANDIDATE_VIDEOS, "Candidate limit")
        pages = (max_candidates + 49) // 50
        with ExitStack() as stack:
            units = stack.enter_context(self.ledger.reserve(None, {"get_videos": 1 + pages}))
            search = stack.enter_context(
                self.search_ledger.reserve(None, {"search_video_ids": pages})
            )
            reads = cast(PublicReader, _ReservedVideoReads(self.provider, units, search))
            seed, coverage = fetch_seed(video_id, reads)
            document = video_to_document(seed)
            # Same Unicode token rule as TF-IDF. Strip search operators and bound the
            # query to 12 terms / 200 characters; full metadata still drives ranking.
            query = ""
            for field in (seed.title, " ".join(seed.tags or ()), seed.description or ""):
                query = " ".join(re.findall(r"(?u)\b\w\w+\b", field)[:12])[:200].strip()
                if query:
                    break
            if not query:
                raise YouTubeMcpError(
                    ErrorCategory.INSUFFICIENT_DATA,
                    "Seed metadata contains no usable text for discovery.",
                    "Choose a video with a descriptive title, tags or description.",
                )
            retrieval = retrieve_video_candidates(
                query, reads, max_candidates=max_candidates, excluded_video_ids=(video_id,)
            )
            scores = self.scorer.score(
                document.text, tuple(video_to_document(video) for video in retrieval.items)
            )
            by_id = {video.id: video for video in retrieval.items}
            if len(scores) != len(by_id) or {s.item_id for s in scores} != set(by_id):
                raise YouTubeMcpError(
                    ErrorCategory.INVALID_INPUT,
                    "Scorer must return exactly one result for each candidate.",
                    "Correct the scoring adapter before retrying.",
                )
            positive = sorted(
                (s for s in scores if s.score is not None and s.score > 0),
                key=lambda s: (-s.score, s.item_id),
            )
            items = tuple(
                SimilarVideo(
                    video=by_id[s.item_id], url=video_url(s.item_id), score=s.score, reason=s.reason
                )
                for s in positive[:limit]
            )
            unscored = sum(s.score is None for s in scores)
            if Source.SEARCH in retrieval.search_coverage.unavailable_sources:
                status, reason = "search_unavailable", "Search was unavailable; try again later."
            elif (
                retrieval.lookup_coverage is not None
                and Source.VIDEO_LOOKUP in retrieval.lookup_coverage.unavailable_sources
            ):
                status, reason = "lookup_unavailable", "Candidate metadata was unavailable."
            elif not by_id:
                status, reason = (
                    "no_candidates",
                    "No candidates remained after retrieval/filtering.",
                )
            elif unscored == len(scores):
                status, reason = (
                    "insufficient_candidates",
                    "Candidates have no usable metadata text.",
                )
            elif not items:
                status, reason = "no_matches", "No positive metadata overlap; try a different seed."
            else:
                status, reason = "ranked", "Ranked by metadata similarity, not search order."
            warnings = []
            for label, cov in (
                ("seed", coverage),
                ("search", retrieval.search_coverage),
                ("candidate metadata", retrieval.lookup_coverage),
            ):
                if cov is not None and (cov.truncated_sources or cov.unavailable_sources):
                    warnings.append(f"Incomplete {label} coverage; inspect its coverage fields.")
            if retrieval.unavailable_ids or retrieval.unresolved_ids:
                warnings.append("Some candidate IDs were unavailable or unresolved.")
            if any(summarise_metadata(v, coverage).missing_fields for v in retrieval.items):
                warnings.append("Some candidate metadata is missing; unknown values are preserved.")
            return SimilarVideos(
                seed=summarise_metadata(seed, coverage),
                search_query=query,
                items=items,
                status=status,
                reason=reason,
                candidate_count=len(by_id),
                scored_count=len(scores) - unscored,
                unscored_count=unscored,
                zero_overlap_count=sum(s.score == 0 for s in scores),
                result_count=len(items),
                retrieval=retrieval,
                warnings=tuple(warnings),
            )
