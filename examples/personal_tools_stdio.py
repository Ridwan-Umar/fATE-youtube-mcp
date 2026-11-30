"""Start a synthetic personal-tools server, exercise both tools over stdio, then stop it."""

import sys
from pathlib import Path

import anyio
from mcp import Client
from mcp.client.stdio import StdioServerParameters

from youtube_mcp.infrastructure.quota import SEARCH_CALL_COSTS, YOUTUBE_UNIT_COSTS, QuotaLedger
from youtube_mcp.models import AccessState, AccountContext, PlaylistItem, PlaylistRef, Video
from youtube_mcp.personalisation.tools import register_personal_tools
from youtube_mcp.providers.fake import FakeAccount, FakeListing, FakePublicData, FakeReadProvider
from youtube_mcp.server import create_server

JAN, FEB, MAR = (f"2026-{month:02d}-01T00:00:00Z" for month in (1, 2, 3))


def fixture_server():
    account = AccountContext(account_id="synthetic", access_state=AccessState.AUTHORISED)
    saved = Video(
        id="saved",
        title="Python loops",
        channel_id="code",
        channel_name="Code",
        duration_seconds=300,
    )
    candidate = saved.model_copy(update={"id": "candidate", "title": "Python practice"})
    provider = FakeReadProvider(
        collected_at=MAR,
        public=FakePublicData(
            videos=(saved, candidate),
            video_searches={"programming": FakeListing(items=("saved", "candidate"))},
        ),
        accounts=[
            FakeAccount(
                account_id=account.account_id,
                likes=FakeListing(items=(saved,)),
                subscriptions=FakeListing(),
                playlists=FakeListing(items=(PlaylistRef(id="p", title="Demo"),)),
                playlist_items={
                    "p": FakeListing(
                        items=tuple(PlaylistItem(video_id="saved", added_at=t) for t in (JAN, FEB))
                    )
                },
            )
        ],
    )
    return create_server(
        provider,
        registrars=[
            lambda server, p: register_personal_tools(
                server,
                p,
                lambda: account,
                lambda _: None,
                QuotaLedger(YOUTUBE_UNIT_COSTS),
                QuotaLedger(SEARCH_CALL_COSTS, budget_units=2),
            )
        ],
    )


async def demo():
    command = StdioServerParameters(
        command=sys.executable, args=[str(Path(__file__).resolve()), "--stdio"]
    )
    async with Client(command) as client:
        rec = await client.call_tool("recommend_videos", {})
        assert not rec.is_error, rec.content
        first = rec.structured_content["recommendations"]["items"][0]
        assert first["video"]["id"] == "candidate"
        print("First recommendation:", first["video"]["title"], "|", first["reason"])
        report = await client.call_tool(
            "analyse_engagement",
            {
                "periods": {
                    "earlier": {"start": JAN, "end": FEB},
                    "later": {"start": FEB, "end": MAR},
                }
            },
        )
        assert not report.is_error, report.content
        data = report.structured_content
        assert data["unique_video_count"] == 1 and data["median_duration_seconds"] == 300
        assert data["comparison"]["change_in_unique_videos"] == 0
        print("One unique saved video; median 300 seconds; January to February change 0.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--stdio"]:
        fixture_server().run("stdio")
    else:
        anyio.run(demo)
