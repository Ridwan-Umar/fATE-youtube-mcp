"""Account-scoped, versioned local storage for exact playlist previews."""

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

from youtube_mcp.errors import ErrorCategory, ErrorInfo, YouTubeMcpError
from youtube_mcp.models import AccountContext
from youtube_mcp.playlists.selection import SelectionResult

type PlaylistPrivacy = Literal["private", "unlisted", "public"]


def _normalize_title(value: str) -> str:
    title = value.strip()
    if not title:
        raise ValueError("Playlist title must not be blank.")
    return title


class PlaylistProposal(BaseModel):
    """A saved preview snapshot. It contains no confirmation or write authority."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    proposal_id: str = Field(min_length=1)
    version: int = Field(ge=1)
    account_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = ""
    privacy: PlaylistPrivacy = "private"
    selection: SelectionResult
    state: Literal["ready", "cancelled"]
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @field_validator("title")
    @classmethod
    def _nonblank_title(cls, value: str) -> str:
        return _normalize_title(value)

    @property
    def write_marker(self) -> str:
        """Return a stable marker unique to this proposal version."""
        return f"[fATE-proposal:{self.proposal_id}:v{self.version}]"

    @property
    def provider_description(self) -> str:
        """Return the exact description a write must use, including its marker."""
        if self.description:
            return f"{self.description}\n\n{self.write_marker}"
        return self.write_marker


class PlaylistCreationProgress(BaseModel):
    """Durable progress for one approved proposal version; never an approval by itself."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    operation_id: str = Field(min_length=1)
    proposal_id: str = Field(min_length=1)
    proposal_version: int = Field(ge=1)
    account_id: str = Field(min_length=1)
    attempt_count: int = Field(ge=1)
    status: Literal[
        "in_progress", "completed", "failed", "partial", "uncertain", "manual_inspection"
    ]
    playlist_id: str | None = None
    inserted_video_ids: tuple[str, ...] = ()
    pending_kind: Literal["create", "insert"] | None = None
    pending_video_index: int | None = Field(default=None, ge=0)
    baseline_video_ids: tuple[str, ...] | None = None
    approval_digest: str = Field(min_length=1)
    error: ErrorInfo | None = None
    created_at: AwareDatetime
    updated_at: AwareDatetime


def _validate_description(description: str) -> str:
    if not isinstance(description, str):
        raise _invalid("Playlist description must be text.")
    return description


def _invalid(
    message: str, recovery: str = "Reload the latest proposal and retry."
) -> YouTubeMcpError:
    return YouTubeMcpError(ErrorCategory.INVALID_INPUT, message, recovery)


def _unavailable() -> YouTubeMcpError:
    return YouTubeMcpError(
        ErrorCategory.UNAVAILABLE_ITEM,
        "This playlist proposal is not available to the account.",
        "Check the account and proposal ID, then reload its current version.",
    )


def _timestamp() -> str:
    return datetime.now(UTC).isoformat()


def _validate_privacy(privacy: str) -> PlaylistPrivacy:
    if not isinstance(privacy, str) or privacy not in {"private", "unlisted", "public"}:
        raise _invalid("Privacy must be private, unlisted or public.")
    return privacy


