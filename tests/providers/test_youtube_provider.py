"""Real provider against scripted Google API services. No network, no credentials."""

import json
from datetime import UTC, datetime

import httplib2
import pytest
from googleapiclient.errors import HttpError

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.auth import Access
from youtube_mcp.infrastructure.quota import YOUTUBE_UNIT_COSTS, QuotaLedger
from youtube_mcp.models import (
    AccessState,
    AccountContext,
    Availability,
    LiveStatus,
    Source,
    WriteStatus,
)
from youtube_mcp.providers.base import YouTubeProvider
from youtube_mcp.providers.youtube import (
    YouTubeApiProvider,
    map_http_error,
    parse_duration,
)

NOW = datetime(2026, 11, 29, 12, tzinfo=UTC)
ALICE = AccountContext(account_id="alice", access_state=AccessState.AUTHORISED)


class _Request:
    def __init__(self, service, resource, method, kwargs):
        self.service, self.resource, self.method, self.kwargs = service, resource, method, kwargs

    def execute(self, num_retries=0):
        self.service.executed.append((self.resource, self.method, self.kwargs, num_retries))
        outcome = self.service.handler(self.resource, self.method, self.kwargs)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class _Resource:
    def __init__(self, service, name):
        self._service, self._name = service, name

    def __getattr__(self, method):
        return lambda **kwargs: _Request(self._service, self._name, method, kwargs)


class ScriptedService:
    """Mimics ``service.<resource>().<method>(**kw).execute()``."""

    def __init__(self, handler):
        self.handler = handler
        self.executed = []

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda: _Resource(self, name)


class Services:
    def __init__(self, handler):
        self.service = ScriptedService(handler)
        self.personal_calls = []

    def public(self):
        return self.service

    def personal(self, account, access):
        self.personal_calls.append((account.account_id, access))
        return self.service


def http_error(status, reason=None):
    body = {"error": {"code": status, "errors": [{"reason": reason}] if reason else []}}
    return HttpError(httplib2.Response({"status": status}), json.dumps(body).encode())


def raw_video(video_id, **snippet):
    return {
        "id": video_id,
        "snippet": {
            "title": f"Title {video_id}",
            "description": "About it",
            "channelId": "ch-1",
            "channelTitle": "Channel One",
            "tags": ["a", "b"],
            "categoryId": "27",
            "defaultAudioLanguage": "en",
            "liveBroadcastContent": "none",
            **snippet,
        },
        "contentDetails": {"duration": "PT1H2M3S"},
        "status": {"uploadStatus": "processed"},
    }


def provider_for(handler):
    services = Services(handler)
    return YouTubeApiProvider(services, clock=lambda: NOW), services


def test_is_a_complete_provider():
    provider, _ = provider_for(lambda *a: {})
    assert isinstance(provider, YouTubeProvider)


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        ("PT1H2M3S", 3723),
        ("PT45S", 45),
        ("P1DT1S", 86401),
        ("P1W", 604800),
        ("PT0S", None),
        ("P0D", None),
        ("", None),
        ("bogus", None),
        (None, None),
    ],
)
def test_parse_duration(text, seconds):
    assert parse_duration(text) == seconds


def test_get_videos_converts_metadata_and_keeps_request_order():
    def handler(resource, method, kwargs):
        assert (resource, method) == ("videos", "list")
        ids = kwargs["id"].split(",")
        return {"items": [raw_video(i) for i in reversed(ids) if i != "gone"]}

    provider, services = provider_for(handler)
    result = provider.get_videos(["v2", "v1", "gone", "v1"])

    assert [v.id for v in result.items] == ["v2", "v1"]
    assert result.unavailable_ids == ("gone",)
    video = result.items[0]
    assert video.duration_seconds == 3723
    assert video.declared_audio_language == "en"
    assert video.tags == ("a", "b")
    assert video.live_status == LiveStatus.NOT_LIVE
    assert video.availability == Availability.AVAILABLE
    assert result.coverage.source_counts == {Source.VIDEO_LOOKUP: 2}
    assert result.coverage.collected_at == NOW
    assert len(services.service.executed) == 1
    assert services.service.executed[0][3] == 0  # never retried by the client library


