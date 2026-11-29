"""Parse supported video references locally; never follow URLs or redirects."""

import re
from urllib.parse import parse_qs, urlsplit

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError

_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}\Z")
_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}


def parse_video_reference(reference: str) -> str:
    """Accept an 11-character ID, HTTPS/HTTP watch URL or youtu.be share URL.

    Also accept /shorts/ID, /live/ID and /embed/ID on the explicit YouTube hosts.
    Tracking/time parameters are ignored; ambiguous repeated v parameters are rejected.
    Scheme-less URLs, credentials, ports and lookalike hosts are not supported.
    """
    invalid = YouTubeMcpError(
        ErrorCategory.INVALID_INPUT,
        "Unsupported or malformed YouTube video reference.",
        "Supply an 11-character video ID or a full YouTube watch/share URL.",
    )
    if not isinstance(reference, str):
        raise invalid
    value = reference.strip()
    if _VIDEO_ID.fullmatch(value):
        return value
    if not value or len(value) > 4096 or any(c.isspace() or ord(c) < 32 for c in value):
        raise invalid
    try:
        url = urlsplit(value)
        host = url.hostname
        if (
            url.scheme not in {"https", "http"}
            or url.username is not None
            or url.password is not None
            or url.port is not None
            or ":" in url.netloc
        ):
            raise invalid
        query = parse_qs(url.query, keep_blank_values=True, max_num_fields=100)
    except ValueError:
        raise invalid from None
    video_id = ""
    if host == "youtu.be" and url.path.count("/") == 1 and "v" not in query:
        video_id = url.path[1:]
    elif host in _HOSTS:
        if url.path == "/watch" and len(query.get("v", ())) == 1:
            video_id = query["v"][0]
        else:
            parts = url.path.split("/")
            if len(parts) == 3 and parts[1] in {"shorts", "live", "embed"} and "v" not in query:
                video_id = parts[2]
    if not _VIDEO_ID.fullmatch(video_id):
        raise invalid
    return video_id


def video_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"
