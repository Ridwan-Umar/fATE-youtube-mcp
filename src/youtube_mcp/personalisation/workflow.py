"""Explicit-topic recommendation orchestration, verified with offline providers."""

import re
from collections import Counter
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from youtube_mcp.config import MAX_CANDIDATE_VIDEOS, MAX_DISCOVERY_RESULTS
from youtube_mcp.discovery.candidates import VideoCandidates, retrieve_video_candidates
from youtube_mcp.discovery.contracts import MetadataScorer
from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import AccountContext, Source
from youtube_mcp.personalisation.collection import collect_sources
from youtube_mcp.personalisation.profiles import build_profile
from youtube_mcp.personalisation.recommendations import RecommendationResult, recommend_videos
from youtube_mcp.personalisation.sources import SourceSnapshot, require_access
from youtube_mcp.providers.base import PersonalReader, PublicReader


class WorkflowStatus(StrEnum):
    EMPTY_PROFILE = "empty_profile"
    INSUFFICIENT_PROFILE = "insufficient_profile"
    SEARCH_UNAVAILABLE = "search_unavailable"
    LOOKUP_UNAVAILABLE = "lookup_unavailable"
    NO_CANDIDATES = "no_candidates"
    TOPIC_REQUIRED = "topic_required"
    NO_MATCHES = "no_matches"
    RANKED = "ranked"


