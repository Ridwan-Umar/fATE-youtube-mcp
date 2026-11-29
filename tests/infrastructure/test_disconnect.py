"""Runtime disconnection: verified deletion of every local store, and blocking on failure.

Covers the handoff task "wire proposal/progress deletion into disconnect": tokens, cached
metadata, playlist proposals (with versions) and creation progress are deleted for one
account only, and an unverified deletion blocks the account until a retry succeeds.
"""

import json
import sqlite3
from datetime import UTC, datetime

import pytest

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.auth import READ_SCOPE, Access, StoredState
from youtube_mcp.infrastructure.quota import YOUTUBE_UNIT_COSTS, QuotaLedger
from youtube_mcp.models import AccessState, AccountContext, Availability, LiveStatus, Video
from youtube_mcp.playlists.constraints import PlaylistConstraints
from youtube_mcp.playlists.creation import PlaylistCreationService, _receipt_for_verified_client
from youtube_mcp.playlists.selection import select_playlist
from youtube_mcp.providers.fake import FakeAccount, FakeProvider, FakePublicData
from youtube_mcp.runtime import Settings, build_runtime

MAIN = AccountContext(account_id="main", access_state=AccessState.AUTHORISED)
OTHER = AccountContext(account_id="other", access_state=AccessState.AUTHORISED)
COLLECTED = datetime(2026, 11, 29, 12, tzinfo=UTC)
VIDEO = Video(
    id="one",
    title="Python loops",
    channel_id="channel",
    channel_name="Fixture channel",
    duration_seconds=1200,
    declared_audio_language="en-US",
    availability=Availability.AVAILABLE,
    live_status=LiveStatus.NOT_LIVE,
)
CONSTRAINTS = PlaylistConstraints(
    topic="python", max_total_seconds=2400, max_video_seconds=1200, audio_language="en"
)


def stored_token(refresh_token="r"):
    return json.dumps(
        {
            "refresh_token": refresh_token,
            "client_id": "client.apps.googleusercontent.com",
            "client_secret": "client-secret",
            "token_uri": "https://oauth2.googleapis.com/token",
            "scopes": [READ_SCOPE],
        }
    )


class Approve:
    """A simulated human approval. Not evidence of a real client confirmation path."""

    def confirm(self, request):
        return _receipt_for_verified_client(request, issued_at=COLLECTED)


@pytest.fixture
def runtime(tmp_path):
    made = build_runtime(Settings(data_dir=tmp_path / "data"))
    yield made
    made.close()


def seed(runtime, account):
    """Token, a cache entry, a proposal and a completed creation for one account."""
    runtime.auth.tokens.save(account.account_id, stored_token())
    runtime.cache.put(account, "listing", "likes:5", [1])
    selection = select_playlist(CONSTRAINTS, (VIDEO,))
    proposal = runtime.proposals.create(account, selection, title="Lessons")
    provider = FakeProvider(
        collected_at=COLLECTED,
        public=FakePublicData(videos=(VIDEO,)),
        accounts=[FakeAccount(account_id=account.account_id)],
    )
    service = PlaylistCreationService(
        provider,
        runtime.proposals,
        QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=10_000),
        Approve(),
        preflight_write_access=lambda _account: None,
    )
    result = service.create(account, proposal.proposal_id, expected_version=1)
    assert result.status == "completed"
    return proposal


def creation_rows(runtime, account_id):
    return runtime.proposals._connection.execute(
        "SELECT COUNT(*) FROM playlist_creation_operations WHERE account_id = ?", (account_id,)
    ).fetchone()[0]


