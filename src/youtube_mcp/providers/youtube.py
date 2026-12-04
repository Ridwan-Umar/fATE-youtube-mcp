"""Real provider over the official YouTube Data API v3; see docs/youtube-provider.md.

Every method follows the contract in ``providers/base.py`` and behaves like the fake:
access, then input, then (for writes) the quota charge, then the request.

The Google client is reached only through a ``ServiceSource``, so tests supply scripted
services and never contact YouTube. Each call builds its own service object, because the
underlying ``httplib2`` connection is not thread-safe. Requests are executed exactly once
(``num_retries=0``); retrying reads is the caller's choice via ``retry_safe_read``.
"""

import json
import re
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime
from typing import Any, Protocol

from youtube_mcp.config import (
    API_ATTEMPT_TIMEOUT_SECONDS,
    MAX_CANDIDATE_VIDEOS,
    MAX_PERSONAL_SOURCE_ITEMS,
)
from youtube_mcp.errors import ErrorCategory, ErrorInfo, YouTubeMcpError
from youtube_mcp.infrastructure.auth import Access, AuthManager
from youtube_mcp.infrastructure.quota import QuotaReservation
from youtube_mcp.models import (
    AccessState,
    AccountContext,
    Availability,
    Channel,
    Collected,
    Coverage,
    LiveStatus,
    PlaylistItem,
    PlaylistRef,
    Source,
    Video,
    WriteResult,
    WriteStatus,
)
from youtube_mcp.providers.base import YouTubeProvider
from youtube_mcp.providers.common import (
    channel_required,
    check_create_playlist,
    check_handle,
    check_ids,
    check_insert_item,
    check_limit,
    check_text,
    count_missing,
    invalid,
    unavailable,
)

# The API returns at most 50 items per page and accepts at most 50 IDs per lookup.
PAGE_SIZE = 50
VIDEO_PARTS = "snippet,contentDetails,status"
CHANNEL_PARTS = "snippet,contentDetails"


class ServiceSource(Protocol):
    """Builds ``googleapiclient`` service objects (or test doubles with the same shape)."""

    def public(self) -> Any: ...

    def personal(self, account: AccountContext, access: Access) -> Any: ...


class GoogleServices:
    """Real services: an API key for public reads, OAuth credentials for personal work."""

    def __init__(
        self,
        *,
        api_key: str | None,
        auth: AuthManager | None,
        timeout_seconds: float = API_ATTEMPT_TIMEOUT_SECONDS,
    ) -> None:
        self._api_key = api_key
        self._auth = auth
        self._timeout = timeout_seconds

    def _http(self) -> Any:
        import httplib2

        return httplib2.Http(timeout=self._timeout)

    def public(self) -> Any:
        from googleapiclient.discovery import build

        if not self._api_key:
            raise YouTubeMcpError(
                ErrorCategory.AUTHORISATION_REQUIRED,
                "Public YouTube access is not configured.",
                "Set YOUTUBE_API_KEY to an API key restricted to the YouTube Data API.",
            )
        return build(
            "youtube",
            "v3",
            developerKey=self._api_key,
            http=self._http(),
            cache_discovery=False,
            static_discovery=True,
        )

    def personal(self, account: AccountContext, access: Access) -> Any:
        from googleapiclient.discovery import build

        if self._auth is None:
            raise YouTubeMcpError(
                ErrorCategory.AUTHORISATION_REQUIRED,
                "Personal YouTube access is not configured.",
                "Set YOUTUBE_MCP_CLIENT_SECRETS and run `youtube-mcp-auth login`.",
            )
        credentials = self._auth.credentials_for(account, access)
        http = refresh_guarded_http(credentials, self._http(), self._auth, account.account_id)
        return build("youtube", "v3", http=http, cache_discovery=False, static_discovery=True)


