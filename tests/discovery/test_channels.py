from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest

from youtube_mcp.discovery.contracts import SimilarityScore
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import Collected, Coverage, Source

SEED = "UCAAAAAAAAAAAAAAAAAAAAAA"
B = "UCBBBBBBBBBBBBBBBBBBBBBB"
C = "UCCCCCCCCCCCCCCCCCCCCCCC"
D = "UCDDDDDDDDDDDDDDDDDDDDDD"
E = "UCEEEEEEEEEEEEEEEEEEEEEE"


def released(service):
    for ledger in (service.ledger, service.search_ledger):
        assert ledger.status().reserved_units == 0
        assert ledger.status().open_reservations == 0


def test_fr2_known_ranking_and_auditable_samples(channel_factory):
    service = channel_factory()
    result = service.find_similar_channels(SEED)
    assert [i.channel.id for i in result.items] == [B, C]
    assert result.items[0].score == result.items[1].score
    assert result.items[0].sampled_video_ids == ("fATEvid0002",)
    assert result.seed.channel.id == SEED
    assert result.candidate_count == 4 and result.result_count == 2
    assert result.sampled_video_count == 4
    assert result.scored_count == 3 and result.unscored_count == 1
    assert result.zero_overlap_count == 1
    assert result.retrieval.excluded_ids == (SEED,)
    assert result.retrieval.duplicate_count == 1
    assert result.retrieval.unavailable_ids == ("UCZZZZZZZZZZZZZZZZZZZZZZ",)
    assert all(i.url.endswith(i.channel.id) and i.reason for i in result.items)
    assert all(not c.personal_data_accessed for c in service.provider.calls)
    assert service.ledger.status().spent_units == 10  # 2 channel reads + 4 upload/metadata pairs
    assert service.search_ledger.status().spent_units == 1
    assert result.candidate_samples[0].videos[0].duration_seconds is None
    assert result.warnings
    released(service)


def test_equivalent_id_handle_and_url_results(channel_factory):
    results = []
    for reference in (
        SEED,
        "@fixture-seed",
        f"https://youtube.com/channel/{SEED}",
        "https://youtube.com/@fixture-seed/videos",
    ):
        service = channel_factory()
        results.append(service.find_similar_channels(reference))
        released(service)
    assert all(r == results[0] for r in results)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"limit": 0},
        {"limit": 21},
        {"limit": True},
        {"limit": "2"},
        {"max_candidates": 21},
        {"max_candidates": 0},
        {"max_candidates": 1.5},
        {"sample_size": 0},
        {"sample_size": 11},
        {"sample_size": False},
        {"max_candidates": 20, "sample_size": 5},
    ],
)
def test_bad_limits_and_combined_video_budget_rejected_before_reads(channel_factory, kwargs):
    service = channel_factory()
    with pytest.raises(YouTubeMcpError) as exc:
        service.find_similar_channels(SEED, **kwargs)
    assert exc.value.info.category == ErrorCategory.INVALID_INPUT
    assert service.provider.calls == ()
    released(service)


@pytest.mark.parametrize("reference", ["not-a-channel", "https://youtube.com/c/legacy"])
def test_invalid_reference_has_zero_calls(channel_factory, reference):
    service = channel_factory()
    with pytest.raises(YouTubeMcpError):
        service.find_similar_channels(reference)
    assert service.provider.calls == ()
    released(service)


@pytest.mark.parametrize(
    "reference,kwargs",
    [
        (SEED, {"budget": 43}),
        (SEED, {"search_budget": 0}),
        ("@fixture-seed", {"budget": 44}),
    ],
)
def test_entire_plan_reserved_before_even_handle_resolution(channel_factory, reference, kwargs):
    service = channel_factory(**kwargs)
    with pytest.raises(YouTubeMcpError) as exc:
        service.find_similar_channels(reference)
    assert exc.value.info.category == ErrorCategory.QUOTA_EXCEEDED
    assert service.provider.calls == ()
    assert service.ledger.status().spent_units == 0
    released(service)


