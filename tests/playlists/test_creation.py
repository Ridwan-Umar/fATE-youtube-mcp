"""Offline integration tests for the playlist creation state machine."""

from datetime import UTC, datetime
from unittest.mock import patch

import pytest

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.quota import YOUTUBE_UNIT_COSTS, QuotaLedger
from youtube_mcp.models import (
    AccessState,
    AccountContext,
    PlaylistItem,
    PlaylistRef,
)
from youtube_mcp.playlists.constraints import PlaylistConstraints
from youtube_mcp.playlists.creation import (
    ConfirmationReceipt,
    PlaylistCreationService,
    _receipt_for_verified_client,
)
from youtube_mcp.playlists.proposals import ProposalStore
from youtube_mcp.playlists.selection import select_playlist
from youtube_mcp.providers.fake import (
    FakeAccount,
    FakeListing,
    FakeProvider,
    FakePublicData,
    WriteFault,
)

ALICE = AccountContext(account_id="alice", access_state=AccessState.AUTHORISED)
BOB = AccountContext(account_id="bob", access_state=AccessState.AUTHORISED)
COLLECTED = datetime(2026, 11, 29, 12, tzinfo=UTC)


class Approve:
    def __init__(self, *, allow=True, override=None):
        self.allow = allow
        self.override = override
        self.requests = []

    def confirm(self, request):
        self.requests.append(request)
        if self.override is not None:
            return self.override(request)
        if not self.allow:
            return None
        return _receipt_for_verified_client(request, issued_at=COLLECTED)


def videos(first):
    second = first.model_copy(
        update={"id": "two", "title": "Python loops advanced", "duration_seconds": 600}
    )
    return first, second


def preview(constraints, records):
    return select_playlist(constraints, records)


def make_provider(records, *, playlists=()):
    return FakeProvider(
        collected_at=COLLECTED,
        public=FakePublicData(videos=records),
        accounts=[
            FakeAccount(account_id="alice", playlists=FakeListing(items=tuple(playlists))),
            FakeAccount(account_id="bob"),
        ],
    )


@pytest.fixture
def constraints():
    return PlaylistConstraints(
        topic="python", max_total_seconds=2400, max_video_seconds=1200, audio_language="en"
    )


@pytest.fixture
def first_video(video):
    return video


def make_proposal(store, constraints, records, account=ALICE, *, title="Python lessons"):
    result = preview(constraints, records)
    assert result.status == "preview"
    return store.create(account, result, title=title, description="Approved learning playlist")


def make_service(store, provider, gate=None, *, budget=10_000):
    return PlaylistCreationService(
        provider,
        store,
        QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=budget),
        gate,
        preflight_write_access=lambda _account: None,
    )


def test_missing_write_scope_preflight_fails_closed_before_provider_calls(
    tmp_path, constraints, first_video
):
    provider = make_provider((first_video,))
    ledger = QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=10_000)
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, (first_video,))
        service = PlaylistCreationService(provider, store, ledger, Approve())

        with pytest.raises(YouTubeMcpError) as excinfo:
            service.create(ALICE, proposal.proposal_id, expected_version=1)

    assert excinfo.value.info.category == ErrorCategory.AUTHORISATION_REQUIRED
    assert provider.calls == ()


def test_successful_creation_rechecks_metadata_preserves_order_and_replays(
    tmp_path, constraints, first_video
):
    records = videos(first_video)
    provider = make_provider(records)
    gate = Approve()
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, records)
        service = make_service(store, provider, gate)

        result = service.create(ALICE, proposal.proposal_id, expected_version=1)
        calls_after_create = provider.calls
        replay = service.create(ALICE, proposal.proposal_id, expected_version=1)

        assert result.status == replay.status == "completed"
        assert result.inserted_video_ids == tuple(
            item.video_id for item in proposal.selection.items
        )
        assert result.playlist_id is not None
        assert len(gate.requests) == 1
        assert gate.requests[0].proposal.provider_description == proposal.provider_description
        assert [call.method for call in calls_after_create] == [
            "get_own_channel",
            "get_videos",
            "create_playlist",
            *["insert_playlist_item"] * len(proposal.selection.items),
        ]
        [playlist] = [
            p
            for p in provider.list_playlists(ALICE, 50).items
            if proposal.write_marker in (p.description or "")
        ]
        assert playlist.id == result.playlist_id
        assert playlist.description == proposal.provider_description


def test_completed_replay_survives_reopening_proposal_store(tmp_path, constraints, first_video):
    path = tmp_path / "proposals.sqlite3"
    records = (first_video,)
    provider = make_provider(records)
    gate = Approve()
    with ProposalStore(path) as store:
        proposal = make_proposal(store, constraints, records)
        completed = make_service(store, provider, gate).create(
            ALICE, proposal.proposal_id, expected_version=1
        )
    call_count = len(provider.calls)

    with ProposalStore(path) as reopened:
        replay = make_service(reopened, provider, Approve()).create(
            ALICE, proposal.proposal_id, expected_version=1
        )

    assert completed.status == replay.status == "completed"
    assert replay.operation_id == completed.operation_id
    assert len(provider.calls) == call_count