def refresh_guarded_http(credentials: Any, http: Any, auth: Any, account_id: str) -> Any:
    """An authorised HTTP client whose mid-request refresh failures become defined errors.

    A stored access token can look valid after Google has revoked the grant. The request
    is then refused with 401, the client refreshes, and Google answers ``invalid_grant``.
    Without this guard that ``RefreshError`` escaped as an unexpected tool error (D-08).
    """
    from google.auth.exceptions import RefreshError
    from google_auth_httplib2 import AuthorizedHttp

    class RefreshGuardedHttp(AuthorizedHttp):
        def request(self, *args: Any, **kwargs: Any) -> Any:
            try:
                return super().request(*args, **kwargs)
            except RefreshError as error:
                raise auth.refresh_failure(account_id, error) from None

    return RefreshGuardedHttp(credentials, http=http)


# Error mapping


_QUOTA_REASONS = frozenset({"quotaExceeded", "dailyLimitExceeded"})
_RATE_REASONS = frozenset({"rateLimitExceeded", "userRateLimitExceeded"})
_SCOPE_REASONS = frozenset({"insufficientPermissions", "ACCESS_TOKEN_SCOPE_INSUFFICIENT"})
_CHANNEL_REASONS = frozenset({"youtubeSignupRequired"})
# The Cloud project behind the OAuth client or API key cannot call the API at all.
_PROJECT_REASONS = frozenset({"accessNotConfigured", "SERVICE_DISABLED"})


def http_error_reason(error: Exception) -> str | None:
    """The first ``reason`` in a Google API error body, if present."""
    content = getattr(error, "content", b"")
    try:
        body = json.loads(content.decode() if isinstance(content, bytes) else content)
        detail = body["error"]
        errors = detail.get("errors") or []
        if errors and errors[0].get("reason"):
            return errors[0]["reason"]
        for item in detail.get("details") or []:
            if item.get("reason"):
                return item["reason"]
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def http_status(error: Exception) -> int | None:
    status = getattr(error, "status_code", None)
    if status is None:
        status = getattr(getattr(error, "resp", None), "status", None)
    try:
        return int(status) if status is not None else None
    except (TypeError, ValueError):
        return None


def map_http_error(status: int | None, reason: str | None) -> ErrorInfo:
    """Translate a YouTube error response to a stable category. No raw body is exposed."""

    def info(category: ErrorCategory, message: str, recovery: str) -> ErrorInfo:
        suffix = f" (YouTube reason: {reason})" if reason else ""
        return ErrorInfo(category=category, message=message + suffix, recovery=recovery)

    if reason in _QUOTA_REASONS:
        return info(
            ErrorCategory.QUOTA_EXCEEDED,
            "The project's YouTube quota is exhausted.",
            "Try again after the daily quota resets at midnight Pacific Time.",
        )
    if reason in _RATE_REASONS or status == 429:
        return info(
            ErrorCategory.RATE_LIMITED, "YouTube is limiting requests.", "Wait, then retry."
        )
    if reason in _SCOPE_REASONS:
        return info(
            ErrorCategory.INSUFFICIENT_SCOPE,
            "The account's access does not include this operation.",
            "Authorise the account again with the required access.",
        )
    if reason in _CHANNEL_REASONS or (reason == "channelNotFound" and status == 403):
        return info(
            ErrorCategory.CHANNEL_REQUIRED,
            "The account has no YouTube channel.",
            "Create a YouTube channel for the account, then try again.",
        )
    if reason in _PROJECT_REASONS:
        return info(
            ErrorCategory.AUTHORISATION_REQUIRED,
            "The Google Cloud project is not enabled for the YouTube Data API.",
            "Enable YouTube Data API v3 in the Cloud project that owns the OAuth client or "
            "API key, wait a few minutes, then try again.",
        )
    if status == 401:
        return info(
            ErrorCategory.EXPIRED_ACCESS,
            "YouTube rejected the account's access.",
            "Authorise access again.",
        )
    if status == 404:
        return info(
            ErrorCategory.UNAVAILABLE_ITEM,
            "The requested item is not available.",
            "Check the reference or choose another item.",
        )
    if status == 403:
        return info(
            ErrorCategory.AUTHORISATION_REQUIRED,
            "YouTube refused access to this item.",
            "Check that the account may access it, or choose another item.",
        )
    if status is not None and 400 <= status < 500:
        return info(
            ErrorCategory.INVALID_INPUT,
            "YouTube rejected the request as invalid.",
            "Correct the request and try again.",
        )
    return info(
        ErrorCategory.RATE_LIMITED,
        "YouTube did not complete the request.",
        "Wait, then retry.",
    )


