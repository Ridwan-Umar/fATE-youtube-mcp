from youtube_mcp import config


def test_limits_match_the_srs():
    assert config.MAX_DISCOVERY_RESULTS == 20
    assert config.MAX_CANDIDATE_VIDEOS == 100
    assert config.MAX_PERSONAL_SOURCE_ITEMS == 500
    assert config.MAX_PLAYLIST_ITEMS == 50
    assert config.MAX_PLAYLIST_DURATION_SECONDS == 86_400
    assert config.DEFAULT_PLAYLIST_PRIVACY == "private"
    assert config.DAILY_QUOTA_UNITS == 10_000
    assert config.API_ATTEMPT_TIMEOUT_SECONDS == 10
    assert config.MAX_SAFE_READ_RETRIES == 2
    assert config.TOOL_DEADLINE_SECONDS == 60