class TopicRecommendations(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    topic: str | None
    topic_origin: str = "explicit"
    status: WorkflowStatus
    recommendations: RecommendationResult
    # None means search was skipped, not that it returned zero rows.
    retrieval: VideoCandidates | None
    warnings: tuple[str, ...] = ()


def recommend_for_topic(
    account: AccountContext,
    topic: str,
    personal: PersonalReader,
    public: PublicReader,
    *,
    limit: int = MAX_DISCOVERY_RESULTS,
    max_candidates: int = MAX_CANDIDATE_VIDEOS,
    scorer: MetadataScorer | None = None,
) -> TopicRecommendations:
    """Collect interests, search only the explicit topic, then rank once.

    A scorer preflight with zero candidates validates profile token availability
    before search. No private profile text is passed to the public reader.
    Live use still needs the infrastructure's OAuth/quota/deadline controls.
    """
    if not isinstance(account, AccountContext):
        raise YouTubeMcpError(
            ErrorCategory.AUTHORISATION_REQUIRED,
            "An authorised account context is required.",
            "Authorise access or use public topic discovery.",
        )
    require_access(account, account.account_id)
    if not isinstance(topic, str) or not topic.strip():
        raise _invalid("Supply a nonblank topic.")
    for name, value, maximum in (
        ("limit", limit, MAX_DISCOVERY_RESULTS),
        ("max_candidates", max_candidates, MAX_CANDIDATE_VIDEOS),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
            raise _invalid(f"{name} must be an integer from 1 to {maximum}.")
    topic = topic.strip()
    snapshot = collect_sources(account, personal, public)
    return recommend_from_snapshot(
        account,
        snapshot,
        public,
        topic=topic,
        limit=limit,
        max_candidates=max_candidates,
        scorer=scorer,
    )


# Only these broad, prewritten labels may be chosen for an automatic public query.
TOPICS = {
    "programming": {"python", "coding", "programming", "algorithms"},
    "cooking": {"baking", "bread", "cooking", "recipes"},
    "music": {"music", "piano", "guitar"},
    "science": {"science", "physics", "chemistry", "biology"},
    "sports": {"sports", "football", "basketball"},
    "art": {"drawing", "painting", "sculpture"},
}


def recommend_from_snapshot(
    account: AccountContext,
    snapshot: SourceSnapshot,
    public: PublicReader,
    *,
    topic: str | None,
    limit: int,
    max_candidates: int,
    scorer: MetadataScorer | None = None,
) -> TopicRecommendations:
    scorer = scorer if scorer is not None else TfidfMetadataScorer()
    profile = build_profile(account, snapshot)
    origin = "explicit" if topic is not None else "none"
    warnings = []
    if profile.coverage.unavailable_sources or profile.coverage.truncated_sources:
        warnings.append("Recommendations use incomplete personal-source coverage.")

    if not profile.text:
        return TopicRecommendations(
            topic=topic,
            topic_origin=origin,
            status=WorkflowStatus.EMPTY_PROFILE,
            recommendations=recommend_videos(account, snapshot, (), scorer, limit=limit),
            retrieval=None,
            warnings=tuple(warnings),
        )
    try:
        scorer.score(profile.text, ())
    except YouTubeMcpError as exc:
        if exc.info.category != ErrorCategory.INSUFFICIENT_DATA:
            raise
        empty = recommend_videos(account, snapshot, (), scorer, limit=limit)
        return TopicRecommendations(
            topic=topic,
            topic_origin=origin,
            status=WorkflowStatus.INSUFFICIENT_PROFILE,
            recommendations=empty.model_copy(
                update={
                    "guidance": (
                        "Available interests contain no usable terms. Supply a seed video or topic."
                    ),
                    "error": exc.info,
                }
            ),
            retrieval=None,
            warnings=tuple(warnings),
        )

    if topic is None:
        terms = Counter(re.findall(r"(?u)\b\w+\b", profile.text.casefold()))
        hits = {label: sum(terms[t] for t in vocabulary) for label, vocabulary in TOPICS.items()}
        label = min(hits, key=lambda key: (-hits[key], key))
        if not hits[label]:
            empty = recommend_videos(account, snapshot, (), scorer, limit=limit)
            return TopicRecommendations(
                topic=None,
                topic_origin="none",
                status=WorkflowStatus.TOPIC_REQUIRED,
                recommendations=empty.model_copy(
                    update={"guidance": "Supply an explicit search topic or use seed discovery."}
                ),
                retrieval=None,
                warnings=tuple(warnings),
            )
        topic, origin = label, "profile_vocabulary"

    retrieved = retrieve_video_candidates(
        topic,
        public,
        max_candidates=max_candidates,
        excluded_video_ids=profile.source_video_ids | profile.unavailable_video_ids,
    )
    result = recommend_videos(
        account,
        snapshot,
        retrieved.items,
        scorer,
        limit=limit,
        unavailable_candidate_ids=frozenset(retrieved.unavailable_ids),
    )
    lookup = retrieved.lookup_coverage
    if retrieved.search_coverage.truncated_sources or (lookup and lookup.truncated_sources):
        warnings.append(
            "Candidate retrieval was truncated; results cover only the retrieved subset."
        )
    if retrieved.unavailable_ids or retrieved.unresolved_ids:
        warnings.append("Some candidate IDs were unavailable or unresolved; see retrieval details.")
    status = WorkflowStatus.RANKED if result.items else WorkflowStatus.NO_MATCHES
    guidance = result.guidance
    if Source.SEARCH in retrieved.search_coverage.unavailable_sources:
        status = WorkflowStatus.SEARCH_UNAVAILABLE
        guidance = "Candidate search was unavailable. Retry when the source is available."
    elif lookup and Source.VIDEO_LOOKUP in lookup.unavailable_sources:
        status = WorkflowStatus.LOOKUP_UNAVAILABLE
        guidance = "Candidate metadata lookup was unavailable. Retry when the source is available."
    elif not retrieved.items:
        status = WorkflowStatus.NO_CANDIDATES
        guidance = "No usable candidates remain in this bounded search. Try another topic."
    elif not result.items and result.candidate_coverage.unscored == len(retrieved.items):
        guidance = "Candidate metadata has insufficient text evidence. Try another topic."
    return TopicRecommendations(
        topic=topic,
        topic_origin=origin,
        status=status,
        recommendations=result.model_copy(update={"guidance": guidance}),
        retrieval=retrieved,
        warnings=tuple(warnings),
    )


def _invalid(message: str) -> YouTubeMcpError:
    return YouTubeMcpError(
        ErrorCategory.INVALID_INPUT, message, "Correct the topic or limits before retrying."
    )
