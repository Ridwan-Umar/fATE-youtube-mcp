"""Check shared-fixture integrity and edge-case coverage, not an unbuilt ranking algorithm."""

import re

from youtube_mcp.models import Availability, LiveStatus


def test_catalog_has_unique_canonical_shaped_ids_and_resolved_channels(
    discovery_catalog, discovery_videos, discovery_channels
):
    assert discovery_catalog["schema_version"] == 1
    assert len(discovery_videos) == len(discovery_catalog["videos"])
    assert len(discovery_channels) == len(discovery_catalog["channels"])
    assert discovery_catalog["seed_video_id"] in discovery_videos
    for video in discovery_videos.values():
        assert re.fullmatch(r"[A-Za-z0-9_-]{11}", video.id)
        assert video.channel_id in discovery_channels
    for channel in discovery_channels.values():
        assert re.fullmatch(r"UC[A-Za-z0-9_-]{22}", channel.id)


def test_all_scenario_references_resolve_and_duplicate_case_is_preserved(
    discovery_catalog, discovery_videos
):
    for ids in discovery_catalog["scenarios"].values():
        assert set(ids) <= discovery_videos.keys()
    ids = discovery_catalog["scenarios"]["seed_and_duplicates"]
    assert discovery_catalog["seed_video_id"] in ids
    assert len(ids) > len(set(ids))


def test_equal_metadata_case_can_exercise_id_tie_breaking(discovery_catalog, discovery_videos):
    ids = discovery_catalog["scenarios"]["equal_metadata"]
    first, second = (discovery_videos[item_id] for item_id in ids)
    assert first.id != second.id
    assert ids != sorted(ids)
    assert (first.title, first.description, first.tags) == (
        second.title,
        second.description,
        second.tags,
    )


def test_absent_and_empty_metadata_remain_distinct(discovery_videos, discovery_channels):
    missing = discovery_videos["fATEvid0005"]
    empty = discovery_videos["fATEvid0006"]
    assert missing.title
    assert missing.description is None and missing.tags is None
    assert missing.duration_seconds is None and missing.declared_audio_language is None
    assert empty.title == empty.description == ""
    assert empty.tags == ()
    assert any(
        channel.description is None and channel.uploads_playlist_id is None
        for channel in discovery_channels.values()
    )


def test_playlist_fixture_has_boundaries_and_ineligible_cases(discovery_catalog, discovery_videos):
    items = [
        discovery_videos[item_id] for item_id in discovery_catalog["scenarios"]["playlist_edges"]
    ]
    durations = [video.duration_seconds for video in items]
    assert durations.count(1200) == 2  # Two 20-minute items reach a 40-minute total.
    assert 1500 in durations  # Must fail a 20-minute individual limit.
    assert None in durations
    assert {video.declared_audio_language for video in items} >= {"en", "hi", None}
    assert {video.live_status for video in items} >= {
        LiveStatus.NOT_LIVE,
        LiveStatus.LIVE,
        LiveStatus.UPCOMING,
        LiveStatus.UNKNOWN,
    }
    assert {video.availability for video in items} >= {
        Availability.AVAILABLE,
        Availability.UNAVAILABLE,
        Availability.UNKNOWN,
    }
