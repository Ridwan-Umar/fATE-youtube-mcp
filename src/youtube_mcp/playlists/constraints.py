"""Inputs for selecting a playlist from already-resolved video metadata."""

import re
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from youtube_mcp.config import MAX_PLAYLIST_DURATION_SECONDS, MAX_PLAYLIST_ITEMS
from youtube_mcp.discovery.text import video_to_document
from youtube_mcp.models import Video

PositiveSeconds = Annotated[int, Field(strict=True, gt=0)]

# Support common language, script, region and variant tags used for audio.
_LANGUAGE_TAG = re.compile(
    r"[a-z]{2,3}(?:-[a-z]{4})?(?:-(?:[a-z]{2}|[0-9]{3}))?"
    r"(?:-(?:[a-z0-9]{5,8}|[0-9][a-z0-9]{3}))*",
    re.ASCII | re.IGNORECASE,
)


def normalize_audio_language(value: str | None) -> str | None:
    """Return a comparable tag only when the declaration identifies a language."""
    if value is None or not _LANGUAGE_TAG.fullmatch(value.strip()):
        return None
    tag = value.strip().lower()
    if tag.split("-", 1)[0] in {"und", "mul", "mis", "zxx"}:
        return None
    return tag


class PlaylistConstraints(BaseModel):
    """Inclusive bounds in whole seconds. The caller supplies a topic or a resolved seed."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    topic: str | None = Field(default=None, min_length=1)
    seed: Video | None = None
    max_total_seconds: PositiveSeconds = Field(le=MAX_PLAYLIST_DURATION_SECONDS)
    max_video_seconds: PositiveSeconds
    min_total_seconds: PositiveSeconds | None = None
    min_video_seconds: PositiveSeconds | None = None
    max_items: int = Field(default=MAX_PLAYLIST_ITEMS, strict=True, ge=1, le=MAX_PLAYLIST_ITEMS)
    audio_language: str | None = None

    @field_validator("audio_language")
    @classmethod
    def _validate_language(cls, value: str | None) -> str | None:
        if value is None:
            return None
        language = normalize_audio_language(value)
        if language is None:
            raise ValueError("Supply a concrete spoken-language tag such as en, en-GB or hi.")
        return language

    @property
    def query_text(self) -> str:
        if self.topic is not None:
            return self.topic
        return video_to_document(self.seed).text if self.seed is not None else ""

    @model_validator(mode="after")
    def _validate_request(self) -> Self:
        if self.seed is not None and (
            not self.seed.id.strip() or self.seed.id != self.seed.id.strip()
        ):
            raise ValueError("Supply a resolved seed with a nonblank, unpadded ID.")
        if not self.query_text:
            raise ValueError("Supply a topic or a seed with descriptive metadata.")
        if self.min_total_seconds is not None and self.min_total_seconds > self.max_total_seconds:
            raise ValueError("Minimum total duration exceeds maximum total duration.")
        if self.min_video_seconds is not None and self.min_video_seconds > self.max_video_seconds:
            raise ValueError("Minimum video duration exceeds maximum video duration.")
        return self
