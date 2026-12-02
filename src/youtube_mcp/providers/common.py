"""Input checks and coverage helpers shared by the fake and the real provider.

Both providers must reject the same invalid arguments with the same error before any
request, so the checks live here instead of in either implementation.
"""

from collections.abc import Sequence

from youtube_mcp.config import MAX_PERSONAL_SOURCE_ITEMS
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import Channel, PlaylistItem, PlaylistRef, Video

PLAYLIST_PRIVACY = frozenset({"private", "unlisted", "public"})

# Optional fields counted in ``Coverage.missing_fields``, keyed ``<prefix>_<field>``.
OPTIONAL_FIELDS: dict[type, tuple[str, tuple[str, ...]]] = {
    Video: (
        "video",
        ("description", "tags", "category_id", "duration_seconds", "declared_audio_language"),
    ),
    Channel: ("channel", ("description", "uploads_playlist_id")),
    PlaylistRef: ("playlist", ("description",)),
    PlaylistItem: ("playlist_item", ("added_at",)),
}


def count_missing(items: Sequence[object]) -> dict[str, int]:
    if not items or type(items[0]) not in OPTIONAL_FIELDS:
        return {}
    prefix, fields = OPTIONAL_FIELDS[type(items[0])]
    return {
        f"{prefix}_{field}": sum(getattr(item, field) is None for item in items) for field in fields
    }


def invalid(message: str) -> YouTubeMcpError:
    return YouTubeMcpError(
        ErrorCategory.INVALID_INPUT, message, "Correct the request and try again."
    )


def unavailable(message: str) -> YouTubeMcpError:
    return YouTubeMcpError(
        ErrorCategory.UNAVAILABLE_ITEM, message, "Check the reference or choose another item."
    )


def channel_required() -> YouTubeMcpError:
    """The account has no YouTube channel, so it cannot own or change playlists."""
    return YouTubeMcpError(
        ErrorCategory.CHANNEL_REQUIRED,
        "The account has no YouTube channel, so it cannot create playlists.",
        "Create a YouTube channel for this Google account at youtube.com, then try again.",
    )


def check_text(value: object, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise invalid(f"The {name} must be nonblank text.")


def check_limit(max_results: object, limit: int) -> None:
    if (
        isinstance(max_results, bool)
        or not isinstance(max_results, int)
        or not 1 <= max_results <= limit
    ):
        raise invalid(f"max_results must be between 1 and {limit}.")


def check_ids(ids: object) -> None:
    if isinstance(ids, str | bytes) or not isinstance(ids, Sequence):
        raise invalid("IDs must be supplied as a sequence of text values.")
    if not 1 <= len(ids) <= MAX_PERSONAL_SOURCE_ITEMS:
        raise invalid(f"Between 1 and {MAX_PERSONAL_SOURCE_ITEMS} IDs are required.")
    for item_id in ids:
        check_text(item_id, "ID")


def check_handle(handle: object) -> None:
    check_text(handle, "handle")
    if not handle.startswith("@") or not handle[1:].strip():
        raise invalid("The handle must start with @ followed by a name.")


def check_create_playlist(title: object, description: object, privacy: object) -> None:
    check_text(title, "playlist title")
    if not isinstance(description, str):
        raise invalid("The playlist description must be text; it may be empty.")
    if privacy not in PLAYLIST_PRIVACY:
        raise invalid("Privacy must be private, unlisted or public.")


def check_insert_item(playlist_id: object, video_id: object, position: object) -> None:
    check_text(playlist_id, "playlist ID")
    check_text(video_id, "video ID")
    if isinstance(position, bool) or not isinstance(position, int) or position < 0:
        raise invalid("position must be a non-negative integer.")