def test_default_confirmation_gate_fails_closed_without_provider_calls(
    tmp_path, constraints, first_video
):
    provider = make_provider((first_video,))
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, (first_video,))
        service = make_service(store, provider)
        with pytest.raises(YouTubeMcpError) as denied:
            service.create(ALICE, proposal.proposal_id, expected_version=1)
    assert denied.value.info.category == ErrorCategory.AUTHORISATION_REQUIRED
    assert provider.calls == ()


def test_declined_or_mismatched_receipt_makes_no_provider_calls(tmp_path, constraints, first_video):
    provider = make_provider((first_video,))
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, (first_video,))
        declined = make_service(store, provider, Approve(allow=False))
        assert declined.create(ALICE, proposal.proposal_id, expected_version=1) is None
        bad = make_service(
            store,
            provider,
            Approve(
                override=lambda request: ConfirmationReceipt(
                    account_id="bob",
                    proposal_id=request.proposal.proposal_id,
                    proposal_version=request.proposal.version,
                    action=request.action,
                    request_digest=request.digest,
                    issued_at=COLLECTED,
                )
            ),
        )
        with pytest.raises(YouTubeMcpError) as mismatch:
            bad.create(ALICE, proposal.proposal_id, expected_version=1)
    assert mismatch.value.info.category == ErrorCategory.INVALID_INPUT
    assert provider.calls == ()


def test_insufficient_full_plan_makes_zero_provider_calls(tmp_path, constraints, first_video):
    provider = make_provider((first_video,))
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, (first_video,))
        required = (
            YOUTUBE_UNIT_COSTS["get_videos"]
            + YOUTUBE_UNIT_COSTS["create_playlist"]
            + YOUTUBE_UNIT_COSTS["insert_playlist_item"]
        )
        service = make_service(store, provider, Approve(), budget=required - 1)
        with pytest.raises(YouTubeMcpError) as quota:
            service.create(ALICE, proposal.proposal_id, expected_version=1)
    assert quota.value.info.category == ErrorCategory.QUOTA_EXCEEDED
    assert provider.calls == ()


def test_changed_metadata_stops_before_write(tmp_path, constraints, first_video):
    records = (first_video,)
    provider = make_provider((first_video.model_copy(update={"title": "Changed title"}),))
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, records)
        service = make_service(store, provider, Approve())
        with pytest.raises(YouTubeMcpError) as changed:
            service.create(ALICE, proposal.proposal_id, expected_version=1)
    assert changed.value.info.category == ErrorCategory.INVALID_INPUT
    assert [call.method for call in provider.calls] == ["get_own_channel", "get_videos"]
    assert not any(
        call.method in {"create_playlist", "insert_playlist_item"} for call in provider.calls
    )


def test_timeout_after_create_is_reconciled_then_resume_requires_fresh_approval(
    tmp_path, constraints, first_video
):
    records = (first_video,)
    provider = make_provider(records)
    provider.inject_write_fault("create_playlist", WriteFault.TIMEOUT_AFTER_EFFECT)
    gate = Approve()
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, records)
        service = make_service(store, provider, gate)

        partial = service.create(ALICE, proposal.proposal_id, expected_version=1)
        assert partial.status == "partial"
        assert partial.playlist_id == "fake-playlist-1"
        assert partial.inserted_video_ids == ()
        assert [c.method for c in provider.calls] == [
            "get_own_channel",
            "get_videos",
            "create_playlist",
            "list_playlists",
        ]

        completed = service.resume(ALICE, proposal.proposal_id, expected_version=1)
        assert completed.status == "completed"
        assert completed.inserted_video_ids == (proposal.selection.items[0].video_id,)
        assert [request.action for request in gate.requests] == ["create", "resume"]
        write_calls = [
            c.method
            for c in provider.calls
            if c.method in {"create_playlist", "insert_playlist_item"}
        ]
        assert write_calls == ["create_playlist", "insert_playlist_item"]


def test_timeout_before_create_and_zero_marker_never_retries_create(
    tmp_path, constraints, first_video
):
    provider = make_provider((first_video,))
    provider.inject_write_fault("create_playlist", WriteFault.TIMEOUT_BEFORE_EFFECT)
    gate = Approve()
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, (first_video,))
        service = make_service(store, provider, gate)
        first = service.create(ALICE, proposal.proposal_id, expected_version=1)
        before = provider.calls
        replay = service.create(ALICE, proposal.proposal_id, expected_version=1)
        resumed = service.resume(ALICE, proposal.proposal_id, expected_version=1)
    assert first.status == replay.status == resumed.status == "uncertain"
    assert [c.method for c in before].count("create_playlist") == 1
    assert [c.method for c in provider.calls].count("create_playlist") == 1
    assert len(gate.requests) == 1


