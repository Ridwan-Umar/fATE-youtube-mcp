"""Deterministic, bounded interest text from available personal metadata."""

from pydantic import BaseModel, ConfigDict

from youtube_mcp.config import MAX_PERSONAL_SOURCE_ITEMS
from youtube_mcp.discovery.text import video_to_document
from youtube_mcp.models import AccountContext, Availability, Coverage, Source
from youtube_mcp.personalisation.sources import SourceSnapshot, require_access


class InterestProfile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    account_id: str
    text: str
    source_video_ids: frozenset[str]
    unavailable_video_ids: frozenset[str]
    unique_video_count: int
    subscription_count: int
    coverage: Coverage
    guidance: str | None = None


def build_profile(account: AccountContext, snapshot: SourceSnapshot) -> InterestProfile:
    require_access(account, snapshot.account_id)
    # Even fetched items outside the text budget must never become new recommendations.
    source_ids = snapshot.fetched_video_ids | frozenset(
        v.id for v in (*snapshot.likes, *snapshot.playlists)
    )
    unavailable_ids = snapshot.unavailable_video_ids | frozenset(
        v.id
        for v in (*snapshot.likes, *snapshot.playlists)
        if v.availability == Availability.UNAVAILABLE
    )
    counts: dict[Source, int] = {}
    truncated = set(snapshot.truncated_sources)
    videos = {}
    channels = {}
    remaining = MAX_PERSONAL_SOURCE_ITEMS
    missing = {"video_description": 0, "video_tags": 0, "channel_description": 0}
    if snapshot.unavailable_video_ids:
        missing["unavailable_videos"] = len(snapshot.unavailable_video_ids)
    if snapshot.unavailable_channel_ids:
        missing["unavailable_channels"] = len(snapshot.unavailable_channel_ids)
    if snapshot.unavailable_playlist_ids:
        missing["unavailable_playlists"] = len(snapshot.unavailable_playlist_ids)
    for source in (Source.LIKES, Source.SUBSCRIPTIONS, Source.PLAYLISTS):
        if source in snapshot.unavailable_sources:
            continue
        items = getattr(snapshot, source.value)
        accepted = items[:remaining]
        remaining -= len(accepted)
        if len(accepted) < len(items):
            truncated.add(source)
        source_seen = set()
        for item in accepted:
            if source != Source.SUBSCRIPTIONS and item.id in unavailable_ids:
                continue
            source_seen.add(item.id)
            target = channels if source == Source.SUBSCRIPTIONS else videos
            target.setdefault(item.id, item)
        counts[source] = len(source_seen)

    pieces = []
    for video_id in sorted(videos):
        video = videos[video_id]
        pieces.append(video_to_document(video).text)
        missing["video_description"] += video.description is None
        missing["video_tags"] += video.tags is None
    for channel_id in sorted(channels):
        channel = channels[channel_id]
        pieces.append(" ".join(part for part in (channel.name, channel.description) if part))
        missing["channel_description"] += channel.description is None
    text = " ".join(" ".join(pieces).split())
    return InterestProfile(
        account_id=account.account_id,
        text=text,
        source_video_ids=source_ids,
        unavailable_video_ids=unavailable_ids,
        unique_video_count=len(videos),
        subscription_count=len(channels),
        coverage=Coverage(
            source_counts=counts,
            truncated_sources=frozenset(truncated),
            unavailable_sources=snapshot.unavailable_sources,
            missing_fields=missing,
            collected_at=snapshot.collected_at,
        ),
        guidance=None if text else "No interest text is available. Supply a seed video or topic.",
    )
