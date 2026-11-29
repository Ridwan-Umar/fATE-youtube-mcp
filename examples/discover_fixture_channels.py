"""Offline channel discovery through MCP. All fixture IDs are synthetic."""

import json
from datetime import UTC, datetime
from pathlib import Path

import anyio
from mcp import Client

from youtube_mcp.discovery.channels import ChannelDiscoveryService
from youtube_mcp.discovery.tools import register_channel_tools
from youtube_mcp.infrastructure.quota import SEARCH_CALL_COSTS, YOUTUBE_UNIT_COSTS, QuotaLedger
from youtube_mcp.providers.fake import FakePublicData, FakeReadProvider
from youtube_mcp.server import create_server


async def main() -> None:
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/discovery/channels.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    provider = FakeReadProvider(
        collected_at=datetime(2026, 11, 29, 12, tzinfo=UTC),
        public=FakePublicData.model_validate(data["public"]),
    )
    service = ChannelDiscoveryService(
        provider, QuotaLedger(YOUTUBE_UNIT_COSTS), QuotaLedger(SEARCH_CALL_COSTS, budget_units=100)
    )
    server = create_server(resources=[lambda s: register_channel_tools(s, service)])
    async with Client(server) as client:
        result = await client.call_tool("find_similar_channels", {"reference": "@fixture-seed"})
        assert not result.is_error, result.content
        body = result.structured_content
        assert [item["channel"]["id"] for item in body["items"]] == [
            "UCBBBBBBBBBBBBBBBBBBBBBB",
            "UCCCCCCCCCCCCCCCCCCCCCCC",
        ]
        print(
            body["status"],
            body["result_count"],
            "results from",
            body["candidate_count"],
            "channels",
        )
        print(body["sampling_rule"])
        for item in body["items"]:
            print(item["channel"]["name"], item["score"], item["reason"])
    assert all(not c.personal_data_accessed for c in provider.calls)


if __name__ == "__main__":
    anyio.run(main)