@pytest.mark.parametrize("reference", ["UCZZZZZZZZZZZZZZZZZZZZZZ", "@unknown"])
def test_unavailable_seed_does_not_search(channel_factory, reference):
    service = channel_factory()
    with pytest.raises(YouTubeMcpError) as exc:
        service.find_similar_channels(reference)
    assert exc.value.info.category == ErrorCategory.UNAVAILABLE_ITEM
    assert not any(c.method == "search_channel_ids" for c in service.provider.calls)
    released(service)


def test_seed_name_alone_is_not_similarity_evidence(channel_factory):
    service = channel_factory()
    with pytest.raises(YouTubeMcpError) as exc:
        service.find_similar_channels(E)
    assert exc.value.info.category == ErrorCategory.INSUFFICIENT_DATA
    assert [c.method for c in service.provider.calls] == ["get_channels"]
    released(service)


def test_empty_uploads_and_missing_description_handled_without_guessing(
    channel_factory, channel_catalog
):
    data = channel_catalog["public"]
    data["uploads"]["uploads-b"] = {"items": []}
    data["channels"][2]["description"] = None  # C scores using upload text alone
    result = channel_factory(data=data).find_similar_channels(SEED)
    assert [i.channel.id for i in result.items] == [B, C]
    beta, gamma = result.candidate_samples[:2]
    assert beta.videos == () and beta.upload_coverage.source_counts[Source.UPLOADS] == 0
    assert gamma.channel.description is None and len(gamma.videos) == 1
    assert beta.warnings and gamma.warnings


def test_duplicate_and_missing_uploads_consume_sample_without_refill(
    channel_factory, channel_catalog
):
    data = channel_catalog["public"]
    data["uploads"]["uploads-b"] = {"items": ["fATEvid0002", "fATEvid0002", "gone", "later"]}
    service = channel_factory(data=data)
    result = service.find_similar_channels(SEED)
    beta = result.candidate_samples[0]
    assert beta.listed_ids == ("fATEvid0002", "fATEvid0002", "gone")
    assert beta.duplicate_count == 1 and beta.unavailable_ids == ("gone",)
    assert Source.UPLOADS in beta.upload_coverage.truncated_sources
    assert [v.id for v in beta.videos] == ["fATEvid0002"]
    assert (
        sum(
            c.method == "list_upload_video_ids" and c.arguments[0] == "uploads-b"
            for c in service.provider.calls
        )
        == 1
    )


def test_unavailable_upload_playlist_falls_back_to_description(channel_factory, channel_catalog):
    del channel_catalog["public"]["uploads"]["uploads-b"]
    result = channel_factory().find_similar_channels(SEED)
    beta = result.candidate_samples[0]
    assert beta.videos == () and beta.sample_error.category == ErrorCategory.UNAVAILABLE_ITEM
    assert beta.upload_coverage is None
    assert result.items[0].channel.id == B


@pytest.mark.parametrize(
    "category",
    [
        ErrorCategory.RATE_LIMITED,
        ErrorCategory.QUOTA_EXCEEDED,
        ErrorCategory.EXPIRED_ACCESS,
        ErrorCategory.INSUFFICIENT_SCOPE,
    ],
)
def test_fatal_sample_errors_propagate_and_release_budget(channel_factory, category):
    service = channel_factory()
    error = YouTubeMcpError(category, "Original message", "Original recovery")
    service.provider.list_upload_video_ids = Mock(side_effect=error)
    with pytest.raises(YouTubeMcpError) as exc:
        service.find_similar_channels(SEED)
    assert exc.value is error
    assert service.provider.list_upload_video_ids.call_count == 1
    assert service.search_ledger.status().spent_units == 0
    released(service)


def test_foreign_channel_upload_is_rejected(channel_factory, channel_catalog):
    channel_catalog["public"]["uploads"]["uploads-b"] = {"items": ["fATEvid0004"]}
    service = channel_factory()
    with pytest.raises(YouTubeMcpError) as exc:
        service.find_similar_channels(SEED)
    assert exc.value.info.category == ErrorCategory.INVALID_INPUT
    released(service)


