"""Writer outcome contract and quota boundary, exercised against the offline fake."""

import pytest

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.quota import QuotaLedger
from youtube_mcp.models import (
    AccessState,
    AccountContext,
    PlaylistRef,
    Video,
    WriteResult,
    WriteStatus,
)
from youtube_mcp.providers.base import YouTubeProvider
from youtube_mcp.providers.fake import (
    CallOutcome,
    FakeAccount,
    FakeListing,
    FakeProvider,
    FakePublicData,
    WriteFault,
)

# Synthetic costs for tests only; they are not claims about YouTube.
COSTS = {"create_playlist": 50, "insert_playlist_item": 50, "list_playlists": 1}
VIDEOS = tuple(
    Video(id=f"v{n}", title=f"Lesson {n}", channel_id="c1", channel_name="Teacher")
    for n in range(1, 4)
)
A = AccountContext(account_id="a", access_state=AccessState.AUTHORISED)
B = AccountContext(account_id="b", access_state=AccessState.AUTHORISED)


@pytest.fixture
def provider():
    return FakeProvider(
        collected_at="2026-11-27T12:00:00Z",
        public=FakePublicData(videos=VIDEOS),
        accounts=[
            FakeAccount(
                account_id="a",
                playlists=FakeListing(items=(PlaylistRef(id="old", title="Saved"),)),
            ),
            FakeAccount(account_id="b"),
        ],
    )


@pytest.fixture
def ledger():
    return QuotaLedger(COSTS, budget_units=10_000)


def plan_for(items):
    return {"create_playlist": 1, "insert_playlist_item": items}


def create_with_items(provider, ledger, account, title, video_ids):
    """The smallest caller following the contract: reserve all, then write in order."""
    with ledger.reserve(account, plan_for(len(video_ids))) as reservation:
        created = provider.create_playlist(account, title, "", "private", reservation=reservation)
        if created.status != WriteStatus.SUCCEEDED:
            return created, []
        inserted = [
            provider.insert_playlist_item(
                account, created.remote_id, video_id, position, reservation=reservation
            )
            for position, video_id in enumerate(video_ids)
        ]
        return created, inserted


def test_fake_provider_is_a_complete_provider(provider):
    assert isinstance(provider, YouTubeProvider)


def test_success_returns_remote_ids_and_is_visible_to_reads(provider, ledger):
    created, inserted = create_with_items(provider, ledger, A, "Python", ["v1", "v2"])

    assert created == WriteResult(status=WriteStatus.SUCCEEDED, remote_id="fake-playlist-1")
    assert [r.remote_id for r in inserted] == ["fake-item-2", "fake-item-3"]
    playlists = provider.list_playlists(A, 50).items
    assert [p.id for p in playlists] == ["old", "fake-playlist-1"]
    items = provider.list_playlist_items(A, "fake-playlist-1", 50).items
    assert [i.video_id for i in items] == ["v1", "v2"]
    assert ledger.status().spent_units == 150


def test_insertion_respects_the_requested_position(provider, ledger):
    with ledger.reserve(A, plan_for(3)) as reservation:
        playlist = provider.create_playlist(A, "P", "", "private", reservation=reservation)
        for video_id, position in (("v1", 0), ("v2", 0), ("v3", 1)):
            provider.insert_playlist_item(
                A, playlist.remote_id, video_id, position, reservation=reservation
            )
    items = provider.list_playlist_items(A, playlist.remote_id, 50).items
    assert [i.video_id for i in items] == ["v2", "v3", "v1"]


def test_refused_reservation_makes_zero_provider_calls(provider):
    ledger = QuotaLedger(COSTS, budget_units=50 * 3 - 1)

    with pytest.raises(YouTubeMcpError) as excinfo:
        create_with_items(provider, ledger, A, "Python", ["v1", "v2"])

    assert excinfo.value.info.category == ErrorCategory.QUOTA_EXCEEDED
    assert provider.calls == ()
    assert ledger.status().spent_units == 0


def test_timeout_after_effect_is_uncertain_after_exactly_one_attempt(provider, ledger):
    provider.inject_write_fault("create_playlist", WriteFault.TIMEOUT_AFTER_EFFECT)

    created, inserted = create_with_items(provider, ledger, A, "Python", ["v1"])

    assert created == WriteResult(status=WriteStatus.UNCERTAIN)
    assert inserted == []
    [call] = provider.calls
    assert (call.method, call.outcome) == ("create_playlist", CallOutcome.UNCERTAIN)
    assert call.request_made and call.remote_effect
    # The attempt stays charged; the unused insertion is returned.
    assert ledger.status().spent_units == 50
    assert ledger.status().reserved_units == 0


