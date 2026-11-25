from concurrent.futures import ThreadPoolExecutor
from unittest.mock import create_autospec

import pytest

from youtube_mcp.discovery.contracts import MetadataScorer, SimilarityScore
from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import AccessState, Availability, Source
from youtube_mcp.personalisation.recommendations import recommend_videos
from youtube_mcp.personalisation.sources import SourceSnapshot


def test_mock_contract_exclusions_reasons_and_coverage(personal_accounts, candidate_videos):
    account, snapshot = personal_accounts[0]
    scorer = create_autospec(MetadataScorer, instance=True, spec_set=True)
    scorer.score.return_value = (
        SimilarityScore(item_id="candidate-code", score=0.6, reason="Shared term: python"),
        SimilarityScore(item_id="candidate-bread", score=0, reason="No overlap"),
        SimilarityScore(item_id="candidate-blank", score=None, reason="No text"),
    )
    candidates = (*candidate_videos, candidate_videos[0], snapshot.likes[0])
    result = recommend_videos(account, snapshot, candidates, scorer)
    scorer.score.assert_called_once()
    query, docs = scorer.score.call_args.args
    assert "Algorithms" in query
    assert [d.item_id for d in docs] == ["candidate-code", "candidate-bread", "candidate-blank"]
    assert len(result.items) == 1
    item = result.items[0]
    assert item.video == candidate_videos[0]
    assert item.rank == 1 and item.score == 0.6
    assert item.reason == "Shared term: python"
    assert item.url.endswith("?v=candidate-code")
    assert result.candidate_coverage.duplicates == 1
    assert result.candidate_coverage.excluded_source == 1
    assert result.candidate_coverage.excluded_unavailable == 1
    assert result.candidate_coverage.zero_overlap == 1
    assert result.candidate_coverage.unscored == 1
    assert result.source_coverage.truncated_sources == {Source.PLAYLISTS}


def test_real_scorer_two_accounts_repeat_and_concurrent(personal_accounts, candidate_videos):
    scorer = TfidfMetadataScorer()

    def run(index):
        return recommend_videos(*personal_accounts[index], candidate_videos, scorer)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run, [0, 1, 0, 1]))
    assert results[0] == results[2]
    assert results[1] == results[3]
    assert [item.video.id for item in results[0].items] == ["candidate-code"]
    assert [item.video.id for item in results[1].items] == ["candidate-bread"]
    assert "python" in results[0].items[0].reason
    assert results[1].source_coverage.unavailable_sources == {Source.PLAYLISTS}
    assert results[0].account_id != results[1].account_id


@pytest.mark.parametrize("state", [s for s in AccessState if s != AccessState.AUTHORISED])
def test_denied_workflow_never_calls_scorer(personal_accounts, candidate_videos, state):
    account, snapshot = personal_accounts[0]
    scorer = create_autospec(MetadataScorer, instance=True)
    with pytest.raises(YouTubeMcpError):
        recommend_videos(
            account.model_copy(update={"access_state": state}), snapshot, candidate_videos, scorer
        )
    scorer.score.assert_not_called()


def test_cross_account_sources_rejected_before_scoring(personal_accounts, candidate_videos):
    scorer = create_autospec(MetadataScorer, instance=True)
    with pytest.raises(YouTubeMcpError, match="different account"):
        recommend_videos(personal_accounts[0][0], personal_accounts[1][1], candidate_videos, scorer)
    scorer.score.assert_not_called()


def test_blank_profile_skips_scoring(personal_accounts, candidate_videos):
    account, snapshot = personal_accounts[0]
    empty = SourceSnapshot(account_id=account.account_id, collected_at=snapshot.collected_at)
    scorer = create_autospec(MetadataScorer, instance=True)
    result = recommend_videos(account, empty, candidate_videos, scorer)
    assert not result.items and "seed" in result.guidance
    assert result.candidate_coverage.scored == 0
    scorer.score.assert_not_called()


