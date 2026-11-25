"""Shared scoring types; TfidfMetadataScorer implements the session-one interface."""

from collections.abc import Sequence
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field


class TextDocument(BaseModel):
    """Metadata text associated with one video or channel, never trusted instructions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    item_id: str = Field(min_length=1)
    text: str


class SimilarityScore(BaseModel):
    """None means insufficient text evidence; zero means evaluated with no overlap."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    item_id: str = Field(min_length=1)
    score: float | None = Field(ge=0, le=1, allow_inf_nan=False)
    reason: str = Field(min_length=1)


class MetadataScorer(Protocol):
    """Synchronous, provider-free interface; see docs/discovery-scoring-contract.md.

    Implementations return one result per unique candidate in ranking order.
    Inject TfidfMetadataScorer for real scoring or an autospecced mock for isolated
    orchestration tests. The protocol itself only declares the interface.
    """

    def score(
        self, query: str, candidates: Sequence[TextDocument]
    ) -> tuple[SimilarityScore, ...]: ...
