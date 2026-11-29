"""Local channel-reference parsing; existence and handle resolution belong to the API."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal
from urllib.parse import unquote, urlsplit

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError

_CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}\Z")
_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
_TABS = {"videos", "shorts", "streams", "featured", "playlists", "community", "about"}


@dataclass(frozen=True)
class ChannelReference:
    kind: Literal["id", "handle"]
    value: str


def is_channel_id(value: str) -> bool:
    return isinstance(value, str) and _CHANNEL_ID.fullmatch(value) is not None


def _handle(value: str) -> bool:
    if not value.startswith("@") or not 1 <= len(value[1:]) <= 30:
        return False
    name = value[1:]
    # Syntax screening, not a copy of YouTube's language/eligibility policy.
    # Preserve case and Unicode exactly; the official API resolves the handle.
    return (
        unicodedata.category(name[0])[0] in "LN"
        and unicodedata.category(name[-1])[0] in "LNM"
        and all(unicodedata.category(c)[0] in "LNM" or c in "_-.·" for c in name)
    )


def parse_channel_reference(reference: str) -> ChannelReference:
    invalid = YouTubeMcpError(
        ErrorCategory.INVALID_INPUT,
        "Unsupported or malformed YouTube channel reference.",
        "Supply a canonical UC channel ID, @handle, /channel/ID URL or /@handle URL. "
        "For legacy /c/ or /user/ URLs, provide the channel's current handle or ID.",
    )
    if not isinstance(reference, str):
        raise invalid
    value = reference.strip()
    if is_channel_id(value):
        return ChannelReference("id", value)
    if _handle(value):
        return ChannelReference("handle", value)
    if not value or len(value) > 4096 or any(c.isspace() or ord(c) < 32 for c in value):
        raise invalid
    try:
        url = urlsplit(value)
        if (
            url.scheme not in {"http", "https"}
            or url.hostname not in _HOSTS
            or url.username is not None
            or url.password is not None
            or ":" in url.netloc
        ):
            raise invalid
        path = unquote(url.path, encoding="utf-8", errors="strict")
    except ValueError:
        raise invalid from None
    parts = path.split("/")[1:]
    if parts and parts[-1] == "":
        parts.pop()  # one optional trailing slash
    if len(parts) in (2, 3) and parts[0] == "channel":
        if is_channel_id(parts[1]) and (len(parts) == 2 or parts[2] in _TABS):
            return ChannelReference("id", parts[1])
    if len(parts) in (1, 2) and _handle(parts[0]):
        if len(parts) == 1 or parts[1] in _TABS:
            return ChannelReference("handle", parts[0])
    raise invalid


def channel_url(channel_id: str) -> str:
    return f"https://www.youtube.com/channel/{channel_id}"
