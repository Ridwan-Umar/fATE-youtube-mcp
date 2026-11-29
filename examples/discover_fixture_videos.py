"""Offline MCP summary and similar-video calls. Synthetic IDs; never call YouTube."""

import json
from datetime import UTC, datetime
from pathlib import Path

import anyio
from mcp import Client

from youtube_mcp.discovery.tools import register_video_tools
from youtube_mcp.discovery.videos import VideoDiscoveryService
from youtube_mcp.infrastructure.quota import SEARCH_CALL_COSTS, YOUTUBE_UNIT_COSTS, QuotaLedger
from youtube_mcp.models import Video
from youtube_mcp.providers.fake import FakeListing, FakePublicData, FakeReadProvider
from youtube_mcp.server import create_server


async def main() -> None:
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/discovery/catalog.json"
    catalog = json.loads(path.read_text(encoding="utf-8"))
    provider = FakeReadProvider(
        collected_at=datetime(2026, 11, 29, 12, tzinfo=UTC),
        public=FakePublicData(
            videos=tuple(Video.model_validate(v) for v in catalog["videos"]),
            video_searches={
                "Python lists and loops": FakeListing(
                    items=(
                        "fATEvid0001",
                        "fATEvid0004",
                        "fATEvid0003",
                        "fATEvid0002",
                        "fATEvid0002",
                    )
                )
            },
        ),
    )
    service = VideoDiscoveryService(
        provider,
        QuotaLedger(YOUTUBE_UNIT_COSTS),
        QuotaLedger(SEARCH_CALL_COSTS, budget_units=100),
    )
    server = create_server(resources=[lambda s: register_video_tools(s, service)])
    async with Client(server) as client:
        for name in ("get_video_summary", "find_similar_videos"):
            result = await client.call_tool(name, {"reference": catalog["seed_video_id"]})
            assert not result.is_error, result.content
            body = result.structured_content
            if name == "find_similar_videos":
                assert [v["video"]["id"] for v in body["items"]] == ["fATEvid0002", "fATEvid0003"]
                print(name, body["status"], body["result_count"], "results")
            else:
                print(name, body["metadata_summary"])
    assert all(not call.personal_data_accessed for call in provider.calls)


if __name__ == "__main__":
    anyio.run(main)
