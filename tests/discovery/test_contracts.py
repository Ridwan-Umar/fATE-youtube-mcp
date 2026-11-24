"""Validate interchange values and the handoff mock; no real similarity is computed."""

from unittest.mock import create_autospec

import pytest
from pydantic import ValidationError

from youtube_mcp.discovery.contracts import MetadataScorer, SimilarityScore, TextDocument


@pytest.mark.parametrize("score", [-0.01, 1.01, float("nan"), float("inf"), -float("inf")])
def test_scores_reject_values_outside_the_finite_unit_interval(score):
    with pytest.raises(ValidationError):
        SimilarityScore(item_id="fATEvid0002", score=score, reason="Fixture reason")


@pytest.mark.parametrize("score", [None, 0.0, 0.5, 1.0])
def test_scores_preserve_missing_zero_and_boundary_values_in_json(score):
    result = SimilarityScore(item_id="fATEvid0002", score=score, reason="Fixture reason")
    restored = SimilarityScore.model_validate_json(result.model_dump_json())
    assert restored.score == score


def test_document_allows_no_text_but_not_missing_identity():
    assert TextDocument(item_id="fATEvid0006", text="").text == ""
    with pytest.raises(ValidationError):
        TextDocument(item_id="", text="Python")


def test_handoff_mock_uses_the_proposed_signature(discovery_videos):
    video = discovery_videos["fATEvid0002"]
    document = TextDocument(
        item_id=video.id,
        text=" ".join(
            part for part in (video.title, video.description, *(video.tags or ())) if part
        ),
    )
    scorer = create_autospec(MetadataScorer, instance=True)
    expected = (
        SimilarityScore(item_id=video.id, score=0.75, reason="TEST STUB: manually assigned score"),
    )
    scorer.score.return_value = expected

    assert scorer.score("python loops", (document,)) == expected
    scorer.score.assert_called_once_with("python loops", (document,))
    with pytest.raises(TypeError):
        scorer.score("python loops")
