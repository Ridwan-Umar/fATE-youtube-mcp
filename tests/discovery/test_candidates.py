from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from unittest.mock import create_autospec

import pytest

from youtube_mcp.discovery.candidates import VideoCandidates, retrieve_video_candidates
from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.discovery.text import video_to_document
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import Availability, Collected, Coverage, Source
from youtube_mcp.providers.base import PublicReader
from youtube_mcp.providers.fake import FakeListing, FakePublicData, FakeReadProvider

COLLECTED_AT = datetime(2026, 11, 26, 12, tzinfo=UTC)


@pytest.fixture
def candidate_provider(discovery_videos):
    return FakeReadProvider(
        collected_at=COLLECTED_AT,
        public=FakePublicData(
            videos=tuple(discovery_videos.values()),
            video_searches={
                "python": FakeListing(
                    items=(
                        "fATEvid0004",
                        "fATEvid0003",
                        "fATEvid0002",
                        "fATEvid0002",
                        "missing",
                        "fATEvid0010",
                        "fATEvid0005",
                        "fATEvid0006",
                    ),
                    truncated=True,
                ),
                "empty": FakeListing(),
                "one": FakeListing(items=("fATEvid0002",)),
                "unknown status": FakeListing(items=("fATEvid0011",)),
            },
        ),
    )


def test_fake_reads_preserve_search_order_but_real_scores_reorder(candidate_provider):
    result = retrieve_video_candidates("python", candidate_provider)
    assert [video.id for video in result.items] == [
        "fATEvid0004",
        "fATEvid0003",
        "fATEvid0002",
        "fATEvid0005",
        "fATEvid0006",
    ]
    assert result.duplicate_count == 1
    assert result.unavailable_ids == ("fATEvid0010", "missing")
    assert result.unresolved_ids == ()
    assert result.search_coverage.truncated_sources == {Source.SEARCH}
    assert result.lookup_coverage.missing_fields["video_description"] == 1
    scores = TfidfMetadataScorer().score(
        "python loops", tuple(map(video_to_document, result.items))
    )
    assert [score.item_id for score in scores] == [
        "fATEvid0002",
        "fATEvid0003",
        "fATEvid0005",
        "fATEvid0004",
        "fATEvid0006",
    ]
    assert scores[-2].score == 0
    assert scores[-1].score is None
    assert [call.method for call in candidate_provider.calls] == ["search_video_ids", "get_videos"]
    assert all(
        call.request_made and not call.personal_data_accessed for call in candidate_provider.calls
    )


def test_exclusions_apply_before_lookup_and_do_not_refill(candidate_provider):
    excluded = ["fATEvid0004", "fATEvid0003", "fATEvid0002", "absent-source-id"]
    before = excluded.copy()
    result = retrieve_video_candidates(
        "python", candidate_provider, max_candidates=4, excluded_video_ids=excluded
    )
    assert result.searched_ids == ("fATEvid0004", "fATEvid0003", "fATEvid0002", "fATEvid0002")
    assert result.excluded_ids == ("fATEvid0004", "fATEvid0003", "fATEvid0002")
    assert result.items == result.requested_ids == ()
    assert result.lookup_coverage is None
    assert result.duplicate_count == 1
    assert len(candidate_provider.calls) == 1
    assert excluded == before


def test_some_excluded_ids_are_never_requested(candidate_provider):
    result = retrieve_video_candidates(
        "python", candidate_provider, max_candidates=3, excluded_video_ids={"fATEvid0003"}
    )
    assert result.requested_ids == ("fATEvid0004", "fATEvid0002")
    assert [video.id for video in result.items] == list(result.requested_ids)
    assert candidate_provider.calls[-1].arguments == (result.requested_ids,)


@pytest.mark.parametrize("query", ["", " \n", None, 12])
def test_bad_query_makes_zero_provider_calls(candidate_provider, query):
    with pytest.raises(YouTubeMcpError) as exc:
        retrieve_video_candidates(query, candidate_provider)
    assert exc.value.info.category == ErrorCategory.INVALID_INPUT
    assert candidate_provider.calls == ()


@pytest.mark.parametrize("limit", [0, -1, 101, True, False, 2.5, "3", None])
def test_bad_limit_makes_zero_provider_calls(candidate_provider, limit):
    with pytest.raises(YouTubeMcpError) as exc:
        retrieve_video_candidates("python", candidate_provider, max_candidates=limit)
    assert exc.value.info.category == ErrorCategory.INVALID_INPUT
    assert candidate_provider.calls == ()