def test_missing_values_stay_missing():
    raw = raw_video("v1", description="", defaultAudioLanguage=None)
    del raw["snippet"]["tags"]
    raw["contentDetails"] = {"duration": "P0D"}
    provider, _ = provider_for(lambda *a: {"items": [raw]})

    video = provider.get_videos(["v1"]).items[0]
    assert (video.description, video.tags, video.duration_seconds) == (None, None, None)
    assert video.declared_audio_language is None
    missing = provider.get_videos(["v1"]).coverage.missing_fields
    assert missing["video_duration_seconds"] == 1 and missing["video_tags"] == 1


def test_rejected_uploads_are_reported_unavailable():
    raw = raw_video("v1")
    raw["status"]["uploadStatus"] = "rejected"
    provider, _ = provider_for(lambda *a: {"items": [raw]})
    result = provider.get_videos(["v1"])
    assert result.items == () and result.unavailable_ids == ("v1",)


def test_lookups_are_batched_in_fifties():
    provider, services = provider_for(lambda r, m, kw: {"items": []})
    provider.get_videos([f"v{i}" for i in range(120)])
    sizes = [len(kw["id"].split(",")) for _, _, kw, _ in services.service.executed]
    assert sizes == [50, 50, 20]


def test_invalid_input_makes_no_request():
    provider, services = provider_for(lambda *a: pytest.fail("no request expected"))
    for call in (
        lambda: provider.get_videos([]),
        lambda: provider.get_videos("v1"),
        lambda: provider.search_video_ids(" ", 5),
        lambda: provider.search_video_ids("ok", 101),
        lambda: provider.get_channel_by_handle("nohandle"),
        lambda: provider.list_liked_videos(ALICE, 0),
    ):
        with pytest.raises(YouTubeMcpError) as excinfo:
            call()
        assert excinfo.value.info.category == ErrorCategory.INVALID_INPUT
    assert services.service.executed == [] and services.personal_calls == []


def test_search_follows_pages_and_reports_truncation():
    pages = {
        None: {"items": [{"id": {"videoId": f"a{i}"}} for i in range(50)], "nextPageToken": "p2"},
        "p2": {"items": [{"id": {"videoId": f"b{i}"}} for i in range(50)], "nextPageToken": "p3"},
    }
    provider, services = provider_for(lambda r, m, kw: pages[kw["pageToken"]])

    result = provider.search_video_ids("rust", 70)

    assert len(result.items) == 70
    assert result.coverage.truncated_sources == frozenset({Source.SEARCH})
    assert [kw["maxResults"] for _, _, kw, _ in services.service.executed] == [50, 20]
    assert services.service.executed[0][2]["type"] == "video"


def test_last_page_is_not_truncated():
    provider, _ = provider_for(lambda *a: {"items": [{"id": {"channelId": "c1"}}]})
    result = provider.search_channel_ids("rust", 10)
    assert result.items == ("c1",) and result.coverage.truncated_sources == frozenset()


@pytest.mark.parametrize("limit,expected_pages", [(1, 1), (50, 1), (51, 2), (100, 2)])
def test_sparse_search_pages_cannot_exceed_reserved_bound(limit, expected_pages):
    provider, services = provider_for(
        lambda *args: {
            "items": [{"id": {}}],
            "nextPageToken": "repeated-token",
        }
    )
    result = provider.search_video_ids("python", limit)
    assert len(services.service.executed) == expected_pages
    assert result.items == ()
    assert Source.SEARCH in result.coverage.truncated_sources


def test_repeated_personal_page_token_stops_and_reports_partial_coverage():
    provider, services = provider_for(
        lambda *args: {
            "items": [],
            "nextPageToken": "same",
        }
    )
    result = provider.list_playlists(ALICE, 500)
    assert len(services.service.executed) == 2
    assert Source.PLAYLISTS in result.coverage.truncated_sources


def test_video_id_lookup_does_not_use_unsupported_max_results_parameter():
    def handler(resource, method, kwargs):
        assert "maxResults" not in kwargs
        return {"items": []}

    provider, _ = provider_for(handler)
    provider.get_videos(["fATEvid0001"])


