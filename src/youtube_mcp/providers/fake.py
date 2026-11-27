"""Configurable offline provider for development and tests; see docs/fake-provider.md.

``FakeReadProvider`` implements the read interfaces only, so a reading feature cannot write
by accident. ``FakeProvider`` adds the playlist writes, charged to a quota reservation and
following the outcome contract in docs/provider-writes-and-quota.md. No network access,
credentials or cache.
"""

import threading
from collections.abc import Callable, Iterable, Sequence
from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from youtube_mcp.config import MAX_CANDIDATE_VIDEOS, MAX_PERSONAL_SOURCE_ITEMS
from youtube_mcp.errors import ErrorCategory, ErrorInfo, YouTubeMcpError
from youtube_mcp.infrastructure.quota import QuotaReservation
from youtube_mcp.models import (
    AccessState,
    AccountContext,
    Availability,
    Channel,
    Collected,
    Coverage,
    PlaylistItem,
    PlaylistRef,
    Source,
    Video,
    WriteResult,
    WriteStatus,
)
from youtube_mcp.providers.base import PersonalReader, PlaylistWriter, PublicReader, YouTubeProvider

READ_METHODS = PublicReader.__abstractmethods__ | PersonalReader.__abstractmethods__
PERSONAL_METHODS = PersonalReader.__abstractmethods__
WRITE_METHODS = PlaylistWriter.__abstractmethods__
PLAYLIST_PRIVACY = frozenset({"private", "unlisted", "public"})

_OPTIONAL_FIELDS: dict[type, tuple[str, tuple[str, ...]]] = {
    Video: (
        "video",
        ("description", "tags", "category_id", "duration_seconds", "declared_audio_language"),
    ),
    Channel: ("channel", ("description", "uploads_playlist_id")),
    PlaylistItem: ("playlist_item", ("added_at",)),
}


