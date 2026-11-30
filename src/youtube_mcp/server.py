"""MCP server entry point over standard input/output."""

import logging
import sys
from collections.abc import Callable, Iterable
from importlib.metadata import version

from mcp.server import MCPServer

from youtube_mcp.providers.base import YouTubeProvider

# Each feature's tools.py exposes one function of this type.
FeatureRegistrar = Callable[[MCPServer, YouTubeProvider], None]
# Resources need no provider; see resources.py.
ResourceRegistrar = Callable[[MCPServer], None]


def create_server(
    provider: YouTubeProvider | None = None,
    registrars: Iterable[FeatureRegistrar] = (),
    resources: Iterable[ResourceRegistrar] = (),
) -> MCPServer:
    """Build the server and register feature adapters against one provider."""
    server = MCPServer("youtube-mcp", version=version("youtube-mcp"))
    for register in registrars:
        if provider is None:
            raise ValueError("feature adapters cannot be registered without a provider")
        register(server, provider)
    for register_resources in resources:
        register_resources(server)
    return server


def main() -> None:
    from youtube_mcp.discovery.channels import ChannelDiscoveryService
    from youtube_mcp.discovery.tools import register_channel_tools, register_video_tools
    from youtube_mcp.discovery.videos import VideoDiscoveryService
    from youtube_mcp.infrastructure.auth import Access
    from youtube_mcp.personalisation.tools import register_personal_tools
    from youtube_mcp.playlists.tools import register_playlist_tools
    from youtube_mcp.resources import register_core_resources, register_proposal_resources
    from youtube_mcp.runtime import Settings, build_runtime

    # Standard output carries protocol messages only (SRS 3.4).
    logging.basicConfig(stream=sys.stderr, level=logging.INFO)
    runtime = build_runtime(Settings.from_env())
    if runtime.provider is None:
        logging.getLogger(__name__).info(
            "No YouTube credentials configured; starting with resources only."
        )
    try:
        create_server(
            runtime.provider,
            registrars=[
                lambda server, provider: register_video_tools(
                    server, VideoDiscoveryService(provider, runtime.ledger, runtime.search_ledger)
                ),
                lambda server, provider: register_channel_tools(
                    server, ChannelDiscoveryService(provider, runtime.ledger, runtime.search_ledger)
                ),
                lambda server, provider: register_personal_tools(
                    server,
                    provider,
                    runtime.active_account,
                    lambda account: runtime.auth.credentials_for(account, Access.READ),
                    runtime.ledger,
                    runtime.search_ledger,
                ),
                lambda server, provider: register_playlist_tools(
                    server,
                    provider,
                    runtime.proposals,
                    runtime.active_account,
                    runtime.ledger,
                    runtime.search_ledger,
                    writes_enabled=runtime.settings.playlist_writes_enabled,
                    preflight_write_access=lambda account: runtime.auth.credentials_for(
                        account, Access.WRITE
                    ),
                ),
            ]
            if runtime.provider is not None
            else [],
            resources=[
                lambda server: register_core_resources(
                    server, ledger=runtime.ledger, search_ledger=runtime.search_ledger
                ),
                lambda server: register_proposal_resources(
                    server, runtime.proposals, runtime.active_account
                ),
            ],
        ).run("stdio")
    finally:
        runtime.close()


if __name__ == "__main__":
    main()