@pytest.mark.parametrize(
    "ids,status",
    [
        ([], "no_candidates"),
        ([SEED, SEED], "no_candidates"),
        ([D], "no_matches"),
        ([E], "insufficient_candidates"),
    ],
)
def test_empty_results_disclose_reason(channel_factory, channel_catalog, ids, status):
    channel_catalog["public"]["channel_searches"][channel_catalog["search_query"]] = {"items": ids}
    result = channel_factory().find_similar_channels(SEED)
    assert result.status == status and result.items == ()
    assert result.reason and result.result_count == 0


def test_result_and_raw_search_caps_are_independent(channel_factory):
    result = channel_factory().find_similar_channels(SEED, limit=1, max_candidates=3)
    assert result.retrieval.searched_ids == (SEED, D, C)
    assert result.candidate_count == 2
    assert [i.channel.id for i in result.items] == [C]
    assert Source.SEARCH in result.retrieval.search_coverage.truncated_sources


def test_identical_candidate_set_search_order_does_not_change_ranking(
    channel_factory, channel_catalog
):
    original = channel_factory().find_similar_channels(SEED)
    channel_catalog["public"]["channel_searches"][channel_catalog["search_query"]][
        "items"
    ].reverse()
    reordered = channel_factory().find_similar_channels(SEED)
    assert original.items == reordered.items
    assert original.candidate_samples == reordered.candidate_samples


def test_concurrent_calls_use_local_profiles(channel_factory):
    service = channel_factory()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: service.find_similar_channels(SEED), range(4)))
    assert all(r == results[0] for r in results)
    released(service)


def test_time_budget_stops_before_next_provider_call(channel_factory):
    now = [0.0]
    service = channel_factory(clock=lambda: now[0])
    original = service.provider.get_channels

    def slow(*args):
        result = original(*args)
        now[0] = 51.0
        return result

    service.provider.get_channels = slow
    with pytest.raises(YouTubeMcpError) as exc:
        service.find_similar_channels(SEED)
    assert exc.value.info.category == ErrorCategory.RATE_LIMITED
    assert [c.method for c in service.provider.calls] == ["get_channels"]
    assert service.ledger.status().spent_units == 1
    released(service)


def test_scorer_contract_is_checked(channel_factory):
    scorer = Mock()
    scorer.score.return_value = (SimilarityScore(item_id="wrong", score=1, reason="bad"),)
    service = channel_factory(scorer=scorer)
    with pytest.raises(YouTubeMcpError) as exc:
        service.find_similar_channels(SEED)
    assert exc.value.info.category == ErrorCategory.INVALID_INPUT
    released(service)


def test_unavailable_search_is_not_a_successful_empty_search(channel_factory):
    service = channel_factory()
    service.provider.search_channel_ids = Mock(
        return_value=Collected(
            items=(),
            coverage=Coverage(
                source_counts={},
                unavailable_sources=frozenset({Source.SEARCH}),
                collected_at=service.provider.get_channels((SEED,)).coverage.collected_at,
            ),
        )
    )
    result = service.find_similar_channels(SEED)
    assert result.status == "search_unavailable" and result.warnings


