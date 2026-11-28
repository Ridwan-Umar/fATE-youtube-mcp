import sqlite3
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

import pytest

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import AccessState, AccountContext
from youtube_mcp.playlists.proposals import ProposalStore
from youtube_mcp.playlists.selection import select_playlist


def account(account_id):
    return AccountContext(account_id=account_id, access_state=AccessState.AUTHORISED)


def make_selection(constraints, video, *, title=None):
    candidate = video.model_copy(update={"title": title or video.title})
    return select_playlist(constraints, [candidate])


def test_create_defaults_private_and_persists_exact_selection(tmp_path, constraints, video):
    path = tmp_path / "proposals.sqlite3"
    preview = make_selection(constraints, video)
    with ProposalStore(path) as store:
        saved = store.create(
            account("account-a"),
            preview,
            title="  Python practice  ",
            description="A short course",
        )
        assert saved.title == "Python practice"
        assert saved.description == "A short course"
        assert saved.write_marker in saved.provider_description
        assert saved.provider_description == f"A short course\n\n{saved.write_marker}"
        assert saved.privacy == "private"
        assert saved.state == "ready"
        assert saved.version == 1
        assert str(UUID(saved.proposal_id)) == saved.proposal_id
        assert saved.selection == preview
        assert saved.created_at == saved.updated_at
        assert "confirmed" not in saved.model_dump()
    with ProposalStore(path) as reopened:
        assert reopened.get(account("account-a"), saved.proposal_id) == saved
        assert reopened.list_for_account(account("account-a")) == (saved,)


def test_privacy_is_stored_as_an_explicit_proposal_value(tmp_path, constraints, video):
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        saved = store.create(
            account("a"), make_selection(constraints, video), title="Python", privacy="unlisted"
        )
        revised = store.revise(
            account("a"), saved.proposal_id, expected_version=1, privacy="public"
        )
    assert (saved.privacy, revised.privacy) == ("unlisted", "public")
    assert revised.version == 2


def test_create_rejects_invalid_or_unconfirmed_proposals(tmp_path, constraints, video):
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        preview = make_selection(constraints, video)
        with pytest.raises(YouTubeMcpError) as blank:
            store.create(account("a"), preview, title="  ")
        assert blank.value.info.category == ErrorCategory.INVALID_INPUT

        for invalid_privacy in ("friends", [], True):
            with pytest.raises(YouTubeMcpError) as privacy:
                store.create(account("a"), preview, title="Python", privacy=invalid_privacy)
            assert privacy.value.info.category == ErrorCategory.INVALID_INPUT

        for invalid_description in (None, 42, []):
            with pytest.raises(YouTubeMcpError) as description:
                store.create(account("a"), preview, title="Python", description=invalid_description)
            assert description.value.info.category == ErrorCategory.INVALID_INPUT

        impossible = select_playlist(constraints.model_copy(update={"min_total_seconds": 2400}), [])
        with pytest.raises(YouTubeMcpError) as empty:
            store.create(account("a"), impossible, title="Python")
        assert empty.value.info.category == ErrorCategory.INVALID_INPUT

        with pytest.raises(TypeError):
            store.create(account("a"), preview, title="Python", confirmed=True)


def test_other_account_cannot_revise_or_cancel(tmp_path, constraints, video):
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        saved = store.create(account("a"), make_selection(constraints, video), title="Python")
        for operation in (
            lambda: store.revise(
                account("b"), saved.proposal_id, expected_version=1, title="stolen"
            ),
            lambda: store.cancel(account("b"), saved.proposal_id, expected_version=1),
        ):
            with pytest.raises(YouTubeMcpError) as hidden:
                operation()
            assert hidden.value.info.category == ErrorCategory.UNAVAILABLE_ITEM
        assert store.get(account("a"), saved.proposal_id) == saved


def test_failed_revision_keeps_previous_version(tmp_path, constraints, video):
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        saved = store.create(account("a"), make_selection(constraints, video), title="Python")
        with pytest.raises(YouTubeMcpError):
            store.revise(account("a"), saved.proposal_id, expected_version=1, title=" ")
        assert store.get(account("a"), saved.proposal_id) == saved


def test_account_isolation_hides_existence(tmp_path, constraints, video):
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        saved = store.create(account("a"), make_selection(constraints, video), title="Python")
        assert store.list_for_account(account("b")) == ()
        for proposal_id in (saved.proposal_id, "unknown"):
            with pytest.raises(YouTubeMcpError) as hidden:
                store.get(account("b"), proposal_id)
            assert hidden.value.info.category == ErrorCategory.UNAVAILABLE_ITEM


