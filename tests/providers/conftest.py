"""Build fake-provider scenarios from the existing synthetic catalogs."""

import json
from pathlib import Path

import pytest

from youtube_mcp.models import (
    AccessState,
    AccountContext,
    Channel,
    PlaylistItem,
    PlaylistRef,
    Video,
)
from youtube_mcp.providers.fake import (
    FakeAccount,
    FakeListing,
    FakePublicData,
    FakeReadProvider,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def build_account(record):
    """Place the fixture's flat list of saved videos in one playlist."""
    playlist_id = f"{record['account_id']}-playlist"
    playlists = items = None
    if "playlists" not in record["unavailable_sources"]:
        playlists = FakeListing(items=(PlaylistRef(id=playlist_id, title="Saved"),))
        saved = [video["id"] for video in record["playlists"]] + record["unavailable_video_ids"]
        items = FakeListing(
            items=tuple(PlaylistItem(video_id=video_id) for video_id in saved),
            truncated="playlists" in record["truncated_sources"],
        )
    return FakeAccount(
        account_id=record["account_id"],
        likes=FakeListing(items=tuple(Video.model_validate(v) for v in record["likes"])),
        subscriptions=FakeListing(items=tuple(c["id"] for c in record["subscriptions"])),
        playlists=playlists,
        playlist_items={playlist_id: items},
    )


@pytest.fixture
def catalog():
    return load("discovery/catalog.json")


@pytest.fixture
def provider(catalog):
    """Discovery catalog as public data, plus both synthetic accounts."""
    personal = load("personalisation/accounts.json")
    videos = {v["id"]: v for v in catalog["videos"]}
    channels = list(catalog["channels"])
    for account in personal["accounts"]:
        videos |= {v["id"]: v for v in account["likes"] + account["playlists"]}
        channels += account["subscriptions"]
    public = FakePublicData(
        videos=tuple(Video.model_validate(v) for v in videos.values()),
        channels=tuple(Channel.model_validate(c) for c in channels),
        unavailable_video_ids=frozenset({"a-deleted", "fATEvid0007"}),
        unavailable_channel_ids=frozenset({"UCBBBBBBBBBBBBBBBBBBBBBB"}),
        handles={
            "@python": "UCAAAAAAAAAAAAAAAAAAAAAA",
            "@gone": "UCBBBBBBBBBBBBBBBBBBBBBB",
        },
        video_searches={
            "python": FakeListing(items=("fATEvid0003", "fATEvid0002", "fATEvid0004")),
            "no matches": FakeListing(),
        },
        channel_searches={"python": FakeListing(items=("UCAAAAAAAAAAAAAAAAAAAAAA",))},
        uploads={"UUAAAAAAAAAAAAAAAAAAAAAA": FakeListing(items=("fATEvid0001",), truncated=True)},
    )
    return FakeReadProvider(
        collected_at=personal["collected_at"],
        public=public,
        accounts=[build_account(record) for record in personal["accounts"]],
    )


@pytest.fixture
def account_a():
    return AccountContext(account_id="synthetic-account-a", access_state=AccessState.AUTHORISED)


@pytest.fixture
def account_b():
    return AccountContext(account_id="synthetic-account-b", access_state=AccessState.AUTHORISED)
