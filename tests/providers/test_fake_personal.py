from datetime import UTC, datetime

import pytest

from youtube_mcp.config import MAX_PERSONAL_SOURCE_ITEMS
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import AccessState, AccountContext, PlaylistItem, Source
from youtube_mcp.providers.base import PersonalReader, PlaylistWriter, PublicReader
from youtube_mcp.providers.fake import (
    PERSONAL_METHODS,
    CallOutcome,
    FakeAccount,
    FakeListing,
    FakeReadProvider,
)

NOW = datetime(2026, 11, 25, 12, tzinfo=UTC)
A_PLAYLIST = "synthetic-account-a-playlist"
B_PLAYLIST = "synthetic-account-b-playlist"

each_personal_method = pytest.mark.parametrize("method", sorted(PERSONAL_METHODS))
# Personal listings take a limit; get_own_channel does not.
each_personal_listing = pytest.mark.parametrize(
    "method", sorted(PERSONAL_METHODS - {"get_own_channel"})
)


def read_personal(provider, method, account, max_results=50):
    if method == "get_own_channel":
        return provider.get_own_channel(account)
    if method == "list_playlist_items":
        return provider.list_playlist_items(account, A_PLAYLIST, max_results)
    return getattr(provider, method)(account, max_results)


def raised_category(call):
    with pytest.raises(YouTubeMcpError) as caught:
        call()
    return caught.value.info.category


def test_fake_offers_reads_but_no_writes(provider):
    assert isinstance(provider, PublicReader)
    assert isinstance(provider, PersonalReader)
    assert not isinstance(provider, PlaylistWriter)
    assert not any(hasattr(provider, name) for name in PlaylistWriter.__abstractmethods__)


def test_all_personal_sources_are_returned_for_the_account(provider, account_a):
    likes = provider.list_liked_videos(account_a, 50)
    subscriptions = provider.list_subscribed_channel_ids(account_a, 50)
    playlists = provider.list_playlists(account_a, 50)
    items = provider.list_playlist_items(account_a, playlists.items[0].id, 50)

    assert [video.id for video in likes.items] == ["a-liked"]
    assert likes.coverage.source_counts == {Source.LIKES: 1}
    assert likes.coverage.missing_fields["video_duration_seconds"] == 1
    assert subscriptions.items == ("a-channel",)
    assert subscriptions.coverage.source_counts == {Source.SUBSCRIPTIONS: 1}
    assert [playlist.id for playlist in playlists.items] == [A_PLAYLIST]
    assert [item.video_id for item in items.items] == ["a-liked", "a-saved", "a-deleted"]
    assert items.coverage.truncated_sources == {Source.PLAYLISTS}
    assert items.coverage.missing_fields == {"playlist_item_added_at": 3}
    assert all(call.personal_data_accessed for call in provider.calls)


def test_listed_ids_resolve_through_separate_public_reads(provider, account_a):
    items = provider.list_playlist_items(account_a, A_PLAYLIST, 50).items
    videos = provider.get_videos([item.video_id for item in items])
    channels = provider.get_channels(provider.list_subscribed_channel_ids(account_a, 50).items)

    assert [video.id for video in videos.items] == ["a-liked", "a-saved"]
    assert videos.unavailable_ids == ("a-deleted",)
    assert [channel.name for channel in channels.items] == ["Programming"]


def test_playlist_addition_time_is_preserved_and_missing_time_is_counted(account_a):
    dated = PlaylistItem(video_id="one", added_at=NOW)
    undated = PlaylistItem(video_id="two")
    account = FakeAccount(
        account_id=account_a.account_id,
        playlist_items={"p": FakeListing(items=(dated, undated))},
    )
    provider = FakeReadProvider(collected_at=NOW, accounts=[account])
    result = provider.list_playlist_items(account_a, "p", 5)

    assert [item.added_at for item in result.items] == [NOW, None]
    assert result.coverage.missing_fields == {"playlist_item_added_at": 1}


