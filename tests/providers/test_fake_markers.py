"""Session 11 handoff checks: creation markers in account-scoped playlist reads."""

from datetime import UTC, datetime

import pytest

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.quota import YOUTUBE_UNIT_COSTS, QuotaLedger
from youtube_mcp.models import AccessState, AccountContext, PlaylistRef, Source, WriteStatus
from youtube_mcp.providers.fake import FakeAccount, FakeListing, FakeProvider, WriteFault

COLLECTED = datetime(2026, 11, 29, 12, tzinfo=UTC)
ALICE = AccountContext(account_id="alice", access_state=AccessState.AUTHORISED)
BOB = AccountContext(account_id="bob", access_state=AccessState.AUTHORISED)
MARKER = "[fATE-proposal:3f2a:v2]"
DESCRIPTION = f"Evening focus\n\n{MARKER}"


@pytest.fixture
def provider():
    return FakeProvider(
        collected_at=COLLECTED,
        accounts=[FakeAccount(account_id="alice"), FakeAccount(account_id="bob")],
    )


def create(provider, account=ALICE):
    ledger = QuotaLedger(YOUTUBE_UNIT_COSTS)
    with ledger.reserve(account, {"create_playlist": 1}) as reservation:
        return provider.create_playlist(
            account, "Focus", DESCRIPTION, "private", reservation=reservation
        )


def marked(listing):
    return [p for p in listing.items if p.description and MARKER in p.description]


def test_successful_create_shows_marker_to_owner_only(provider):
    result = create(provider)
    assert result.status == WriteStatus.SUCCEEDED

    owned = provider.list_playlists(ALICE, 50)
    assert [(p.id, p.description) for p in marked(owned)] == [(result.remote_id, DESCRIPTION)]
    assert marked(provider.list_playlists(BOB, 50)) == []


def test_timeout_after_effect_stays_uncertain_but_leaves_read_evidence(provider):
    provider.inject_write_fault("create_playlist", WriteFault.TIMEOUT_AFTER_EFFECT)
    result = create(provider)
    assert result.status == WriteStatus.UNCERTAIN and result.remote_id is None

    evidence = marked(provider.list_playlists(ALICE, 50))
    assert len(evidence) == 1
    assert marked(provider.list_playlists(BOB, 50)) == []


def test_timeout_before_effect_leaves_no_marker(provider):
    provider.inject_write_fault("create_playlist", WriteFault.TIMEOUT_BEFORE_EFFECT)
    assert create(provider).status == WriteStatus.UNCERTAIN
    assert marked(provider.list_playlists(ALICE, 50)) == []


def test_truncated_or_uncollected_reads_stay_visibly_inconclusive():
    many = tuple(PlaylistRef(id=f"PL{i}", title="x") for i in range(3))
    provider = FakeProvider(
        collected_at=COLLECTED,
        accounts=[
            FakeAccount(account_id="alice", playlists=FakeListing[PlaylistRef](items=many)),
            FakeAccount(account_id="carol"),
        ],
    )
    provider.inject_write_fault("create_playlist", WriteFault.TIMEOUT_BEFORE_EFFECT)
    create(provider)

    partial = provider.list_playlists(ALICE, 2)
    # Absence of the marker here proves nothing: the listing says it is truncated.
    assert marked(partial) == []
    assert Source.PLAYLISTS in partial.coverage.truncated_sources
    # Configured fixture playlists have no description; coverage counts that gap.
    assert partial.coverage.missing_fields == {"playlist_description": 2}

    carol = AccountContext(account_id="carol", access_state=AccessState.AUTHORISED)
    uncollected = provider.list_playlists(carol, 5)
    assert uncollected.coverage.unavailable_sources == frozenset({Source.PLAYLISTS})


def test_marker_reads_need_authorised_access(provider):
    create(provider)
    expired = AccountContext(account_id="alice", access_state=AccessState.EXPIRED)
    with pytest.raises(YouTubeMcpError) as excinfo:
        provider.list_playlists(expired, 50)
    assert excinfo.value.info.category == ErrorCategory.EXPIRED_ACCESS