def test_discovery_real_provider_100_candidates_fits_five_request_plan():
    from youtube_mcp.discovery.videos import VideoDiscoveryService
    from youtube_mcp.infrastructure.quota import SEARCH_CALL_COSTS

    seed = "fATEvid0001"
    ids = [f"fATE{i:07d}" for i in range(100)]

    def handler(resource, method, kwargs):
        if resource == "videos":
            return {"items": [raw_video(i, title="Python loops") for i in kwargs["id"].split(",")]}
        assert resource == "search"
        assert kwargs["q"] == "Python loops"
        if kwargs["pageToken"] is None:
            return {"items": [{"id": {"videoId": i}} for i in ids[:50]], "nextPageToken": "p2"}
        return {"items": [{"id": {"videoId": i}} for i in ids[50:]]}

    provider, services = provider_for(handler)
    ledger = QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=3)
    searches = QuotaLedger(SEARCH_CALL_COSTS, budget_units=2)
    result = VideoDiscoveryService(provider, ledger, searches).find_similar_videos(seed)
    assert result.candidate_count == 100 and result.result_count == 20
    assert len(services.service.executed) == 5
    assert ledger.status().spent_units == 3 and searches.status().spent_units == 2
    assert not services.personal_calls


def test_channels_and_handles():
    raw = {
        "id": "ch-1",
        "snippet": {"title": "One", "description": "Desc"},
        "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}},
    }
    provider, services = provider_for(lambda r, m, kw: {"items": [raw]})
    assert provider.get_channels(["ch-1"]).items[0].uploads_playlist_id == "UU1"
    assert provider.get_channel_by_handle("@one").id == "ch-1"
    assert services.service.executed[-1][2]["forHandle"] == "@one"

    provider, _ = provider_for(lambda *a: {"items": []})
    with pytest.raises(YouTubeMcpError) as excinfo:
        provider.get_channel_by_handle("@missing")
    assert excinfo.value.info.category == ErrorCategory.UNAVAILABLE_ITEM


def test_channel_discovery_uses_real_provider_contract_offline():
    from youtube_mcp.discovery.channels import ChannelDiscoveryService
    from youtube_mcp.infrastructure.quota import SEARCH_CALL_COSTS

    seed, candidate = "UC" + "A" * 22, "UC" + "B" * 22

    def raw_channel(channel_id):
        return {
            "id": channel_id,
            "snippet": {"title": "Fixture", "description": "python"},
            "contentDetails": {"relatedPlaylists": {"uploads": "uploads-" + channel_id}},
        }

    def handler(resource, method, kwargs):
        if resource == "channels":
            ids = [seed] if "forHandle" in kwargs else kwargs["id"].split(",")
            return {"items": [raw_channel(i) for i in ids]}
        if resource == "search":
            assert kwargs["type"] == "channel"
            return {"items": [{"id": {"channelId": seed}}, {"id": {"channelId": candidate}}]}
        if resource == "playlistItems":
            video = "fATEvid0001" if kwargs["playlistId"].endswith(seed) else "fATEvid0002"
            return {"items": [{"contentDetails": {"videoId": video}}]}
        assert resource == "videos"
        video = kwargs["id"]
        return {
            "items": [
                raw_video(
                    video,
                    title="python",
                    description="",
                    tags=[],
                    channelId=seed if video == "fATEvid0001" else candidate,
                )
            ]
        }

    provider, services = provider_for(handler)
    ledger = QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=9)
    searches = QuotaLedger(SEARCH_CALL_COSTS, budget_units=1)
    result = ChannelDiscoveryService(provider, ledger, searches).find_similar_channels(
        "@fixture",
        max_candidates=2,
        sample_size=1,
    )
    assert [item.channel.id for item in result.items] == [candidate]
    assert result.sampled_video_count == 2
    assert len(services.service.executed) == 8
    assert ledger.status().spent_units == 7 and searches.status().spent_units == 1
    assert not services.personal_calls


def test_uploads_playlist_not_found_is_unavailable():
    provider, _ = provider_for(lambda *a: http_error(404, "playlistNotFound"))
    with pytest.raises(YouTubeMcpError) as excinfo:
        provider.list_upload_video_ids("UU1", 10)
    assert excinfo.value.info.category == ErrorCategory.UNAVAILABLE_ITEM


