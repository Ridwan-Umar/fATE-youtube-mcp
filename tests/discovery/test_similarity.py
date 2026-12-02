import math
from concurrent.futures import ThreadPoolExecutor
from itertools import permutations

import pytest

from youtube_mcp.config import MAX_CANDIDATE_VIDEOS
from youtube_mcp.discovery.contracts import MetadataScorer, TextDocument
from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.discovery.text import video_to_document
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError


@pytest.fixture
def scorer() -> MetadataScorer:
    return TfidfMetadataScorer()


def test_known_order_and_independently_calculated_cosine(scorer):
    documents = (
        TextDocument(item_id="unrelated", text="carrot"),
        TextDocument(item_id="partial", text="apple"),
        TextDocument(item_id="identical", text="apple banana"),
    )
    results = scorer.score("apple banana", documents)

    # Four corpus documents, including the query. Smoothed IDF = ln((1+n)/(1+df))+1.
    apple_idf = math.log(5 / 4) + 1
    banana_idf = math.log(5 / 3) + 1
    expected_partial = apple_idf / math.sqrt(apple_idf**2 + banana_idf**2)
    assert [result.item_id for result in results] == ["identical", "partial", "unrelated"]
    assert results[0].score == pytest.approx(1.0)
    assert results[1].score == pytest.approx(expected_partial)
    assert results[2].score == 0.0
    assert results[1].reason == "Matching metadata terms: apple."
    assert results[2].reason == "No shared metadata terms with the query."


def test_ties_and_permutations_do_not_depend_on_input_order(scorer):
    documents = (
        TextDocument(item_id="b", text="python loops"),
        TextDocument(item_id="a", text="python loops"),
        TextDocument(item_id="c", text="baking"),
    )
    expected = scorer.score("python loops", documents)
    assert [result.item_id for result in expected] == ["a", "b", "c"]
    for permutation in permutations(documents):
        assert scorer.score("python loops", permutation) == expected


def test_real_catalog_tie_uses_canonical_ids(scorer, discovery_catalog, discovery_videos):
    documents = [
        video_to_document(discovery_videos[item_id])
        for item_id in discovery_catalog["scenarios"]["equal_metadata"]
    ]
    result = scorer.score("python loops", documents)
    assert [item.item_id for item in result] == ["fATEvid0002", "fATEvid0003"]
    assert result[0].score == result[1].score


def test_missing_evidence_is_distinct_from_zero_and_sorted_last(scorer):
    documents = (
        TextDocument(item_id="missing-b", text="!!!"),
        TextDocument(item_id="zero", text="baking"),
        TextDocument(item_id="positive", text="python"),
        TextDocument(item_id="missing-a", text=""),
    )
    result = scorer.score("python", documents)
    assert [item.item_id for item in result] == ["positive", "zero", "missing-a", "missing-b"]
    assert result[0].score == pytest.approx(1.0)
    assert result[1].score == 0.0
    assert result[2].score is result[3].score is None
    assert "Insufficient evidence" in result[2].reason


def test_unusable_candidates_do_not_change_the_fitted_corpus(scorer):
    documents = [
        TextDocument(item_id="a", text="python"),
        TextDocument(item_id="b", text="loops"),
    ]
    expected = scorer.score("python loops", documents)
    result = scorer.score("python loops", [*documents, TextDocument(item_id="empty", text="")])
    assert result[:-1] == expected
    assert result[-1].score is None


def test_every_candidate_can_be_unscored(scorer):
    result = scorer.score(
        "python", [TextDocument(item_id="b", text="a !"), TextDocument(item_id="a", text="")]
    )
    assert [item.item_id for item in result] == ["a", "b"]
    assert all(item.score is None for item in result)


@pytest.mark.parametrize("query", ["", " \n\t", None, 42])
def test_invalid_query_is_rejected_even_without_candidates(scorer, query):
    with pytest.raises(YouTubeMcpError) as error:
        scorer.score(query, ())
    assert error.value.info.category is ErrorCategory.INVALID_INPUT
    assert error.value.info.recovery


@pytest.mark.parametrize("query", ["!!!", "a I x", "🙂"])
def test_query_with_no_usable_tokens_reports_insufficient_data(scorer, query):
    with pytest.raises(YouTubeMcpError) as error:
        scorer.score(query, ())
    assert error.value.info.category is ErrorCategory.INSUFFICIENT_DATA


def test_valid_query_without_candidates_returns_empty(scorer):
    assert scorer.score("python", ()) == ()


