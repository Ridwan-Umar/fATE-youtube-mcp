"""Two synthetic accounts: collection -> explicit topic search -> real ranking."""

import json
from pathlib import Path

from youtube_mcp.models import (
    AccessState,
    AccountContext,
    Channel,
    PlaylistItem,
    PlaylistRef,
    Video,
)
from youtube_mcp.personalisation.workflow import recommend_for_topic
from youtube_mcp.providers.fake import FakeAccount, FakeListing, FakePublicData, FakeReadProvider


def main() -> None:
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/personalisation/accounts.json"
    catalog = json.loads(path.read_text(encoding="utf-8"))
    videos = {v["id"]: Video.model_validate(v) for v in catalog["candidates"]}
    channels = {}
    accounts = []
    for row in catalog["accounts"]:
        videos.update({v["id"]: Video.model_validate(v) for v in row["likes"] + row["playlists"]})
        channels.update({c["id"]: Channel.model_validate(c) for c in row["subscriptions"]})
        accounts.append(
            FakeAccount(
                account_id=row["account_id"],
                likes=FakeListing(items=tuple(Video.model_validate(v) for v in row["likes"])),
                subscriptions=FakeListing(items=tuple(c["id"] for c in row["subscriptions"])),
                playlists=None
                if "playlists" in row["unavailable_sources"]
                else FakeListing(items=(PlaylistRef(id="saved", title="Saved"),)),
                playlist_items={
                    "saved": FakeListing(
                        items=tuple(PlaylistItem(video_id=v["id"]) for v in row["playlists"])
                        + tuple(PlaylistItem(video_id=i) for i in row["unavailable_video_ids"]),
                        truncated="playlists" in row["truncated_sources"],
                    )
                },
            )
        )
    provider = FakeReadProvider(
        collected_at=catalog["collected_at"],
        accounts=accounts,
        public=FakePublicData(
            videos=tuple(videos.values()),
            channels=tuple(channels.values()),
            video_searches={"practice": FakeListing(items=tuple(videos))},
        ),
    )
    for row in catalog["accounts"]:
        account = AccountContext(account_id=row["account_id"], access_state=AccessState.AUTHORISED)
        print(
            recommend_for_topic(account, "practice", provider, provider).model_dump_json(indent=2)
        )


if __name__ == "__main__":
    main()