def test_revision_appends_version_and_stale_versions_are_rejected(tmp_path, constraints, video):
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        saved = store.create(account("a"), make_selection(constraints, video), title="Python")
        revised = store.revise(
            account("a"),
            saved.proposal_id,
            expected_version=1,
            selection=make_selection(constraints, video, title="Updated Python loops"),
            title="Python, revised",
            description="Revised course description",
        )
        assert revised.version == 2
        assert revised.title == "Python, revised"
        assert revised.description == "Revised course description"
        assert revised.write_marker != saved.write_marker
        assert revised.selection.items[0].title == "Updated Python loops"
        assert revised.created_at == saved.created_at
        assert revised.updated_at >= saved.updated_at
        with pytest.raises(YouTubeMcpError) as stale_read:
            store.get(account("a"), saved.proposal_id, version=1)
        with pytest.raises(YouTubeMcpError) as stale_edit:
            store.revise(account("a"), saved.proposal_id, expected_version=1, title="Lost update")
        assert (
            stale_read.value.info.category
            == stale_edit.value.info.category
            == ErrorCategory.INVALID_INPUT
        )
        with pytest.raises(YouTubeMcpError) as stale_cancel:
            store.cancel(account("a"), saved.proposal_id, expected_version=1)
        assert stale_cancel.value.info.category == ErrorCategory.INVALID_INPUT
        assert store.get(account("a"), saved.proposal_id) == revised


def test_cancel_is_idempotent_and_blocks_revision(tmp_path, constraints, video):
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        saved = store.create(account("a"), make_selection(constraints, video), title="Python")
        cancelled = store.cancel(account("a"), saved.proposal_id, expected_version=1)
        assert cancelled.state == "cancelled" and cancelled.version == 2
        assert cancelled.description == saved.description
        assert store.cancel(account("a"), saved.proposal_id, expected_version=1) == cancelled
        assert store.cancel(account("a"), saved.proposal_id, expected_version=2) == cancelled
        with pytest.raises(YouTubeMcpError):
            store.cancel(account("a"), saved.proposal_id, expected_version=0)
        with pytest.raises(YouTubeMcpError):
            store.get(account("a"), saved.proposal_id, version=1)
        with pytest.raises(YouTubeMcpError) as revise:
            store.revise(account("a"), saved.proposal_id, expected_version=1, title="New")
        assert revise.value.info.category == ErrorCategory.INVALID_INPUT
        assert store.list_for_account(account("a")) == (cancelled,)


def test_revision_is_atomic_across_store_instances(tmp_path, constraints, video):
    path = tmp_path / "proposals.sqlite3"
    with ProposalStore(path) as setup:
        initial = setup.create(account("a"), make_selection(constraints, video), title="Python")
    with ProposalStore(path) as first, ProposalStore(path) as second:
        stores = [first, second]

        def revise(index):
            try:
                return stores[index].revise(
                    account("a"), initial.proposal_id, expected_version=1, title=f"Title {index}"
                )
            except YouTubeMcpError as error:
                return error

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = tuple(pool.map(revise, (0, 1)))
        assert sum(not isinstance(result, YouTubeMcpError) for result in results) == 1
        assert sum(isinstance(result, YouTubeMcpError) for result in results) == 1
        assert first.get(account("a"), initial.proposal_id).version == 2


def test_existing_database_gains_description_column(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE playlist_proposals (
                proposal_id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                current_version INTEGER NOT NULL,
                state TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE playlist_proposal_versions (
                proposal_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                title TEXT NOT NULL,
                privacy TEXT NOT NULL,
                selection_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (proposal_id, version)
            );
            """
        )

    with ProposalStore(path) as store:
        columns = {
            row["name"]
            for row in store._connection.execute("PRAGMA table_info(playlist_proposal_versions)")
        }
    assert "description" in columns


@pytest.mark.parametrize("version", [0, -1, True, "1"])
def test_invalid_expected_version_is_rejected(tmp_path, constraints, video, version):
    with ProposalStore(tmp_path / "proposals.sqlite3") as store:
        saved = store.create(account("a"), make_selection(constraints, video), title="Python")
        with pytest.raises(YouTubeMcpError) as error:
            store.revise(account("a"), saved.proposal_id, expected_version=version)
        assert error.value.info.category == ErrorCategory.INVALID_INPUT
