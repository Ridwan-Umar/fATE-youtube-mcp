from concurrent.futures import ThreadPoolExecutor

import pytest

from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import (
    AccessState,
    AccountContext,
    Channel,
    PlaylistItem,
    PlaylistRef,
    Source,
)
from youtube_mcp.personalisation.collection import collect_sources
from youtube_mcp.personalisation.profiles import build_profile
from youtube_mcp.personalisation.recommendations import recommend_videos
from youtube_mcp.providers.fake import FakeAccount, FakeListing, FakePublicData, FakeReadProvider


@pytest.fixture
def collection_provider(personal_accounts):
    accounts, videos, channels = [], {}, {}
    for account, snapshot in personal_accounts:
        videos.update({v.id: v for v in (*snapshot.likes, *snapshot.playlists)})
        channels.update({c.id: c for c in snapshot.subscriptions})
        playlist = account.account_id + "-playlist"
        accounts.append(
            FakeAccount(
                account_id=account.account_id,
                likes=FakeListing(items=snapshot.likes),
                subscriptions=FakeListing(items=tuple(c.id for c in snapshot.subscriptions)),
                playlists=None
                if Source.PLAYLISTS in snapshot.unavailable_sources
                else FakeListing(items=(PlaylistRef(id=playlist, title="Saved"),)),
                playlist_items={
                    playlist: FakeListing(
                        items=tuple(PlaylistItem(video_id=v.id) for v in snapshot.playlists)
                        + (PlaylistItem(video_id="missing"),),
                        truncated=True,
                    )
                },
            )
        )
    return FakeReadProvider(
        collected_at="2026-11-26T10:00:00Z",
        accounts=accounts,
        public=FakePublicData(videos=tuple(videos.values()), channels=tuple(channels.values())),
    )


def test_real_collection_to_ranking_two_accounts(
    collection_provider, personal_accounts, candidate_videos
):
    def run(pair):
        account, _ = pair
        snapshot = collect_sources(account, collection_provider, collection_provider)
        result = recommend_videos(account, snapshot, candidate_videos, TfidfMetadataScorer())
        return snapshot, result

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run, personal_accounts))
    a, b = results
    assert a[0].collection_item_count == 6
    assert a[0].unavailable_video_ids == {"missing"}
    assert a[0].truncated_sources == {Source.PLAYLISTS}
    assert b[0].unavailable_sources == {Source.PLAYLISTS}
    assert [i.video.id for i in a[1].items] == ["candidate-code"]
    assert [i.video.id for i in b[1].items] == ["candidate-bread"]
    profile = build_profile(personal_accounts[0][0], a[0])
    assert profile.unique_video_count == 2
    assert "a-liked" in profile.source_video_ids


@pytest.mark.parametrize("state", [s for s in AccessState if s != AccessState.AUTHORISED])
def test_no_reads_without_consent(collection_provider, personal_accounts, state):
    account = personal_accounts[0][0].model_copy(update={"access_state": state})
    with pytest.raises(YouTubeMcpError):
        collect_sources(account, collection_provider, collection_provider)
    assert collection_provider.calls == ()
    assert all(not c.request_made for c in collection_provider.calls)


@pytest.mark.parametrize(
    "method",
    [
        "list_liked_videos",
        "list_subscribed_channel_ids",
        "get_channels",
        "list_playlists",
        "list_playlist_items",
        "get_videos",
    ],
)
@pytest.mark.parametrize(
    "category",
    [
        ErrorCategory.QUOTA_EXCEEDED,
        ErrorCategory.AUTHORISATION_REQUIRED,
        ErrorCategory.EXPIRED_ACCESS,
        ErrorCategory.INSUFFICIENT_SCOPE,
        ErrorCategory.RATE_LIMITED,
        ErrorCategory.INVALID_INPUT,
    ],
)
def test_fatal_failures_stop_immediately(collection_provider, personal_accounts, method, category):
    collection_provider.inject_failure(method, category)
    with pytest.raises(YouTubeMcpError) as exc:
        collect_sources(personal_accounts[0][0], collection_provider, collection_provider)
    assert exc.value.info.category == category
    assert collection_provider.calls[-1].method == method