@pytest.mark.parametrize(
    "excluded", [None, "video-id", b"id", {"id": "value"}, [None], [1], [""], [" \t"]]
)
def test_bad_exclusions_make_zero_provider_calls(candidate_provider, excluded):
    with pytest.raises(YouTubeMcpError) as exc:
        retrieve_video_candidates("python", candidate_provider, excluded_video_ids=excluded)
    assert exc.value.info.category == ErrorCategory.INVALID_INPUT
    assert candidate_provider.calls == ()


def test_known_empty_and_unavailable_search_are_distinct(candidate_provider):
    empty = retrieve_video_candidates("empty", candidate_provider)
    missing = retrieve_video_candidates("unconfigured", candidate_provider)
    assert empty.items == missing.items == ()
    assert empty.lookup_coverage is missing.lookup_coverage is None
    assert empty.search_coverage.source_counts == {Source.SEARCH: 0}
    assert not empty.search_coverage.unavailable_sources
    assert missing.search_coverage.unavailable_sources == {Source.SEARCH}
    assert all(call.method == "search_video_ids" for call in candidate_provider.calls)


def test_unknown_status_is_preserved_and_query_edges_are_trimmed(candidate_provider):
    result = retrieve_video_candidates("  unknown status\n", candidate_provider, max_candidates=1)
    assert result.items[0].availability == Availability.UNKNOWN
    assert result.items[0].duration_seconds is None
    assert candidate_provider.calls[0].arguments == ("unknown status", 1)
    assert not result.search_coverage.truncated_sources


def test_maximum_search_limit_is_bounded_without_refill(discovery_videos):
    ids = tuple(f"fATEvid{index:04d}" for index in range(101))
    template = discovery_videos["fATEvid0002"]
    provider = FakeReadProvider(
        collected_at=COLLECTED_AT,
        public=FakePublicData(
            videos=tuple(template.model_copy(update={"id": item_id}) for item_id in ids),
            video_searches={"python": FakeListing(items=ids)},
        ),
    )
    result = retrieve_video_candidates("python", provider)
    assert len(result.items) == len(result.requested_ids) == 100
    assert result.search_limit == 100
    assert result.search_coverage.truncated_sources == {Source.SEARCH}
    assert len(provider.calls) == 2


@pytest.mark.parametrize("method", ["search_video_ids", "get_videos"])
@pytest.mark.parametrize("category", list(ErrorCategory))
def test_all_defined_provider_errors_propagate_without_retry(candidate_provider, method, category):
    candidate_provider.inject_failure(method, category, times=1)
    with pytest.raises(YouTubeMcpError) as exc:
        retrieve_video_candidates("one", candidate_provider)
    assert exc.value.info.category == category
    assert [call.method for call in candidate_provider.calls] == (
        ["search_video_ids"] if method == "search_video_ids" else ["search_video_ids", "get_videos"]
    )
    # A later explicit request works; failure state is not retained by the service.
    assert len(retrieve_video_candidates("one", candidate_provider).items) == 1