def test_read_evidence_settles_an_uncertain_create(provider, ledger):
    before = {p.id for p in provider.list_playlists(A, 50).items}
    provider.inject_write_fault("create_playlist", WriteFault.TIMEOUT_AFTER_EFFECT)
    create_with_items(provider, ledger, A, "Python", [])

    after = provider.list_playlists(A, 50).items
    new = [p for p in after if p.id not in before and p.title == "Python"]

    assert [p.id for p in new] == ["fake-playlist-1"]


def test_timeout_before_effect_leaves_no_evidence(provider, ledger):
    provider.inject_write_fault("create_playlist", WriteFault.TIMEOUT_BEFORE_EFFECT)

    created, _ = create_with_items(provider, ledger, A, "Python", [])

    assert created.status == WriteStatus.UNCERTAIN
    assert not provider.calls[0].remote_effect
    assert [p.id for p in provider.list_playlists(A, 50).items] == ["old"]


def test_uncertain_insertion_is_settled_by_listing_the_playlist(provider, ledger):
    provider.inject_write_fault("insert_playlist_item", WriteFault.TIMEOUT_AFTER_EFFECT)

    created, inserted = create_with_items(provider, ledger, A, "Python", ["v1", "v2"])

    assert [r.status for r in inserted] == [WriteStatus.UNCERTAIN, WriteStatus.SUCCEEDED]
    items = provider.list_playlist_items(A, created.remote_id, 50).items
    assert [i.video_id for i in items] == ["v1", "v2"]


def test_definite_failure_reports_the_error_and_changes_nothing(provider, ledger):
    provider.inject_write_fault(
        "create_playlist", WriteFault.FAIL, category=ErrorCategory.RATE_LIMITED
    )

    created, _ = create_with_items(provider, ledger, A, "Python", ["v1"])

    assert created.status == WriteStatus.FAILED
    assert created.error.category == ErrorCategory.RATE_LIMITED
    call = provider.calls[0]
    assert (call.outcome, call.error_category) == (
        CallOutcome.WRITE_FAILED,
        ErrorCategory.RATE_LIMITED,
    )
    assert call.request_made and not call.remote_effect
    assert [p.id for p in provider.list_playlists(A, 50).items] == ["old"]


def test_no_write_is_retried_automatically(provider, ledger):
    provider.inject_write_fault("create_playlist", WriteFault.FAIL, times=None)
    create_with_items(provider, ledger, A, "Python", ["v1"])
    assert [c.method for c in provider.calls] == ["create_playlist"]


def test_an_explicit_retry_needs_a_planned_attempt(provider, ledger):
    provider.inject_write_fault("create_playlist", WriteFault.FAIL)
    with ledger.reserve(A, {"create_playlist": 1}) as reservation:
        first = provider.create_playlist(A, "P", "", "private", reservation=reservation)
        with pytest.raises(YouTubeMcpError) as excinfo:
            provider.create_playlist(A, "P", "", "private", reservation=reservation)

    assert first.status == WriteStatus.FAILED
    assert excinfo.value.info.category == ErrorCategory.QUOTA_EXCEEDED
    assert [(c.outcome, c.request_made) for c in provider.calls] == [
        (CallOutcome.WRITE_FAILED, True),
        (CallOutcome.QUOTA_REFUSED, False),
    ]


@pytest.mark.parametrize(
    ("state", "category"),
    [
        (AccessState.EXPIRED, ErrorCategory.EXPIRED_ACCESS),
        (AccessState.REVOKED, ErrorCategory.AUTHORISATION_REQUIRED),
        (AccessState.DENIED, ErrorCategory.AUTHORISATION_REQUIRED),
    ],
)
def test_access_failure_raises_before_any_charge(provider, ledger, state, category):
    account = AccountContext(account_id="a", access_state=state)
    reservation = ledger.reserve(account, {"create_playlist": 1})

    with pytest.raises(YouTubeMcpError) as excinfo:
        provider.create_playlist(account, "P", "", "private", reservation=reservation)

    assert excinfo.value.info.category == category
    assert reservation.charged_units == 0
    assert not provider.calls[0].request_made


@pytest.mark.parametrize(
    ("title", "description", "privacy"),
    [("", "", "private"), ("P", None, "private"), ("P", "", "secret"), (None, "", "public")],
)
def test_invalid_create_input_raises_before_any_charge(
    provider, ledger, title, description, privacy
):
    reservation = ledger.reserve(A, {"create_playlist": 1})

    with pytest.raises(YouTubeMcpError) as excinfo:
        provider.create_playlist(A, title, description, privacy, reservation=reservation)

    assert excinfo.value.info.category == ErrorCategory.INVALID_INPUT
    assert reservation.charged_units == 0