@each_personal_method
@pytest.mark.parametrize(
    ("state", "category"),
    [
        (AccessState.AUTHORISATION_REQUIRED, ErrorCategory.AUTHORISATION_REQUIRED),
        (AccessState.DENIED, ErrorCategory.AUTHORISATION_REQUIRED),
        (AccessState.REVOKED, ErrorCategory.AUTHORISATION_REQUIRED),
        (AccessState.EXPIRED, ErrorCategory.EXPIRED_ACCESS),
    ],
)
def test_unauthorised_access_makes_no_personal_request(provider, method, state, category):
    account = AccountContext(account_id="synthetic-account-a", access_state=state)

    assert raised_category(lambda: read_personal(provider, method, account)) == category

    (call,) = provider.calls
    assert (call.method, call.account_id) == (method, "synthetic-account-a")
    assert call.outcome == CallOutcome.ACCESS_DENIED
    assert call.error_category == category
    assert not call.request_made
    assert not call.personal_data_accessed


def test_every_non_authorised_state_is_covered_above():
    assert set(AccessState) == {
        AccessState.AUTHORISED,
        AccessState.AUTHORISATION_REQUIRED,
        AccessState.DENIED,
        AccessState.REVOKED,
        AccessState.EXPIRED,
    }


@each_personal_method
@pytest.mark.parametrize("account", [None, "synthetic-account-a"])
def test_missing_account_context_is_denied(provider, method, account):
    category = raised_category(lambda: read_personal(provider, method, account))

    assert category == ErrorCategory.AUTHORISATION_REQUIRED
    assert not provider.calls[-1].request_made


@each_personal_method
def test_unknown_account_is_denied_even_when_it_claims_authorisation(provider, method):
    account = AccountContext(account_id="unknown", access_state=AccessState.AUTHORISED)
    category = raised_category(lambda: read_personal(provider, method, account))

    assert category == ErrorCategory.AUTHORISATION_REQUIRED
    assert not provider.calls[-1].request_made


def test_access_is_checked_before_input(provider):
    account = AccountContext(account_id="synthetic-account-a", access_state=AccessState.DENIED)
    category = raised_category(lambda: provider.list_liked_videos(account, 0))

    assert category == ErrorCategory.AUTHORISATION_REQUIRED


def test_accounts_receive_only_their_own_records(provider, account_a, account_b):
    likes_a = provider.list_liked_videos(account_a, 50).items
    likes_b = provider.list_liked_videos(account_b, 50).items

    assert [video.id for video in likes_a] == ["a-liked"]
    assert [video.id for video in likes_b] == ["b-liked"]
    assert provider.list_subscribed_channel_ids(account_b, 50).items == ("b-channel",)


def test_another_accounts_playlist_looks_the_same_as_a_missing_one(provider, account_b):
    errors = []
    for playlist_id in (A_PLAYLIST, "never-existed"):
        with pytest.raises(YouTubeMcpError) as caught:
            provider.list_playlist_items(account_b, playlist_id, 50)
        errors.append(caught.value.info)

    assert errors[0] == errors[1]
    assert errors[0].category == ErrorCategory.UNAVAILABLE_ITEM
    assert not any(call.personal_data_accessed for call in provider.calls)


def test_private_records_are_not_public(provider, account_a):
    liked = provider.list_liked_videos(account_a, 1).items
    account = FakeAccount(account_id=account_a.account_id, likes=FakeListing(items=liked))
    private_only = FakeReadProvider(collected_at=NOW, accounts=[account])

    assert private_only.get_videos([liked[0].id]).unavailable_ids == (liked[0].id,)


def test_unavailable_playlist_source_is_not_reported_as_empty(provider, account_b):
    results = [
        provider.list_playlists(account_b, 50),
        provider.list_playlist_items(account_b, B_PLAYLIST, 50),
    ]

    for result in results:
        assert result.items == ()
        assert result.coverage.source_counts == {}
        assert result.coverage.unavailable_sources == {Source.PLAYLISTS}
    assert all(call.request_made for call in provider.calls)
    assert not any(call.personal_data_accessed for call in provider.calls)


