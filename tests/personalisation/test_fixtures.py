from youtube_mcp.models import Channel, Video


def test_two_account_sources_follow_shared_models(personal_catalog):
    accounts = personal_catalog["accounts"]
    assert len({a["account_id"] for a in accounts}) == 2
    video_sets = []
    for account in accounts:
        videos = [Video.model_validate(v) for v in account["likes"] + account["playlists"]]
        channels = [Channel.model_validate(c) for c in account["subscriptions"]]
        ids = {v.id for v in videos}
        assert len(ids) == account["expected_unique_videos"]
        assert len(channels) == 1
        video_sets.append(ids)
    assert video_sets[0].isdisjoint(video_sets[1])
    candidates = [Video.model_validate(v) for v in personal_catalog["candidates"]]
    assert len({v.id for v in candidates}) == 4
