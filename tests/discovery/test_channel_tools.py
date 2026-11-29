import json

import anyio
import pytest
from mcp import Client

from youtube_mcp.discovery.tools import register_channel_tools
from youtube_mcp.server import create_server


def call(service, arguments):
    async def run():
        server = create_server(resources=[lambda s: register_channel_tools(s, service)])
        async with Client(server) as client:
            tools = (await client.list_tools()).tools
            assert [t.name for t in tools] == ["find_similar_channels"]
            assert tools[0].annotations.read_only_hint
            return await client.call_tool("find_similar_channels", arguments)

    return anyio.run(run)


def test_channel_tool_returns_explained_rankings(channel_factory):
    result = call(channel_factory(), {"reference": "https://youtube.com/@fixture-seed"})
    assert not result.is_error
    body = result.structured_content
    assert json.loads(result.content[0].text) == body
    assert [i["channel"]["id"] for i in body["items"]] == [
        "UCBBBBBBBBBBBBBBBBBBBBBB",
        "UCCCCCCCCCCCCCCCCCCCCCCC",
    ]
    assert body["result_count"] == 2 and body["sampling_rule"]


@pytest.mark.parametrize(
    "arguments,category",
    [
        ({"reference": "https://youtube.com/c/legacy"}, "invalid_input"),
        ({"reference": "@missing"}, "unavailable_item"),
        ({"reference": "@fixture-seed", "sample_size": 5}, "invalid_input"),
    ],
)
def test_channel_tool_has_structured_defined_errors(channel_factory, arguments, category):
    result = call(channel_factory(), arguments)
    assert result.is_error
    assert result.structured_content["error"]["category"] == category
    assert result.structured_content["error"]["recovery"]


def test_channel_tool_quota_refusal_never_resolves_handle(channel_factory):
    service = channel_factory(search_budget=0)
    result = call(service, {"reference": "@fixture-seed"})
    assert result.is_error and result.structured_content["error"]["category"] == "quota_exceeded"
    assert service.provider.calls == ()


@pytest.mark.parametrize("value", [True, "3", 2.5])
def test_channel_tool_rejects_type_coercion(channel_factory, value):
    service = channel_factory()
    result = call(service, {"reference": "@fixture-seed", "sample_size": value})
    assert result.is_error
    assert service.provider.calls == ()
