from itertools import combinations

import pytest

from youtube_mcp.config import MAX_PLAYLIST_DURATION_SECONDS, MAX_PLAYLIST_ITEMS
from youtube_mcp.errors import ErrorCategory
from youtube_mcp.playlists.selection import select_playlist


def test_real_ranking_then_id_and_remaining_time(constraints, video):
    exact = video.model_copy(update={"id": "z", "title": "python", "duration_seconds": 1100})
    first_tie = video.model_copy(update={"id": "a", "duration_seconds": 900})
    second_tie = video.model_copy(update={"id": "b", "duration_seconds": 900})
    unrelated = video.model_copy(update={"id": "bread", "title": "Bread baking"})
    textless = video.model_copy(update={"id": "empty", "title": ""})
    rows = [second_tie, unrelated, textless, first_tie, exact]
    preview = select_playlist(constraints, rows)
    assert select_playlist(constraints, rows[::-1]) == preview
    assert preview.status == "preview" and preview.error is None
    assert [(item.video_id, item.duration_seconds) for item in preview.items] == [
        ("z", 1100),
        ("a", 900),
    ]
    assert preview.items[0].score > preview.items[1].score > 0
    assert all("python" in item.reason for item in preview.items)
    assert (preview.total_seconds, preview.unused_seconds) == (2000, 400)
    assert [(row.video_id, row.reason) for row in preview.exclusions] == [
        ("b", "total_duration_limit"),
        ("bread", "no_topic_overlap"),
        ("empty", "unscored_metadata"),
    ]
    assert preview.model_dump(mode="json")["status"] == "preview"
    assert "may be inaccurate" in preview.language_note


def test_exact_total_can_require_skipping_the_top_video(constraints, video):
    rows = [
        video.model_copy(update={"id": name, "duration_seconds": mins * 60})
        for name, mins in (("a", 9), ("b", 6), ("c", 4))
    ]
    request = constraints.model_copy(update={"min_total_seconds": 600, "max_total_seconds": 600})
    preview = select_playlist(request, rows)
    assert [item.video_id for item in preview.items] == ["b", "c"]
    assert (preview.total_seconds, preview.unused_seconds) == (600, 0)
    assert [(row.video_id, row.reason) for row in preview.exclusions] == [
        ("a", "total_duration_range")
    ]
    failure = select_playlist(request.model_copy(update={"max_items": 1}), rows)
    assert failure.error.category == ErrorCategory.UNSATISFIED_CONSTRAINTS
    assert failure.items == () and failure.total_seconds == 0
    assert failure.unused_seconds == 600 and failure.error.recovery


def test_item_limit_is_distinct_from_discovery_limit(constraints, video):
    rows = [
        video.model_copy(update={"id": f"item-{i:02}", "duration_seconds": 1}) for i in range(100)
    ]
    request = constraints.model_copy(update={"min_total_seconds": MAX_PLAYLIST_ITEMS})
    preview = select_playlist(request, rows)
    assert [item.video_id for item in preview.items] == [
        row.id for row in rows[:MAX_PLAYLIST_ITEMS]
    ]
    assert len(preview.exclusions) == 100 - MAX_PLAYLIST_ITEMS
    assert {row.reason for row in preview.exclusions} == {"item_limit"}


def test_single_item_at_24_hour_ceiling(constraints, video):
    ceiling = MAX_PLAYLIST_DURATION_SECONDS
    request = constraints.model_copy(
        update={
            "min_total_seconds": ceiling,
            "max_total_seconds": ceiling,
            "max_video_seconds": ceiling,
        }
    )
    preview = select_playlist(request, [video.model_copy(update={"duration_seconds": ceiling})])
    assert preview.status == "preview" and preview.total_seconds == ceiling
    assert preview.unused_seconds == 0


def test_empty_and_tokenless_queries_have_different_recovery(constraints):
    no_matches = select_playlist(constraints, [])
    no_terms = select_playlist(constraints.model_copy(update={"topic": "!"}), [])
    assert no_matches.status == ErrorCategory.UNSATISFIED_CONSTRAINTS
    assert no_terms.status == ErrorCategory.INSUFFICIENT_DATA
    assert no_matches.error.recovery != no_terms.error.recovery
    assert not no_matches.items and not no_terms.items


@pytest.mark.parametrize("max_items", [1, 2, 4])
def test_range_selection_matches_exhaustive_subsets(constraints, video, max_items):
    # Equal relevance makes a..d the rank order. Enumerate every subset independently.
    durations = (9, 6, 4, 3)
    ids = ("a", "b", "c", "d")
    rows = [
        video.model_copy(update={"id": name, "duration_seconds": t})
        for name, t in zip(ids, durations, strict=True)
    ]
    subsets = [
        (set(indices), sum(durations[i] for i in indices))
        for k in range(1, max_items + 1)
        for indices in combinations(range(len(rows)), k)
    ]
    for minimum, maximum in ((1, 1), (3, 13), (6, 8), (7, 7), (10, 10), (11, 14), (19, 22)):
        request = constraints.model_copy(
            update={
                "min_total_seconds": minimum,
                "max_total_seconds": maximum,
                "max_items": max_items,
            }
        )
        feasible = [subset for subset, total in subsets if minimum <= total <= maximum]
        best = max(
            feasible, key=lambda subset: tuple(i in subset for i in range(len(rows))), default=set()
        )
        actual = select_playlist(request, rows)
        assert [item.video_id for item in actual.items] == [
            name for i, name in enumerate(ids) if i in best
        ]
        assert (actual.error is None) == bool(feasible)