@pytest.mark.parametrize(
    ("status", "reason", "category"),
    [
        (403, "quotaExceeded", ErrorCategory.QUOTA_EXCEEDED),
        (403, "rateLimitExceeded", ErrorCategory.RATE_LIMITED),
        (429, None, ErrorCategory.RATE_LIMITED),
        (403, "insufficientPermissions", ErrorCategory.INSUFFICIENT_SCOPE),
        (401, "youtubeSignupRequired", ErrorCategory.CHANNEL_REQUIRED),
        (403, "channelNotFound", ErrorCategory.CHANNEL_REQUIRED),
        (404, "channelNotFound", ErrorCategory.UNAVAILABLE_ITEM),
        (401, "authError", ErrorCategory.EXPIRED_ACCESS),
        (403, "forbidden", ErrorCategory.AUTHORISATION_REQUIRED),
        (403, "accessNotConfigured", ErrorCategory.AUTHORISATION_REQUIRED),
        (400, "invalidValue", ErrorCategory.INVALID_INPUT),
        (503, "backendError", ErrorCategory.RATE_LIMITED),
    ],
)
def test_http_errors_map_to_stable_categories(status, reason, category):
    assert map_http_error(status, reason).category == category
    provider, _ = provider_for(lambda *a: http_error(status, reason))
    with pytest.raises(YouTubeMcpError) as excinfo:
        provider.get_videos(["v1"])
    assert excinfo.value.info.category == category


def test_disabled_api_names_the_project_fix_not_the_item():
    info = map_http_error(403, "accessNotConfigured")
    assert "not enabled for the YouTube Data API" in info.message
    assert "Enable YouTube Data API v3" in info.recovery


def test_read_timeout_is_a_retryable_condition():
    provider, _ = provider_for(lambda *a: TimeoutError("timed out"))
    with pytest.raises(YouTubeMcpError) as excinfo:
        provider.search_video_ids("rust", 5)
    assert excinfo.value.info.category == ErrorCategory.RATE_LIMITED


# Personal reads


@pytest.mark.parametrize(
    ("state", "category"),
    [
        (AccessState.AUTHORISATION_REQUIRED, ErrorCategory.AUTHORISATION_REQUIRED),
        (AccessState.DENIED, ErrorCategory.AUTHORISATION_REQUIRED),
        (AccessState.EXPIRED, ErrorCategory.EXPIRED_ACCESS),
        (AccessState.REVOKED, ErrorCategory.EXPIRED_ACCESS),
    ],
)
def test_unauthorised_personal_reads_make_no_request(state, category):
    provider, services = provider_for(lambda *a: pytest.fail("no request expected"))
    account = AccountContext(account_id="alice", access_state=state)
    for call in (
        lambda: provider.list_liked_videos(account, 5),
        lambda: provider.list_subscribed_channel_ids(account, 5),
        lambda: provider.list_playlists(account, 5),
        lambda: provider.list_playlist_items(account, "PL1", 5),
        lambda: provider.get_own_channel(account),
    ):
        with pytest.raises(YouTubeMcpError) as excinfo:
            call()
        assert excinfo.value.info.category == category
    assert services.personal_calls == [] and services.service.executed == []


