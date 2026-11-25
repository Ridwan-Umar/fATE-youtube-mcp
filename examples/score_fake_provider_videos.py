"""Fake provider reads, shared models and real metadata scoring; no network or credentials."""

import json
from pathlib import Path

from youtube_mcp.discovery.candidates import retrieve_video_candidates
from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.discovery.text import video_to_document
from youtube_mcp.models import Video
from youtube_mcp.providers.base import PublicReader
from youtube_mcp.providers.fake import FakeListing, FakePublicData, FakeReadProvider

# Any timezone-aware value; fixed so that repeated runs print the same output.
COLLECTED_AT = "2026-11-25T12:00:00Z"


def build_provider() -> FakeReadProvider:
    root = Path(__file__).resolve().parents[1]
    catalog = json.loads(
        (root / "tests/fixtures/discovery/catalog.json").read_text(encoding="utf-8")
    )
    candidates = (
        "fATEvid0004",
        "fATEvid0003",
        "fATEvid0002",
        "fATEvid0002",
        "fATEvid0001",
        "fATEvid0006",
        "fATEvid0010",
    )
    return FakeReadProvider(
        collected_at=COLLECTED_AT,
        public=FakePublicData(
            videos=tuple(Video.model_validate(record) for record in catalog["videos"]),
            video_searches={"python loops": FakeListing(items=candidates)},
        ),
    )


def score_search(provider: PublicReader, seed_id: str, query: str) -> dict:
    """Exercise bounded retrieval and scoring with an explicit fixture topic/seed.

    Reference parsing and deriving a search strategy from a seed remain future FR-1 work.
    """
    (seed,) = provider.get_videos([seed_id]).items
    candidates = retrieve_video_candidates(
        query, provider, max_candidates=7, excluded_video_ids={seed_id}
    )
    documents = tuple(video_to_document(video) for video in candidates.items)
    scores = TfidfMetadataScorer().score(video_to_document(seed).text, documents)
    return {
        "scores": [score.model_dump(mode="json") for score in scores],
        "candidate_ids": [video.id for video in candidates.items],
        "duplicate_count": candidates.duplicate_count,
        "excluded_ids": candidates.excluded_ids,
        "unavailable_ids": candidates.unavailable_ids,
        "unresolved_ids": candidates.unresolved_ids,
        "search_coverage": candidates.search_coverage.model_dump(mode="json"),
        "lookup_coverage": candidates.lookup_coverage.model_dump(mode="json")
        if candidates.lookup_coverage is not None
        else None,
    }


def main() -> None:
    provider = build_provider()
    print(json.dumps(score_search(provider, "fATEvid0001", "python loops"), indent=2))


if __name__ == "__main__":
    main()
