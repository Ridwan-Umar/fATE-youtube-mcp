"""CachedProvider over the fake: isolation, freshness and what is never cached."""

from datetime import UTC, datetime

import pytest

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.cache import MetadataCache
from youtube_mcp.models import AccessState, AccountContext, PlaylistRef, Video
from youtube_mcp.providers.cached import CachedProvider
from youtube_mcp.providers.fake import FakeAccount, FakeListing, FakeProvider, FakePublicData

COLLECTED = datetime(2026, 11, 29, 12, tzinfo=UTC)
ALICE = AccountContext(account_id="alice", access_state=AccessState.AUTHORISED)
BOB = AccountContext(account_id="bob", access_state=AccessState.AUTHORISED)


def video(video_id):
    return Video(id=video_id, title=video_id, channel_id="ch", channel_name="Ch")


@pytest.fixture
def setup(tmp_path):
    fake = FakeProvider(
        collected_at=COLLECTED,
        public=FakePublicData(videos=(video("v1"), video("v2"))),
        accounts=[
            FakeAccount(account_id="alice", likes=FakeListing[Video](items=(video("v1"),))),
            FakeAccount(
                account_id="bob",
                likes=FakeListing[Video](items=(video("v2"),)),
                playlists=FakeListing[PlaylistRef](items=(PlaylistRef(id="PL", title="t"),)),
            ),
        ],
    )
    now = [COLLECTED.timestamp() + 10]
    cache = MetadataCache(tmp_path / "c.sqlite3", retention_seconds=100, clock=lambda: now[0])
    yield CachedProvider(fake, cache), fake, now
    cache.close()


def methods(fake):
    return [call.method for call in fake.calls]


def test_public_lookups_are_cached_per_id(setup):
    provider, fake, _ = setup
    first = provider.get_videos(["v1", "missing"])
    second = provider.get_videos(["v1", "v2"])
    assert [v.id for v in first.items] == ["v1"] and first.unavailable_ids == ("missing",)
    assert [v.id for v in second.items] == ["v1", "v2"]
    # The second call asked the fake only for the uncached ID.
    assert fake.calls[-1].arguments == (("v2",),)
    assert provider.get_videos(["v1"]).coverage.collected_at <= COLLECTED.replace(second=10)
    assert methods(fake).count("get_videos") == 2


def test_cache_hits_expire(setup):
    provider, fake, now = setup
    provider.get_videos(["v1"])
    now[0] += 100
    provider.get_videos(["v1"])
    assert methods(fake).count("get_videos") == 2


def test_personal_listings_are_isolated(setup):
    provider, fake, _ = setup
    assert provider.list_liked_videos(ALICE, 5).items[0].id == "v1"
    assert provider.list_liked_videos(BOB, 5).items[0].id == "v2"
    assert provider.list_liked_videos(ALICE, 5).items[0].id == "v1"
    assert methods(fake).count("list_liked_videos") == 2


def test_cached_personal_data_is_not_returned_without_access(setup):
    provider, _, _ = setup
    provider.list_liked_videos(ALICE, 5)
    expired = AccountContext(account_id="alice", access_state=AccessState.EXPIRED)
    with pytest.raises(YouTubeMcpError) as excinfo:
        provider.list_liked_videos(expired, 5)
    assert excinfo.value.info.category == ErrorCategory.EXPIRED_ACCESS


def test_disconnect_purge_removes_cached_personal_data(setup):
    provider, fake, _ = setup
    provider.list_liked_videos(ALICE, 5)
    assert provider.cache.delete_account("alice")
    provider.list_liked_videos(ALICE, 5)
    assert methods(fake).count("list_liked_videos") == 2


def test_playlist_reads_are_never_cached(setup):
    provider, fake, _ = setup
    provider.list_playlists(BOB, 5)
    provider.list_playlists(BOB, 5)
    assert methods(fake).count("list_playlists") == 2
