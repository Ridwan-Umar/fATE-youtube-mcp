"""Show the 40-minute playlist preview using the shared synthetic discovery catalog."""

import json
from pathlib import Path

from youtube_mcp.models import Video
from youtube_mcp.playlists.constraints import PlaylistConstraints
from youtube_mcp.playlists.selection import select_playlist


def main() -> None:
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/discovery/catalog.json"
    catalog = json.loads(path.read_text(encoding="utf-8"))
    videos = {record["id"]: Video.model_validate(record) for record in catalog["videos"]}
    candidates = [videos[item_id] for item_id in catalog["scenarios"]["playlist_edges"]]
    request = PlaylistConstraints(
        topic="python loops",
        max_total_seconds=40 * 60,
        max_video_seconds=20 * 60,
        audio_language="en",
    )
    print(select_playlist(request, candidates).model_dump_json(indent=2))


if __name__ == "__main__":
    main()