class ProposalStore:
    """Persist proposals in SQLite and bind every operation to its account ID.

    The store opens one connection so in-memory databases work and serializes
    connection use within this process. SQLite transactions protect updates across
    separate store instances that open the same file.
    """

    def __init__(self, database: str | Path) -> None:
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(
            str(database), isolation_level=None, timeout=10, check_same_thread=False
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA busy_timeout = 10000")
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS playlist_proposals (
                proposal_id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                current_version INTEGER NOT NULL CHECK (current_version >= 1),
                state TEXT NOT NULL CHECK (state IN ('ready', 'cancelled')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS playlist_proposals_by_account
                ON playlist_proposals(account_id, updated_at, proposal_id);
            CREATE TABLE IF NOT EXISTS playlist_proposal_versions (
                proposal_id TEXT NOT NULL REFERENCES playlist_proposals(proposal_id),
                version INTEGER NOT NULL CHECK (version >= 1),
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                privacy TEXT NOT NULL CHECK (privacy IN ('private', 'unlisted', 'public')),
                selection_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (proposal_id, version)
            );
            CREATE TABLE IF NOT EXISTS playlist_creation_operations (
                proposal_id TEXT NOT NULL,
                proposal_version INTEGER NOT NULL,
                account_id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (proposal_id, proposal_version),
                FOREIGN KEY (proposal_id, proposal_version)
                    REFERENCES playlist_proposal_versions(proposal_id, version)
            );
            """
        )
        version_columns = {
            row["name"]
            for row in self._connection.execute("PRAGMA table_info(playlist_proposal_versions)")
        }
        if "description" not in version_columns:
            self._connection.execute(
                "ALTER TABLE playlist_proposal_versions "
                "ADD COLUMN description TEXT NOT NULL DEFAULT ''"
            )

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def __enter__(self) -> "ProposalStore":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    @staticmethod
    def _validate_selection(selection: SelectionResult) -> None:
        if not isinstance(selection, SelectionResult):
            raise _invalid("A validated playlist selection result is required.")
        if selection.status != "preview" or not selection.items:
            raise _invalid(
                "Only a nonempty, constraint-valid preview can be saved.",
                "Choose a feasible candidate set and create a new preview.",
            )

    @staticmethod
    def _snapshot(row: sqlite3.Row, version: sqlite3.Row) -> PlaylistProposal:
        return PlaylistProposal(
            proposal_id=row["proposal_id"],
            version=version["version"],
            account_id=row["account_id"],
            title=version["title"],
            description=version["description"],
            privacy=version["privacy"],
            selection=SelectionResult.model_validate_json(version["selection_json"]),
            state=row["state"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _current_snapshot(self, proposal_id: str, account_id: str) -> PlaylistProposal:
        row = self._connection.execute(
            """
            SELECT p.*, v.version, v.title, v.description, v.privacy, v.selection_json
            FROM playlist_proposals AS p
            JOIN playlist_proposal_versions AS v
              ON v.proposal_id = p.proposal_id AND v.version = p.current_version
            WHERE p.proposal_id = ? AND p.account_id = ?
            """,
            (proposal_id, account_id),
        ).fetchone()
        if row is None:
            raise _unavailable()
        return self._snapshot(row, row)

    def create(
        self,
        account: AccountContext,
        selection: SelectionResult,
        *,
        title: str,
        description: str = "",
        privacy: PlaylistPrivacy = "private",
    ) -> PlaylistProposal:
        """Save the first version of a nonempty preview, private by default."""
        if not isinstance(account, AccountContext):
            raise _invalid("A valid account context is required.")
        self._validate_selection(selection)
        try:
            normalized_title = _normalize_title(title)
        except (AttributeError, TypeError, ValueError) as exc:
            raise _invalid("Playlist title must be nonblank text.") from exc
        description = _validate_description(description)
        privacy = _validate_privacy(privacy)
        proposal_id = str(uuid4())
        now = _timestamp()
        selection_json = selection.model_dump_json(exclude={"status"})
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                self._connection.execute(
                    """
                    INSERT INTO playlist_proposals
                        (proposal_id, account_id, current_version, state, created_at, updated_at)
                    VALUES (?, ?, 1, 'ready', ?, ?)
                    """,
                    (proposal_id, account.account_id, now, now),
                )
                self._connection.execute(
                    """
                    INSERT INTO playlist_proposal_versions
                        (proposal_id, version, title, description,
                         privacy, selection_json, created_at)
                    VALUES (?, 1, ?, ?, ?, ?, ?)
                    """,
                    (proposal_id, normalized_title, description, privacy, selection_json, now),
                )
                result = self._current_snapshot(proposal_id, account.account_id)
                self._connection.execute("COMMIT")
            except BaseException:
                self._connection.execute("ROLLBACK")
                raise
        return result

    def get(
        self, account: AccountContext, proposal_id: str, *, version: int | None = None
    ) -> PlaylistProposal:
        """Read only the current version for its owning account."""
        if not isinstance(account, AccountContext) or not isinstance(proposal_id, str):
            raise _invalid("A valid account and proposal ID are required.")
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM playlist_proposals WHERE proposal_id = ? AND account_id = ?",
                (proposal_id, account.account_id),
            ).fetchone()
            if row is None:
                raise _unavailable()
            if version is not None and (
                isinstance(version, bool)
                or not isinstance(version, int)
                or version != row["current_version"]
            ):
                raise _invalid(
                    "The proposal version is stale.", "Reload and review the current version."
                )
            snapshot = self._connection.execute(
                """
                SELECT * FROM playlist_proposal_versions
                WHERE proposal_id = ? AND version = ?
                """,
                (proposal_id, row["current_version"]),
            ).fetchone()
            return self._snapshot(row, snapshot)

    def list_for_account(self, account: AccountContext) -> tuple[PlaylistProposal, ...]:
        """List current proposals for one account, including that account's cancellations."""
        if not isinstance(account, AccountContext):
            raise _invalid("A valid account context is required.")
        with self._lock:
            rows = self._connection.execute(
                """
                SELECT p.*, v.version, v.title, v.description, v.privacy, v.selection_json
                FROM playlist_proposals AS p
                JOIN playlist_proposal_versions AS v
                  ON v.proposal_id = p.proposal_id AND v.version = p.current_version
                WHERE p.account_id = ?
                ORDER BY p.created_at, p.proposal_id
                """,
                (account.account_id,),
            ).fetchall()
            return tuple(self._snapshot(row, row) for row in rows)

    def revise(
        self,
        account: AccountContext,
        proposal_id: str,
        *,
        expected_version: int,
        selection: SelectionResult | None = None,
        title: str | None = None,
        description: str | None = None,
        privacy: PlaylistPrivacy | None = None,
    ) -> PlaylistProposal:
        """Append a new immutable version. Any confirmation bound to an older version is stale."""
        if not isinstance(account, AccountContext):
            raise _invalid("A valid account context is required.")
        if selection is not None:
            self._validate_selection(selection)
        if (
            isinstance(expected_version, bool)
            or not isinstance(expected_version, int)
            or expected_version < 1
        ):
            raise _invalid("Expected version must be a positive integer.")
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                row = self._connection.execute(
                    "SELECT * FROM playlist_proposals WHERE proposal_id = ? AND account_id = ?",
                    (proposal_id, account.account_id),
                ).fetchone()
                if row is None:
                    raise _unavailable()
                if row["state"] != "ready":
                    raise _invalid("A cancelled proposal cannot be revised.")
                if row["current_version"] != expected_version:
                    raise _invalid(
                        "The proposal version is stale.", "Reload and review the current version."
                    )
                if self._creation_status(proposal_id, expected_version) in {
                    "in_progress",
                    "partial",
                    "uncertain",
                    "manual_inspection",
                }:
                    raise _invalid(
                        "A playlist creation for this version is in progress or unresolved.",
                        "Resolve its saved progress before revising the proposal.",
                    )
                current = self._connection.execute(
                    """
                    SELECT * FROM playlist_proposal_versions
                    WHERE proposal_id = ? AND version = ?
                    """,
                    (proposal_id, expected_version),
                ).fetchone()
                if title is None:
                    next_title = current["title"]
                else:
                    try:
                        next_title = _normalize_title(title)
                    except (AttributeError, TypeError, ValueError) as exc:
                        raise _invalid("Playlist title must be nonblank text.") from exc
                next_description = (
                    _validate_description(description)
                    if description is not None
                    else current["description"]
                )
                next_privacy = (
                    _validate_privacy(privacy) if privacy is not None else current["privacy"]
                )
                next_selection = (
                    selection.model_dump_json(exclude={"status"})
                    if selection is not None
                    else current["selection_json"]
                )
                now = _timestamp()
                next_version = expected_version + 1
                self._connection.execute(
                    """
                    INSERT INTO playlist_proposal_versions
                        (proposal_id, version, title, description,
                         privacy, selection_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        proposal_id,
                        next_version,
                        next_title,
                        next_description,
                        next_privacy,
                        next_selection,
                        now,
                    ),
                )
                self._connection.execute(
                    """
                    UPDATE playlist_proposals
                    SET current_version = ?, updated_at = ?
                    WHERE proposal_id = ? AND account_id = ? AND current_version = ?
                    """,
                    (next_version, now, proposal_id, account.account_id, expected_version),
                )
                result = self._current_snapshot(proposal_id, account.account_id)
                self._connection.execute("COMMIT")
            except BaseException:
                self._connection.execute("ROLLBACK")
                raise
        return result

    def cancel(
        self, account: AccountContext, proposal_id: str, *, expected_version: int
    ) -> PlaylistProposal:
        """Cancel the current version. Repeating cancellation at that version is safe."""
        if not isinstance(account, AccountContext):
            raise _invalid("A valid account context is required.")
        if (
            isinstance(expected_version, bool)
            or not isinstance(expected_version, int)
            or expected_version < 1
        ):
            raise _invalid("Expected version must be a positive integer.")
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                row = self._connection.execute(
                    "SELECT * FROM playlist_proposals WHERE proposal_id = ? AND account_id = ?",
                    (proposal_id, account.account_id),
                ).fetchone()
                if row is None:
                    raise _unavailable()
                if row["state"] == "ready":
                    if row["current_version"] != expected_version:
                        raise _invalid(
                            "The proposal version is stale.",
                            "Reload and review the current version.",
                        )
                    if self._creation_status(proposal_id, expected_version) in {
                        "in_progress",
                        "completed",
                        "partial",
                        "uncertain",
                        "manual_inspection",
                    }:
                        raise _invalid(
                            "A playlist creation exists for this version and cannot be cancelled.",
                            "Review its saved creation progress instead.",
                        )
                    current = self._connection.execute(
                        """
                        SELECT * FROM playlist_proposal_versions
                        WHERE proposal_id = ? AND version = ?
                        """,
                        (proposal_id, expected_version),
                    ).fetchone()
                    now = _timestamp()
                    cancelled_version = expected_version + 1
                    self._connection.execute(
                        """
                        INSERT INTO playlist_proposal_versions
                            (proposal_id, version, title, description,
                             privacy, selection_json, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            proposal_id,
                            cancelled_version,
                            current["title"],
                            current["description"],
                            current["privacy"],
                            current["selection_json"],
                            now,
                        ),
                    )
                    self._connection.execute(
                        """
                        UPDATE playlist_proposals
                        SET current_version = ?, state = 'cancelled', updated_at = ?
                        WHERE proposal_id = ? AND account_id = ? AND current_version = ?
                        """,
                        (cancelled_version, now, proposal_id, account.account_id, expected_version),
                    )
                elif expected_version not in (row["current_version"] - 1, row["current_version"]):
                    raise _invalid(
                        "The proposal version is stale.", "Reload and review the current version."
                    )
                result = self._current_snapshot(proposal_id, account.account_id)
                self._connection.execute("COMMIT")
            except BaseException:
                self._connection.execute("ROLLBACK")
                raise
        return result

    def _creation_status(self, proposal_id: str, version: int) -> str | None:
        row = self._connection.execute(
            """
            SELECT payload_json FROM playlist_creation_operations
            WHERE proposal_id = ? AND proposal_version = ?
            """,
            (proposal_id, version),
        ).fetchone()
        return json.loads(row["payload_json"]).get("status") if row is not None else None

    @staticmethod
    def _creation_payload(payload: dict[str, object]) -> tuple[str, str, int, str]:
        proposal_id = payload.get("proposal_id")
        account_id = payload.get("account_id")
        version = payload.get("proposal_version")
        updated_at = payload.get("updated_at")
        if (
            not isinstance(proposal_id, str)
            or not isinstance(account_id, str)
            or isinstance(version, bool)
            or not isinstance(version, int)
            or not isinstance(updated_at, str)
        ):
            raise _invalid("Creation progress is malformed.")
        return proposal_id, account_id, version, updated_at

    def get_creation(
        self, account: AccountContext, proposal_id: str, version: int
    ) -> dict[str, object] | None:
        """Read saved operation progress for one proposal version and its owner."""
        if not isinstance(account, AccountContext) or not isinstance(proposal_id, str):
            raise _invalid("A valid account and proposal ID are required.")
        if isinstance(version, bool) or not isinstance(version, int) or version < 1:
            raise _invalid("Proposal version must be a positive integer.")
        with self._lock:
            row = self._connection.execute(
                """
                SELECT payload_json FROM playlist_creation_operations
                WHERE proposal_id = ? AND proposal_version = ? AND account_id = ?
                """,
                (proposal_id, version, account.account_id),
            ).fetchone()
            return json.loads(row["payload_json"]) if row is not None else None

    def list_creations_for_proposal(
        self, account: AccountContext, proposal_id: str
    ) -> tuple[dict[str, object], ...]:
        """List saved operation attempts for one account-bound proposal."""
        if not isinstance(account, AccountContext) or not isinstance(proposal_id, str):
            raise _invalid("A valid account and proposal ID are required.")
        with self._lock:
            rows = self._connection.execute(
                """
                SELECT payload_json FROM playlist_creation_operations
                WHERE proposal_id = ? AND account_id = ?
                ORDER BY proposal_version
                """,
                (proposal_id, account.account_id),
            ).fetchall()
            return tuple(json.loads(row["payload_json"]) for row in rows)

    def begin_creation(
        self, account: AccountContext, proposal_id: str, version: int, payload: dict[str, object]
    ) -> tuple[dict[str, object], bool]:
        """Create a progress row after approval and quota reservation, or return its replay."""
        if not isinstance(account, AccountContext):
            raise _invalid("A valid account context is required.")
        payload_id, payload_account, payload_version, updated_at = self._creation_payload(payload)
        if (proposal_id, account.account_id, version) != (
            payload_id,
            payload_account,
            payload_version,
        ):
            raise _invalid("Creation progress does not match the proposal account and version.")
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                proposal = self._connection.execute(
                    """
                    SELECT current_version, state FROM playlist_proposals
                    WHERE proposal_id = ? AND account_id = ?
                    """,
                    (proposal_id, account.account_id),
                ).fetchone()
                if proposal is None:
                    raise _unavailable()
                if proposal["state"] != "ready" or proposal["current_version"] != version:
                    raise _invalid(
                        "The proposal is cancelled or stale.",
                        "Reload and review the current proposal before creating it.",
                    )
                existing = self._connection.execute(
                    """
                    SELECT payload_json FROM playlist_creation_operations
                    WHERE proposal_id = ? AND proposal_version = ? AND account_id = ?
                    """,
                    (proposal_id, version, account.account_id),
                ).fetchone()
                if existing is not None:
                    old_payload = json.loads(existing["payload_json"])
                    if old_payload.get("status") != "failed":
                        self._connection.execute("COMMIT")
                        return old_payload, False
                    payload["attempt_count"] = int(old_payload.get("attempt_count", 1)) + 1
                    self._connection.execute(
                        """
                        UPDATE playlist_creation_operations
                        SET payload_json = ?, updated_at = ?
                        WHERE proposal_id = ? AND proposal_version = ? AND account_id = ?
                        """,
                        (
                            json.dumps(payload, sort_keys=True),
                            updated_at,
                            proposal_id,
                            version,
                            account.account_id,
                        ),
                    )
                    self._connection.execute("COMMIT")
                    return payload, True
                self._connection.execute(
                    """
                    INSERT INTO playlist_creation_operations
                        (proposal_id, proposal_version, account_id, payload_json, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        proposal_id,
                        version,
                        account.account_id,
                        json.dumps(payload, sort_keys=True),
                        updated_at,
                    ),
                )
                self._connection.execute("COMMIT")
            except BaseException:
                self._connection.execute("ROLLBACK")
                raise
        return payload, True

    def save_creation(
        self,
        account: AccountContext,
        payload: dict[str, object],
        *,
        expected_updated_at: str,
    ) -> dict[str, object]:
        """Atomically update progress if no other caller has advanced it."""
        if not isinstance(account, AccountContext):
            raise _invalid("A valid account context is required.")
        proposal_id, payload_account, version, updated_at = self._creation_payload(payload)
        if payload_account != account.account_id:
            raise _unavailable()
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                cursor = self._connection.execute(
                    """
                    UPDATE playlist_creation_operations
                    SET payload_json = ?, updated_at = ?
                    WHERE proposal_id = ? AND proposal_version = ? AND account_id = ?
                      AND updated_at = ?
                    """,
                    (
                        json.dumps(payload, sort_keys=True),
                        updated_at,
                        proposal_id,
                        version,
                        account.account_id,
                        expected_updated_at,
                    ),
                )
                if cursor.rowcount != 1:
                    raise _invalid(
                        "Creation progress changed in another request.",
                        "Reload the latest operation status before continuing.",
                    )
                self._connection.execute("COMMIT")
            except BaseException:
                self._connection.execute("ROLLBACK")
                raise
        return payload

    def delete_account(self, account_id: str) -> bool:
        """Delete all proposals and creation progress for an account, verifying the purge."""
        if not isinstance(account_id, str) or not account_id.strip():
            return False
        with self._lock:
            try:
                self._connection.execute("BEGIN IMMEDIATE")
                self._connection.execute(
                    "DELETE FROM playlist_creation_operations WHERE account_id = ?", (account_id,)
                )
                self._connection.execute(
                    """
                    DELETE FROM playlist_proposal_versions
                    WHERE proposal_id IN (
                        SELECT proposal_id FROM playlist_proposals WHERE account_id = ?
                    )
                    """,
                    (account_id,),
                )
                self._connection.execute(
                    "DELETE FROM playlist_proposals WHERE account_id = ?", (account_id,)
                )
                remaining = self._connection.execute(
                    """
                    SELECT
                        (SELECT COUNT(*) FROM playlist_proposals WHERE account_id = ?)
                      + (SELECT COUNT(*) FROM playlist_creation_operations WHERE account_id = ?)
                    """,
                    (account_id, account_id),
                ).fetchone()[0]
                self._connection.execute("COMMIT")
                return remaining == 0
            except sqlite3.Error:
                if self._connection.in_transaction:
                    self._connection.execute("ROLLBACK")
                return False
