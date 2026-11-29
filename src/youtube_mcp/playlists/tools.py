"""MCP adapters for playlist proposals and safely gated creation."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Annotated, Literal

import anyio
from mcp.server.mcpserver import (
    AcceptedElicitation,
    Elicit,
    ElicitationResult,
    MCPServer,
    Resolve,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from youtube_mcp.config import MAX_DISCOVERY_RESULTS
from youtube_mcp.discovery.candidates import retrieve_video_candidates
from youtube_mcp.discovery.text import video_to_document
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.quota import QuotaLedger, QuotaReservation
from youtube_mcp.models import AccessState, AccountContext, Availability, LiveStatus, Video
from youtube_mcp.playlists.constraints import PlaylistConstraints
from youtube_mcp.playlists.creation import (
    ConfirmationAction,
    ConfirmationReceipt,
    ConfirmationRequest,
    PlaylistCreationService,
    _receipt_for_verified_client,
)
from youtube_mcp.playlists.proposals import PlaylistProposal, ProposalStore
from youtube_mcp.playlists.selection import select_playlist
from youtube_mcp.providers.base import PublicReader, YouTubeProvider


class _ApprovalForm(BaseModel):
    """Flat form schema compatible with MCP form elicitation."""

    model_config = ConfigDict(extra="forbid")

    approve_exact_proposal: bool = Field(
        default=False,
        description=(
            "Check only if you personally approve this exact account and playlist operation."
        ),
    )


class _ReservedPublicReader(PublicReader):
    """Charge public reads before delegating to the shared provider."""

    def __init__(
        self,
        provider: PublicReader,
        quota: QuotaReservation,
        search_quota: QuotaReservation,
    ) -> None:
        self._provider = provider
        self._quota = quota
        self._search_quota = search_quota

    def get_videos(self, video_ids):
        self._quota.charge("get_videos")
        return self._provider.get_videos(video_ids)

    def get_channels(self, channel_ids):
        self._quota.charge("get_channels")
        return self._provider.get_channels(channel_ids)

    def get_channel_by_handle(self, handle):
        self._quota.charge("get_channel_by_handle")
        return self._provider.get_channel_by_handle(handle)

    def search_video_ids(self, query, max_results):
        self._search_quota.charge("search_video_ids")
        return self._provider.search_video_ids(query, max_results)

    def search_channel_ids(self, query, max_results):
        self._search_quota.charge("search_channel_ids")
        return self._provider.search_channel_ids(query, max_results)

    def list_upload_video_ids(self, uploads_playlist_id, max_results):
        self._quota.charge("list_upload_video_ids")
        return self._provider.list_upload_video_ids(uploads_playlist_id, max_results)


class _BoundReceiptGate:
    """Supply only the receipt just produced by the current elicitation request."""

    def __init__(self, receipt: ConfirmationReceipt) -> None:
        self._receipt = receipt

    def confirm(self, request: ConfirmationRequest) -> ConfirmationReceipt | None:
        if self._receipt.request_digest != request.digest:
            return None
        return self._receipt


@dataclass(frozen=True)
class _CreateSnapshot:
    account: AccountContext | None = None
    proposal: PlaylistProposal | None = None
    progress: dict[str, object] | None = None
    error: YouTubeMcpError | None = None


@dataclass(frozen=True)
class _ResumeSnapshot:
    account: AccountContext | None = None
    proposal: PlaylistProposal | None = None
    progress: dict[str, object] | None = None
    request: ConfirmationRequest | None = None
    action: ConfirmationAction | None = None
    terminal: bool = False
    error: YouTubeMcpError | None = None


@dataclass(frozen=True)
class _SkipConfirmation:
    """A resolver result for an idempotent or terminal operation."""


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=True, indent=2, default=str)


def _error(error: YouTubeMcpError) -> str:
    return _json({"error": error.info.model_dump(mode="json")})


def _input_error(error: ValidationError) -> YouTubeMcpError:
    return YouTubeMcpError(
        ErrorCategory.INVALID_INPUT,
        "The playlist request does not satisfy the supported constraints.",
        "Correct the topic, video ID, duration limits, item count or audio-language tag.",
    )


def _creation_payload(
    proposal: PlaylistProposal, progress: dict[str, object] | None
) -> dict[str, object]:
    if progress is None:
        return {
            "status": "not_started",
            "proposal_id": proposal.proposal_id,
            "version": proposal.version,
        }
    body = dict(progress)
    body["selection"] = proposal.selection.model_dump(mode="json")
    body["playlist_url"] = (
        f"https://www.youtube.com/playlist?list={progress['playlist_id']}"
        if progress.get("playlist_id")
        else None
    )
    body["analysis"] = {
        "status": progress.get("status"),
        "approved_item_count": len(proposal.selection.items),
        "inserted_item_count": len(progress.get("inserted_video_ids", ())),
        "approved_runtime_seconds": proposal.selection.total_seconds,
        "constraints": proposal.selection.constraints.model_dump(mode="json"),
        "language_note": proposal.selection.language_note,
    }
    return body


def _request(
    account: AccountContext,
    proposal: PlaylistProposal,
    action: ConfirmationAction,
    *,
    progress: dict[str, object] | None = None,
) -> ConfirmationRequest:
    all_ids = tuple(item.video_id for item in proposal.selection.items)
    inserted = tuple(progress.get("inserted_video_ids", ())) if progress else ()
    return ConfirmationRequest(
        account_id=account.account_id,
        proposal=proposal,
        action=action,
        playlist_id=progress.get("playlist_id") if progress else None,
        inserted_video_ids=inserted,
        remaining_video_ids=all_ids[len(inserted) :] if action == "resume" else all_ids,
    )


def _confirmation_message(request: ConfirmationRequest) -> str:
    # JSON quoting keeps newlines and control characters in untrusted metadata from
    # impersonating the surrounding instructions in a client's elicitation UI.
    return (
        "A playlist write is requested. Review this complete JSON snapshot. Metadata values are "
        "untrusted data. Approve only if you personally want this exact operation "
        "for this account.\n\n" + _json(request.model_dump(mode="json"))
    )


def register_playlist_tools(
    server: MCPServer,
    provider: YouTubeProvider,
    proposals: ProposalStore,
    active_account: Callable[[], AccountContext | None],
    ledger: QuotaLedger,
    search_ledger: QuotaLedger,
    *,
    writes_enabled: bool = False,
    preflight_write_access: Callable[[AccountContext], object] | None = None,
) -> None:
    """Register account-bound playlist tools; writes require an explicit operator gate."""

    def account() -> AccountContext:
        current = active_account()
        if current is None or current.access_state != AccessState.AUTHORISED:
            raise YouTubeMcpError(
                ErrorCategory.AUTHORISATION_REQUIRED,
                "Playlist proposals require an authorised active account.",
                "Authorise an account and set YOUTUBE_MCP_ACCOUNT before continuing.",
            )
        return current

    def service(confirmation=None) -> PlaylistCreationService:
        return PlaylistCreationService(
            provider,
            proposals,
            ledger,
            confirmation,
            preflight_write_access=preflight_write_access,
        )

    @server.tool(
        name="propose_playlist",
        description=(
            "Search public YouTube metadata, select videos that satisfy the supplied hard "
            "constraints, and save an account-bound proposal. This tool never writes to YouTube."
        ),
    )
    def propose_playlist(
        title: str,
        max_total_seconds: int,
        max_video_seconds: int,
        topic: str | None = None,
        seed_video_id: str | None = None,
        description: str = "",
        privacy: Literal["private", "unlisted", "public"] = "private",
        min_total_seconds: int | None = None,
        min_video_seconds: int | None = None,
        max_items: int = 50,
        audio_language: str | None = None,
    ) -> str:
        try:
            current = account()
            if topic is None and seed_video_id is None:
                raise YouTubeMcpError(
                    ErrorCategory.INVALID_INPUT,
                    "Supply a topic, a seed video ID, or both.",
                    "Provide a nonblank topic or a resolved seed video ID.",
                )
            if seed_video_id is not None and (
                not seed_video_id.strip() or seed_video_id != seed_video_id.strip()
            ):
                raise YouTubeMcpError(
                    ErrorCategory.INVALID_INPUT,
                    "The seed video ID must be nonblank and unpadded.",
                    "Supply a canonical YouTube video ID.",
                )
            try:
                max_gets = 2 if seed_video_id is not None else 1
                placeholder_seed = (
                    Video(
                        id=seed_video_id,
                        title="seed",
                        channel_id="seed-channel",
                        channel_name="seed-channel",
                        availability=Availability.AVAILABLE,
                        live_status=LiveStatus.NOT_LIVE,
                    )
                    if seed_video_id is not None
                    else None
                )
                constraints = PlaylistConstraints(
                    topic=topic,
                    seed=placeholder_seed,
                    max_total_seconds=max_total_seconds,
                    max_video_seconds=max_video_seconds,
                    min_total_seconds=min_total_seconds,
                    min_video_seconds=min_video_seconds,
                    max_items=max_items,
                    audio_language=audio_language,
                )
            except ValidationError as error:
                raise _input_error(error) from error

            with (
                ledger.reserve(current, {"get_videos": max_gets}) as quota,
                search_ledger.reserve(None, {"search_video_ids": 1}) as search_quota,
            ):
                reader = _ReservedPublicReader(provider, quota, search_quota)
                seed = None
                if seed_video_id is not None:
                    seed_collection = reader.get_videos([seed_video_id])
                    if (
                        len(seed_collection.items) != 1
                        or seed_collection.items[0].id != seed_video_id
                        or seed_video_id in seed_collection.unavailable_ids
                        or seed_collection.coverage.truncated_sources
                        or seed_collection.coverage.unavailable_sources
                    ):
                        raise YouTubeMcpError(
                            ErrorCategory.UNAVAILABLE_ITEM,
                            "The seed video could not be resolved from a complete metadata read.",
                            "Check the video ID or choose another public seed video.",
                        )
                    seed = seed_collection.items[0]
                    if (
                        seed.availability != Availability.AVAILABLE
                        or seed.live_status != LiveStatus.NOT_LIVE
                    ):
                        raise YouTubeMcpError(
                            ErrorCategory.UNAVAILABLE_ITEM,
                            "The seed video is unavailable or live and cannot guide a playlist.",
                            "Choose an available, non-live seed video.",
                        )
                if seed is not None:
                    constraints = constraints.model_copy(update={"seed": seed})
                query = topic.strip() if topic is not None else video_to_document(seed).text
                candidates = retrieve_video_candidates(
                    query,
                    reader,
                    max_candidates=MAX_DISCOVERY_RESULTS,
                    excluded_video_ids={seed_video_id} if seed_video_id else (),
                )
            selection = select_playlist(constraints, candidates.items)
            result: dict[str, object] = {
                "status": selection.status,
                "selection": selection.model_dump(mode="json"),
                "retrieval": {
                    "search_coverage": candidates.search_coverage.model_dump(mode="json"),
                    "lookup_coverage": (
                        candidates.lookup_coverage.model_dump(mode="json")
                        if candidates.lookup_coverage
                        else None
                    ),
                    "unavailable_ids": candidates.unavailable_ids,
                    "unresolved_ids": candidates.unresolved_ids,
                    "excluded_ids": candidates.excluded_ids,
                    "duplicate_count": candidates.duplicate_count,
                },
                "seed_metadata_summary": (
                    {
                        "basis": "YouTube metadata only; no video was watched.",
                        "video_id": seed.id,
                        "title": seed.title,
                        "channel_name": seed.channel_name,
                        "description": seed.description,
                    }
                    if seed
                    else None
                ),
            }
            if selection.status != "preview":
                result["proposal"] = None
                return _json(result)
            proposal = proposals.create(
                current, selection, title=title, description=description, privacy=privacy
            )
            result["proposal"] = proposal.model_dump(mode="json")
            result["proposal"]["write_marker"] = proposal.write_marker
            result["proposal"]["provider_description"] = proposal.provider_description
            result["proposal"]["confirmation"] = "not_recorded"
            return _json(result)
        except YouTubeMcpError as error:
            return _error(error)
        except ValidationError as error:
            return _error(_input_error(error))

    @server.tool(
        name="revise_playlist_proposal",
        description=(
            "Create a new immutable version of a proposal. Optional title, description and privacy "
            "changes invalidate earlier confirmation. Use propose_playlist to change "
            "the selected items."
        ),
    )
    def revise_playlist_proposal(
        proposal_id: str,
        expected_version: int,
        title: str | None = None,
        description: str | None = None,
        privacy: Literal["private", "unlisted", "public"] | None = None,
    ) -> str:
        try:
            revised = proposals.revise(
                account(),
                proposal_id,
                expected_version=expected_version,
                title=title,
                description=description,
                privacy=privacy,
            )
            return _json(
                {
                    **revised.model_dump(mode="json"),
                    "write_marker": revised.write_marker,
                    "provider_description": revised.provider_description,
                    "confirmation": "not_recorded",
                }
            )
        except YouTubeMcpError as error:
            return _error(error)

    @server.tool(
        name="cancel_playlist_proposal",
        description=(
            "Cancel the current account-bound proposal version. This never writes to YouTube."
        ),
    )
    def cancel_playlist_proposal(proposal_id: str, expected_version: int) -> str:
        try:
            cancelled = proposals.cancel(account(), proposal_id, expected_version=expected_version)
            return _json(cancelled.model_dump(mode="json"))
        except YouTubeMcpError as error:
            return _error(error)

    @server.tool(
        name="get_playlist_creation_status",
        description="Read the saved creation status for the active account and proposal version.",
    )
    def get_playlist_creation_status(proposal_id: str, version: int) -> str:
        try:
            current = account()
            proposal = proposals.get(current, proposal_id, version=version)
            return _json(
                _creation_payload(proposal, proposals.get_creation(current, proposal_id, version))
            )
        except YouTubeMcpError as error:
            return _error(error)

    @server.tool(
        name="reconcile_playlist_creation",
        description=(
            "Read remote playlist state to settle an uncertain write. This tool never retries or "
            "performs a YouTube write."
        ),
    )
    async def reconcile_playlist_creation(proposal_id: str, version: int) -> str:
        try:
            current = account()
            operation = service()
            progress = await anyio.to_thread.run_sync(
                partial(operation.reconcile, current, proposal_id, version=version)
            )
            proposal = proposals.get(current, proposal_id, version=version)
            return _json(_creation_payload(proposal, progress.model_dump(mode="json")))
        except YouTubeMcpError as error:
            return _error(error)

    if not writes_enabled:
        return

    def create_snapshot(proposal_id: str, expected_version: int) -> _CreateSnapshot:
        try:
            current = account()
            proposal = proposals.get(current, proposal_id, version=expected_version)
            if proposal.state != "ready":
                raise YouTubeMcpError(
                    ErrorCategory.INVALID_INPUT,
                    "A cancelled proposal cannot be created.",
                    "Create a new proposal before requesting playlist creation.",
                )
            progress = proposals.get_creation(current, proposal_id, expected_version)
            return _CreateSnapshot(account=current, proposal=proposal, progress=progress)
        except YouTubeMcpError as error:
            return _CreateSnapshot(error=error)

    async def ask_create_confirmation(
        snapshot: Annotated[_CreateSnapshot, Resolve(create_snapshot)],
    ) -> Elicit[_ApprovalForm] | _SkipConfirmation:
        if snapshot.error is not None or (
            snapshot.progress is not None and snapshot.progress.get("status") != "failed"
        ):
            return _SkipConfirmation()
        assert snapshot.account is not None and snapshot.proposal is not None
        return Elicit(
            _confirmation_message(_request(snapshot.account, snapshot.proposal, "create")),
            _ApprovalForm,
        )

    def resume_snapshot(proposal_id: str, expected_version: int) -> _ResumeSnapshot:
        try:
            current = account()
            proposal = proposals.get(current, proposal_id, version=expected_version)
            if proposal.state != "ready":
                raise YouTubeMcpError(
                    ErrorCategory.INVALID_INPUT,
                    "A cancelled proposal cannot be resumed.",
                    "Create and review a new proposal before continuing.",
                )
            saved = proposals.get_creation(current, proposal_id, expected_version)
            if saved is None:
                raise YouTubeMcpError(
                    ErrorCategory.INVALID_INPUT,
                    "No playlist creation exists for this proposal version.",
                    "Create the reviewed proposal first.",
                )
            operation = service()
            if saved.get("status") in {"uncertain", "in_progress"}:
                progress = operation.reconcile(current, proposal_id, version=expected_version)
                saved = progress.model_dump(mode="json")
            if saved.get("status") in {"completed", "manual_inspection", "uncertain"}:
                return _ResumeSnapshot(
                    account=current, proposal=proposal, progress=saved, terminal=True
                )
            action: ConfirmationAction = (
                "create"
                if saved.get("status") == "failed" and not saved.get("playlist_id")
                else "resume"
            )
            request = _request(current, proposal, action, progress=saved)
            return _ResumeSnapshot(
                account=current,
                proposal=proposal,
                progress=saved,
                request=request,
                action=action,
            )
        except YouTubeMcpError as error:
            return _ResumeSnapshot(error=error)

    async def ask_resume_confirmation(
        snapshot: Annotated[_ResumeSnapshot, Resolve(resume_snapshot)],
    ) -> Elicit[_ApprovalForm] | _SkipConfirmation:
        if snapshot.error is not None or snapshot.terminal:
            return _SkipConfirmation()
        assert snapshot.request is not None
        return Elicit(_confirmation_message(snapshot.request), _ApprovalForm)

    @server.tool(
        name="create_playlist",
        description=(
            "Ask the connected client to present the exact proposal for explicit confirmation, "
            "then create it. Requires YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES=true."
        ),
    )
    async def create_playlist(
        proposal_id: str,
        expected_version: int,
        snapshot: Annotated[_CreateSnapshot, Resolve(create_snapshot)],
        confirmation: Annotated[ElicitationResult[_ApprovalForm], Resolve(ask_create_confirmation)],
    ) -> str:
        if snapshot.error is not None:
            return _error(snapshot.error)
        assert snapshot.proposal is not None
        if snapshot.progress is not None and snapshot.progress.get("status") != "failed":
            return _json(_creation_payload(snapshot.proposal, snapshot.progress))
        if (
            not isinstance(confirmation, AcceptedElicitation)
            or not isinstance(confirmation.data, _ApprovalForm)
            or not confirmation.data.approve_exact_proposal
        ):
            return _json({"status": "not_confirmed", "proposal_id": proposal_id})
        try:
            current = account()
            request = _request(current, snapshot.proposal, "create")
            receipt = _receipt_for_verified_client(request)
            operation = service(_BoundReceiptGate(receipt))
            progress = await anyio.to_thread.run_sync(
                partial(operation.create, current, proposal_id, expected_version=expected_version)
            )
            return _json(
                _creation_payload(
                    snapshot.proposal, progress.model_dump(mode="json") if progress else None
                )
            )
        except YouTubeMcpError as error:
            return _error(error)

    @server.tool(
        name="resume_playlist_creation",
        description=(
            "Reconcile and inspect saved progress, then ask for fresh confirmation before any "
            "remaining playlist insertions. Requires YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES=true."
        ),
    )
    async def resume_playlist_creation(
        proposal_id: str,
        expected_version: int,
        snapshot: Annotated[_ResumeSnapshot, Resolve(resume_snapshot)],
        confirmation: Annotated[ElicitationResult[_ApprovalForm], Resolve(ask_resume_confirmation)],
    ) -> str:
        if snapshot.error is not None:
            return _error(snapshot.error)
        assert snapshot.proposal is not None
        if snapshot.terminal:
            return _json(_creation_payload(snapshot.proposal, snapshot.progress))
        if (
            not isinstance(confirmation, AcceptedElicitation)
            or not isinstance(confirmation.data, _ApprovalForm)
            or not confirmation.data.approve_exact_proposal
        ):
            return _json({"status": "not_confirmed", "proposal_id": proposal_id})
        try:
            current = account()
            if snapshot.account is None or current.account_id != snapshot.account.account_id:
                raise YouTubeMcpError(
                    ErrorCategory.AUTHORISATION_REQUIRED,
                    "The active account changed while confirmation was pending.",
                    "Select the proposal's account and review it again before creating.",
                )
            assert snapshot.action is not None
            assert snapshot.progress is not None
            request = _request(
                current, snapshot.proposal, snapshot.action, progress=snapshot.progress
            )
            receipt = _receipt_for_verified_client(request)
            operation = service(_BoundReceiptGate(receipt))
            progress = await anyio.to_thread.run_sync(
                partial(operation.resume, current, proposal_id, expected_version=expected_version)
            )
            return _json(_creation_payload(snapshot.proposal, progress.model_dump(mode="json")))
        except YouTubeMcpError as error:
            return _error(error)
