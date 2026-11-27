"""Show each writer outcome and a refused reservation, offline.

Run: uv run --locked python examples/fake_write_outcomes.py

The costs below are synthetic. Actual YouTube method costs must be verified before
live use (SRS 5.5).
"""

from youtube_mcp.errors import YouTubeMcpError
from youtube_mcp.infrastructure.quota import QuotaLedger
from youtube_mcp.models import AccessState, AccountContext, Video
from youtube_mcp.providers.fake import FakeAccount, FakeProvider, FakePublicData, WriteFault

COSTS = {"create_playlist": 50, "insert_playlist_item": 50}
ACCOUNT = AccountContext(account_id="demo", access_state=AccessState.AUTHORISED)
VIDEO = Video(id="v1", title="Lesson", channel_id="c1", channel_name="Teacher")


def new_provider() -> FakeProvider:
    return FakeProvider(
        collected_at="2026-11-27T12:00:00Z",
        public=FakePublicData(videos=(VIDEO,)),
        accounts=[FakeAccount(account_id="demo")],
    )


def attempt(label: str, fault: WriteFault | None) -> None:
    provider = new_provider()
    if fault is not None:
        provider.inject_write_fault("create_playlist", fault)
    ledger = QuotaLedger(COSTS, budget_units=1_000)
    with ledger.reserve(ACCOUNT, {"create_playlist": 1}) as reservation:
        result = provider.create_playlist(
            ACCOUNT, "Lessons", "", "private", reservation=reservation
        )
    evidence = [p.id for p in provider.list_playlists(ACCOUNT, 50).items]
    print(f"{label:<24} {result.model_dump_json(exclude_none=True)}")
    print(f"{'':<24} attempts={len(provider.calls) - 1} playlists after={evidence}")


def refused() -> None:
    provider = new_provider()
    ledger = QuotaLedger(COSTS, budget_units=149)
    try:
        ledger.reserve(ACCOUNT, {"create_playlist": 1, "insert_playlist_item": 2})
    except YouTubeMcpError as error:
        print(f"{'refused reservation':<24} {error.info.category.value}: {error.info.message}")
    print(f"{'':<24} provider calls={len(provider.calls)}")


if __name__ == "__main__":
    attempt("succeeded", None)
    attempt("failed", WriteFault.FAIL)
    attempt("uncertain, applied", WriteFault.TIMEOUT_AFTER_EFFECT)
    attempt("uncertain, not applied", WriteFault.TIMEOUT_BEFORE_EFFECT)
    refused()