def test_concurrent_callers_keep_exclusions_local(candidate_provider):
    def run(exclusions):
        return retrieve_video_candidates(
            "python", candidate_provider, max_candidates=3, excluded_video_ids=exclusions
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(run, [{"fATEvid0003"}, {"fATEvid0002"}])
    assert [v.id for v in first.items] == ["fATEvid0004", "fATEvid0002"]
    assert [v.id for v in second.items] == ["fATEvid0004", "fATEvid0003"]
    assert VideoCandidates.model_validate_json(first.model_dump_json()) == first


def coverage(source, *, unavailable=False, truncated=False):
    return Coverage(
        source_counts={} if unavailable else {source: 0},
        unavailable_sources={source} if unavailable else set(),
        truncated_sources={source} if truncated else set(),
        missing_fields={"fixture_missing_field": 1},
        collected_at=COLLECTED_AT,
    )


@pytest.fixture
def reader(discovery_videos):
    mock = create_autospec(PublicReader, instance=True)
    mock.search_video_ids.return_value = Collected[str](
        items=("fATEvid0002", "fATEvid0003"), coverage=coverage(Source.SEARCH)
    )
    mock.get_videos.return_value = Collected(
        items=(discovery_videos["fATEvid0002"],),
        coverage=coverage(Source.VIDEO_LOOKUP, truncated=True),
    )
    return mock


def test_partial_metadata_preserves_coverage_and_distinguishes_unresolved_ids(reader):
    result = retrieve_video_candidates("python", reader)
    assert result.unresolved_ids == ("fATEvid0003",)
    assert result.unavailable_ids == ()
    assert result.search_coverage == reader.search_video_ids.return_value.coverage
    assert result.lookup_coverage == reader.get_videos.return_value.coverage
    assert result.lookup_coverage.truncated_sources == {Source.VIDEO_LOOKUP}


def test_unavailable_metadata_source_leaves_requested_ids_unresolved(reader):
    reader.get_videos.return_value = Collected(
        items=(), coverage=coverage(Source.VIDEO_LOOKUP, unavailable=True)
    )
    result = retrieve_video_candidates("python", reader)
    assert result.items == ()
    assert result.unresolved_ids == result.requested_ids
    assert result.unavailable_ids == ()
    assert result.lookup_coverage.unavailable_sources == {Source.VIDEO_LOOKUP}


def test_search_reported_unavailable_ids_are_preserved_without_lookup(reader):
    reader.search_video_ids.return_value = Collected[str](
        items=(), unavailable_ids=("missing",), coverage=coverage(Source.SEARCH)
    )
    result = retrieve_video_candidates("python", reader)
    assert result.unavailable_ids == ("missing",)
    assert result.lookup_coverage is None
    reader.get_videos.assert_not_called()


def test_lookup_order_is_restored_and_explicit_unavailable_status_wins(reader, discovery_videos):
    a, b = (discovery_videos[item_id] for item_id in ("fATEvid0002", "fATEvid0003"))
    reader.get_videos.return_value = Collected(items=(b, a), coverage=coverage(Source.VIDEO_LOOKUP))
    assert [v.id for v in retrieve_video_candidates("python", reader).items] == [a.id, b.id]
    reader.get_videos.return_value = Collected(
        items=(b, a), unavailable_ids=(a.id,), coverage=coverage(Source.VIDEO_LOOKUP)
    )
    result = retrieve_video_candidates("python", reader)
    assert [v.id for v in result.items] == [b.id]
    assert result.unavailable_ids == (a.id,)
    assert result.unresolved_ids == ()


def test_returned_unavailable_video_is_filtered(reader, discovery_videos):
    video = discovery_videos["fATEvid0002"].model_copy(
        update={"availability": Availability.UNAVAILABLE}
    )
    reader.get_videos.return_value = Collected(
        items=(video,), coverage=coverage(Source.VIDEO_LOOKUP)
    )
    result = retrieve_video_candidates("python", reader)
    assert result.items == ()
    assert result.unavailable_ids == (video.id,)
    assert result.unresolved_ids == ("fATEvid0003",)


@pytest.mark.parametrize("ids", [("",), (" ",), ("a", "b", "c")])
def test_invalid_search_response_stops_before_metadata(reader, ids):
    reader.search_video_ids.return_value = Collected[str](
        items=ids, coverage=coverage(Source.SEARCH)
    )
    with pytest.raises(YouTubeMcpError) as exc:
        retrieve_video_candidates("python", reader, max_candidates=2)
    assert exc.value.info.category == ErrorCategory.INVALID_INPUT
    reader.get_videos.assert_not_called()


@pytest.mark.parametrize(
    "kind", ["duplicate", "foreign_item", "foreign_missing", "unavailable_with_items"]
)
def test_invalid_metadata_response_raises_defined_error(reader, discovery_videos, kind):
    a = discovery_videos["fATEvid0002"]
    items = (a, a) if kind == "duplicate" else (a,)
    if kind == "foreign_item":
        items = (discovery_videos["fATEvid0004"],)
    reader.get_videos.return_value = Collected(
        items=items,
        unavailable_ids=("foreign",) if kind == "foreign_missing" else (),
        coverage=coverage(Source.VIDEO_LOOKUP, unavailable=kind == "unavailable_with_items"),
    )
    with pytest.raises(YouTubeMcpError) as exc:
        retrieve_video_candidates("python", reader)
    assert exc.value.info.category == ErrorCategory.INVALID_INPUT


def test_unavailable_search_cannot_silently_return_items(reader):
    reader.search_video_ids.return_value = Collected[str](
        items=("a",), coverage=coverage(Source.SEARCH, unavailable=True)
    )
    with pytest.raises(YouTubeMcpError):
        retrieve_video_candidates("python", reader)
    reader.get_videos.assert_not_called()
