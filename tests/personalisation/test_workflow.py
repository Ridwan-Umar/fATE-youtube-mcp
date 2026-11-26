from concurrent.futures import ThreadPoolExecutor
from unittest.mock import create_autospec

import pytest

from youtube_mcp.discovery.contracts import MetadataScorer
from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import AccessState, Collected, Coverage, PlaylistItem, PlaylistRef, Source
from youtube_mcp.personalisation.workflow import WorkflowStatus, recommend_for_topic
from youtube_mcp.providers.base import PublicReader
from youtube_mcp.providers.fake import FakeAccount, FakeListing, FakePublicData, FakeReadProvider


def test_missing_account_no_calls(provider_factory):
    provider = provider_factory()
    with pytest.raises(YouTubeMcpError) as exc:
        recommend_for_topic(None, "topic", provider, provider)
    assert exc.value.info.category == ErrorCategory.AUTHORISATION_REQUIRED
    assert not provider.calls


def test_scorer_preflight_failure_prevents_search(provider_factory, personal_accounts):
    provider = provider_factory()
    scorer = create_autospec(MetadataScorer, instance=True)
    failure = YouTubeMcpError(ErrorCategory.INVALID_INPUT, "Bad scorer input", "Check the contract")
    scorer.score.side_effect = failure
    with pytest.raises(YouTubeMcpError) as exc:
        recommend_for_topic(
            personal_accounts[0][0], "explicit topic", provider, provider, scorer=scorer
        )
    assert exc.value is failure
    assert not any(c.method.startswith("search_") for c in provider.calls)


def test_candidate_lookup_failure_stops_without_retry(provider_factory, personal_accounts):
    provider = provider_factory()
    public = create_autospec(PublicReader, instance=True)
    public.search_video_ids.side_effect = provider.search_video_ids
    public.get_channels.side_effect = provider.get_channels
    failure = YouTubeMcpError(ErrorCategory.RATE_LIMITED, "Rate limited", "Wait before retrying")

    def lookup(ids):
        if "candidate-code" in ids:
            raise failure
        return provider.get_videos(ids)

    public.get_videos.side_effect = lookup
    with pytest.raises(YouTubeMcpError) as exc:
        recommend_for_topic(personal_accounts[0][0], "explicit topic", provider, public)
    assert exc.value is failure
    assert public.search_video_ids.call_count == 1
    assert sum("candidate-code" in c.args[0] for c in public.get_videos.call_args_list) == 1


@pytest.fixture
def provider_factory(personal_accounts, candidate_videos):
    def make(*, searches=None, accounts=None, videos=None):
        configured = []
        channels = []
        for account, snapshot in personal_accounts:
            channels.extend(snapshot.subscriptions)
            configured.append(
                FakeAccount(
                    account_id=account.account_id,
                    likes=FakeListing(items=snapshot.likes),
                    subscriptions=FakeListing(items=tuple(c.id for c in snapshot.subscriptions)),
                    playlists=FakeListing(items=(PlaylistRef(id="saved", title="Saved"),)),
                    playlist_items={
                        "saved": FakeListing(items=(PlaylistItem(video_id="lost-source"),))
                    },
                )
            )
        return FakeReadProvider(
            collected_at="2026-11-26T12:00:00Z",
            accounts=configured if accounts is None else accounts,
            public=FakePublicData(
                videos=candidate_videos if videos is None else videos,
                channels=tuple(channels),
                video_searches={
                    "explicit topic": FakeListing(
                        items=(
                            "a-liked",
                            "b-liked",
                            "lost-source",
                            "candidate-code",
                            "candidate-code",
                            "candidate-bread",
                            "candidate-blank",
                            "candidate-deleted",
                        ),
                        truncated=True,
                    )
                }
                if searches is None
                else searches,
            ),
        )

    return make


