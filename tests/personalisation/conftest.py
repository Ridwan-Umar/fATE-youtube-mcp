"""Synthetic inputs only; not a substitute for the shared fake provider."""

import json
from pathlib import Path

import pytest


@pytest.fixture
def personal_catalog():
    path = Path(__file__).resolve().parents[1] / "fixtures/personalisation/accounts.json"
    return json.loads(path.read_text(encoding="utf-8"))