def test_uncertain_create_with_incomplete_marker_listing_requires_manual_inspection(
    tmp_path, constraints, first_video
):
    records = (first_video,)
    # The old playlist lacks description, so the read cannot prove marker uniqueness.
    provider = make_provider(records, playlists=(PlaylistRef(id="old", title="Old"),))
    provider.inject_write_fault("create_playlist", WriteFault.TIMEOUT_AFTER_EFFECT)
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, records)
        result = make_service(store, provider, Approve()).create(
            ALICE, proposal.proposal_id, expected_version=1
        )
    assert result.status == "manual_inspection"
    assert result.playlist_id is None
    assert [c.method for c in provider.calls].count("insert_playlist_item") == 0


def test_definite_insert_failure_resumes_only_after_new_approval(
    tmp_path, constraints, first_video
):
    records = (first_video,)
    provider = make_provider(records)
    provider.inject_write_fault("insert_playlist_item", WriteFault.FAIL)
    gate = Approve()
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, records)
        service = make_service(store, provider, gate)
        partial = service.create(ALICE, proposal.proposal_id, expected_version=1)
        assert partial.status == "partial"
        assert partial.inserted_video_ids == ()
        assert service.resume(ALICE, proposal.proposal_id, expected_version=1).status == "completed"
    assert [r.action for r in gate.requests] == ["create", "resume"]
    assert [c.method for c in provider.calls].count("create_playlist") == 1
    assert [c.method for c in provider.calls].count("insert_playlist_item") == 2


def test_definite_create_failure_retries_only_after_fresh_confirmation(
    tmp_path, constraints, first_video
):
    records = (first_video,)
    provider = make_provider(records)
    provider.inject_write_fault("create_playlist", WriteFault.FAIL)
    gate = Approve()
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, records)
        service = make_service(store, provider, gate)
        failed = service.create(ALICE, proposal.proposal_id, expected_version=1)
        completed = service.create(ALICE, proposal.proposal_id, expected_version=1)

    assert failed.status == "failed"
    assert completed.status == "completed"
    assert completed.attempt_count == 2
    assert [request.action for request in gate.requests] == ["create", "create"]
    assert [c.method for c in provider.calls].count("create_playlist") == 2


def test_revision_during_confirmation_prevents_writes(tmp_path, constraints, first_video):
    records = (first_video,)
    provider = make_provider(records)

    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, records)

        def revise_during_confirmation(request):
            store.revise(
                ALICE,
                proposal.proposal_id,
                expected_version=1,
                title="Changed while awaiting approval",
            )
            return _receipt_for_verified_client(request, issued_at=COLLECTED)

        service = make_service(store, provider, Approve(override=revise_during_confirmation))
        with pytest.raises(YouTubeMcpError) as stale:
            service.create(ALICE, proposal.proposal_id, expected_version=1)

    assert stale.value.info.category == ErrorCategory.INVALID_INPUT
    assert [call.method for call in provider.calls] == ["get_own_channel", "get_videos"]
    assert not any(
        call.method in {"create_playlist", "insert_playlist_item"} for call in provider.calls
    )


def test_uncertain_insert_after_effect_is_reconciled_without_duplicate(
    tmp_path, constraints, first_video
):
    records = videos(first_video)
    provider = make_provider(records)
    provider.inject_write_fault("insert_playlist_item", WriteFault.TIMEOUT_AFTER_EFFECT)
    gate = Approve()
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, records)
        service = make_service(store, provider, gate)
        partial = service.create(ALICE, proposal.proposal_id, expected_version=1)
        first_id = proposal.selection.items[0].video_id
        assert partial.status == "partial"
        assert partial.inserted_video_ids == (first_id,)
        completed = service.resume(ALICE, proposal.proposal_id, expected_version=1)
        items = provider.list_playlist_items(ALICE, completed.playlist_id, 50).items
    assert completed.status == "completed"
    assert tuple(item.video_id for item in items) == tuple(
        item.video_id for item in proposal.selection.items
    )
    assert [c.method for c in provider.calls].count("insert_playlist_item") == len(
        proposal.selection.items
    )


def test_uncertain_insert_absence_remains_inconclusive_and_is_not_retried(
    tmp_path, constraints, first_video
):
    provider = make_provider((first_video,))
    provider.inject_write_fault("insert_playlist_item", WriteFault.TIMEOUT_BEFORE_EFFECT)
    gate = Approve()
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, (first_video,))
        service = make_service(store, provider, gate)
        first = service.create(ALICE, proposal.proposal_id, expected_version=1)
        second = service.resume(ALICE, proposal.proposal_id, expected_version=1)
    assert first.status == second.status == "uncertain"
    assert [c.method for c in provider.calls].count("insert_playlist_item") == 1
    assert [r.action for r in gate.requests] == ["create"]


