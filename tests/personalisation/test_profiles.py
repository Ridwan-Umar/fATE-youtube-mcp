from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import AccessState, AccountContext, Channel, Source, Video
from youtube_mcp.personalisation.profiles import build_profile
from youtube_mcp.personalisation.sources import SourceSnapshot


def account(account_id="synthetic-account-a", state=AccessState.AUTHORISED):
    return AccountContext(account_id=account_id, access_state=state)


def snapshot(**kwargs):
    return SourceSnapshot(
        account_id="synthetic-account-a", collected_at=datetime(2026, 11, 25, tzinfo=UTC), **kwargs
    )


def video(item_id="video", **kwargs):
    return Video(id=item_id, title="Python", channel_id="channel", channel_name="Code", **kwargs)


def test_all_sources_and_deduplication(personal_catalog):
    row = personal_catalog["accounts"][0]
    data = {k: v for k, v in row.items() if k != "expected_unique_videos"}
    data["collected_at"] = personal_catalog["collected_at"]
    profile = build_profile(account(), SourceSnapshot.model_validate(data))
    assert profile.unique_video_count == 2
    assert profile.subscription_count == 1
    assert profile.text.count("Python loops") == 1
    assert "Lists exercises" in profile.text
    assert "Programming Algorithms tutorials" in profile.text
    assert profile.coverage.source_counts == {
        Source.LIKES: 1,
        Source.PLAYLISTS: 2,
        Source.SUBSCRIPTIONS: 1,
    }
    assert profile.coverage.truncated_sources == {Source.PLAYLISTS}
    assert profile.coverage.missing_fields["video_description"] == 1
    assert profile.unavailable_video_ids == {"a-deleted"}


def test_partial_and_empty_profiles():
    profile = build_profile(account(), snapshot(unavailable_sources={Source.LIKES}))
    assert profile.text == ""
    assert "seed" in profile.guidance
    assert Source.LIKES not in profile.coverage.source_counts
    assert profile.coverage.unavailable_sources == {Source.LIKES}


def test_combined_budget_counts_rows_before_deduplication():
    rows = tuple(video(str(i)) for i in range(499))
    profile = build_profile(
        account(),
        snapshot(
            likes=rows,
            subscriptions=(Channel(id="sub", name="Algorithms"),),
            playlists=(video("over-budget"),),
        ),
    )
    assert profile.unique_video_count == 499
    assert profile.subscription_count == 1
    assert profile.coverage.source_counts[Source.PLAYLISTS] == 0
    assert profile.coverage.truncated_sources == {Source.PLAYLISTS}
    assert "over-budget" in profile.source_video_ids
    repeated = build_profile(account(), snapshot(likes=(video(),) * 501))
    assert repeated.unique_video_count == 1
    assert repeated.coverage.truncated_sources == {Source.LIKES}


def test_first_metadata_wins_and_unavailable_ids_override():
    original = video()
    changed = original.model_copy(update={"title": "Changed"})
    profile = build_profile(account(), snapshot(likes=(original,), playlists=(changed,)))
    assert profile.text == "Python"
    profile = build_profile(
        account(), snapshot(likes=(original,), unavailable_video_ids={original.id})
    )
    assert profile.text == ""
    assert original.id in profile.source_video_ids


@pytest.mark.parametrize("state", [s for s in AccessState if s != AccessState.AUTHORISED])
def test_access_required(state):
    with pytest.raises(YouTubeMcpError) as exc:
        build_profile(account(state=state), snapshot())
    expected = (
        ErrorCategory.EXPIRED_ACCESS
        if state == AccessState.EXPIRED
        else (ErrorCategory.AUTHORISATION_REQUIRED)
    )
    assert exc.value.info.category == expected


def test_account_mismatch():
    with pytest.raises(YouTubeMcpError, match="different account"):
        build_profile(account("synthetic-account-b"), snapshot())


@pytest.mark.parametrize(
    "kwargs",
    [
        {"unavailable_sources": {Source.SEARCH}},
        {"unavailable_sources": {Source.LIKES}, "likes": (video(),)},
        {"unavailable_sources": {Source.LIKES}, "truncated_sources": {Source.LIKES}},
    ],
)
def test_inconsistent_source_coverage_rejected(kwargs):
    with pytest.raises(ValidationError):
        snapshot(**kwargs)