def test_two_accounts_full_workflow(provider_factory, personal_accounts):
    provider = provider_factory()

    def run(pair):
        return recommend_for_topic(pair[0], " explicit topic ", provider, provider)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run, personal_accounts))
    assert [r.recommendations.items[0].video.id for r in results] == [
        "candidate-code",
        "candidate-bread",
    ]
    for result in results:
        assert result.status == WorkflowStatus.RANKED
        assert result.retrieval.duplicate_count == 1
        assert "lost-source" in result.retrieval.excluded_ids
        assert "lost-source" not in result.retrieval.requested_ids
        assert result.retrieval.search_coverage.truncated_sources == {Source.SEARCH}
        assert "candidate-deleted" in result.retrieval.unavailable_ids
        assert result.recommendations.source_coverage.truncated_sources == {Source.PLAYLISTS}
        assert result.warnings
    searches = [c for c in provider.calls if c.method == "search_video_ids"]
    assert len(searches) == 2
    assert all(c.arguments == ("explicit topic", 100) for c in searches)


@pytest.mark.parametrize("state", [s for s in AccessState if s != AccessState.AUTHORISED])
def test_denied_access_no_calls(provider_factory, personal_accounts, state):
    provider = provider_factory()
    account = personal_accounts[0][0].model_copy(update={"access_state": state})
    with pytest.raises(YouTubeMcpError):
        recommend_for_topic(account, "topic", provider, provider)
    assert not provider.calls


@pytest.mark.parametrize(
    "kwargs",
    [
        {"topic": ""},
        {"topic": "  "},
        {"topic": None},
        {"topic": 1},
        {"limit": 0},
        {"limit": 21},
        {"limit": True},
        {"limit": "2"},
        {"limit": 2.5},
        {"max_candidates": 0},
        {"max_candidates": 101},
        {"max_candidates": True},
        {"max_candidates": "5"},
        {"max_candidates": 3.5},
    ],
)
def test_invalid_inputs_no_reads(provider_factory, personal_accounts, kwargs):
    provider = provider_factory()
    args = {"topic": "topic"} | kwargs
    with pytest.raises(YouTubeMcpError) as exc:
        recommend_for_topic(personal_accounts[0][0], personal=provider, public=provider, **args)
    assert exc.value.info.category == ErrorCategory.INVALID_INPUT
    assert not provider.calls


@pytest.mark.parametrize("title,expected", [("", "empty_profile"), ("! C", "insufficient_profile")])
def test_empty_interests_skip_search(provider_factory, personal_accounts, title, expected):
    account, snapshot = personal_accounts[0]
    video = snapshot.likes[0].model_copy(update={"title": title, "description": None, "tags": None})
    provider = provider_factory(
        accounts=[
            FakeAccount(
                account_id=account.account_id,
                likes=FakeListing(items=(video,)),
                subscriptions=FakeListing(),
                playlists=FakeListing(),
            )
        ]
    )
    result = recommend_for_topic(account, "explicit topic", provider, provider)
    assert result.status == expected
    assert result.retrieval is None
    assert "seed" in result.recommendations.guidance
    assert not any(c.method.startswith("search_") for c in provider.calls)
    if title:
        assert result.recommendations.error.category == ErrorCategory.INSUFFICIENT_DATA


@pytest.mark.parametrize(
    "searches,expected",
    [
        ({}, "search_unavailable"),
        ({"explicit topic": FakeListing()}, "no_candidates"),
        ({"explicit topic": FakeListing(items=("a-liked", "lost-source"))}, "no_candidates"),
    ],
)
def test_empty_and_unavailable_search_differ(
    provider_factory, personal_accounts, searches, expected
):
    provider = provider_factory(searches=searches)
    result = recommend_for_topic(personal_accounts[0][0], "explicit topic", provider, provider)
    assert result.status == expected
    assert result.retrieval is not None
    assert result.retrieval.lookup_coverage is None
    assert not result.recommendations.items