@pytest.mark.parametrize(
    "candidates",
    [None, "python", {"item_id": "a", "text": "python"}, ["python"]],
)
def test_invalid_candidate_structure_uses_shared_error(scorer, candidates):
    with pytest.raises(YouTubeMcpError) as error:
        scorer.score("python", candidates)
    assert error.value.info.category is ErrorCategory.INVALID_INPUT


def test_whitespace_id_is_invalid(scorer):
    with pytest.raises(YouTubeMcpError) as error:
        scorer.score("python", [TextDocument(item_id=" \t", text="python")])
    assert error.value.info.category is ErrorCategory.INVALID_INPUT


@pytest.mark.parametrize("second_text", ["python", "baking"])
def test_duplicate_ids_are_rejected_even_when_metadata_agrees(scorer, second_text):
    with pytest.raises(YouTubeMcpError) as error:
        scorer.score(
            "python",
            [TextDocument(item_id="a", text="python"), TextDocument(item_id="a", text=second_text)],
        )
    assert error.value.info.category is ErrorCategory.INVALID_INPUT


def test_candidate_limit_is_enforced_and_not_confused_with_result_limit(scorer):
    documents = [
        TextDocument(item_id=f"fATEvid{index:04d}", text="python loops")
        for index in range(MAX_CANDIDATE_VIDEOS)
    ]
    assert len(scorer.score("python", documents)) == MAX_CANDIDATE_VIDEOS
    with pytest.raises(YouTubeMcpError) as error:
        scorer.score("python", [*documents, TextDocument(item_id="extra", text="python")])
    assert error.value.info.category is ErrorCategory.INVALID_INPUT


def test_normalisation_and_reason_terms_are_documented_and_deterministic(scorer):
    result = scorer.score(
        "PYTHON, loops; lists functions",
        [TextDocument(item_id="a", text="FUNCTIONS lists loops python")],
    )
    assert result[0].score == pytest.approx(1.0)
    assert result[0].reason == "Matching metadata terms: functions, lists, loops."


def test_unicode_terms_are_supported_without_translation(scorer):
    results = scorer.score(
        "café 数据",
        [TextDocument(item_id="a", text="CAFÉ 数据"), TextDocument(item_id="b", text="cafe")],
    )
    assert results[0].score == pytest.approx(1.0)
    assert results[1].score == 0.0  # No accent stripping or inferred translation.


def test_calls_do_not_retain_other_queries_and_do_not_modify_inputs(scorer):
    documents = [
        TextDocument(item_id="a", text="python loops"),
        TextDocument(item_id="b", text="bread"),
    ]
    before = [document.model_dump() for document in documents]
    first = scorer.score("python", documents)
    assert scorer.score("bread", documents)[0].item_id == "b"
    assert scorer.score("python", documents) == first
    assert [document.model_dump() for document in documents] == before


def test_one_scorer_can_be_shared_by_concurrent_callers(scorer):
    documents = (TextDocument(item_id="a", text="python"), TextDocument(item_id="b", text="bread"))
    queries = ["python", "bread"] * 4
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda query: scorer.score(query, documents), queries))
    assert [result[0].item_id for result in results] == ["a", "b"] * 4


def test_scoring_does_not_apply_seed_or_playlist_filters(scorer, discovery_videos):
    ids = ["fATEvid0001", "fATEvid0005", "fATEvid0007", "fATEvid0008", "fATEvid0010"]
    documents = tuple(video_to_document(discovery_videos[item_id]) for item_id in ids)
    results = scorer.score(video_to_document(discovery_videos[ids[0]]).text, documents)
    assert {result.item_id for result in results} == set(ids)
    assert all(result.score is not None for result in results)


def test_reason_terms_favour_contributing_words_over_timestamp_numbers(scorer):
    # Live finding (2 Dec 2026): alphabetical choice explained real matches with "00, 03, 04".
    query = "learn python programming course 0:00 0:03 0:04 python python"
    result = scorer.score(
        query,
        [
            TextDocument(item_id="a", text="python course 0:00 0:03 0:04 python programming"),
            TextDocument(item_id="b", text="cooking 0:00"),
        ],
    )
    top = next(item for item in result if item.item_id == "a")
    assert top.reason == "Matching metadata terms: python, course, programming."


def test_reason_terms_skip_function_words_and_link_fragments(scorer):
    text = "the and to https com learning maths with python"
    (result,) = scorer.score(text, [TextDocument(item_id="a", text=text)])
    assert result.reason == "Matching metadata terms: learning, maths, python."
