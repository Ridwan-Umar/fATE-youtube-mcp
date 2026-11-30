"""AT-03/04 through the MCP SDK with isolated, manually countable source histories."""

import json
from unittest.mock import Mock

import anyio
import pytest
from mcp import Client

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.quota import SEARCH_CALL_COSTS, YOUTUBE_UNIT_COSTS, QuotaLedger
from youtube_mcp.models import (
    AccessState,
    AccountContext,
    Channel,
    PlaylistItem,
    PlaylistRef,
    Video,
)
from youtube_mcp.personalisation.tools import register_personal_tools
from youtube_mcp.providers.fake import FakeAccount, FakeListing, FakePublicData, FakeReadProvider
from youtube_mcp.server import create_server

JAN, FEB, MAR = (f"2026-{month:02d}-01T00:00:00Z" for month in (1, 2, 3))
PERIODS = {"earlier": {"start": JAN, "end": FEB}, "later": {"start": FEB, "end": MAR}}


def video(key, duration=None, channel="a", title="Python", category="28"):
    return Video(
        id=key,
        title=title,
        channel_id=channel,
        channel_name=channel.upper(),
        category_id=category,
        duration_seconds=duration,
    )


@pytest.fixture
def fixture():
    videos = [
        video("v1", 300),
        video("v2", 301),
        video("v3", 1200),
        video("v4", 1201, "b"),
        video("v5", 3600, "b"),
        video("v6", 3601, "c", category="10"),
        video("v7", category=None),
    ]
    # January v1 twice, February v1 and v2; v3 exactly on excluded March boundary.
    events = [
        ("v1", JAN),
        ("v1", JAN),
        ("v1", FEB),
        ("v2", "2026-02-01T05:30:00+05:30"),
        ("v3", MAR),
        ("v4", None),
        ("deleted", JAN),
    ]
    account_a = FakeAccount(
        account_id="A",
        likes=FakeListing(items=tuple(videos)),
        subscriptions=FakeListing(items=("a", "a")),
        playlists=FakeListing(items=(PlaylistRef(id="p", title="Saved"),)),
        playlist_items={
            "p": FakeListing(items=tuple(PlaylistItem(video_id=v, added_at=t) for v, t in events))
        },
    )
    account_b = FakeAccount(
        account_id="B",
        likes=FakeListing(items=(video("b1", 12, "B", "Bread"),)),
        subscriptions=FakeListing(),
        playlists=None,
    )
    empty = FakeAccount(
        account_id="empty",
        likes=FakeListing(),
        subscriptions=FakeListing(),
        playlists=FakeListing(),
    )
    provider = FakeReadProvider(
        collected_at="2026-04-01T00:00:00Z",
        accounts=[account_a, account_b, empty],
        public=FakePublicData(
            videos=(*videos, video("code"), video("bread", title="Bread recipes")),
            channels=(Channel(id="a", name="A"),),
            video_searches={
                key: FakeListing(items=("code", "bread", "v1", "v1"))
                for key in ("programming", "cooking", "my topic")
            },
        ),
    )
    return provider


def account(name, state=AccessState.AUTHORISED):
    return AccountContext(account_id=name, access_state=state)


def call(provider, name, args=None, *, active=None, preflight=None, budget=100, search_budget=10):
    units = QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=budget)
    search = QuotaLedger(SEARCH_CALL_COSTS, budget_units=search_budget)
    server = create_server(
        provider,
        registrars=[
            lambda s, p: register_personal_tools(
                s, p, active or (lambda: account("A")), preflight or (lambda a: None), units, search
            )
        ],
    )

    async def run():
        async with Client(server) as client:
            return await client.call_tool(name, args or {})

    result = anyio.run(run)
    assert units.status().open_reservations == search.status().open_reservations == 0
    return result


