"""Account-bound metadata snapshots; fetching and OAuth remain provider responsibilities."""

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from youtube_mcp.config import MAX_PERSONAL_SOURCE_ITEMS
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import AccessState, AccountContext, Channel, PlaylistItem, Source, Video

PERSONAL_SOURCES = frozenset({Source.LIKES, Source.SUBSCRIPTIONS, Source.PLAYLISTS})


class SourceSnapshot(BaseModel):
    """Trusted caller supplies ownership and coverage after authorised collection."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    account_id: str = Field(min_length=1)
    likes: tuple[Video, ...] = ()
    subscriptions: tuple[Channel, ...] = ()
    playlists: tuple[Video, ...] = ()
    playlist_entries: tuple[PlaylistItem, ...] = ()
    unavailable_video_ids: frozenset[str] = frozenset()
    unavailable_channel_ids: frozenset[str] = frozenset()
    unavailable_playlist_ids: frozenset[str] = frozenset()
    fetched_video_ids: frozenset[str] = frozenset()
    collection_item_count: int = Field(default=0, ge=0, le=MAX_PERSONAL_SOURCE_ITEMS)
    unavailable_sources: frozenset[Source] = frozenset()
    truncated_sources: frozenset[Source] = frozenset()
    collected_at: AwareDatetime

    @model_validator(mode="after")
    def _coverage_consistency(self) -> "SourceSnapshot":
        if not (self.unavailable_sources | self.truncated_sources) <= PERSONAL_SOURCES:
            raise ValueError("snapshot coverage must use personal sources only")
        if self.unavailable_sources & self.truncated_sources:
            raise ValueError("an unavailable source cannot also be truncated")
        for source in self.unavailable_sources:
            if getattr(self, source.value):
                raise ValueError("an unavailable source cannot contain items")
        return self


def require_access(account: AccountContext, owner_id: str) -> None:
    """Recheck access and ownership at every personalisation entry point."""
    if account.access_state != AccessState.AUTHORISED:
        category = (
            ErrorCategory.EXPIRED_ACCESS
            if account.access_state == AccessState.EXPIRED
            else ErrorCategory.AUTHORISATION_REQUIRED
        )
        raise YouTubeMcpError(
            category,
            "Personal-source access is not authorised.",
            "Authorise access or use public seed/topic discovery.",
        )
    if account.account_id != owner_id:
        raise YouTubeMcpError(
            ErrorCategory.AUTHORISATION_REQUIRED,
            "The source data belongs to a different account.",
            "Collect fresh sources for the active account.",
        )