def _is_http_error(error: Exception) -> bool:
    try:
        from googleapiclient.errors import HttpError
    except ImportError:  # pragma: no cover - the dependency is required
        return False
    return isinstance(error, HttpError)


def _transport_errors() -> tuple[type[BaseException], ...]:
    errors: list[type[BaseException]] = [TimeoutError, ConnectionError, OSError]
    try:
        import httplib2

        errors.append(httplib2.HttpLib2Error)
    except ImportError:  # pragma: no cover
        pass
    return tuple(errors)


_NO_ANSWER = ErrorInfo(
    category=ErrorCategory.RATE_LIMITED,
    message="YouTube did not answer within the time limit.",
    recovery="Wait, then retry.",
)


# Conversion

_DURATION = re.compile(
    r"P(?:(?P<weeks>\d+)W)?(?:(?P<days>\d+)D)?"
    r"(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+(?:\.\d+)?)S)?)?"
)
_LIVE = {"none": LiveStatus.NOT_LIVE, "live": LiveStatus.LIVE, "upcoming": LiveStatus.UPCOMING}
_UNAVAILABLE_UPLOADS = frozenset({"deleted", "failed", "rejected"})


def parse_duration(value: object) -> int | None:
    """ISO 8601 duration to whole seconds. Zero or unparseable means unknown (None)."""
    if not isinstance(value, str):
        return None
    match = _DURATION.fullmatch(value)
    if match is None or value in ("P", "PT"):
        return None
    parts = {name: float(number or 0) for name, number in match.groupdict().items()}
    seconds = (
        parts["weeks"] * 604800
        + parts["days"] * 86400
        + parts["hours"] * 3600
        + parts["minutes"] * 60
        + parts["seconds"]
    )
    return int(seconds) if seconds >= 1 else None