def test_hand_calculated_report(fixture):
    result = call(fixture, "analyse_engagement", {"periods": PERIODS})
    assert not result.is_error, result.content
    body = result.structured_content
    assert json.loads(result.content[0].text) == body
    assert body["coverage"]["source_counts"] == {"likes": 7, "playlists": 4, "subscriptions": 1}
    assert body["coverage"]["collected_at"].startswith("2026-04-01")
    assert body["collection_rows"] == 17
    assert body["status"] == "partial"
    assert body["coverage"]["truncated_sources"] == ["playlists"]
    assert body["coverage"]["missing_fields"]["unavailable_videos"] == 1
    assert body["unique_video_count"] == 7 and body["subscription_count"] == 1
    assert [(r["id"], r["unique_videos"]) for r in body["channels"]] == [
        ("a", 4),
        ("b", 2),
        ("c", 1),
    ]
    assert [(r["id"], r["unique_videos"]) for r in body["categories"]] == [("28", 5), ("10", 1)]
    assert body["unknown_category_count"] == body["unknown_duration_count"] == 1
    assert body["known_duration_count"] == 6 and body["median_duration_seconds"] == 1200.5
    assert body["duration_bins"] == {
        "0_to_5_minutes": 1,
        "over_5_to_20_minutes": 2,
        "over_20_to_60_minutes": 2,
        "over_60_minutes": 1,
    }
    comp = body["comparison"]
    assert comp["status"] == "compared"
    assert [
        comp[k]
        for k in (
            "dated_rows",
            "undated_rows",
            "earlier_unique_videos",
            "later_unique_videos",
            "change_in_unique_videos",
        )
    ] == [5, 1, 1, 2, 1]


@pytest.mark.parametrize(
    "earlier,later",
    [
        ({"start": JAN, "end": JAN}, PERIODS["later"]),
        ({"start": FEB, "end": JAN}, PERIODS["later"]),
        ({"start": JAN, "end": MAR}, PERIODS["later"]),
        ({"start": "2026-01-01T00:00:00", "end": FEB}, PERIODS["later"]),
        (PERIODS["later"], PERIODS["earlier"]),
    ],
)
def test_invalid_periods_make_no_calls(fixture, earlier, later):
    result = call(fixture, "analyse_engagement", {"periods": {"earlier": earlier, "later": later}})
    assert result.is_error and not fixture.calls


def test_empty_and_unavailable_history(fixture):
    for owner, status in (("empty", "no_data"), ("B", "partial")):
        body = call(
            fixture,
            "analyse_engagement",
            {"periods": PERIODS},
            active=lambda owner=owner: account(owner),
        ).structured_content
        assert body["status"] == status
        assert body["comparison"]["status"] == "insufficient_history"
        assert body["comparison"]["change_in_unique_videos"] is None
        assert body["median_duration_seconds"] == (None if owner == "empty" else 12)
        if owner == "empty":
            assert body["guidance"] and body["unique_video_count"] == 0
        else:
            assert body["coverage"]["unavailable_sources"] == ["playlists"]


@pytest.mark.parametrize(
    "owner,label,expected", [("A", "programming", "code"), ("B", "cooking", "bread")]
)
def test_auto_topic_is_broad_and_account_scoped(fixture, owner, label, expected):
    body = call(fixture, "recommend_videos", active=lambda: account(owner)).structured_content
    assert body["topic"] == label and body["topic_origin"] == "profile_vocabulary"
    assert body["status"] == "ranked"
    assert body["recommendations"]["items"][0]["video"]["id"] == expected
    assert body["recommendations"]["items"][0]["reason"]
    assert [c.arguments[0] for c in fixture.calls if c.method == "search_video_ids"] == [label]
    assert {c.account_id for c in fixture.calls if c.personal_data_accessed} == {owner}


def test_explicit_topic_wins(fixture):
    body = call(fixture, "recommend_videos", {"topic": " my topic ", "limit": 1}).structured_content
    assert (body["topic"], body["topic_origin"]) == ("my topic", "explicit")
    assert len(body["recommendations"]["items"]) == 1


def test_cold_start_skips_public_search(fixture):
    body = call(fixture, "recommend_videos", active=lambda: account("empty")).structured_content
    assert body["status"] == "empty_profile" and "seed" in body["recommendations"]["guidance"]
    assert not any(c.method == "search_video_ids" for c in fixture.calls)


@pytest.mark.parametrize("name", ["recommend_videos", "analyse_engagement"])
@pytest.mark.parametrize(
    "state",
    [
        None,
        AccessState.EXPIRED,
        AccessState.DENIED,
        AccessState.REVOKED,
        AccessState.AUTHORISATION_REQUIRED,
    ],
)
def test_no_account_or_consent_zero_reads(fixture, name, state):
    preflight = Mock()
    result = call(
        fixture, name, active=lambda: account("A", state) if state else None, preflight=preflight
    )
    assert result.is_error and not fixture.calls
    preflight.assert_not_called()


@pytest.mark.parametrize(
    "name,budget,search", [("analyse_engagement", 23, 10), ("recommend_videos", 100, 1)]
)
def test_refused_plan_before_any_provider_call(fixture, name, budget, search):
    result = call(fixture, name, budget=budget, search_budget=search)
    assert result.structured_content["error"]["category"] == "quota_exceeded"
    assert not fixture.calls


