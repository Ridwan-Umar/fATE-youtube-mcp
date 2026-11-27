import pytest
from pydantic import ValidationError

from youtube_mcp.config import MAX_PLAYLIST_DURATION_SECONDS, MAX_PLAYLIST_ITEMS
from youtube_mcp.models import Video
from youtube_mcp.playlists.constraints import PlaylistConstraints

BASE = {"topic": "python loops", "max_total_seconds": 2400, "max_video_seconds": 1200}


@pytest.mark.parametrize(
    "changes",
    [
        {"topic": None},
        {"topic": "   "},
        {"max_total_seconds": 0},
        {"max_total_seconds": MAX_PLAYLIST_DURATION_SECONDS + 1},
        {"max_video_seconds": -1},
        {"max_video_seconds": 12.5},
        {"max_total_seconds": "2400"},
        {"min_total_seconds": True},
        {"min_video_seconds": 0},
        {"min_video_seconds": 1201},
        {"min_total_seconds": 2401},
        {"max_items": 0},
        {"max_items": True},
        {"max_items": MAX_PLAYLIST_ITEMS + 1},
        {"confirmed": True},
    ],
)
def test_invalid_requests(changes):
    with pytest.raises(ValidationError):
        PlaylistConstraints.model_validate(BASE | changes)


def test_inclusive_bounds_and_defaults():
    request = PlaylistConstraints(
        topic="  python loops  ",
        max_total_seconds=MAX_PLAYLIST_DURATION_SECONDS,
        min_total_seconds=MAX_PLAYLIST_DURATION_SECONDS,
        min_video_seconds=1200,
        max_video_seconds=1200,
    )
    assert request.query_text == "python loops"
    assert request.max_items == MAX_PLAYLIST_ITEMS
    assert request.audio_language is None


@pytest.mark.parametrize("language", ["", "English", "*", "en_US", "en--US", "und", "zxx", "mul"])
def test_strict_requests_need_a_concrete_language(language):
    with pytest.raises(ValidationError):
        PlaylistConstraints(**BASE, audio_language=language)


@pytest.mark.parametrize("language", ["en", "en-US", "ZH-Hant-TW", "es-419", "de-CH-1901"])
def test_supported_audio_language_tags(language):
    assert PlaylistConstraints(**BASE, audio_language=language).audio_language == language.lower()


def test_seed_metadata_supplies_query_and_explicit_topic_takes_precedence():
    seed = Video(id="seed", title="Loops", tags=("Python",), channel_id="ch", channel_name="Code")
    request = PlaylistConstraints.model_validate(BASE | {"topic": None, "seed": seed})
    assert request.query_text == "Loops Python"
    assert PlaylistConstraints(**BASE, seed=seed).query_text == "python loops"
    for unusable in (
        seed.model_copy(update={"title": "", "tags": None}),
        seed.model_copy(update={"id": " "}),
    ):
        with pytest.raises(ValidationError):
            PlaylistConstraints.model_validate(BASE | {"topic": None, "seed": unusable})