@pytest.mark.parametrize("unavailable", [False, True])
def test_lookup_unresolved_coverage_preserved(provider_factory, personal_accounts, unavailable):
    personal = provider_factory()
    public = create_autospec(PublicReader, instance=True)
    public.get_videos.side_effect = personal.get_videos
    public.get_channels.side_effect = personal.get_channels
    public.search_video_ids.side_effect = personal.search_video_ids
    original = personal.get_videos

    def lookup(ids):
        if "candidate-code" not in ids:
            return original(ids)
        return Collected(
            items=(),
            coverage=Coverage(
                source_counts={} if unavailable else {Source.VIDEO_LOOKUP: 0},
                unavailable_sources={Source.VIDEO_LOOKUP} if unavailable else set(),
                truncated_sources=set() if unavailable else {Source.VIDEO_LOOKUP},
                collected_at="2026-11-26T12:00:00Z",
            ),
        )

    public.get_videos.side_effect = lookup
    result = recommend_for_topic(personal_accounts[0][0], "explicit topic", personal, public)
    assert result.status == ("lookup_unavailable" if unavailable else "no_candidates")
    assert "candidate-code" in result.retrieval.unresolved_ids
    assert result.retrieval.lookup_coverage is not None
    assert result.warnings


@pytest.mark.parametrize("method", ["list_liked_videos", "search_video_ids", "get_videos"])
@pytest.mark.parametrize(
    "category",
    [ErrorCategory.QUOTA_EXCEEDED, ErrorCategory.EXPIRED_ACCESS, ErrorCategory.RATE_LIMITED],
)
def test_fatal_failures_no_retry(provider_factory, personal_accounts, method, category):
    provider = provider_factory()
    provider.inject_failure(method, category)
    with pytest.raises(YouTubeMcpError) as exc:
        recommend_for_topic(personal_accounts[0][0], "explicit topic", provider, provider)
    assert exc.value.info.category == category
    assert provider.calls[-1].method == method
    assert sum(c.method == method for c in provider.calls) == 1


def test_limits_and_scorer_preflight(provider_factory, personal_accounts, candidate_videos):
    videos = tuple(candidate_videos[0].model_copy(update={"id": f"v{i:03}"}) for i in range(105))
    provider = provider_factory(
        videos=videos,
        searches={"explicit topic": FakeListing(items=tuple(v.id for v in reversed(videos)))},
    )
    scorer = create_autospec(MetadataScorer, instance=True)
    scorer.score.side_effect = TfidfMetadataScorer().score
    result = recommend_for_topic(
        personal_accounts[0][0],
        "explicit topic",
        provider,
        provider,
        limit=3,
        max_candidates=100,
        scorer=scorer,
    )
    assert len(result.recommendations.items) == 3
    assert result.retrieval.search_limit == 100
    assert result.recommendations.candidate_coverage.scored == 100
    assert result.recommendations.candidate_coverage.omitted_by_result_limit == 97
    assert len(scorer.score.call_args_list) == 2
    assert scorer.score.call_args_list[0].args[1] == ()
    assert len(scorer.score.call_args_list[1].args[1]) == 100
    assert [i.video.id for i in result.recommendations.items] == ["v005", "v006", "v007"]


@pytest.mark.parametrize("item_id,unscored", [("candidate-bread", 0), ("candidate-blank", 1)])
def test_zero_overlap_distinct_from_unscored(
    provider_factory, personal_accounts, item_id, unscored
):
    provider = provider_factory(searches={"explicit topic": FakeListing(items=(item_id,))})
    result = recommend_for_topic(personal_accounts[0][0], "explicit topic", provider, provider)
    assert result.status == "no_matches"
    assert result.recommendations.candidate_coverage.unscored == unscored
    assert result.recommendations.candidate_coverage.zero_overlap == 1 - unscored
    assert ("insufficient text" in result.recommendations.guidance) == bool(unscored)
