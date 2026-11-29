"""Local fixture loaders; these do not implement or replace the shared fake provider."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from youtube_mcp.discovery.channels import ChannelDiscoveryService
from youtube_mcp.infrastructure.quota import SEARCH_CALL_COSTS, YOUTUBE_UNIT_COSTS, QuotaLedger
from youtube_mcp.models import Channel, Video
from youtube_mcp.providers.fake import FakePublicData, FakeReadProvider


@pytest.fixture
def discovery_catalog():
    path = Path(__file__).resolve().parents[1] / "fixtures" / "discovery" / "catalog.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def discovery_videos(discovery_catalog):
    return {record["id"]: Video.model_validate(record) for record in discovery_catalog["videos"]}


@pytest.fixture
def discovery_channels(discovery_catalog):
    return {
        record["id"]: Channel.model_validate(record) for record in discovery_catalog["channels"]
    }


@pytest.fixture
def channel_catalog():
    path = Path(__file__).resolve().parents[1] / "fixtures/discovery/channels.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def channel_factory(channel_catalog):
    def build(*, data=None, budget=1000, search_budget=100, **kwargs):
        provider = FakeReadProvider(
            collected_at=datetime(2026, 11, 29, 12, tzinfo=UTC),
            public=FakePublicData.model_validate(data or channel_catalog["public"]),
        )
        return ChannelDiscoveryService(
            provider,
            QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=budget),
            QuotaLedger(SEARCH_CALL_COSTS, budget_units=search_budget),
            **kwargs,
        )

    return build