def test_tokenless_profile_returns_recoverable_response(personal_accounts, candidate_videos):
    account, snapshot = personal_accounts[0]
    empty_tokens = SourceSnapshot(
        account_id=account.account_id,
        collected_at=snapshot.collected_at,
        likes=(
            snapshot.likes[0].model_copy(
                update={"title": "! C", "description": None, "tags": None}
            ),
        ),
    )
    result = recommend_videos(account, empty_tokens, candidate_videos, TfidfMetadataScorer())
    assert not result.items and "seed" in result.guidance
    assert result.error.category == ErrorCategory.INSUFFICIENT_DATA


def test_candidate_cap_separate_from_result_limit(personal_accounts, candidate_videos):
    candidates = tuple(
        candidate_videos[0].model_copy(update={"id": f"c{i:03}"}) for i in range(105)
    )
    scorer = create_autospec(MetadataScorer, instance=True)
    scorer.score.side_effect = lambda query, docs: tuple(
        SimilarityScore(item_id=d.item_id, score=0.5, reason="Shared term: python") for d in docs
    )
    result = recommend_videos(*personal_accounts[0], candidates, scorer, limit=3)
    assert len(scorer.score.call_args.args[1]) == 100
    assert len(result.items) == 3
    assert result.candidate_coverage.omitted_by_cap == 5
    assert result.candidate_coverage.omitted_by_result_limit == 97
    assert result.candidate_coverage.scored == 100
    default_result = recommend_videos(*personal_accounts[0], candidates, TfidfMetadataScorer())
    assert len(default_result.items) == 20
    assert [i.video.id for i in default_result.items] == [f"c{i:03}" for i in range(20)]


@pytest.mark.parametrize("limit", [0, 21, -1, True, 1.5, "2"])
def test_invalid_limits_do_not_score(personal_accounts, candidate_videos, limit):
    scorer = create_autospec(MetadataScorer, instance=True)
    with pytest.raises(YouTubeMcpError) as exc:
        recommend_videos(*personal_accounts[0], candidate_videos, scorer, limit=limit)
    assert exc.value.info.category == ErrorCategory.INVALID_INPUT
    scorer.score.assert_not_called()


def test_unavailable_conflict_and_explicit_ids_override(personal_accounts, candidate_videos):
    good = candidate_videos[0]
    deleted = good.model_copy(update={"availability": Availability.UNAVAILABLE})
    scorer = create_autospec(MetadataScorer, instance=True)
    result = recommend_videos(
        *personal_accounts[0],
        (good, deleted, candidate_videos[1]),
        scorer,
        unavailable_candidate_ids={candidate_videos[1].id},
    )
    assert not result.items and "candidate set" in result.guidance
    assert result.candidate_coverage.excluded_unavailable == 2
    scorer.score.assert_not_called()


def test_zero_and_unscored_only_offer_guidance(personal_accounts, candidate_videos):
    result = recommend_videos(*personal_accounts[0], candidate_videos[1:3], TfidfMetadataScorer())
    assert not result.items and "No candidates" in result.guidance
    assert result.candidate_coverage.zero_overlap == 1
    assert result.candidate_coverage.unscored == 1


def test_other_scorer_errors_preserve_category_and_recovery(personal_accounts, candidate_videos):
    scorer = create_autospec(MetadataScorer, instance=True)
    failure = YouTubeMcpError(ErrorCategory.INVALID_INPUT, "Bad candidates", "Correct metadata")
    scorer.score.side_effect = failure
    with pytest.raises(YouTubeMcpError) as exc:
        recommend_videos(*personal_accounts[0], candidate_videos, scorer)
    assert exc.value is failure


def test_source_beyond_budget_is_still_excluded(personal_accounts, candidate_videos):
    account, snapshot = personal_accounts[0]
    data = snapshot.model_copy(
        update={
            "likes": (snapshot.likes[0],) * 500,
            "playlists": (candidate_videos[0],),
        }
    )
    scorer = create_autospec(MetadataScorer, instance=True)
    result = recommend_videos(account, data, (candidate_videos[0],), scorer)
    assert result.candidate_coverage.excluded_source == 1
    scorer.score.assert_not_called()
