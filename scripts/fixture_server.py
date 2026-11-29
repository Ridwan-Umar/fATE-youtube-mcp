"""Offline MCP server over stdio: the real adapters and resources on a fake provider.

    uv run --locked python scripts/fixture_server.py

Used by ``local-check`` to call a read-only tool through a real stdio process without
credentials or network. Data comes from ``tests/fixtures/discovery/catalog.json``; every
ID is synthetic. Results from this server are fixture evidence, not live YouTube evidence.
"""

import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from youtube_mcp.discovery.tools import register_video_tools
from youtube_mcp.discovery.videos import VideoDiscoveryService
from youtube_mcp.infrastructure.quota import SEARCH_CALL_COSTS, YOUTUBE_UNIT_COSTS, QuotaLedger
from youtube_mcp.models import Video
from youtube_mcp.providers.fake import FakePublicData, FakeReadProvider
from youtube_mcp.resources import register_core_resources
from youtube_mcp.server import create_server

CATALOG = Path(__file__).resolve().parents[1] / "tests/fixtures/discovery/catalog.json"


def build():
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    provider = FakeReadProvider(
        collected_at=datetime(2026, 11, 29, 12, tzinfo=UTC),
        public=FakePublicData(videos=tuple(Video.model_validate(v) for v in catalog["videos"])),
    )
    ledger = QuotaLedger(YOUTUBE_UNIT_COSTS)  # in memory: nothing persists
    search_ledger = QuotaLedger(SEARCH_CALL_COSTS, budget_units=100)
    service = VideoDiscoveryService(provider, ledger, search_ledger)
    return create_server(
        provider,
        registrars=[lambda server, _provider: register_video_tools(server, service)],
        resources=[
            lambda server: register_core_resources(
                server, ledger=ledger, search_ledger=search_ledger
            )
        ],
    )


def main() -> None:
    logging.basicConfig(stream=sys.stderr, level=logging.INFO)
    logging.getLogger(__name__).info("Fixture server: synthetic data, no network.")
    build().run("stdio")


if __name__ == "__main__":
    main()
