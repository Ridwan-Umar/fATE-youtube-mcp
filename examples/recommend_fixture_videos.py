"""Run both synthetic accounts through the real profile/scoring/response workflow."""

import json
from pathlib import Path

from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.models import AccessState, AccountContext, Video
from youtube_mcp.personalisation.recommendations import recommend_videos
from youtube_mcp.personalisation.sources import SourceSnapshot


def main() -> None:
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/personalisation/accounts.json"
    catalog = json.loads(path.read_text(encoding="utf-8"))
    candidates = tuple(Video.model_validate(v) for v in catalog["candidates"])
    scorer = TfidfMetadataScorer()
    for record in catalog["accounts"]:
        data = {k: v for k, v in record.items() if k != "expected_unique_videos"}
        data["collected_at"] = catalog["collected_at"]
        snapshot = SourceSnapshot.model_validate(data)
        account = AccountContext(
            account_id=snapshot.account_id, access_state=AccessState.AUTHORISED
        )
        result = recommend_videos(account, snapshot, candidates, scorer)
        print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
