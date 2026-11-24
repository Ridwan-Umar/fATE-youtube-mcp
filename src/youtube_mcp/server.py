"""MCP server entry point over standard input/output."""

import logging
import sys
from collections.abc import Callable, Iterable
from importlib.metadata import version

from mcp.server import MCPServer

from youtube_mcp.providers.base import YouTubeProvider

# Each feature's tools.py exposes one function of this type.
FeatureRegistrar = Callable[[MCPServer, YouTubeProvider], None]


def create_server(
    provider: YouTubeProvider | None = None,
    registrars: Iterable[FeatureRegistrar] = (),
) -> MCPServer:
    """Build the server and register feature adapters against one provider."""
    server = MCPServer("youtube-mcp", version=version("youtube-mcp"))
    for register in registrars:
        if provider is None:
            raise ValueError("feature adapters cannot be registered without a provider")
        register(server, provider)
    return server


def main() -> None:
    # Standard output carries protocol messages only (SRS 3.4).
    logging.basicConfig(stream=sys.stderr, level=logging.INFO)
    create_server().run("stdio")


if __name__ == "__main__":
    main()