def test_personal_reads_use_read_access_and_convert():
    def handler(resource, method, kwargs):
        if resource == "videos":
            assert kwargs["myRating"] == "like"
            return {"items": [raw_video("v1")]}
        if resource == "subscriptions":
            assert kwargs["mine"] is True
            return {"items": [{"snippet": {"resourceId": {"channelId": "ch-9"}}}]}
        if resource == "playlists":
            return {
                "items": [
                    {"id": "PL1", "snippet": {"title": "Mix", "description": "x\n\n[marker]"}},
                    {"id": "PL2", "snippet": {"title": "No description field"}},
                ]
            }
        return {
            "items": [
                {
                    "snippet": {"publishedAt": "2026-11-01T10:00:00Z"},
                    "contentDetails": {"videoId": "v1"},
                },
                {"snippet": {}, "contentDetails": {"videoId": "v2"}},
            ]
        }

    provider, services = provider_for(handler)
    assert provider.list_liked_videos(ALICE, 5).items[0].id == "v1"
    assert provider.list_subscribed_channel_ids(ALICE, 5).items == ("ch-9",)
    playlists = provider.list_playlists(ALICE, 5)
    assert playlists.items[0].description == "x\n\n[marker]"
    assert playlists.items[1].description is None
    assert playlists.coverage.missing_fields == {"playlist_description": 1}
    items = provider.list_playlist_items(ALICE, "PL1", 5)
    assert items.items[0].added_at == datetime(2026, 11, 1, 10, tzinfo=UTC)
    assert items.items[1].added_at is None
    assert {access for _, access in services.personal_calls} == {Access.READ}


def test_own_channel_uses_mine_and_read_access():
    raw = {
        "id": "UC-own",
        "snippet": {"title": "Mine", "description": "My channel"},
        "contentDetails": {"relatedPlaylists": {"uploads": "UU-own"}},
    }
    provider, services = provider_for(lambda r, m, kw: {"items": [raw]})

    assert provider.get_own_channel(ALICE).id == "UC-own"
    resource, method, kwargs, _ = services.service.executed[-1]
    assert (resource, method, kwargs["mine"]) == ("channels", "list", True)
    assert services.personal_calls == [("alice", Access.READ)]


def test_account_without_a_channel_is_channel_required():
    # YouTube answers channels.list mine=true with no items when the account has no channel.
    provider, _ = provider_for(lambda *a: {"pageInfo": {"totalResults": 0}, "items": []})
    with pytest.raises(YouTubeMcpError) as excinfo:
        provider.get_own_channel(ALICE)
    assert excinfo.value.info.category == ErrorCategory.CHANNEL_REQUIRED


def test_personal_read_scope_error():
    provider, _ = provider_for(lambda *a: http_error(403, "insufficientPermissions"))
    with pytest.raises(YouTubeMcpError) as excinfo:
        provider.list_playlists(ALICE, 5)
    assert excinfo.value.info.category == ErrorCategory.INSUFFICIENT_SCOPE


# Writes


def ledger():
    return QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=1000)


def test_create_playlist_sends_exact_description_and_charges_once():
    sent = []

    def handler(resource, method, kwargs):
        sent.append(kwargs)
        return {"id": "PLnew"}

    provider, services = provider_for(handler)
    book = ledger()
    with book.reserve(ALICE, {"create_playlist": 1}) as reservation:
        result = provider.create_playlist(
            ALICE, "Focus", "Notes\n\n[fATE-proposal:p:v1]", "private", reservation=reservation
        )
    assert result.status == WriteStatus.SUCCEEDED and result.remote_id == "PLnew"
    assert sent[0]["body"]["snippet"]["description"] == "Notes\n\n[fATE-proposal:p:v1]"
    assert sent[0]["body"]["status"]["privacyStatus"] == "private"
    assert book.status().spent_units == 50
    assert services.personal_calls == [("alice", Access.WRITE)]


def test_insert_item_body():
    sent = []
    provider, _ = provider_for(lambda r, m, kw: sent.append(kw) or {"id": "item-1"})
    with ledger().reserve(ALICE, {"insert_playlist_item": 1}) as reservation:
        result = provider.insert_playlist_item(ALICE, "PL1", "v1", 0, reservation=reservation)
    assert result.remote_id == "item-1"
    assert sent[0]["body"]["snippet"] == {
        "playlistId": "PL1",
        "position": 0,
        "resourceId": {"kind": "youtube#video", "videoId": "v1"},
    }


