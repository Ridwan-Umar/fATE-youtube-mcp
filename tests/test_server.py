import json
import os
import subprocess
import sys
from unittest.mock import create_autospec

import anyio
import pytest
from mcp import Client

from youtube_mcp.models import Channel
from youtube_mcp.providers.base import YouTubeProvider
from youtube_mcp.server import create_server


def register_test_adapter(server, provider):
    """Temporary adapter used only to exercise registration."""

    @server.tool()
    def lookup_handle(handle: str) -> str:
        return provider.get_channel_by_handle(handle).id


def test_server_starts_without_feature_tools():
    async def check():
        async with Client(create_server()) as client:
            assert (await client.list_tools()).tools == []

    anyio.run(check)


def test_registered_adapter_uses_the_supplied_provider():
    provider = create_autospec(YouTubeProvider, instance=True)
    provider.get_channel_by_handle.return_value = Channel(id="ch-1", name="Fixture")

    async def check():
        async with Client(create_server(provider, [register_test_adapter])) as client:
            result = await client.call_tool("lookup_handle", {"handle": "@fixture"})
            assert not result.is_error
            assert result.content[0].text == "ch-1"

    anyio.run(check)
    provider.get_channel_by_handle.assert_called_once_with("@fixture")


def test_adapters_require_a_provider():
    with pytest.raises(ValueError, match="without a provider"):
        create_server(registrars=[register_test_adapter])


def test_standard_output_carries_protocol_messages_only(tmp_path):
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "0"},
        },
    }
    process = subprocess.Popen(
        [sys.executable, "-m", "youtube_mcp.server"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        # Keep the runtime's stores out of the real per-user data directory.
        env={**os.environ, "YOUTUBE_MCP_DATA_DIR": str(tmp_path / "data")},
    )
    try:
        stdout, stderr = process.communicate(json.dumps(request) + "\n", timeout=30)
    finally:
        process.kill()

    assert process.returncode == 0, stderr
    messages = [json.loads(line) for line in stdout.splitlines()]
    assert len(messages) == 1
    assert messages[0]["id"] == 1
    assert messages[0]["result"]["serverInfo"]["name"] == "youtube-mcp"
