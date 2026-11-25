"""The fake provider with real modules: the metadata scorer and the MCP server."""

import anyio
from mcp import Client

from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.discovery.text import video_to_document
from youtube_mcp.models import Source
from youtube_mcp.server import create_server


def test_fake_reads_feed_the_real_scorer(provider):
    (seed,) = provider.get_videos(["fATEvid0001"]).items
    found = provider.search_video_ids("python", 20)
    candidates = provider.get_videos([*found.items, "fATEvid0006", "fATEvid0010"])
    documents = [video_to_document(video) for video in candidates.items]

    scores = TfidfMetadataScorer().score(video_to_document(seed).text, documents)

    # Search returned 0003 first; the equal-score tie is ordered by ID instead.
    assert found.items[0] == "fATEvid0003"
    assert [score.item_id for score in scores] == [
        "fATEvid0002",
        "fATEvid0003",
        "fATEvid0004",
        "fATEvid0006",
    ]
    assert scores[0].score == scores[1].score > 0
    assert scores[2].score == 0
    assert scores[3].score is None
    assert candidates.unavailable_ids == ("fATEvid0010",)
    assert candidates.coverage.source_counts == {Source.VIDEO_LOOKUP: 4}
    assert [call.method for call in provider.calls] == [
        "get_videos",
        "search_video_ids",
        "get_videos",
    ]


def test_fake_reads_work_through_an_mcp_tool(provider):
    def register_test_adapter(server, reader):
        """Temporary adapter used only to exercise the fake through MCP."""

        @server.tool()
        def lookup_title(video_id: str) -> str:
            return reader.get_videos([video_id]).items[0].title

    async def check():
        async with Client(create_server(provider, [register_test_adapter])) as client:
            result = await client.call_tool("lookup_title", {"video_id": "fATEvid0001"})
            assert not result.is_error
            assert result.content[0].text == "Python lists and loops"

    anyio.run(check)
    assert [call.method for call in provider.calls] == ["get_videos"]