@pytest.mark.parametrize(
    ("method", "source"),
    [
        ("list_liked_videos", Source.LIKES),
        ("list_subscribed_channel_ids", Source.SUBSCRIPTIONS),
        ("list_playlists", Source.PLAYLISTS),
    ],
)
def test_empty_source_differs_from_an_unconfigured_source(method, source, account_a):
    empty = FakeAccount(
        account_id=account_a.account_id,
        likes=FakeListing(),
        subscriptions=FakeListing(),
        playlists=FakeListing(),
    )
    provider = FakeReadProvider(collected_at=NOW, accounts=[empty])
    assert getattr(provider, method)(account_a, 5).coverage.source_counts == {source: 0}

    unconfigured = FakeAccount(account_id=account_a.account_id)
    provider = FakeReadProvider(collected_at=NOW, accounts=[unconfigured])
    assert getattr(provider, method)(account_a, 5).coverage.unavailable_sources == {source}


@each_personal_listing
@pytest.mark.parametrize("limit", [0, -1, MAX_PERSONAL_SOURCE_ITEMS + 1, True, 2.0, None])
def test_invalid_limit_is_rejected_before_a_request(provider, account_a, method, limit):
    category = raised_category(lambda: read_personal(provider, method, account_a, limit))

    assert category == ErrorCategory.INVALID_INPUT
    assert provider.calls[-1].outcome == CallOutcome.INVALID_INPUT
    assert not provider.calls[-1].request_made


@each_personal_listing
@pytest.mark.parametrize("limit", [1, MAX_PERSONAL_SOURCE_ITEMS])
def test_limit_boundaries_are_accepted(provider, account_a, method, limit):
    assert len(read_personal(provider, method, account_a, limit).items) >= 1


@pytest.mark.parametrize("playlist_id", ["", " ", None])
def test_blank_playlist_id_is_rejected(provider, account_a, playlist_id):
    category = raised_category(lambda: provider.list_playlist_items(account_a, playlist_id, 5))
    assert category == ErrorCategory.INVALID_INPUT


def test_caller_limit_bounds_the_items_and_reports_truncation(account_a):
    ids = tuple(f"channel-{number}" for number in range(MAX_PERSONAL_SOURCE_ITEMS + 1))
    account = FakeAccount(account_id=account_a.account_id, subscriptions=FakeListing(items=ids))
    provider = FakeReadProvider(collected_at=NOW, accounts=[account])
    result = provider.list_subscribed_channel_ids(account_a, MAX_PERSONAL_SOURCE_ITEMS)

    assert result.items == ids[:MAX_PERSONAL_SOURCE_ITEMS]
    assert result.coverage.source_counts == {Source.SUBSCRIPTIONS: MAX_PERSONAL_SOURCE_ITEMS}
    assert result.coverage.truncated_sources == {Source.SUBSCRIPTIONS}
    assert provider.calls[-1].arguments == (MAX_PERSONAL_SOURCE_ITEMS,)


def test_account_cannot_be_configured_twice():
    account = FakeAccount(account_id="a")
    with pytest.raises(ValueError, match="configured twice"):
        FakeReadProvider(collected_at=NOW, accounts=[account, account])


def test_own_channel_is_returned_for_an_account_with_a_channel(provider, account_a):
    channel = provider.get_own_channel(account_a)

    assert channel.id == "UC-fake-synthetic-account-a"
    (call,) = provider.calls
    assert call.outcome == CallOutcome.RETURNED
    assert call.request_made and call.personal_data_accessed


def test_account_without_a_channel_is_reported_as_channel_required(account_a):
    no_channel = FakeAccount(account_id="synthetic-account-a", has_channel=False)
    provider = FakeReadProvider(collected_at=NOW, accounts=[no_channel])

    category = raised_category(lambda: provider.get_own_channel(account_a))

    assert category == ErrorCategory.CHANNEL_REQUIRED
    (call,) = provider.calls
    assert call.request_made
    assert call.error_category == ErrorCategory.CHANNEL_REQUIRED
    assert not call.personal_data_accessed
