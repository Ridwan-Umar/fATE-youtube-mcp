"""Local fixture loaders; these do not implement or replace the shared fake provider."""

import json
from pathlib import Path

import pytest

from youtube_mcp.models import Channel, Video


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
