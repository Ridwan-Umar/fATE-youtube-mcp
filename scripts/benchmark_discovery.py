"""Informational offline scoring benchmark using the SRS sample-count procedure."""

import hashlib
import json
import platform
import sys
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from youtube_mcp.config import MAX_CANDIDATE_VIDEOS
from youtube_mcp.discovery.channel_references import parse_channel_reference
from youtube_mcp.discovery.contracts import TextDocument
from youtube_mcp.discovery.references import parse_video_reference
from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.discovery.text import video_to_document
from youtube_mcp.infrastructure.quota import SEARCH_CALL_COSTS, YOUTUBE_UNIT_COSTS, QuotaLedger
from youtube_mcp.models import Video


def main() -> None:
    fixture = Path(__file__).resolve().parents[1] / "tests/fixtures/discovery/catalog.json"
    raw = fixture.read_bytes()
    catalog = json.loads(raw)
    videos = [Video.model_validate(record) for record in catalog["videos"]]
    texts = [video_to_document(video).text for video in videos]
    documents = tuple(
        TextDocument(item_id=f"fATEvid{index:04d}", text=texts[index % len(texts)])
        for index in range(MAX_CANDIDATE_VIDEOS)
    )
    scorer = TfidfMetadataScorer()
    query = "python lists loops"
    for _ in range(5):
        scorer.score(query, documents)
    durations = []
    for _ in range(100):
        started = perf_counter()
        scorer.score(query, documents)
        durations.append(perf_counter() - started)
    # NFR-P1 first clause: validation and quota checks within 0.5 s. One check = parse a
    # video URL and a channel URL, then reserve and release a full similar-videos plan.
    ledger = QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=10_000)
    search_ledger = QuotaLedger(SEARCH_CALL_COSTS, budget_units=100)

    def validate_and_reserve() -> None:
        parse_video_reference("https://www.youtube.com/watch?v=rfscVS0vtbw")
        parse_channel_reference("https://www.youtube.com/@freecodecamp")
        with (
            ledger.reserve(None, {"get_videos": 3}),
            search_ledger.reserve(None, {"search_video_ids": 2}),
        ):
            pass

    for _ in range(5):
        validate_and_reserve()
    checks = []
    for _ in range(100):
        started = perf_counter()
        validate_and_reserve()
        checks.append(perf_counter() - started)
    print(
        json.dumps(
            {
                "validation_quota_runs_at_or_below_half_second": sum(v <= 0.5 for v in checks),
                "validation_quota_p95_seconds": sorted(checks)[94],
                "purpose": "Informational scoring measurement, not final NFR-P1 acceptance",
                "python": sys.version.split()[0],
                "platform": platform.platform(),
                "scikit_learn": version("scikit-learn"),
                "reference_8gb_hardware_verified": False,
                "fixture_sha256": hashlib.sha256(raw).hexdigest(),
                "query": query,
                "candidate_count": len(documents),
                "warmups": 5,
                "measured_runs": len(durations),
                "concurrent_requests": 1,
                "runs_at_or_below_two_seconds": sum(value <= 2 for value in durations),
                "p95_seconds": sorted(durations)[94],
                "max_seconds": max(durations),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
