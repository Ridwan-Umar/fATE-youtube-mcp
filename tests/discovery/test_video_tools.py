import json
from unittest.mock import Mock

import anyio
import pytest
from mcp import Client

from youtube_mcp.discovery.tools import register_video_tools
from youtube_mcp.server import create_server

from .test_video_workflows import SEED, service_for


def call(service, name, arguments):
    async def run():
        server = create_server(resources=[lambda s: register_video_tools(s, service)])
        async with Client(server) as client:
            return await client.call_tool(name, arguments)

    return anyio.run(run)


def test_mcp_lists_read_only_tools_and_returns_structured_summary(discovery_videos):
    service = service_for(discovery_videos.values())

    async def run():
        server = create_server(resources=[lambda s: register_video_tools(s, service)])
        async with Client(server) as client:
            tools = (await client.list_tools()).tools
            assert {t.name for t in tools} == {"get_video_summary", "find_similar_videos"}
            assert all(t.annotations.read_only_hint for t in tools)
            result = await client.call_tool("get_video_summary", {"reference": SEED})
            assert not result.is_error
            assert result.structured_content["video"]["id"] == SEED
            assert json.loads(result.content[0].text) == result.structured_content

    anyio.run(run)


def test_mcp_similar_videos_exercises_provider_and_real_scorer(discovery_videos):
    service = service_for(discovery_videos.values(), ["fATEvid0003", "fATEvid0002", SEED])
    result = call(service, "find_similar_videos", {"reference": f"https://youtu.be/{SEED}"})
    assert not result.is_error
    body = result.structured_content
    assert body["status"] == "ranked"
    assert [item["video"]["id"] for item in body["items"]] == ["fATEvid0002", "fATEvid0003"]
    assert body["result_count"] == 2
    assert all(not c.personal_data_accessed for c in service.provider.calls)


@pytest.mark.parametrize(
    "arguments,category",
    [
        ({"reference": "bad"}, "invalid_input"),
        ({"reference": SEED, "limit": 21}, "invalid_input"),
        ({"reference": SEED}, "unavailable_item"),
    ],
)
def test_mcp_errors_preserve_category_and_recovery(arguments, category):
    result = call(service_for([]), "find_similar_videos", arguments)
    assert result.is_error
    body = json.loads(result.content[0].text)
    assert body["error"]["category"] == category
    assert body["error"]["recovery"]
    assert body == result.structured_content


@pytest.mark.parametrize("value", [True, 1.5, "2"])
def test_mcp_does_not_coerce_bad_limit_types(value):
    service = service_for([])
    result = call(service, "find_similar_videos", {"reference": SEED, "limit": value})
    assert result.is_error
    assert service.provider.calls == ()


def test_mcp_quota_failure_makes_zero_calls():
    service = service_for([], search_budget=0)
    result = call(service, "find_similar_videos", {"reference": SEED})
    assert result.is_error
    assert result.structured_content["error"]["category"] == "quota_exceeded"
    assert service.provider.calls == ()


def test_entrypoint_registers_tools_with_runtime_ledgers(monkeypatch, discovery_videos):
    from youtube_mcp import runtime, server

    service = service_for(discovery_videos.values())
    state = Mock(
        provider=service.provider,
        ledger=service.ledger,
        search_ledger=service.search_ledger,
        proposals=Mock(),
        active_account=lambda: None,
        auth=Mock(),
        settings=Mock(playlist_writes_enabled=False),
    )
    monkeypatch.setattr(runtime, "build_runtime", lambda settings: state)
    real_create = server.create_server

    def create(provider, registrars=(), resources=()):
        instance = real_create(provider, registrars)

        def run(transport):
            assert transport == "stdio"

            async def check():
                async with Client(instance) as client:
                    assert {t.name for t in (await client.list_tools()).tools} == {
                        "get_video_summary",
                        "find_similar_videos",
                        "find_similar_channels",
                        "recommend_videos",
                        "analyse_engagement",
                        "propose_playlist",
                        "revise_playlist_proposal",
                        "cancel_playlist_proposal",
                        "get_playlist_creation_status",
                        "reconcile_playlist_creation",
                    }
                    result = await client.call_tool("get_video_summary", {"reference": SEED})
                    assert not result.is_error

            anyio.run(check)

        instance.run = run
        return instance

    monkeypatch.setattr(server, "create_server", create)
    server.main()
    assert service.ledger.status().spent_units == 1
    state.close.assert_called_once()