@pytest.mark.parametrize(
    ("outcome", "status"),
    [
        (http_error(403, "playlistItemsNotAccessible"), WriteStatus.FAILED),
        (http_error(404, "videoNotFound"), WriteStatus.FAILED),
        (http_error(500, "backendError"), WriteStatus.UNCERTAIN),
        (TimeoutError("timed out"), WriteStatus.UNCERTAIN),
        (ConnectionResetError("reset"), WriteStatus.UNCERTAIN),
        ({}, WriteStatus.UNCERTAIN),  # an answer without an ID settles nothing
    ],
)
def test_write_outcomes_are_returned_not_raised_and_never_retried(outcome, status):
    provider, services = provider_for(lambda *a: outcome)
    book = ledger()
    with book.reserve(ALICE, {"insert_playlist_item": 2}) as reservation:
        result = provider.insert_playlist_item(ALICE, "PL1", "v1", 0, reservation=reservation)
        assert reservation.remaining == {"insert_playlist_item": 1}
    assert result.status == status
    assert len(services.service.executed) == 1


def test_write_checks_run_before_charge_and_request():
    provider, services = provider_for(lambda *a: pytest.fail("no request expected"))
    book = ledger()
    bob = AccountContext(account_id="bob", access_state=AccessState.AUTHORISED)
    expired = AccountContext(account_id="alice", access_state=AccessState.EXPIRED)
    with book.reserve(ALICE, {"create_playlist": 1}) as reservation:
        cases = [
            (
                lambda: provider.create_playlist(
                    expired, "T", "", "private", reservation=reservation
                ),
                ErrorCategory.EXPIRED_ACCESS,
            ),
            (
                lambda: provider.create_playlist(
                    ALICE, " ", "", "private", reservation=reservation
                ),
                ErrorCategory.INVALID_INPUT,
            ),
            (
                lambda: provider.create_playlist(ALICE, "T", "", "secret", reservation=reservation),
                ErrorCategory.INVALID_INPUT,
            ),
            (
                lambda: provider.create_playlist(bob, "T", "", "private", reservation=reservation),
                ErrorCategory.INVALID_INPUT,
            ),
            (
                lambda: provider.create_playlist(ALICE, "T", "", "private", reservation=None),
                ErrorCategory.INVALID_INPUT,
            ),
        ]
        for call, category in cases:
            with pytest.raises(YouTubeMcpError) as excinfo:
                call()
            assert excinfo.value.info.category == category
        assert reservation.charged_units == 0
    assert services.service.executed == [] and services.personal_calls == []


def test_unplanned_write_is_refused_without_a_request():
    provider, services = provider_for(lambda *a: {"id": "PL"})
    with ledger().reserve(ALICE, {"insert_playlist_item": 1}) as reservation:
        with pytest.raises(YouTubeMcpError) as excinfo:
            provider.create_playlist(ALICE, "T", "", "private", reservation=reservation)
    assert excinfo.value.info.category == ErrorCategory.QUOTA_EXCEEDED
    assert services.service.executed == []


class RevokedCredentials:
    """Looks valid locally, but Google refuses its refresh token (D-08)."""

    token = "stale"
    valid = False

    def before_request(self, request, method, url, headers):
        from google.auth.exceptions import RefreshError

        raise RefreshError("invalid_grant: Token has been expired or revoked.")


class RecordingAuth:
    def __init__(self):
        self.failures = []

    def refresh_failure(self, account_id, error):
        self.failures.append((account_id, str(error)))
        return YouTubeMcpError(ErrorCategory.EXPIRED_ACCESS, "revoked", "Authorise again.")


def test_refresh_refused_mid_request_becomes_expired_access():
    from youtube_mcp.providers.youtube import refresh_guarded_http

    auth = RecordingAuth()
    http = refresh_guarded_http(RevokedCredentials(), object(), auth, "alice")
    with pytest.raises(YouTubeMcpError) as excinfo:
        http.request("https://www.googleapis.com/youtube/v3/videos")
    assert excinfo.value.info.category == ErrorCategory.EXPIRED_ACCESS
    assert auth.failures and auth.failures[0][0] == "alice"


def test_refresh_refused_before_a_write_is_a_failed_write():
    def refuse(*args):
        raise YouTubeMcpError(ErrorCategory.EXPIRED_ACCESS, "revoked", "Authorise again.")

    provider, _ = provider_for(refuse)
    result = provider._write(type("Request", (), {"execute": lambda self, **k: refuse()})())
    assert result.status == WriteStatus.FAILED
    assert result.error.category == ErrorCategory.EXPIRED_ACCESS