def test_reservation_must_belong_to_the_writing_account(provider, ledger):
    reservation = ledger.reserve(B, {"create_playlist": 1})

    with pytest.raises(YouTubeMcpError) as excinfo:
        provider.create_playlist(A, "P", "", "private", reservation=reservation)

    assert excinfo.value.info.category == ErrorCategory.INVALID_INPUT
    assert reservation.charged_units == 0


def test_missing_reservation_is_invalid(provider):
    with pytest.raises(YouTubeMcpError) as excinfo:
        provider.create_playlist(A, "P", "", "private", reservation=None)
    assert excinfo.value.info.category == ErrorCategory.INVALID_INPUT


@pytest.mark.parametrize(
    ("playlist_id", "video_id", "position", "category"),
    [
        ("missing", "v1", 0, ErrorCategory.UNAVAILABLE_ITEM),
        ("old", "v1", 0, ErrorCategory.UNAVAILABLE_ITEM),
        ("fake-playlist-1", "unknown", 0, ErrorCategory.UNAVAILABLE_ITEM),
        ("fake-playlist-1", "v1", 1, ErrorCategory.INVALID_INPUT),
    ],
)
def test_server_side_insert_errors_are_failed_results(
    provider, ledger, playlist_id, video_id, position, category
):
    with ledger.reserve(A, plan_for(1)) as reservation:
        provider.create_playlist(A, "P", "", "private", reservation=reservation)
        result = provider.insert_playlist_item(
            A, playlist_id, video_id, position, reservation=reservation
        )

    assert result.status == WriteStatus.FAILED
    assert result.error.category == category
    assert ledger.status().spent_units == 100


@pytest.mark.parametrize("position", [-1, True, 1.0])
def test_invalid_position_is_rejected_before_the_request(provider, ledger, position):
    reservation = ledger.reserve(A, {"insert_playlist_item": 1})
    with pytest.raises(YouTubeMcpError) as excinfo:
        provider.insert_playlist_item(A, "p", "v1", position, reservation=reservation)
    assert excinfo.value.info.category == ErrorCategory.INVALID_INPUT
    assert reservation.charged_units == 0


def test_written_playlists_stay_with_their_account(provider, ledger):
    created, _ = create_with_items(provider, ledger, A, "Python", ["v1"])

    assert provider.list_playlists(B, 50).items == ()
    with pytest.raises(YouTubeMcpError) as excinfo:
        provider.list_playlist_items(B, created.remote_id, 50)
    assert excinfo.value.info.category == ErrorCategory.UNAVAILABLE_ITEM


def test_account_with_no_configured_playlists_reports_the_source_until_it_writes(provider, ledger):
    assert provider.list_playlists(B, 50).coverage.unavailable_sources

    create_with_items(provider, ledger, B, "Mine", [])

    listing = provider.list_playlists(B, 50)
    assert [p.title for p in listing.items] == ["Mine"]
    assert not listing.coverage.unavailable_sources


def test_faults_can_target_one_account(provider, ledger):
    provider.inject_write_fault("create_playlist", WriteFault.FAIL, account_id="b")

    assert create_with_items(provider, ledger, A, "P", [])[0].status == WriteStatus.SUCCEEDED
    assert create_with_items(provider, ledger, B, "P", [])[0].status == WriteStatus.FAILED


def test_clear_failures_removes_write_faults(provider, ledger):
    provider.inject_write_fault("create_playlist", WriteFault.FAIL, times=None)
    provider.clear_failures()
    assert create_with_items(provider, ledger, A, "P", [])[0].status == WriteStatus.SUCCEEDED


@pytest.mark.parametrize(("method", "times"), [("get_videos", 1), ("create_playlist", 0)])
def test_fault_injection_arguments_are_checked(provider, method, times):
    with pytest.raises(ValueError):
        provider.inject_write_fault(method, WriteFault.FAIL, times=times)


@pytest.mark.parametrize(
    "fields",
    [
        {"status": WriteStatus.SUCCEEDED},
        {"status": WriteStatus.FAILED},
        {"status": WriteStatus.UNCERTAIN, "remote_id": "x"},
    ],
)
def test_write_result_fields_must_match_status(fields):
    with pytest.raises(ValueError):
        WriteResult(**fields)