def test_scope_rechecked_before_cached_reads(fixture):
    check = Mock(
        side_effect=YouTubeMcpError(
            ErrorCategory.INSUFFICIENT_SCOPE, "Scope missing.", "Grant read access."
        )
    )
    result = call(fixture, "analyse_engagement", preflight=check)
    assert result.structured_content["error"]["category"] == "insufficient_scope"
    check.assert_called_once_with(account("A"))
    assert not fixture.calls


def test_account_switch_with_shared_private_cache(fixture, tmp_path):
    from youtube_mcp.infrastructure.cache import MetadataCache
    from youtube_mcp.providers.cached import CachedProvider

    cache = MetadataCache(tmp_path / "metadata.sqlite3", retention_seconds=300)
    try:
        cached = CachedProvider(fixture, cache)
        owners = iter(["A", "B", "A"])
        medians = [
            call(
                cached, "analyse_engagement", active=lambda: account(next(owners))
            ).structured_content["median_duration_seconds"]
            for _ in range(3)
        ]
        assert medians == [1200.5, 12, 1200.5]
        assert [c.account_id for c in fixture.calls if c.method == "list_liked_videos"] == [
            "A",
            "B",
        ]
    finally:
        cache.close()


def test_scripted_real_provider_uses_playlist_addition_not_publication():
    from tests.providers.test_youtube_provider import provider_for, raw_video

    def handler(resource, method, params):
        assert method == "list"
        if resource == "videos":
            return {"items": [raw_video("v", publishedAt=MAR)]}
        if resource == "playlists":
            return {"items": [{"id": "p", "snippet": {"title": "Saved"}}]}
        if resource == "playlistItems":
            return {
                "items": [
                    {
                        "contentDetails": {"videoId": "v", "videoPublishedAt": MAR},
                        "snippet": {"publishedAt": date},
                    }
                    for date in (JAN, FEB)
                ]
            }
        assert resource == "subscriptions"
        return {"items": []}

    provider, services = provider_for(handler)
    result = call(provider, "analyse_engagement", {"periods": PERIODS})
    assert not result.is_error, result.content
    body = result.structured_content
    assert body["unique_video_count"] == 1
    assert body["comparison"]["change_in_unique_videos"] == 0
    assert {a for a, _ in services.personal_calls} == {"A"}


@pytest.mark.parametrize(
    "title,label", [("obscure private phrase", None), ("private phrase piano bread", "cooking")]
)
def test_automatic_topic_ties_and_no_match(title, label):
    provider = FakeReadProvider(
        collected_at=MAR,
        public=FakePublicData(),
        accounts=[
            FakeAccount(
                account_id="A",
                likes=FakeListing(items=(video("v", title=title),)),
                subscriptions=FakeListing(),
                playlists=FakeListing(),
            )
        ],
    )
    result = call(provider, "recommend_videos")
    assert not result.is_error
    body = result.structured_content
    assert body["topic"] == label
    searches = [c.arguments[0] for c in provider.calls if c.method == "search_video_ids"]
    assert searches == ([label] if label else [])
    if not label:
        assert body["status"] == "topic_required" and body["recommendations"]["guidance"]


def test_tool_caps_source_rows_and_discloses_truncation():
    provider = FakeReadProvider(
        collected_at=MAR,
        public=FakePublicData(),
        accounts=[
            FakeAccount(
                account_id="A",
                likes=FakeListing(items=tuple(video(str(i)) for i in range(51))),
                subscriptions=FakeListing(),
                playlists=FakeListing(
                    items=tuple(PlaylistRef(id=str(i), title="p") for i in range(11))
                ),
                playlist_items={str(i): FakeListing() for i in range(11)},
            )
        ],
    )
    body = call(provider, "analyse_engagement").structured_content
    assert body["unique_video_count"] == 50 and body["collection_rows"] == 60
    assert set(body["coverage"]["truncated_sources"]) == {"likes", "playlists"}
    assert len([c for c in provider.calls if c.method == "list_playlist_items"]) == 10


def test_legacy_snapshot_without_row_counter(personal_accounts):
    from youtube_mcp.personalisation.engagement import analyse_snapshot

    owner, snapshot = personal_accounts[0]
    report = analyse_snapshot(owner, snapshot)
    assert report.unique_video_count == 2
    assert report.collection_rows is None
    assert report.median_duration_seconds is None
    assert report.unknown_duration_count == 2