def test_manual_inspection_state_cannot_be_resumed(tmp_path, constraints, first_video):
    provider = make_provider((first_video,))
    provider.inject_write_fault("insert_playlist_item", WriteFault.TIMEOUT_BEFORE_EFFECT)
    gate = Approve()
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, (first_video,))
        service = make_service(store, provider, gate)
        original_read = provider.list_playlist_items

        def show_concurrent_change(account, playlist_id, max_results):
            listing = original_read(account, playlist_id, max_results)
            return listing.model_copy(update={"items": (PlaylistItem(video_id="outside"),)})

        with patch.object(provider, "list_playlist_items", side_effect=show_concurrent_change):
            manual = service.create(ALICE, proposal.proposal_id, expected_version=1)
            call_count = len(provider.calls)
            replay = service.resume(ALICE, proposal.proposal_id, expected_version=1)

    assert manual.status == replay.status == "manual_inspection"
    assert len(provider.calls) == call_count
    assert [request.action for request in gate.requests] == ["create"]


def test_proposal_revision_and_cancel_are_blocked_during_unresolved_creation(
    tmp_path, constraints, first_video
):
    provider = make_provider((first_video,))
    provider.inject_write_fault("create_playlist", WriteFault.TIMEOUT_BEFORE_EFFECT)
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, (first_video,))
        service = make_service(store, provider, Approve())
        service.create(ALICE, proposal.proposal_id, expected_version=1)
        for action in (
            lambda: store.revise(ALICE, proposal.proposal_id, expected_version=1, title="New"),
            lambda: store.cancel(ALICE, proposal.proposal_id, expected_version=1),
        ):
            with pytest.raises(YouTubeMcpError) as blocked:
                action()
            assert blocked.value.info.category == ErrorCategory.INVALID_INPUT


def test_delete_account_removes_proposals_and_creation_progress_only_for_that_account(
    tmp_path, constraints, first_video
):
    path = tmp_path / "proposals.sqlite3"
    records = (first_video,)
    provider = make_provider(records)
    with ProposalStore(path) as store:
        alice = make_proposal(store, constraints, records, ALICE, title="Alice")
        bob = make_proposal(store, constraints, records, BOB, title="Bob")
        result = make_service(store, provider, Approve()).create(
            ALICE, alice.proposal_id, expected_version=1
        )
        assert result.status == "completed"
        assert store.delete_account("alice")
        assert store.list_for_account(ALICE) == ()
        assert store.list_creations_for_proposal(ALICE, alice.proposal_id) == ()
        assert store.get(BOB, bob.proposal_id) == bob
        with pytest.raises(YouTubeMcpError):
            store.get(ALICE, alice.proposal_id)


def test_account_without_a_channel_reaches_no_write(tmp_path, constraints, first_video):
    """Channel-eligibility preflight (TQ-4 youtubeSignupRequired): zero writes, no progress."""
    records = (first_video,)
    provider = FakeProvider(
        collected_at=COLLECTED,
        public=FakePublicData(videos=records),
        accounts=[FakeAccount(account_id="alice", has_channel=False)],
    )
    ledger = QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=10_000)
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, records)
        service = PlaylistCreationService(
            provider, store, ledger, Approve(), preflight_write_access=lambda _account: None
        )
        with pytest.raises(YouTubeMcpError) as refused:
            service.create(ALICE, proposal.proposal_id, expected_version=1)
        progress = store.get_creation(ALICE, proposal.proposal_id, 1)

    assert refused.value.info.category == ErrorCategory.CHANNEL_REQUIRED
    assert "channel" in refused.value.info.recovery.lower()
    assert [call.method for call in provider.calls] == ["get_own_channel"]
    assert not any(
        call.request_made and call.method in {"create_playlist", "insert_playlist_item"}
        for call in provider.calls
    )
    assert progress is None
    # Only the one eligibility read was charged; the unused reservation was released.
    status = ledger.status()
    assert status.spent_units == YOUTUBE_UNIT_COSTS["get_own_channel"]
    assert (status.reserved_units, status.open_reservations) == (0, 0)


def test_account_with_a_channel_passes_the_preflight_and_creates(
    tmp_path, constraints, first_video
):
    records = (first_video,)
    provider = make_provider(records)
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        proposal = make_proposal(store, constraints, records)
        result = make_service(store, provider, Approve()).create(
            ALICE, proposal.proposal_id, expected_version=1
        )

    assert result.status == "completed"
    methods = [call.method for call in provider.calls]
    assert methods.index("get_own_channel") < methods.index("create_playlist")
