"""Synthetic inputs only; not a substitute for the shared fake provider."""

import json
from pathlib import Path

import pytest

from youtube_mcp.models import AccessState, AccountContext, Video
from youtube_mcp.personalisation.sources import SourceSnapshot


@pytest.fixture
def personal_catalog():
    path = Path(__file__).resolve().parents[1] / "fixtures/personalisation/accounts.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def personal_accounts(personal_catalog):
    result = []
    for record in personal_catalog["accounts"]:
        data = {k: v for k, v in record.items() if k != "expected_unique_videos"}
        data["collected_at"] = personal_catalog["collected_at"]
        snapshot = SourceSnapshot.model_validate(data)
        account = AccountContext(
            account_id=snapshot.account_id, access_state=AccessState.AUTHORISED
        )
        result.append((account, snapshot))
    return result


@pytest.fixture
def candidate_videos(personal_catalog):
    return tuple(Video.model_validate(v) for v in personal_catalog["candidates"])