@pytest.mark.parametrize(
    "method,source",
    [
        ("list_liked_videos", Source.LIKES),
        ("list_subscribed_channel_ids", Source.SUBSCRIPTIONS),
        ("get_channels", Source.SUBSCRIPTIONS),
        ("list_playlists", Source.PLAYLISTS),
        ("list_playlist_items", Source.PLAYLISTS),
    ],
)
def test_unavailable_sources_and_next_valid_request(
    collection_provider, personal_accounts, method, source
):
    collection_provider.inject_failure(method, ErrorCategory.UNAVAILABLE_ITEM)
    result = collect_sources(personal_accounts[0][0], collection_provider, collection_provider)
    assert source in result.unavailable_sources
    assert source not in result.truncated_sources
    recovered = collect_sources(personal_accounts[0][0], collection_provider, collection_provider)
    assert source not in recovered.unavailable_sources


@pytest.mark.parametrize("like_count", [498, 499, 500, 501])
def test_shared_budget_and_no_zero_requests(personal_accounts, like_count):
    account, snapshot = personal_accounts[0]
    provider = FakeReadProvider(
        collected_at=snapshot.collected_at,
        accounts=[
            FakeAccount(
                account_id=account.account_id,
                likes=FakeListing(items=snapshot.likes * like_count),
                subscriptions=FakeListing(items=("channel",)),
                playlists=FakeListing(items=(PlaylistRef(id="p", title="Saved"),)),
                playlist_items={"p": FakeListing(items=(PlaylistItem(video_id="v"),))},
            )
        ],
        public=FakePublicData(channels=(Channel(id="channel", name="Code"),)),
    )
    result = collect_sources(account, provider, provider)
    assert result.collection_item_count == 500
    assert Source.PLAYLISTS in result.truncated_sources
    assert not any(c.method == "list_playlist_items" for c in provider.calls)
    for call in provider.calls:
        if call.method.startswith("list_"):
            assert call.arguments[-1] >= 1
    if like_count >= 500:
        assert len(provider.calls) == 1
        assert Source.SUBSCRIPTIONS in result.truncated_sources


def test_partial_playlists_and_missing_channels(personal_accounts):
    account, snapshot = personal_accounts[0]
    provider = FakeReadProvider(
        collected_at=snapshot.collected_at,
        accounts=[
            FakeAccount(
                account_id=account.account_id,
                likes=FakeListing(),
                subscriptions=FakeListing(items=("missing-channel",)),
                playlists=FakeListing(
                    items=(PlaylistRef(id="bad", title="Bad"), PlaylistRef(id="good", title="Good"))
                ),
                playlist_items={"good": FakeListing(items=(PlaylistItem(video_id="lost"),))},
            )
        ],
    )
    result = collect_sources(account, provider, provider)
    assert result.unavailable_playlist_ids == {"bad"}
    assert result.unavailable_channel_ids == {"missing-channel"}
    assert result.unavailable_video_ids == {"lost"}
    assert result.fetched_video_ids == {"lost"}
    assert result.truncated_sources == {Source.SUBSCRIPTIONS, Source.PLAYLISTS}
    assert not result.unavailable_sources
    assert build_profile(account, result).coverage.missing_fields["unavailable_channels"] == 1


def test_metadata_failure_retains_exclusions(collection_provider, personal_accounts):
    collection_provider.inject_failure("get_videos", ErrorCategory.UNAVAILABLE_ITEM)
    account = personal_accounts[0][0]
    result = collect_sources(account, collection_provider, collection_provider)
    assert {"a-liked", "a-saved", "missing"} <= result.unavailable_video_ids
    assert "a-saved" in build_profile(account, result).source_video_ids
    assert Source.PLAYLISTS in result.truncated_sources


def test_unknown_account_never_accesses_other_data(collection_provider):
    account = AccountContext(account_id="other", access_state=AccessState.AUTHORISED)
    with pytest.raises(YouTubeMcpError):
        collect_sources(account, collection_provider, collection_provider)
    assert all(not c.request_made for c in collection_provider.calls)


def test_successfully_empty_sources(personal_accounts):
    account, snapshot = personal_accounts[0]
    provider = FakeReadProvider(
        collected_at=snapshot.collected_at,
        accounts=[
            FakeAccount(
                account_id=account.account_id,
                likes=FakeListing(),
                subscriptions=FakeListing(),
                playlists=FakeListing(),
            )
        ],
    )
    result = collect_sources(account, provider, provider)
    assert not result.unavailable_sources and not result.truncated_sources
    assert result.collection_item_count == 0
    assert build_profile(account, result).guidance
