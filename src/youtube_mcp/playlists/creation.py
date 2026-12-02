"""Confirmed playlist creation with durable progress and conservative recovery."""

import hashlib
import json
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from youtube_mcp.errors import ErrorCategory, ErrorInfo, YouTubeMcpError
from youtube_mcp.infrastructure.quota import QuotaLedger
from youtube_mcp.models import (
    AccessState,
    AccountContext,
    Availability,
    LiveStatus,
    WriteStatus,
)
from youtube_mcp.playlists.constraints import normalize_audio_language
from youtube_mcp.playlists.proposals import (
    PlaylistCreationProgress,
    PlaylistProposal,
    ProposalStore,
)
from youtube_mcp.providers.base import YouTubeProvider

type ConfirmationAction = Literal["create", "resume"]


class ConfirmationRequest(BaseModel):
    """The complete account, proposal and action a verified client must display."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    account_id: str = Field(min_length=1)
    proposal: PlaylistProposal
    action: ConfirmationAction
    playlist_id: str | None = None
    inserted_video_ids: tuple[str, ...] = ()
    remaining_video_ids: tuple[str, ...]

    @property
    def digest(self) -> str:
        body = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(body.encode("utf-8")).hexdigest()


class ConfirmationReceipt(BaseModel):
    """Internal receipt bound to the exact account, snapshot and action."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    account_id: str = Field(min_length=1)
    proposal_id: str = Field(min_length=1)
    proposal_version: int = Field(ge=1)
    action: ConfirmationAction
    request_digest: str = Field(min_length=1)
    issued_at: AwareDatetime


class ConfirmationGate(Protocol):
    """A trusted, server-side adapter; never accept this receipt as a tool argument."""

    def confirm(self, request: ConfirmationRequest) -> ConfirmationReceipt | None:
        """Return an exact, verified approval or ``None`` when the user did not approve."""


class DisabledConfirmationGate:
    """Fail closed until a supported client's human confirmation has been verified."""

    def confirm(self, request: ConfirmationRequest) -> ConfirmationReceipt | None:
        del request
        raise YouTubeMcpError(
            ErrorCategory.AUTHORISATION_REQUIRED,
            "No verified human-confirmation client is configured; playlist writes are disabled.",
            "Use a client whose confirmation UI has been tested, then retry the exact proposal.",
        )


def _receipt_for_verified_client(
    request: ConfirmationRequest, *, issued_at: datetime | None = None
) -> ConfirmationReceipt:
    """Build a receipt inside a verified client adapter after its user action."""
    return ConfirmationReceipt(
        account_id=request.account_id,
        proposal_id=request.proposal.proposal_id,
        proposal_version=request.proposal.version,
        action=request.action,
        request_digest=request.digest,
        issued_at=issued_at or datetime.now(UTC),
    )


def _invalid(message: str, recovery: str) -> YouTubeMcpError:
    return YouTubeMcpError(ErrorCategory.INVALID_INPUT, message, recovery)


def _partial(message: str, recovery: str) -> ErrorInfo:
    return ErrorInfo(category=ErrorCategory.PARTIAL_CREATION, message=message, recovery=recovery)