def test_exactly_100_sample_rows_across_seed_and_candidates(channel_factory):
    ids = ["UC" + str(i).zfill(22) for i in range(10)]
    videos, uploads = [], {}
    for index, channel_id in enumerate(ids):
        sample_ids = [f"fATE{index:02d}{j:05d}" for j in range(10)]
        uploads[f"uploads-{index}"] = {"items": sample_ids}
        videos.extend(
            {"id": i, "title": "python", "channel_id": channel_id, "channel_name": "Synthetic"}
            for i in sample_ids
        )
    data = {
        "channels": [
            {
                "id": i,
                "name": "Synthetic",
                "description": "python",
                "uploads_playlist_id": f"uploads-{n}",
            }
            for n, i in enumerate(ids)
        ],
        "videos": videos,
        "uploads": uploads,
        "channel_searches": {"python": {"items": list(reversed(ids[1:]))}},
    }
    service = channel_factory(data=data)
    result = service.find_similar_channels(ids[0], max_candidates=9, sample_size=10)
    assert result.sampled_video_count == 100
    assert result.result_count == 9
    assert [i.channel.id for i in result.items] == ids[1:]
    assert (
        sum(len(c.arguments[0]) for c in service.provider.calls if c.method == "get_videos") == 100
    )
    assert service.ledger.status().spent_units == 22
    released(service)


def test_concurrent_reservations_refuse_without_extra_reads(channel_factory):
    service = channel_factory(budget=44, search_budget=1)

    def run(_):
        try:
            return service.find_similar_channels(SEED).status
        except YouTubeMcpError as error:
            return error.info.category.value

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(run, range(4)))
    assert results.count("ranked") == 1 and results.count("quota_exceeded") == 3
    assert len(service.provider.calls) == 11
    released(service)


@pytest.mark.parametrize("fault", ["overbound", "foreign", "duplicate", "noncanonical"])
def test_invalid_provider_responses_do_not_become_rankings(channel_factory, fault):
    service = channel_factory()
    if fault in {"overbound", "noncanonical"}:
        original = service.provider.search_channel_ids

        def search(*args):
            result = original(*args)
            return result.model_copy(
                update={"items": (B,) * 21 if fault == "overbound" else ("bad",)}
            )

        service.provider.search_channel_ids = search
    else:
        original = service.provider.get_channels

        def channels(*args):
            result = original(*args)
            if args[0] == (SEED,):
                if fault == "foreign":
                    return result.model_copy(
                        update={"items": (result.items[0].model_copy(update={"id": B}),)}
                    )
                return result.model_copy(update={"items": result.items * 2})
            return result

        service.provider.get_channels = channels
    with pytest.raises(YouTubeMcpError) as exc:
        service.find_similar_channels(SEED)
    assert exc.value.info.category == ErrorCategory.INVALID_INPUT
    released(service)


def test_partial_candidate_lookup_records_unresolved_ids(channel_factory):
    service = channel_factory()
    original = service.provider.get_channels

    def partial(ids):
        result = original(ids)
        return result.model_copy(update={"items": tuple(ch for ch in result.items if ch.id != B)})

    service.provider.get_channels = partial
    result = service.find_similar_channels(SEED)
    assert result.retrieval.unresolved_ids == (B,)
    assert [item.channel.id for item in result.items] == [C]
    assert result.warnings


def test_sample_lookup_unavailability_retains_description(channel_factory):
    service = channel_factory()
    original = service.provider.get_videos

    def unavailable(ids):
        if ids == ("fATEvid0002",):
            raise YouTubeMcpError(ErrorCategory.UNAVAILABLE_ITEM, "Unavailable", "Try later")
        return original(ids)

    service.provider.get_videos = unavailable
    result = service.find_similar_channels(SEED)
    beta = result.candidate_samples[0]
    assert beta.sample_error.category == ErrorCategory.UNAVAILABLE_ITEM
    assert beta.unresolved_ids == ("fATEvid0002",) and beta.videos == ()
    assert [item.channel.id for item in result.items] == [B, C]
    released(service)


def test_channel_search_query_keeps_distinct_topical_terms():
    from youtube_mcp.discovery.channels import channel_search_query

    tokens = (
        "Learn math programming and computer science for free 501 tax exempt charity We also"
    ).split()
    assert channel_search_query(tokens) == "Learn math programming computer science free"
    assert channel_search_query(["Python", "python", "PYTHON", "loops"]) == "Python loops"
    # Nothing topical: fall back to the first tokens instead of an empty search.
    assert channel_search_query(["the", "and", "2024"]) == "the and 2024"