def parse_time(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def _text_or_none(value: object) -> str | None:
    return value if isinstance(value, str) and value != "" else None


def video_from_api(raw: dict[str, Any]) -> Video | None:
    """Convert one ``youtube#video`` resource. Returns None if required fields are absent."""
    snippet = raw.get("snippet") or {}
    details = raw.get("contentDetails") or {}
    status = raw.get("status") or {}
    video_id, channel_id = raw.get("id"), snippet.get("channelId")
    if not isinstance(video_id, str) or not video_id or not isinstance(channel_id, str):
        return None
    if not channel_id:
        return None
    upload = status.get("uploadStatus")
    if upload in _UNAVAILABLE_UPLOADS:
        availability = Availability.UNAVAILABLE
    elif upload == "processed":
        availability = Availability.AVAILABLE
    else:
        availability = Availability.UNKNOWN
    tags = snippet.get("tags")
    return Video(
        id=video_id,
        title=snippet.get("title") or "",
        description=_text_or_none(snippet.get("description")),
        channel_id=channel_id,
        channel_name=snippet.get("channelTitle") or "",
        tags=tuple(tags) if isinstance(tags, list) else None,
        category_id=_text_or_none(snippet.get("categoryId")),
        duration_seconds=parse_duration(details.get("duration")),
        declared_audio_language=_text_or_none(snippet.get("defaultAudioLanguage")),
        availability=availability,
        live_status=_LIVE.get(snippet.get("liveBroadcastContent"), LiveStatus.UNKNOWN),
    )


def channel_from_api(raw: dict[str, Any]) -> Channel | None:
    snippet = raw.get("snippet") or {}
    related = (raw.get("contentDetails") or {}).get("relatedPlaylists") or {}
    channel_id = raw.get("id")
    if not isinstance(channel_id, str) or not channel_id:
        return None
    return Channel(
        id=channel_id,
        name=snippet.get("title") or "",
        description=_text_or_none(snippet.get("description")),
        uploads_playlist_id=_text_or_none(related.get("uploads")),
    )


def playlist_from_api(raw: dict[str, Any]) -> PlaylistRef | None:
    """The description is kept exactly as returned, so proposal markers survive."""
    snippet = raw.get("snippet") or {}
    playlist_id = raw.get("id")
    if not isinstance(playlist_id, str) or not playlist_id:
        return None
    description = snippet.get("description")
    return PlaylistRef(
        id=playlist_id,
        title=snippet.get("title") or "",
        description=description if isinstance(description, str) else None,
    )


def playlist_item_from_api(raw: dict[str, Any]) -> PlaylistItem | None:
    """``snippet.publishedAt`` of a playlist item is when it was added to the playlist."""
    video_id = (raw.get("contentDetails") or {}).get("videoId") or (
        ((raw.get("snippet") or {}).get("resourceId") or {}).get("videoId")
    )
    if not isinstance(video_id, str) or not video_id:
        return None
    return PlaylistItem(
        video_id=video_id, added_at=parse_time((raw.get("snippet") or {}).get("publishedAt"))
    )


# Provider


class YouTubeApiProvider(YouTubeProvider):
    """``YouTubeProvider`` backed by the YouTube Data API v3."""

    def __init__(
        self, services: ServiceSource, *, clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._services = services
        self._clock = clock

    # Public reads

    def get_videos(self, video_ids: Sequence[str]) -> Collected[Video]:
        check_ids(video_ids)
        return self._lookup(
            video_ids,
            lambda service, ids: service.videos().list(part=VIDEO_PARTS, id=",".join(ids)),
            video_from_api,
            Source.VIDEO_LOOKUP,
            usable=lambda video: video.availability != Availability.UNAVAILABLE,
        )

    def get_channels(self, channel_ids: Sequence[str]) -> Collected[Channel]:
        check_ids(channel_ids)
        return self._lookup(
            channel_ids,
            lambda service, ids: service.channels().list(
                part=CHANNEL_PARTS, id=",".join(ids), maxResults=PAGE_SIZE
            ),
            channel_from_api,
            Source.CHANNEL_LOOKUP,
        )

    def get_channel_by_handle(self, handle: str) -> Channel:
        check_handle(handle)
        service = self._services.public()
        response = self._execute(
            service.channels().list(part=CHANNEL_PARTS, forHandle=handle, maxResults=1)
        )
        for raw in response.get("items") or []:
            channel = channel_from_api(raw)
            if channel is not None:
                return channel
        raise unavailable("No available channel matches this handle.")

    def search_video_ids(self, query: str, max_results: int) -> Collected[str]:
        return self._search(query, max_results, "video", "videoId")

    def search_channel_ids(self, query: str, max_results: int) -> Collected[str]:
        return self._search(query, max_results, "channel", "channelId")

    def list_upload_video_ids(self, uploads_playlist_id: str, max_results: int) -> Collected[str]:
        check_text(uploads_playlist_id, "uploads playlist ID")
        check_limit(max_results, MAX_CANDIDATE_VIDEOS)
        service = self._services.public()
        items, truncated = self._paged(
            lambda token, size: service.playlistItems().list(
                part="contentDetails",
                playlistId=uploads_playlist_id,
                maxResults=size,
                pageToken=token,
            ),
            max_results,
            lambda raw: (raw.get("contentDetails") or {}).get("videoId") or None,
        )
        return self._collected(items, Source.UPLOADS, truncated=truncated)

    # Personal reads

    def get_own_channel(self, account: AccountContext) -> Channel:
        _check_access(account)
        service = self._services.personal(account, Access.READ)
        # An account without a channel gets a successful response with no items.
        response = self._execute(service.channels().list(part=CHANNEL_PARTS, mine=True))
        for raw in response.get("items") or []:
            channel = channel_from_api(raw)
            if channel is not None:
                return channel
        raise channel_required()

    def list_liked_videos(self, account: AccountContext, max_results: int) -> Collected[Video]:
        _check_access(account)
        check_limit(max_results, MAX_PERSONAL_SOURCE_ITEMS)
        service = self._services.personal(account, Access.READ)
        items, truncated = self._paged(
            lambda token, size: service.videos().list(
                part=VIDEO_PARTS, myRating="like", maxResults=size, pageToken=token
            ),
            max_results,
            video_from_api,
        )
        return self._collected(items, Source.LIKES, truncated=truncated)

    def list_subscribed_channel_ids(
        self, account: AccountContext, max_results: int
    ) -> Collected[str]:
        _check_access(account)
        check_limit(max_results, MAX_PERSONAL_SOURCE_ITEMS)
        service = self._services.personal(account, Access.READ)
        items, truncated = self._paged(
            lambda token, size: service.subscriptions().list(
                part="snippet", mine=True, maxResults=size, pageToken=token
            ),
            max_results,
            lambda raw: (
                ((raw.get("snippet") or {}).get("resourceId") or {}).get("channelId") or None
            ),
        )
        return self._collected(items, Source.SUBSCRIPTIONS, truncated=truncated)

    def list_playlists(self, account: AccountContext, max_results: int) -> Collected[PlaylistRef]:
        _check_access(account)
        check_limit(max_results, MAX_PERSONAL_SOURCE_ITEMS)
        service = self._services.personal(account, Access.READ)
        items, truncated = self._paged(
            lambda token, size: service.playlists().list(
                part="snippet", mine=True, maxResults=size, pageToken=token
            ),
            max_results,
            playlist_from_api,
        )
        return self._collected(items, Source.PLAYLISTS, truncated=truncated)

    def list_playlist_items(
        self, account: AccountContext, playlist_id: str, max_results: int
    ) -> Collected[PlaylistItem]:
        _check_access(account)
        check_text(playlist_id, "playlist ID")
        check_limit(max_results, MAX_PERSONAL_SOURCE_ITEMS)
        service = self._services.personal(account, Access.READ)
        items, truncated = self._paged(
            lambda token, size: service.playlistItems().list(
                part="snippet,contentDetails",
                playlistId=playlist_id,
                maxResults=size,
                pageToken=token,
            ),
            max_results,
            playlist_item_from_api,
        )
        return self._collected(items, Source.PLAYLISTS, truncated=truncated)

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
        _check_access(account)
        check_create_playlist(title, description, privacy)
        _check_reservation(reservation, account)
        service = self._services.personal(account, Access.WRITE)
        reservation.charge("create_playlist")
        body = {
            "snippet": {"title": title, "description": description},
            "status": {"privacyStatus": privacy},
        }
        return self._write(service.playlists().insert(part="snippet,status", body=body))

    def insert_playlist_item(
        self,
        account: AccountContext,
        playlist_id: str,
        video_id: str,
        position: int,
        *,
        reservation: QuotaReservation,
    ) -> WriteResult:
        _check_access(account)
        check_insert_item(playlist_id, video_id, position)
        _check_reservation(reservation, account)
        service = self._services.personal(account, Access.WRITE)
        reservation.charge("insert_playlist_item")
        body = {
            "snippet": {
                "playlistId": playlist_id,
                "position": position,
                "resourceId": {"kind": "youtube#video", "videoId": video_id},
            }
        }
        return self._write(service.playlistItems().insert(part="snippet", body=body))

    # Shared behaviour

    def _execute(self, request: Any) -> dict[str, Any]:
        """One read request. Every failure becomes a ``YouTubeMcpError``."""
        try:
            response = request.execute(num_retries=0)
        except YouTubeMcpError:
            raise
        except Exception as error:
            if _is_http_error(error):
                info = map_http_error(http_status(error), http_error_reason(error))
            elif isinstance(error, _transport_errors()):
                info = _NO_ANSWER
            else:
                raise
            raise YouTubeMcpError(info.category, info.message, info.recovery) from None
        return response if isinstance(response, dict) else {}

    def _write(self, request: Any) -> WriteResult:
        """Exactly one write request; the outcome is returned, never raised or retried."""
        try:
            response = request.execute(num_retries=0)
        except YouTubeMcpError as error:
            # Raised only when access could not be refreshed: the write was refused or
            # never sent, so nothing was applied.
            return WriteResult(status=WriteStatus.FAILED, error=error.info)
        except Exception as error:
            if _is_http_error(error):
                status = http_status(error)
                if status is not None and status >= 500:
                    # The server may have applied the change before failing.
                    return WriteResult(status=WriteStatus.UNCERTAIN)
                info = map_http_error(status, http_error_reason(error))
                return WriteResult(status=WriteStatus.FAILED, error=info)
            if isinstance(error, _transport_errors()):
                return WriteResult(status=WriteStatus.UNCERTAIN)
            raise
        remote_id = response.get("id") if isinstance(response, dict) else None
        if not isinstance(remote_id, str) or not remote_id:
            return WriteResult(status=WriteStatus.UNCERTAIN)
        return WriteResult(status=WriteStatus.SUCCEEDED, remote_id=remote_id)

    def _lookup[T](
        self,
        requested: Sequence[str],
        make_request: Callable[[Any, list[str]], Any],
        convert: Callable[[dict[str, Any]], T | None],
        source: Source,
        usable: Callable[[T], bool] = lambda item: True,
    ) -> Collected[T]:
        unique = list(dict.fromkeys(requested))
        service = self._services.public()
        found: dict[str, T] = {}
        for start in range(0, len(unique), PAGE_SIZE):
            batch = unique[start : start + PAGE_SIZE]
            response = self._execute(make_request(service, batch))
            for raw in response.get("items") or []:
                item = convert(raw)
                if item is not None and usable(item):
                    found[item.id] = item
        items = [found[item_id] for item_id in unique if item_id in found]
        missing = tuple(item_id for item_id in unique if item_id not in found)
        return self._collected(items, source, unavailable_ids=missing)

    def _search(self, query: str, max_results: int, kind: str, id_field: str) -> Collected[str]:
        check_text(query, "search query")
        check_limit(max_results, MAX_CANDIDATE_VIDEOS)
        service = self._services.public()
        items, truncated = self._paged(
            lambda token, size: service.search().list(
                part="id", q=query, type=kind, maxResults=size, pageToken=token
            ),
            max_results,
            lambda raw: (raw.get("id") or {}).get(id_field) or None,
        )
        return self._collected(list(dict.fromkeys(items)), Source.SEARCH, truncated=truncated)

    def _paged[T](
        self,
        make_request: Callable[[str | None, int], Any],
        max_results: int,
        convert: Callable[[dict[str, Any]], T | None],
    ) -> tuple[list[T], bool]:
        """Read at most ceil(max_results / PAGE_SIZE) pages; report partial coverage.

        Sparse/malformed pages and repeated tokens must not exceed a workflow's
        preflight request budget. Never refill beyond this fixed page bound.
        """
        items: list[T] = []
        token: str | None = None
        seen_tokens: set[str] = set()
        for _ in range((max_results + PAGE_SIZE - 1) // PAGE_SIZE):
            size = min(PAGE_SIZE, max_results - len(items))
            response = self._execute(make_request(token, size))
            items.extend(_converted(response.get("items") or [], convert))
            token = response.get("nextPageToken") or None
            if len(items) >= max_results:
                return items[:max_results], len(items) > max_results or token is not None
            if token is None:
                return items, False
            if token in seen_tokens:
                return items, True
            seen_tokens.add(token)
        return items, True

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
                missing_fields=count_missing(items),
                collected_at=self._clock(),
            ),
        )


def _converted[T](raws: Iterable[dict[str, Any]], convert: Callable[[Any], T | None]) -> list[T]:
    return [item for item in (convert(raw) for raw in raws) if item is not None]


def _check_reservation(reservation: object, account: AccountContext) -> None:
    if not isinstance(reservation, QuotaReservation):
        raise invalid("A quota reservation is required for every write.")
    if reservation.account_id != account.account_id:
        raise invalid("The quota reservation belongs to another account.")


def _check_access(account: object) -> None:
    """Access step, from the account state alone. No request and no credential use."""
    if not isinstance(account, AccountContext):
        raise YouTubeMcpError(
            ErrorCategory.AUTHORISATION_REQUIRED,
            "An account context is required for personal data.",
            "Authorise access and supply the active account.",
        )
    if account.access_state in (AccessState.EXPIRED, AccessState.REVOKED):
        raise YouTubeMcpError(
            ErrorCategory.EXPIRED_ACCESS,
            "Access to personal data has expired or was revoked.",
            "Authorise access again.",
        )
    if account.access_state != AccessState.AUTHORISED:
        raise YouTubeMcpError(
            ErrorCategory.AUTHORISATION_REQUIRED,
            "Access to personal data is not authorised.",
            "Authorise access or use public seed/topic discovery.",
        )