class PlaylistCreationService:
    """Create only after an injected trusted gate approves the exact proposal and action.

    The default gate is disabled. Production callers must also supply a preflight that checks
    write scope before the workflow's first YouTube API call.
    """

    def __init__(
        self,
        provider: YouTubeProvider,
        proposals: ProposalStore,
        ledger: QuotaLedger,
        confirmation: ConfirmationGate | None = None,
        *,
        preflight_write_access: Callable[[AccountContext], object] | None = None,
    ) -> None:
        self._provider = provider
        self._proposals = proposals
        self._ledger = ledger
        self._confirmation = confirmation or DisabledConfirmationGate()
        self._preflight_write_access = preflight_write_access
        self._lock = threading.RLock()

    def _check_write_access(self, account: AccountContext) -> None:
        if self._preflight_write_access is None:
            raise YouTubeMcpError(
                ErrorCategory.AUTHORISATION_REQUIRED,
                "Playlist write access has not been checked before creation.",
                "Configure a write-scope preflight and authorise the account with playlist-write "
                "access.",
            )
        self._preflight_write_access(account)

    @staticmethod
    def _require_authorised(account: AccountContext) -> None:
        if (
            not isinstance(account, AccountContext)
            or account.access_state != AccessState.AUTHORISED
        ):
            raise YouTubeMcpError(
                ErrorCategory.AUTHORISATION_REQUIRED,
                "Playlist creation requires an authorised account.",
                "Authorise the target account and reload the proposal.",
            )

    @staticmethod
    def _all_video_ids(proposal: PlaylistProposal) -> tuple[str, ...]:
        return tuple(item.video_id for item in proposal.selection.items)

    @staticmethod
    def _request(
        account: AccountContext,
        proposal: PlaylistProposal,
        action: ConfirmationAction,
        *,
        playlist_id: str | None = None,
        inserted_video_ids: tuple[str, ...] = (),
        remaining_video_ids: tuple[str, ...] | None = None,
    ) -> ConfirmationRequest:
        return ConfirmationRequest(
            account_id=account.account_id,
            proposal=proposal,
            action=action,
            playlist_id=playlist_id,
            inserted_video_ids=inserted_video_ids,
            remaining_video_ids=(
                remaining_video_ids
                if remaining_video_ids is not None
                else PlaylistCreationService._all_video_ids(proposal)
            ),
        )

    def _approve(self, request: ConfirmationRequest) -> ConfirmationReceipt | None:
        receipt = self._confirmation.confirm(request)
        if receipt is None:
            return None
        expected = (
            request.account_id,
            request.proposal.proposal_id,
            request.proposal.version,
            request.action,
            request.digest,
        )
        actual = (
            receipt.account_id,
            receipt.proposal_id,
            receipt.proposal_version,
            receipt.action,
            receipt.request_digest,
        )
        if actual != expected:
            raise _invalid(
                "The confirmation receipt does not match the account, proposal version or action.",
                "Reload the proposal and obtain a new confirmation for the exact operation.",
            )
        return receipt

    @staticmethod
    def _record(
        raw: dict[str, object] | None,
    ) -> PlaylistCreationProgress | None:
        return PlaylistCreationProgress.model_validate(raw) if raw is not None else None

    @staticmethod
    def _payload(record: PlaylistCreationProgress) -> dict[str, object]:
        return record.model_dump(mode="json")

    @staticmethod
    def _next_record(
        record: PlaylistCreationProgress, **changes: object
    ) -> PlaylistCreationProgress:
        now = datetime.now(UTC)
        if now <= record.updated_at:
            now = record.updated_at + timedelta(microseconds=1)
        payload = {**record.model_dump(mode="python"), **changes, "updated_at": now}
        return PlaylistCreationProgress.model_validate(payload)

    def _save(
        self,
        account: AccountContext,
        previous: PlaylistCreationProgress,
        next_record: PlaylistCreationProgress,
    ) -> PlaylistCreationProgress:
        old_time = self._payload(previous)["updated_at"]
        saved = self._proposals.save_creation(
            account,
            self._payload(next_record),
            expected_updated_at=str(old_time),
        )
        return PlaylistCreationProgress.model_validate(saved)

    def _check_channel(self, account: AccountContext, *, reservation) -> None:
        """Channel-eligibility preflight: an account without a channel reaches no write.

        ``get_own_channel`` raises CHANNEL_REQUIRED, which propagates before any progress
        record or write exists, so nothing is left to reconcile.
        """
        reservation.charge("get_own_channel")
        self._provider.get_own_channel(account)

    def _check_fresh_metadata(
        self,
        proposal: PlaylistProposal,
        video_ids: tuple[str, ...],
        *,
        reservation,
    ) -> None:
        """Recheck exact titles and eligibility before any playlist write."""
        reservation.charge("get_videos")
        collected = self._provider.get_videos(video_ids)
        current = {video.id: video for video in collected.items}
        selected = {item.video_id: item for item in proposal.selection.items}
        missing = set(video_ids) - current.keys()
        missing.update(set(video_ids) & set(collected.unavailable_ids))
        if (
            missing
            or len(current) != len(collected.items)
            or set(current) != set(video_ids)
            or collected.coverage.truncated_sources
            or collected.coverage.unavailable_sources
        ):
            raise YouTubeMcpError(
                ErrorCategory.UNAVAILABLE_ITEM,
                "The current metadata read is incomplete or an approved video is unavailable.",
                "Retry with a complete read or create a new proposal without unavailable videos.",
            )
        constraints = proposal.selection.constraints
        for video_id in video_ids:
            video = current[video_id]
            item = selected[video_id]
            if (
                video.title != item.title
                or video.duration_seconds != item.duration_seconds
                or video.declared_audio_language != item.declared_audio_language
                or video.availability != Availability.AVAILABLE
                or video.live_status != LiveStatus.NOT_LIVE
            ):
                raise YouTubeMcpError(
                    ErrorCategory.INVALID_INPUT,
                    f"Video {video_id} changed or no longer meets the approved preview.",
                    "Create and review a fresh proposal before trying again.",
                )
            if (
                video.duration_seconds is None
                or (
                    constraints.min_video_seconds is not None
                    and video.duration_seconds < constraints.min_video_seconds
                )
                or video.duration_seconds > constraints.max_video_seconds
                or video.duration_seconds > constraints.max_total_seconds
            ):
                raise YouTubeMcpError(
                    ErrorCategory.INVALID_INPUT,
                    f"Video {video_id} no longer satisfies the approved duration limit.",
                    "Create and review a fresh proposal before trying again.",
                )
            if constraints.audio_language is not None:
                language = normalize_audio_language(video.declared_audio_language)
                if language is None or (
                    language != constraints.audio_language
                    and not language.startswith(constraints.audio_language + "-")
                ):
                    raise YouTubeMcpError(
                        ErrorCategory.INVALID_INPUT,
                        f"Video {video_id} no longer satisfies the approved audio-language rule.",
                        "Create and review a fresh proposal before trying again.",
                    )

    def _initial_record(
        self,
        account: AccountContext,
        proposal: PlaylistProposal,
        receipt: ConfirmationReceipt,
    ) -> PlaylistCreationProgress:
        now = datetime.now(UTC)
        return PlaylistCreationProgress(
            operation_id=str(uuid4()),
            proposal_id=proposal.proposal_id,
            proposal_version=proposal.version,
            account_id=account.account_id,
            attempt_count=1,
            status="in_progress",
            pending_kind="create",
            approval_digest=receipt.request_digest,
            created_at=now,
            updated_at=now,
        )

    def _blocked_by_previous_version(
        self, account: AccountContext, proposal: PlaylistProposal
    ) -> None:
        unresolved = {"in_progress", "partial", "uncertain", "manual_inspection"}
        for raw in self._proposals.list_creations_for_proposal(account, proposal.proposal_id):
            if raw.get("proposal_version") != proposal.version and raw.get("status") in unresolved:
                raise YouTubeMcpError(
                    ErrorCategory.PARTIAL_CREATION,
                    "An earlier version has an unresolved playlist creation.",
                    "Reconcile or manually inspect that operation before creating a newer version.",
                )

    def create(
        self, account: AccountContext, proposal_id: str, *, expected_version: int
    ) -> PlaylistCreationProgress | None:
        """Create once for the current version; completed calls replay saved progress."""
        self._require_authorised(account)
        proposal = self._proposals.get(account, proposal_id, version=expected_version)
        if proposal.state != "ready":
            raise _invalid("A cancelled proposal cannot be created.", "Create a new proposal.")
        existing = self._record(
            self._proposals.get_creation(account, proposal_id, proposal.version)
        )
        if existing is not None and existing.status != "failed":
            return existing
        self._blocked_by_previous_version(account, proposal)
        ids = self._all_video_ids(proposal)
        request = self._request(account, proposal, "create", remaining_video_ids=ids)
        receipt = self._approve(request)
        if receipt is None:
            return None

        self._check_write_access(account)

        plan = {
            "get_own_channel": 1,
            "get_videos": 1,
            "create_playlist": 1,
            "insert_playlist_item": len(ids),
        }
        with self._lock, self._ledger.reserve(account, plan) as reservation:
            self._check_channel(account, reservation=reservation)
            self._check_fresh_metadata(proposal, ids, reservation=reservation)
            initial = self._initial_record(account, proposal, receipt)
            raw, started = self._proposals.begin_creation(
                account, proposal.proposal_id, proposal.version, self._payload(initial)
            )
            if not started:
                return PlaylistCreationProgress.model_validate(raw)
            progress = PlaylistCreationProgress.model_validate(raw)
            try:
                created = self._provider.create_playlist(
                    account,
                    proposal.title,
                    proposal.provider_description,
                    proposal.privacy,
                    reservation=reservation,
                )
            except YouTubeMcpError as error:
                failed = self._next_record(
                    progress,
                    status="failed",
                    pending_kind=None,
                    error=error.info,
                )
                self._save(account, progress, failed)
                raise

            if created.status == WriteStatus.FAILED:
                failed = self._next_record(
                    progress,
                    status="failed",
                    pending_kind=None,
                    error=created.error,
                )
                return self._save(account, progress, failed)
            if created.status == WriteStatus.UNCERTAIN:
                uncertain = self._next_record(
                    progress,
                    status="uncertain",
                    pending_kind="create",
                    error=_partial(
                        "Playlist creation timed out; the remote playlist may exist.",
                        "Inspect account-scoped marker readback. Never retry create automatically.",
                    ),
                )
                progress = self._save(account, progress, uncertain)
            else:
                progress = self._save(
                    account,
                    progress,
                    self._next_record(
                        progress,
                        playlist_id=created.remote_id,
                        pending_kind=None,
                        error=None,
                    ),
                )
                progress = self._insert_remaining(
                    account, proposal, progress, reservation, start_index=0
                )

        if progress.status == "uncertain":
            return self.reconcile(account, proposal_id, version=proposal.version)
        return progress

    def _insert_remaining(
        self,
        account: AccountContext,
        proposal: PlaylistProposal,
        progress: PlaylistCreationProgress,
        reservation,
        *,
        start_index: int,
    ) -> PlaylistCreationProgress:
        ids = self._all_video_ids(proposal)
        for index in range(start_index, len(ids)):
            video_id = ids[index]
            before = progress
            pending = self._next_record(
                progress,
                status="in_progress",
                pending_kind="insert",
                pending_video_index=index,
                baseline_video_ids=progress.inserted_video_ids,
                error=None,
            )
            progress = self._save(account, before, pending)
            try:
                result = self._provider.insert_playlist_item(
                    account,
                    progress.playlist_id,
                    video_id,
                    index,
                    reservation=reservation,
                )
            except YouTubeMcpError as error:
                partial = self._next_record(
                    progress,
                    status="partial",
                    pending_kind=None,
                    pending_video_index=None,
                    baseline_video_ids=None,
                    error=error.info,
                )
                return self._save(account, progress, partial)
            if result.status == WriteStatus.SUCCEEDED:
                inserted = (*progress.inserted_video_ids, video_id)
                next_status = "completed" if len(inserted) == len(ids) else "in_progress"
                updated = self._next_record(
                    progress,
                    status=next_status,
                    inserted_video_ids=inserted,
                    pending_kind=None,
                    pending_video_index=None,
                    baseline_video_ids=None,
                    error=None,
                )
                progress = self._save(account, progress, updated)
                continue
            if result.status == WriteStatus.FAILED:
                partial = self._next_record(
                    progress,
                    status="partial",
                    pending_kind=None,
                    pending_video_index=None,
                    baseline_video_ids=None,
                    error=result.error,
                )
                return self._save(account, progress, partial)
            uncertain = self._next_record(
                progress,
                status="uncertain",
                pending_kind="insert",
                error=_partial(
                    f"Insertion of video {video_id} timed out; it may be present.",
                    "Read the playlist and reconcile this exact item before any further write.",
                ),
            )
            return self._save(account, progress, uncertain)
        return progress

    def resume(
        self, account: AccountContext, proposal_id: str, *, expected_version: int
    ) -> PlaylistCreationProgress:
        """Reconcile uncertainty, then resume pending inserts only after fresh approval."""
        self._require_authorised(account)
        proposal = self._proposals.get(account, proposal_id, version=expected_version)
        if proposal.state != "ready":
            raise _invalid("A cancelled proposal cannot be resumed.", "Create a new proposal.")
        progress = self._record(
            self._proposals.get_creation(account, proposal_id, proposal.version)
        )
        if progress is None:
            raise _invalid(
                "No saved creation exists for this proposal.", "Create the approved proposal first."
            )
        if progress.status == "completed":
            return progress
        if progress.status == "manual_inspection":
            return progress
        if progress.status == "failed" and progress.playlist_id is None:
            retry = self.create(account, proposal_id, expected_version=expected_version)
            return retry if retry is not None else progress
        self._check_write_access(account)
        if progress.status in {"uncertain", "in_progress"}:
            progress = self.reconcile(account, proposal_id, version=proposal.version)
            if progress.status in {"uncertain", "manual_inspection", "completed"}:
                return progress
        if progress.playlist_id is None:
            return progress

        if progress.status == "partial":
            with self._ledger.reserve(account, {"list_playlist_items": 1}) as reservation:
                reservation.charge("list_playlist_items")
                listing = self._provider.list_playlist_items(account, progress.playlist_id, 50)
            observed = tuple(item.video_id for item in listing.items)
            if (
                listing.coverage.truncated_sources
                or listing.coverage.unavailable_sources
                or observed != progress.inserted_video_ids
            ):
                return self._save(
                    account,
                    progress,
                    self._next_record(
                        progress,
                        status="manual_inspection",
                        error=_partial(
                            "The playlist no longer matches the recorded inserted-item prefix.",
                            "Inspect concurrent changes before considering another insertion.",
                        ),
                    ),
                )
        ids = self._all_video_ids(proposal)
        remaining = ids[len(progress.inserted_video_ids) :]
        if not remaining:
            return self._save(
                account,
                progress,
                self._next_record(
                    progress,
                    status="completed",
                    pending_kind=None,
                    pending_video_index=None,
                    baseline_video_ids=None,
                    error=None,
                ),
            )

        request = self._request(
            account,
            proposal,
            "resume",
            playlist_id=progress.playlist_id,
            inserted_video_ids=progress.inserted_video_ids,
            remaining_video_ids=remaining,
        )
        receipt = self._approve(request)
        if receipt is None:
            return progress
        plan = {"get_own_channel": 1, "get_videos": 1, "insert_playlist_item": len(remaining)}
        with self._lock, self._ledger.reserve(account, plan) as reservation:
            self._check_channel(account, reservation=reservation)
            self._check_fresh_metadata(proposal, remaining, reservation=reservation)
            current = self._record(
                self._proposals.get_creation(account, proposal_id, proposal.version)
            )
            if current is None or current.updated_at != progress.updated_at:
                raise _invalid(
                    "Creation progress changed while confirmation was pending.",
                    "Reload the operation status and review a new recovery plan.",
                )
            started = self._next_record(
                progress,
                operation_id=str(uuid4()),
                status="in_progress",
                pending_kind=None,
                pending_video_index=None,
                baseline_video_ids=None,
                approval_digest=receipt.request_digest,
                error=None,
            )
            progress = self._save(account, progress, started)
            try:
                progress = self._insert_remaining(
                    account,
                    proposal,
                    progress,
                    reservation,
                    start_index=len(progress.inserted_video_ids),
                )
            except YouTubeMcpError as error:
                partial = self._next_record(
                    progress, status="partial", error=error.info, pending_kind=None
                )
                progress = self._save(account, progress, partial)
                raise
        if progress.status == "uncertain":
            return self.reconcile(account, proposal_id, version=proposal.version)
        return progress

    def reconcile(
        self, account: AccountContext, proposal_id: str, *, version: int
    ) -> PlaylistCreationProgress:
        """Use complete account-scoped reads to settle applied writes, never inferred absence."""
        self._require_authorised(account)
        proposal = self._proposals.get(account, proposal_id, version=version)
        progress = self._record(self._proposals.get_creation(account, proposal_id, version))
        if progress is None:
            raise _invalid(
                "No saved creation exists for this proposal.", "Create the approved proposal first."
            )
        if progress.status not in {"uncertain", "in_progress"}:
            return progress

        if progress.pending_kind == "create" or (
            progress.pending_kind is None and progress.playlist_id is None
        ):
            with self._ledger.reserve(account, {"list_playlists": 1}) as reservation:
                reservation.charge("list_playlists")
                listing = self._provider.list_playlists(account, 50)
            matches = [
                playlist
                for playlist in listing.items
                if playlist.description
                and proposal.write_marker in playlist.description.splitlines()
            ]
            incomplete = bool(
                listing.coverage.truncated_sources
                or listing.coverage.unavailable_sources
                or listing.coverage.missing_fields.get("playlist_description", 0)
            )
            if len(matches) == 1 and not incomplete:
                return self._save(
                    account,
                    progress,
                    self._next_record(
                        progress,
                        status="partial",
                        playlist_id=matches[0].id,
                        pending_kind=None,
                        pending_video_index=None,
                        baseline_video_ids=None,
                        error=_partial(
                            "Marker confirms creation; no items were inserted after the timeout.",
                            "Review and confirm the remaining approved videos.",
                        ),
                    ),
                )
            if len(matches) > 1 or incomplete:
                return self._save(
                    account,
                    progress,
                    self._next_record(
                        progress,
                        status="manual_inspection",
                        error=_partial(
                            "Playlist marker readback is incomplete or has multiple matches.",
                            "Inspect the account's playlists manually. Do not retry creation.",
                        ),
                    ),
                )
            return self._save(
                account,
                progress,
                self._next_record(
                    progress,
                    status="uncertain",
                    error=_partial(
                        "No matching marker was read; absence does not prove the create failed.",
                        "Wait or inspect. Never retry automatically.",
                    ),
                ),
            )

        if progress.pending_kind == "insert" and progress.playlist_id is not None:
            index = progress.pending_video_index
            if index is None or index >= len(proposal.selection.items):
                raise _invalid(
                    "The saved insertion progress is malformed.", "Inspect the operation."
                )
            video_id = proposal.selection.items[index].video_id
            with self._ledger.reserve(account, {"list_playlist_items": 1}) as reservation:
                reservation.charge("list_playlist_items")
                listing = self._provider.list_playlist_items(account, progress.playlist_id, 50)
            if listing.coverage.truncated_sources or listing.coverage.unavailable_sources:
                return self._save(
                    account,
                    progress,
                    self._next_record(
                        progress,
                        status="manual_inspection",
                        error=_partial(
                            "Playlist item readback is incomplete.",
                            "Inspect the playlist manually before deciding whether to continue.",
                        ),
                    ),
                )
            observed = tuple(item.video_id for item in listing.items)
            baseline = progress.baseline_video_ids or ()
            expected = (*baseline[:index], video_id, *baseline[index:])
            if observed == expected:
                complete = len(expected) == len(proposal.selection.items)
                return self._save(
                    account,
                    progress,
                    self._next_record(
                        progress,
                        status="completed" if complete else "partial",
                        inserted_video_ids=expected,
                        pending_kind=None,
                        pending_video_index=None,
                        baseline_video_ids=None,
                        error=None
                        if complete
                        else _partial(
                            "The uncertain insertion is present in the approved position.",
                            "Review and explicitly confirm the remaining insertions.",
                        ),
                    ),
                )
            if observed == baseline:
                return self._save(
                    account,
                    progress,
                    self._next_record(
                        progress,
                        status="uncertain",
                        error=_partial(
                            "The missing item may reflect propagation delay.",
                            "Wait or inspect manually. Do not retry without clear evidence.",
                        ),
                    ),
                )
            return self._save(
                account,
                progress,
                self._next_record(
                    progress,
                    status="manual_inspection",
                    error=_partial(
                        "Playlist order matches neither the before nor expected after state.",
                        "Inspect concurrent edits and the uncertain insertion manually.",
                    ),
                ),
            )

        if progress.status == "in_progress" and progress.playlist_id is not None:
            return self._save(
                account,
                progress,
                self._next_record(
                    progress,
                    status="partial",
                    error=_partial(
                        "The previous process stopped between recorded writes.",
                        "Review progress and explicitly confirm any remaining insertions.",
                    ),
                ),
            )
        return progress
