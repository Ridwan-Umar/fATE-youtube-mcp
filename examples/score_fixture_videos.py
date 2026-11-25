"""Run real metadata scoring on synthetic inputs; no API access or playlist writes."""

import json
from pathlib import Path

from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.discovery.text import video_to_document
from youtube_mcp.models import Video


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    catalog = json.loads(
        (root / "tests/fixtures/discovery/catalog.json").read_text(encoding="utf-8")
    )
    videos = {record["id"]: Video.model_validate(record) for record in catalog["videos"]}
    query = video_to_document(videos[catalog["seed_video_id"]]).text
    # Caller-owned seed exclusion; deliberately include zero-overlap and no-text cases.
    candidate_ids = ("fATEvid0003", "fATEvid0002", "fATEvid0004", "fATEvid0005", "fATEvid0006")
    documents = tuple(video_to_document(videos[item_id]) for item_id in candidate_ids)
    results = TfidfMetadataScorer().score(query, documents)
    print(json.dumps([result.model_dump(mode="json") for result in results], indent=2))


if __name__ == "__main__":
    main()