def test_disconnect_deletes_proposals_and_creation_progress(runtime):
    proposal = seed(runtime, MAIN)
    assert creation_rows(runtime, "main") == 1

    report = runtime.disconnect("main", revoke_remote=False)

    assert report.verified is True
    assert report.failed == ()
    assert {"token", "cache", "proposals"} <= set(report.removed)
    assert runtime.proposals.list_for_account(MAIN) == ()
    assert runtime.proposals.list_creations_for_proposal(MAIN, proposal.proposal_id) == ()
    assert creation_rows(runtime, "main") == 0
    versions = runtime.proposals._connection.execute(
        "SELECT COUNT(*) FROM playlist_proposal_versions WHERE proposal_id = ?",
        (proposal.proposal_id,),
    ).fetchone()[0]
    assert versions == 0
    assert runtime.cache.count(MAIN) == 0
    assert runtime.auth.tokens.load("main") is None
    assert runtime.auth.account_context("main").access_state == AccessState.AUTHORISATION_REQUIRED


def test_disconnect_leaves_other_accounts_untouched(runtime):
    seed(runtime, MAIN)
    other = seed(runtime, OTHER)

    assert runtime.disconnect("main", revoke_remote=False).verified

    assert runtime.proposals.get(OTHER, other.proposal_id).proposal_id == other.proposal_id
    assert creation_rows(runtime, "other") == 1
    assert runtime.cache.count(OTHER) == 1
    assert runtime.auth.tokens.load("other") is not None


def break_proposal_store(runtime, monkeypatch):
    """Make proposal deletion fail the way a locked or corrupt database would."""

    class Broken:
        def __init__(self, real):
            self.real = real

        def execute(self, sql, *args):
            if sql.lstrip().upper().startswith("DELETE"):
                raise sqlite3.OperationalError("database is locked")
            return self.real.execute(sql, *args)

        def __getattr__(self, name):
            return getattr(self.real, name)

    real = runtime.proposals._connection
    monkeypatch.setattr(runtime.proposals, "_connection", Broken(real))
    return lambda: monkeypatch.setattr(runtime.proposals, "_connection", real)


def test_failed_proposal_deletion_is_reported_and_blocks_reuse(runtime, monkeypatch):
    proposal = seed(runtime, MAIN)
    repair = break_proposal_store(runtime, monkeypatch)

    report = runtime.disconnect("main", revoke_remote=False)

    assert report.verified is False
    assert "proposals" in report.failed
    assert "cache" in report.removed
    # The data really is still there; nothing claims otherwise.
    repair()
    assert runtime.proposals.get(MAIN, proposal.proposal_id).proposal_id == proposal.proposal_id

    # The account is blocked: it reads as revoked, yields no credentials and cannot log in.
    assert runtime.auth.tokens.state("main") == StoredState.DELETION_INCOMPLETE
    assert runtime.auth.account_context("main").access_state == AccessState.REVOKED
    for attempt in (
        lambda: runtime.auth.credentials_for(MAIN, Access.READ),
        lambda: runtime.auth.authorise("main"),
    ):
        with pytest.raises(YouTubeMcpError) as blocked:
            attempt()
        assert blocked.value.info.category == ErrorCategory.AUTHORISATION_REQUIRED
        assert "logout main" in blocked.value.info.recovery


def test_retry_after_failed_deletion_verifies_and_unblocks(runtime, monkeypatch):
    seed(runtime, MAIN)
    repair = break_proposal_store(runtime, monkeypatch)
    assert runtime.disconnect("main", revoke_remote=False).verified is False
    repair()

    report = runtime.disconnect("main", revoke_remote=False)

    assert report.verified is True and report.failed == ()
    assert runtime.auth.tokens.state("main") is None
    assert runtime.proposals.list_for_account(MAIN) == ()
    assert creation_rows(runtime, "main") == 0
    assert runtime.auth.account_context("main").access_state == AccessState.AUTHORISATION_REQUIRED


def test_purger_exception_is_a_failure_not_a_success(runtime, monkeypatch):
    seed(runtime, MAIN)

    def explode(account_id):
        raise RuntimeError("disk error")

    monkeypatch.setattr(runtime.cache, "delete_account", explode)
    report = runtime.disconnect("main", revoke_remote=False)

    assert report.verified is False and "cache" in report.failed
    assert "proposals" in report.removed
    assert runtime.auth.account_context("main").access_state == AccessState.REVOKED