class _Config(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class FakeListing[T](_Config):
    """One collected listing. An absent or ``None`` listing means it was not collected."""

    items: tuple[T, ...] = ()
    # The provider holds more items than it supplied, whatever limit the caller asked for.
    truncated: bool = False


class FakePublicData(_Config):
    """Public records. Searches are keyed by their exact query text."""

    videos: tuple[Video, ...] = ()
    channels: tuple[Channel, ...] = ()
    # These override any record configured for the same ID.
    unavailable_video_ids: frozenset[str] = frozenset()
    unavailable_channel_ids: frozenset[str] = frozenset()
    handles: dict[str, str] = Field(default_factory=dict)
    video_searches: dict[str, FakeListing[str]] = Field(default_factory=dict)
    channel_searches: dict[str, FakeListing[str]] = Field(default_factory=dict)
    uploads: dict[str, FakeListing[str]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _ids_are_unique(self) -> "FakePublicData":
        for records in (self.videos, self.channels):
            if len({record.id for record in records}) < len(records):
                raise ValueError("each public video or channel ID may be configured only once")
        return self


class FakeAccount(_Config):
    """One account's private data, reachable only through its own account ID."""

    account_id: str = Field(min_length=1)
    likes: FakeListing[Video] | None = None
    subscriptions: FakeListing[str] | None = None
    playlists: FakeListing[PlaylistRef] | None = None
    # Every playlist this account may open. ``None`` means the items could not be collected.
    playlist_items: dict[str, FakeListing[PlaylistItem] | None] = Field(default_factory=dict)


class CallOutcome(StrEnum):
    ACCESS_DENIED = "access_denied"
    INVALID_INPUT = "invalid_input"
    INJECTED_FAILURE = "injected_failure"
    UNAVAILABLE = "unavailable"
    RETURNED = "returned"
    # Writes only.
    QUOTA_REFUSED = "quota_refused"
    WRITE_FAILED = "write_failed"
    UNCERTAIN = "uncertain"


class CallRecord(_Config):
    """One attempted invocation. Being logged does not mean that data was accessed."""

    method: str
    account_id: str | None
    # Arguments as supplied, without the account. Kept in memory only.
    arguments: tuple[object, ...]
    outcome: CallOutcome
    error_category: ErrorCategory | None
    # Passed access and input checks, so a real provider would have contacted YouTube.
    request_made: bool
    # The account's own stored records were read.
    personal_data_accessed: bool
    # A write changed the fake's remote state, whether or not the caller was told.
    remote_effect: bool = False


class _Call:
    """Progress of one invocation, held by the calling thread only."""

    outcome = CallOutcome.RETURNED
    request_made = False
    personal_data_accessed = False
    remote_effect = False


class _Failure:
    def __init__(self, method: str, info: ErrorInfo, account_id: str | None, times: int | None):
        self.method = method
        self.info = info
        self.account_id = account_id
        self.remaining = times

    def matches(self, method: str, account_id: str | None) -> bool:
        return self.method == method and self.account_id in (None, account_id)


class FakeReadProvider(PublicReader, PersonalReader):
    """Deterministic reads over supplied records.

    Records are fixed at construction. Only the call log and the injected failures change,
    and both are guarded by one lock, so concurrent calls are safe.
    """

    def __init__(
        self,
        *,
        collected_at: AwareDatetime,
        public: FakePublicData | None = None,
        accounts: Iterable[FakeAccount] = (),
    ) -> None:
        # Deep copies keep later changes to the caller's configuration out of this provider.
        self._public = (public or FakePublicData()).model_copy(deep=True)
        # Only usable records: get_videos reports every other requested ID as unavailable.
        self._videos = {
            video.id: video
            for video in self._public.videos
            if video.id not in self._public.unavailable_video_ids
            and video.availability != Availability.UNAVAILABLE
        }
        self._channels = {
            channel.id: channel
            for channel in self._public.channels
            if channel.id not in self._public.unavailable_channel_ids
        }
        self._accounts: dict[str, FakeAccount] = {}
        for account in accounts:
            if account.account_id in self._accounts:
                raise ValueError(f"account {account.account_id!r} is configured twice")
            self._accounts[account.account_id] = account.model_copy(deep=True)
        # Reject a naive timestamp now instead of during the first read.
        self._collected_at = Coverage(source_counts={}, collected_at=collected_at).collected_at
        self._lock = threading.Lock()
        self._log: list[CallRecord] = []
        self._failures: list[_Failure] = []

    # Test controls

    def inject_failure(
        self,
        method: str,
        category: ErrorCategory,
        *,
        message: str = "Injected provider failure.",
        recovery: str = "Retry after the injected failure is cleared.",
        account_id: str | None = None,
        times: int | None = 1,
    ) -> None:
        """Make the next ``times`` matching requests fail; ``None`` means every request.

        Without ``account_id`` the failure applies to any caller. The first matching failure
        is used, in the order injected. Calls rejected before a request consume no failure.
        """
        if method not in READ_METHODS:
            raise ValueError(f"{method!r} is not a provider read method")
        if account_id is not None and method not in PERSONAL_METHODS:
            raise ValueError("public reads have no account to match")
        if times is not None and times < 1:
            raise ValueError("times must be at least 1, or None for every request")
        info = ErrorInfo(category=category, message=message, recovery=recovery)
        with self._lock:
            self._failures.append(_Failure(method, info, account_id, times))

    def clear_failures(self) -> None:
        with self._lock:
            self._failures.clear()

    @property
    def calls(self) -> tuple[CallRecord, ...]:
        """A snapshot of finished invocations, in the order they finished."""
        with self._lock:
            return tuple(self._log)

    # Public reads

    def get_videos(self, video_ids: Sequence[str]) -> Collected[Video]:
        def read(call: _Call) -> Collected[Video]:
            return self._lookup(video_ids, self._videos, Source.VIDEO_LOOKUP)

        arguments = (_loggable(video_ids),)
        return self._run("get_videos", None, arguments, lambda: _check_ids(video_ids), read)

    def get_channels(self, channel_ids: Sequence[str]) -> Collected[Channel]:
        def read(call: _Call) -> Collected[Channel]:
            return self._lookup(channel_ids, self._channels, Source.CHANNEL_LOOKUP)

        arguments = (_loggable(channel_ids),)
        return self._run("get_channels", None, arguments, lambda: _check_ids(channel_ids), read)

    def get_channel_by_handle(self, handle: str) -> Channel:
        def check() -> None:
            _check_text(handle, "handle")
            if not handle.startswith("@") or not handle[1:].strip():
                raise _invalid("The handle must start with @ followed by a name.")

        def read(call: _Call) -> Channel:
            channel = self._channels.get(self._public.handles.get(handle))
            if channel is None:
                raise _unavailable("No available channel matches this handle.")
            return channel

        return self._run("get_channel_by_handle", None, (_loggable(handle),), check, read)

    def search_video_ids(self, query: str, max_results: int) -> Collected[str]:
        searches = self._public.video_searches
        return self._search("search_video_ids", searches, query, max_results)

    def search_channel_ids(self, query: str, max_results: int) -> Collected[str]:
        searches = self._public.channel_searches
        return self._search("search_channel_ids", searches, query, max_results)

    def list_upload_video_ids(self, uploads_playlist_id: str, max_results: int) -> Collected[str]:
        def check() -> None:
            _check_text(uploads_playlist_id, "uploads playlist ID")
            _check_limit(max_results, MAX_CANDIDATE_VIDEOS)

        def read(call: _Call) -> Collected[str]:
            if uploads_playlist_id not in self._public.uploads:
                raise _unavailable("The uploads playlist is not available.")
            listing = self._public.uploads[uploads_playlist_id]
            return self._page(listing, max_results, Source.UPLOADS)

        arguments = (_loggable(uploads_playlist_id), _loggable(max_results))
        return self._run("list_upload_video_ids", None, arguments, check, read)

    # Personal reads

    def list_liked_videos(self, account: AccountContext, max_results: int) -> Collected[Video]:
        return self._list_personal(
            "list_liked_videos", account, max_results, Source.LIKES, lambda data: data.likes
        )

    def list_subscribed_channel_ids(
        self, account: AccountContext, max_results: int
    ) -> Collected[str]:
        return self._list_personal(
            "list_subscribed_channel_ids",
            account,
            max_results,
            Source.SUBSCRIPTIONS,
            lambda data: data.subscriptions,
        )

    def list_playlists(self, account: AccountContext, max_results: int) -> Collected[PlaylistRef]:
        return self._list_personal(
            "list_playlists", account, max_results, Source.PLAYLISTS, lambda data: data.playlists
        )

    def list_playlist_items(
        self, account: AccountContext, playlist_id: str, max_results: int
    ) -> Collected[PlaylistItem]:
        def check() -> None:
            _check_text(playlist_id, "playlist ID")
            _check_limit(max_results, MAX_PERSONAL_SOURCE_ITEMS)

        def read(call: _Call) -> Collected[PlaylistItem]:
            data = self._accounts[account.account_id]
            if playlist_id not in data.playlist_items:
                # Identical for missing and other accounts' playlists, to reveal neither.
                raise _unavailable("The playlist is not available to this account.")
            listing = data.playlist_items[playlist_id]
            call.personal_data_accessed = listing is not None
            return self._page(listing, max_results, Source.PLAYLISTS)

        arguments = (_loggable(playlist_id), _loggable(max_results))
        return self._run("list_playlist_items", account, arguments, check, read)

    # Shared behaviour

    def _run[T](
        self,
        method: str,
        account: AccountContext | None,
        arguments: tuple[object, ...],
        check: Callable[[], None],
        read: Callable[[_Call], T],
    ) -> T:
        """Apply access, input, failure and data steps in that order, logging the result."""
        call = _Call()
        account_id = account.account_id if isinstance(account, AccountContext) else None
        category = None
        try:
            if method in PERSONAL_METHODS:
                call.outcome = CallOutcome.ACCESS_DENIED
                self._check_access(account)
            call.outcome = CallOutcome.INVALID_INPUT
            check()
            call.request_made = True
            call.outcome = CallOutcome.INJECTED_FAILURE
            self._raise_injected(method, account_id)
            call.outcome = CallOutcome.UNAVAILABLE
            result = read(call)
            call.outcome = CallOutcome.RETURNED
            return result
        except YouTubeMcpError as error:
            category = error.info.category
            raise
        finally:
            record = CallRecord(
                method=method,
                account_id=account_id,
                arguments=arguments,
                outcome=call.outcome,
                error_category=category,
                request_made=call.request_made,
                personal_data_accessed=call.personal_data_accessed,
                remote_effect=call.remote_effect,
            )
            with self._lock:
                self._log.append(record)

    def _check_access(self, account: AccountContext) -> None:
        if not isinstance(account, AccountContext):
            raise YouTubeMcpError(
                ErrorCategory.AUTHORISATION_REQUIRED,
                "An account context is required for personal data.",
                "Authorise access and supply the active account.",
            )
        if account.access_state == AccessState.EXPIRED:
            raise YouTubeMcpError(
                ErrorCategory.EXPIRED_ACCESS,
                "Access to personal data has expired.",
                "Authorise access again.",
            )
        if account.access_state != AccessState.AUTHORISED:
            raise YouTubeMcpError(
                ErrorCategory.AUTHORISATION_REQUIRED,
                "Access to personal data is not authorised.",
                "Authorise access or use public seed/topic discovery.",
            )
        if account.account_id not in self._accounts:
            raise YouTubeMcpError(
                ErrorCategory.AUTHORISATION_REQUIRED,
                "No authorised personal data exists for this account.",
                "Authorise access for the active account.",
            )

    def _raise_injected(self, method: str, account_id: str | None) -> None:
        with self._lock:
            for failure in self._failures:
                if failure.matches(method, account_id):
                    if failure.remaining is not None:
                        failure.remaining -= 1
                        if failure.remaining == 0:
                            self._failures.remove(failure)
                    info = failure.info
                    break
            else:
                return
        # A new exception each time, so threads never share a traceback.
        raise YouTubeMcpError(info.category, info.message, info.recovery)

    def _search(
        self, method: str, searches: dict[str, FakeListing[str]], query: str, max_results: int
    ) -> Collected[str]:
        def check() -> None:
            _check_text(query, "search query")
            _check_limit(max_results, MAX_CANDIDATE_VIDEOS)

        def read(call: _Call) -> Collected[str]:
            return self._page(searches.get(query), max_results, Source.SEARCH)

        arguments = (_loggable(query), _loggable(max_results))
        return self._run(method, None, arguments, check, read)

    def _list_personal[T](
        self,
        method: str,
        account: AccountContext,
        max_results: int,
        source: Source,
        select: Callable[[FakeAccount], FakeListing[T] | None],
    ) -> Collected[T]:
        def check() -> None:
            _check_limit(max_results, MAX_PERSONAL_SOURCE_ITEMS)

        def read(call: _Call) -> Collected[T]:
            listing = select(self._accounts[account.account_id])
            call.personal_data_accessed = listing is not None
            return self._page(listing, max_results, source)

        return self._run(method, account, (_loggable(max_results),), check, read)

    def _lookup[T](
        self, requested: Sequence[str], records: dict[str, T], source: Source
    ) -> Collected[T]:
        items, missing = [], []
        for item_id in dict.fromkeys(requested):
            if item_id in records:
                items.append(records[item_id])
            else:
                missing.append(item_id)
        return self._collected(items, source, unavailable_ids=tuple(missing))

    def _page[T](
        self, listing: FakeListing[T] | None, max_results: int, source: Source
    ) -> Collected[T]:
        if listing is None:
            return Collected(
                items=(),
                coverage=Coverage(
                    source_counts={},
                    unavailable_sources=frozenset({source}),
                    collected_at=self._collected_at,
                ),
            )
        truncated = listing.truncated or len(listing.items) > max_results
        return self._collected(listing.items[:max_results], source, truncated=truncated)

    def _collected[T](
        self,
        items: Sequence[T],
        source: Source,
        *,
        truncated: bool = False,
        unavailable_ids: tuple[str, ...] = (),
    ) -> Collected[T]:
        return Collected(
            items=tuple(items),
            unavailable_ids=unavailable_ids,
            coverage=Coverage(
                source_counts={source: len(items)},
                truncated_sources=frozenset({source}) if truncated else frozenset(),
                missing_fields=_count_missing(items),
                collected_at=self._collected_at,
            ),
        )


class WriteFault(StrEnum):
    """How an injected write attempt ends after its request is made."""

    # YouTube answers with an error. Nothing changes; the result is FAILED.
    FAIL = "fail"
    # No answer, and the change was never made. The result is UNCERTAIN.
    TIMEOUT_BEFORE_EFFECT = "timeout_before_effect"
    # No answer, but the change was made. The result is UNCERTAIN.
    TIMEOUT_AFTER_EFFECT = "timeout_after_effect"


class _WriteFault:
    def __init__(
        self,
        method: str,
        fault: WriteFault,
        info: ErrorInfo | None,
        account_id: str | None,
        times: int | None,
    ):
        self.method = method
        self.fault = fault
        self.info = info
        self.account_id = account_id
        self.remaining = times

    def matches(self, method: str, account_id: str | None) -> bool:
        return self.method == method and self.account_id in (None, account_id)


class _WrittenPlaylist:
    def __init__(self, ref: PlaylistRef, description: str, privacy: str):
        self.ref = ref
        self.description = description
        self.privacy = privacy
        self.items: list[PlaylistItem] = []


class FakeProvider(FakeReadProvider, YouTubeProvider):
    """Complete fake: the configured reads plus playlist writes held in memory.

    Created playlists and inserted items appear in later ``list_playlists`` and
    ``list_playlist_items`` reads for the same account only, so tests can settle an
    uncertain write through read evidence. Only playlists created through this provider
    accept insertions.
    """

    def __init__(
        self,
        *,
        collected_at: AwareDatetime,
        public: FakePublicData | None = None,
        accounts: Iterable[FakeAccount] = (),
    ) -> None:
        super().__init__(collected_at=collected_at, public=public, accounts=accounts)
        self._written: dict[str, dict[str, _WrittenPlaylist]] = {}
        self._write_faults: list[_WriteFault] = []
        self._next_id = 1

    # Test controls

    def inject_write_fault(
        self,
        method: str,
        fault: WriteFault,
        *,
        category: ErrorCategory = ErrorCategory.RATE_LIMITED,
        message: str = "Injected write failure.",
        recovery: str = "Inspect the account before deciding whether to try again.",
        account_id: str | None = None,
        times: int | None = 1,
    ) -> None:
        """Make the next ``times`` matching write requests end with ``fault``.

        ``category``, ``message`` and ``recovery`` describe the error of a ``FAIL`` fault.
        Calls rejected before their request consume no fault.
        """
        if method not in WRITE_METHODS:
            raise ValueError(f"{method!r} is not a provider write method")
        if times is not None and times < 1:
            raise ValueError("times must be at least 1, or None for every request")
        fault = WriteFault(fault)
        info = None
        if fault == WriteFault.FAIL:
            info = ErrorInfo(category=category, message=message, recovery=recovery)
        with self._lock:
            self._write_faults.append(_WriteFault(method, fault, info, account_id, times))

    def clear_failures(self) -> None:
        super().clear_failures()
        with self._lock:
            self._write_faults.clear()

    # Writes

    def create_playlist(
        self,
        account: AccountContext,
        title: str,
        description: str,
        privacy: str,
        *,
        reservation: QuotaReservation,
    ) -> WriteResult:
        def check() -> None:
            _check_text(title, "playlist title")
            if not isinstance(description, str):
                raise _invalid("The playlist description must be text; it may be empty.")
            if privacy not in PLAYLIST_PRIVACY:
                raise _invalid("Privacy must be private, unlisted or public.")

        def apply() -> str:
            playlist_id = self._new_id("playlist")
            playlists = self._written.setdefault(account.account_id, {})
            ref = PlaylistRef(id=playlist_id, title=title)
            playlists[playlist_id] = _WrittenPlaylist(ref, description, privacy)
            return playlist_id

        arguments = (_loggable(title), _loggable(description), _loggable(privacy))
        return self._write("create_playlist", account, reservation, arguments, check, apply)

    def insert_playlist_item(
        self,
        account: AccountContext,
        playlist_id: str,
        video_id: str,
        position: int,
        *,
        reservation: QuotaReservation,
    ) -> WriteResult:
        def check() -> None:
            _check_text(playlist_id, "playlist ID")
            _check_text(video_id, "video ID")
            if isinstance(position, bool) or not isinstance(position, int) or position < 0:
                raise _invalid("position must be a non-negative integer.")

        def apply() -> str:
            playlist = self._written.get(account.account_id, {}).get(playlist_id)
            if playlist is None:
                raise _unavailable("The playlist is not available to this account.")
            if video_id not in self._videos:
                raise _unavailable("The video is not available.")
            if position > len(playlist.items):
                raise _invalid("position is beyond the end of the playlist.")
            item = PlaylistItem(video_id=video_id, added_at=self._collected_at)
            playlist.items.insert(position, item)
            return self._new_id("item")

        arguments = (_loggable(playlist_id), _loggable(video_id), _loggable(position))
        return self._write("insert_playlist_item", account, reservation, arguments, check, apply)

    # Reads that also show written state

    def list_playlists(self, account: AccountContext, max_results: int) -> Collected[PlaylistRef]:
        def select(data: FakeAccount) -> FakeListing[PlaylistRef] | None:
            with self._lock:
                written = tuple(p.ref for p in self._written.get(data.account_id, {}).values())
            if data.playlists is None and not written:
                return None
            configured = data.playlists or FakeListing[PlaylistRef]()
            return FakeListing[PlaylistRef](
                items=configured.items + written, truncated=configured.truncated
            )

        return self._list_personal("list_playlists", account, max_results, Source.PLAYLISTS, select)

    def list_playlist_items(
        self, account: AccountContext, playlist_id: str, max_results: int
    ) -> Collected[PlaylistItem]:
        account_id = account.account_id if isinstance(account, AccountContext) else None
        with self._lock:
            written = self._written.get(account_id, {}).get(playlist_id)
            items = tuple(written.items) if written is not None else None
        if items is None:
            return super().list_playlist_items(account, playlist_id, max_results)

        def check() -> None:
            _check_text(playlist_id, "playlist ID")
            _check_limit(max_results, MAX_PERSONAL_SOURCE_ITEMS)

        def read(call: _Call) -> Collected[PlaylistItem]:
            call.personal_data_accessed = True
            listing = FakeListing[PlaylistItem](items=items)
            return self._page(listing, max_results, Source.PLAYLISTS)

        arguments = (_loggable(playlist_id), _loggable(max_results))
        return self._run("list_playlist_items", account, arguments, check, read)

    # Shared write behaviour

    def _write(
        self,
        method: str,
        account: AccountContext,
        reservation: QuotaReservation,
        arguments: tuple[object, ...],
        check: Callable[[], None],
        apply: Callable[[], str],
    ) -> WriteResult:
        """Access, input, charge, then exactly one request. Nothing here retries."""
        call = _Call()
        account_id = account.account_id if isinstance(account, AccountContext) else None
        category = None
        try:
            call.outcome = CallOutcome.ACCESS_DENIED
            self._check_access(account)
            call.outcome = CallOutcome.INVALID_INPUT
            check()
            if not isinstance(reservation, QuotaReservation):
                raise _invalid("A quota reservation is required for every write.")
            if reservation.account_id != account_id:
                raise _invalid("The quota reservation belongs to another account.")
            call.outcome = CallOutcome.QUOTA_REFUSED
            reservation.charge(method)
            call.request_made = True
            result = self._attempt(method, account_id, apply, call)
            call.outcome = _WRITE_OUTCOMES[result.status]
            if result.error is not None:
                category = result.error.category
            return result
        except YouTubeMcpError as error:
            category = error.info.category
            raise
        finally:
            record = CallRecord(
                method=method,
                account_id=account_id,
                arguments=arguments,
                outcome=call.outcome,
                error_category=category,
                request_made=call.request_made,
                personal_data_accessed=False,
                remote_effect=call.remote_effect,
            )
            with self._lock:
                self._log.append(record)

    def _attempt(
        self, method: str, account_id: str | None, apply: Callable[[], str], call: _Call
    ) -> WriteResult:
        """The single simulated request."""
        fault = self._take_write_fault(method, account_id)
        if fault is not None and fault.fault == WriteFault.FAIL:
            return WriteResult(status=WriteStatus.FAILED, error=fault.info)
        if fault is not None and fault.fault == WriteFault.TIMEOUT_BEFORE_EFFECT:
            return WriteResult(status=WriteStatus.UNCERTAIN)
        try:
            with self._lock:
                remote_id = apply()
        except YouTubeMcpError as error:
            return WriteResult(status=WriteStatus.FAILED, error=error.info)
        call.remote_effect = True
        if fault is not None:
            return WriteResult(status=WriteStatus.UNCERTAIN)
        return WriteResult(status=WriteStatus.SUCCEEDED, remote_id=remote_id)

    def _take_write_fault(self, method: str, account_id: str | None) -> _WriteFault | None:
        with self._lock:
            for fault in self._write_faults:
                if fault.matches(method, account_id):
                    if fault.remaining is not None:
                        fault.remaining -= 1
                        if fault.remaining == 0:
                            self._write_faults.remove(fault)
                    return fault
        return None

    def _new_id(self, kind: str) -> str:
        """Deterministic remote ID. Call while holding the lock."""
        remote_id = f"fake-{kind}-{self._next_id}"
        self._next_id += 1
        return remote_id


_WRITE_OUTCOMES = {
    WriteStatus.SUCCEEDED: CallOutcome.RETURNED,
    WriteStatus.FAILED: CallOutcome.WRITE_FAILED,
    WriteStatus.UNCERTAIN: CallOutcome.UNCERTAIN,
}


def _count_missing(items: Sequence[object]) -> dict[str, int]:
    if not items or type(items[0]) not in _OPTIONAL_FIELDS:
        return {}
    prefix, fields = _OPTIONAL_FIELDS[type(items[0])]
    return {
        f"{prefix}_{field}": sum(getattr(item, field) is None for item in items) for field in fields
    }


def _loggable(value: object) -> object:
    """Copy a caller's list so later changes to it cannot rewrite the log."""
    return tuple(value) if isinstance(value, list) else value


def _invalid(message: str) -> YouTubeMcpError:
    return YouTubeMcpError(
        ErrorCategory.INVALID_INPUT, message, "Correct the request and try again."
    )


def _unavailable(message: str) -> YouTubeMcpError:
    return YouTubeMcpError(
        ErrorCategory.UNAVAILABLE_ITEM, message, "Check the reference or choose another item."
    )


def _check_text(value: object, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise _invalid(f"The {name} must be nonblank text.")


def _check_limit(max_results: object, limit: int) -> None:
    if (
        isinstance(max_results, bool)
        or not isinstance(max_results, int)
        or not 1 <= max_results <= limit
    ):
        raise _invalid(f"max_results must be between 1 and {limit}.")


def _check_ids(ids: object) -> None:
    if isinstance(ids, str | bytes) or not isinstance(ids, Sequence):
        raise _invalid("IDs must be supplied as a sequence of text values.")
    if not 1 <= len(ids) <= MAX_PERSONAL_SOURCE_ITEMS:
        raise _invalid(f"Between 1 and {MAX_PERSONAL_SOURCE_ITEMS} IDs are required.")
    for item_id in ids:
        _check_text(item_id, "ID")
