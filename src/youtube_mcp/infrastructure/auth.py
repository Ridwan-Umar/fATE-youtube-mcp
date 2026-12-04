"""OAuth access, protected token storage and account state; see docs/auth-and-privacy.md.

Tokens are stored per account as files in a directory outside the repository. They never
enter model-visible data: callers see only ``AccountContext`` (an opaque ID and an access
state) and ``YouTubeMcpError`` values with no token content.

Scopes are the minimum Google documents for each kind of work:

- personal reads: ``youtube.readonly``
- playlist writes: ``youtube``. ``playlists.insert`` and ``playlistItems.insert`` accept
  ``youtube``, ``youtube.force-ssl`` or ``youtubepartner``, not ``youtube.readonly``.

Installed apps cannot add scopes incrementally, so granting write access runs the consent
flow again with the write scope, which also covers reads.
"""

import json
import os
import re
import stat
import threading
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import AccessState, AccountContext

READ_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
WRITE_SCOPE = "https://www.googleapis.com/auth/youtube"
# Any one of these is accepted by playlists.insert and playlistItems.insert.
WRITE_CAPABLE_SCOPES = frozenset(
    {
        WRITE_SCOPE,
        "https://www.googleapis.com/auth/youtube.force-ssl",
        "https://www.googleapis.com/auth/youtubepartner",
    }
)
READ_CAPABLE_SCOPES = WRITE_CAPABLE_SCOPES | {READ_SCOPE}

REVOKE_URL = "https://oauth2.googleapis.com/revoke"

_ACCOUNT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")


class Access(StrEnum):
    READ = "read"
    WRITE = "write"


def scopes_for(access: Access) -> list[str]:
    return [WRITE_SCOPE] if access == Access.WRITE else [READ_SCOPE]


def has_access(granted: Iterable[str], access: Access) -> bool:
    capable = WRITE_CAPABLE_SCOPES if access == Access.WRITE else READ_CAPABLE_SCOPES
    return bool(set(granted) & capable)


def check_account_id(account_id: object) -> str:
    """Account IDs name token files, so only a safe, bounded alphabet is accepted."""
    if not isinstance(account_id, str) or not _ACCOUNT_ID.fullmatch(account_id):
        raise YouTubeMcpError(
            ErrorCategory.INVALID_INPUT,
            "Account IDs use 1-64 letters, digits, '-' or '_', starting with a letter or digit.",
            "Choose a short local name for the account, such as 'main'.",
        )
    return account_id


def default_data_dir() -> Path:
    """Per-user application directory, outside any repository by default."""
    override = os.environ.get("YOUTUBE_MCP_DATA_DIR")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "youtube-mcp"
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "youtube-mcp"


def find_repository_root(path: Path) -> Path | None:
    """The nearest enclosing directory that contains ``.git``, if any."""
    for candidate in (path, *path.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def ensure_outside_repository(path: Path) -> Path:
    """Refuse a credential location inside a Git working tree, where it could be committed."""
    resolved = path.expanduser().resolve()
    root = find_repository_root(resolved)
    if root is not None:
        raise YouTubeMcpError(
            ErrorCategory.INVALID_INPUT,
            "The credential directory is inside a Git repository.",
            "Set YOUTUBE_MCP_DATA_DIR to a directory outside the repository.",
        )
    return resolved


class StoredState(StrEnum):
    """Why an account has no usable token, recorded so status survives restarts."""

    DENIED = "denied"
    REVOKED = "revoked"
    # A disconnection could not verify that every local record was deleted. The account
    # stays blocked (reported as revoked) until a later disconnection verifies deletion.
    DELETION_INCOMPLETE = "deletion_incomplete"


class DeletionReport(BaseModel):
    """What was removed for one account. ``verified`` is true only if nothing remains."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    account_id: str
    removed: tuple[str, ...]
    failed: tuple[str, ...]
    remote_revocation: str  # "not_requested", "revoked", "failed" or "no_token"
    verified: bool


class TokenStore:
    """One JSON token file per account, readable only by the current user where supported.

    Files are written to a temporary name and renamed, so a crash cannot leave a half-written
    token. The store refuses a directory inside a Git working tree.
    """

    def __init__(self, directory: Path | None = None, *, allow_inside_repository=False):
        directory = (directory or default_data_dir() / "tokens").expanduser()
        self.directory = (
            directory.resolve()
            if allow_inside_repository
            else (ensure_outside_repository(directory))
        )
        self._lock = threading.Lock()

    def _path(self, account_id: str, suffix: str) -> Path:
        return self.directory / f"{check_account_id(account_id)}.{suffix}.json"

    def _write(self, path: Path, text: str) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.directory, stat.S_IRWXU)
        except OSError:
            pass
        temporary = path.with_suffix(".tmp")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(temporary, path)

    def load(self, account_id: str) -> str | None:
        path = self._path(account_id, "token")
        with self._lock:
            try:
                return path.read_text(encoding="utf-8")
            except FileNotFoundError:
                return None

    def save(self, account_id: str, token_json: str) -> None:
        json.loads(token_json)  # refuse to store something that is not JSON
        with self._lock:
            self._write(self._path(account_id, "token"), token_json)
            self._path(account_id, "state").unlink(missing_ok=True)

    def state(self, account_id: str) -> StoredState | None:
        path = self._path(account_id, "state")
        with self._lock:
            try:
                return StoredState(json.loads(path.read_text(encoding="utf-8"))["state"])
            except (FileNotFoundError, KeyError, ValueError):
                return None

    def mark(self, account_id: str, state: StoredState) -> None:
        """Record denial or revocation and remove any token for the account."""
        with self._lock:
            self._path(account_id, "token").unlink(missing_ok=True)
            record = {"state": state.value, "at": datetime.now(UTC).isoformat()}
            self._write(self._path(account_id, "state"), json.dumps(record))

    def accounts(self) -> tuple[str, ...]:
        if not self.directory.exists():
            return ()
        names = {p.name.split(".", 1)[0] for p in self.directory.glob("*.json")}
        return tuple(sorted(n for n in names if _ACCOUNT_ID.fullmatch(n)))

    def delete(self, account_id: str) -> tuple[list[str], list[str]]:
        """Remove every file for the account; return (removed, failed) by kind."""
        removed, failed = [], []
        with self._lock:
            for kind in ("token", "state"):
                path = self._path(account_id, kind)
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
                (failed if path.exists() else removed).append(kind)
        return removed, failed


class CredentialsLike(Protocol):
    """The parts of ``google.oauth2.credentials.Credentials`` this module uses."""

    token: str | None
    refresh_token: str | None
    scopes: Sequence[str] | None
    granted_scopes: Sequence[str] | None

    @property
    def valid(self) -> bool: ...

    @property
    def expired(self) -> bool: ...

    def refresh(self, request: Any) -> None: ...

    def to_json(self) -> str: ...


class ConsentDenied(Exception):
    """The person declined the consent screen."""


def _load_google_credentials(token_json: str) -> CredentialsLike:
    from google.oauth2.credentials import Credentials

    return Credentials.from_authorized_user_info(json.loads(token_json))


def _google_request() -> Any:
    from google.auth.transport.requests import Request

    return Request()


def _run_installed_app_flow(client_secrets: Path, scopes: list[str]) -> CredentialsLike:
    """Open the consent screen in a browser and wait on a loopback redirect (with PKCE)."""
    from google_auth_oauthlib.flow import InstalledAppFlow
    from oauthlib.oauth2.rfc6749.errors import AccessDeniedError

    flow = InstalledAppFlow.from_client_secrets_file(str(client_secrets), scopes=scopes)
    try:
        return flow.run_local_server(port=0, open_browser=True)
    except AccessDeniedError as error:
        raise ConsentDenied() from error


def _post_revoke(token: str) -> bool:
    import urllib.parse
    import urllib.request

    data = urllib.parse.urlencode({"token": token}).encode()
    request = urllib.request.Request(
        REVOKE_URL, data=data, headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status == 200
    except OSError:
        return False


def _is_revocation(error: Exception) -> bool:
    return "invalid_grant" in str(error)


class AuthManager:
    """Account access for the provider. The only place that handles token content.

    All Google calls are injectable, so tests run without a browser or network.
    """

    def __init__(
        self,
        tokens: TokenStore,
        *,
        client_secrets: Path | None = None,
        load_credentials: Callable[[str], CredentialsLike] = _load_google_credentials,
        run_consent: Callable[[Path, list[str]], CredentialsLike] = _run_installed_app_flow,
        make_request: Callable[[], Any] = _google_request,
        revoke: Callable[[str], bool] = _post_revoke,
    ) -> None:
        self.tokens = tokens
        self.client_secrets = client_secrets
        self._load = load_credentials
        self._consent = run_consent
        self._request = make_request
        self._revoke = revoke
        self._lock = threading.Lock()

    # Account state, for the server and resources

    def account_context(self, account_id: str) -> AccountContext:
        """Opaque context with the access state; never makes a network request."""
        check_account_id(account_id)
        marked = self.tokens.state(account_id)
        if marked == StoredState.DENIED:
            return AccountContext(account_id=account_id, access_state=AccessState.DENIED)
        if marked in (StoredState.REVOKED, StoredState.DELETION_INCOMPLETE):
            return AccountContext(account_id=account_id, access_state=AccessState.REVOKED)
        token_json = self.tokens.load(account_id)
        if token_json is None:
            state = AccessState.AUTHORISATION_REQUIRED
        else:
            try:
                credentials = self._load(token_json)
            except (ValueError, KeyError):
                state = AccessState.AUTHORISATION_REQUIRED
            else:
                refreshable = bool(credentials.refresh_token)
                usable = credentials.valid or refreshable
                state = AccessState.AUTHORISED if usable else AccessState.EXPIRED
        return AccountContext(account_id=account_id, access_state=state)

    def granted_access(self, account_id: str) -> frozenset[Access]:
        token_json = self.tokens.load(check_account_id(account_id))
        if token_json is None:
            return frozenset()
        try:
            granted = _granted(self._load(token_json))
        except (ValueError, KeyError):
            return frozenset()
        return frozenset(a for a in Access if has_access(granted, a))

    # Consent

    def authorise(self, account_id: str, access: Access = Access.READ) -> AccountContext:
        """Run the consent flow and store the token. Interactive; not used by tests live."""
        check_account_id(account_id)
        if self.tokens.state(account_id) == StoredState.DELETION_INCOMPLETE:
            raise _deletion_incomplete(account_id)
        if self.client_secrets is None or not Path(self.client_secrets).is_file():
            raise YouTubeMcpError(
                ErrorCategory.AUTHORISATION_REQUIRED,
                "No OAuth client configuration is available.",
                "Set YOUTUBE_MCP_CLIENT_SECRETS to the downloaded OAuth client JSON file.",
            )
        try:
            credentials = self._consent(Path(self.client_secrets), scopes_for(access))
        except ConsentDenied:
            self.tokens.mark(account_id, StoredState.DENIED)
            return self.account_context(account_id)
        if not has_access(_granted(credentials), access):
            # The person unticked the scope on the consent screen.
            self.tokens.mark(account_id, StoredState.DENIED)
            return self.account_context(account_id)
        self.tokens.save(account_id, credentials.to_json())
        return self.account_context(account_id)

    # Credentials for the provider

    def credentials_for(self, account: AccountContext, access: Access) -> CredentialsLike:
        """Valid credentials for one account, refreshed if needed.

        Raises AUTHORISATION_REQUIRED, EXPIRED_ACCESS or INSUFFICIENT_SCOPE before any
        YouTube request. A refresh rejected with ``invalid_grant`` marks the account revoked.
        """
        if not isinstance(account, AccountContext):
            raise _required()
        account_id = check_account_id(account.account_id)
        with self._lock:
            if self.tokens.state(account_id) == StoredState.DELETION_INCOMPLETE:
                raise _deletion_incomplete(account_id)
            current = self.account_context(account_id)
            if current.access_state in (AccessState.REVOKED, AccessState.EXPIRED):
                raise _expired()
            if current.access_state != AccessState.AUTHORISED:
                raise _required()
            credentials = self._load(self.tokens.load(account_id) or "{}")
            if not has_access(_granted(credentials), access):
                raise YouTubeMcpError(
                    ErrorCategory.INSUFFICIENT_SCOPE,
                    f"This account has not granted {access.value} access.",
                    f"Authorise the account again with {access.value} access.",
                )
            if not credentials.valid:
                try:
                    credentials.refresh(self._request())
                except Exception as error:  # google.auth.exceptions.RefreshError and transport
                    raise self.refresh_failure(account_id, error) from None
                self.tokens.save(account_id, credentials.to_json())
            return credentials

    def refresh_failure(self, account_id: str, error: Exception) -> YouTubeMcpError:
        """The error to raise when Google refuses or cannot complete a refresh.

        ``invalid_grant`` means the grant was revoked or expired: the account is marked
        revoked and gets EXPIRED_ACCESS. Anything else is temporary and keeps the token.
        Used before a request and by the provider when a refresh fails mid-request.
        """
        if _is_revocation(error):
            self.tokens.mark(account_id, StoredState.REVOKED)
            return _expired()
        return YouTubeMcpError(
            ErrorCategory.RATE_LIMITED,
            "Access could not be refreshed right now.",
            "Try again shortly.",
        )

    # Disconnection

    def disconnect(
        self,
        account_id: str,
        *,
        revoke_remote: bool = True,
        purgers: Iterable[Callable[[str], bool]] = (),
    ) -> DeletionReport:
        """Revoke (optionally), then delete local tokens and account data.

        Each purger deletes one kind of local data for the account and returns whether it
        verified that nothing remains. ``verified`` is false if anything could not be
        confirmed deleted; a failed deletion is never reported as success.

        After an unverified deletion the account is marked ``DELETION_INCOMPLETE``: it reads
        as revoked, cannot be authorised again and yields no credentials until a later
        disconnection verifies that everything was removed.
        """
        check_account_id(account_id)
        revocation = "not_requested"
        if revoke_remote:
            token_json = self.tokens.load(account_id)
            if token_json is None:
                revocation = "no_token"
            else:
                info = json.loads(token_json)
                token = info.get("refresh_token") or info.get("token")
                revocation = "revoked" if token and self._revoke(token) else "failed"
        removed, failed = self.tokens.delete(account_id)
        for purger in purgers:
            name = getattr(purger, "__name__", "purger")
            try:
                (removed if purger(account_id) else failed).append(name)
            except Exception:
                failed.append(name)
        if failed:
            try:
                self.tokens.mark(account_id, StoredState.DELETION_INCOMPLETE)
            except OSError:
                failed.append("block_marker")
        return DeletionReport(
            account_id=account_id,
            removed=tuple(removed),
            failed=tuple(failed),
            remote_revocation=revocation,
            verified=not failed,
        )


def _granted(credentials: CredentialsLike) -> set[str]:
    return set(credentials.granted_scopes or credentials.scopes or ())


def _required() -> YouTubeMcpError:
    return YouTubeMcpError(
        ErrorCategory.AUTHORISATION_REQUIRED,
        "Access to personal data is not authorised.",
        "Authorise access with `youtube-mcp-auth login`, or use public seed/topic discovery.",
    )


def _deletion_incomplete(account_id: str) -> YouTubeMcpError:
    return YouTubeMcpError(
        ErrorCategory.AUTHORISATION_REQUIRED,
        "Local data for this account could not be confirmed deleted, so the account is blocked.",
        f"Run `youtube-mcp-auth logout {account_id}` again; the account can be authorised "
        "after deletion is verified.",
    )


def _expired() -> YouTubeMcpError:
    return YouTubeMcpError(
        ErrorCategory.EXPIRED_ACCESS,
        "Access to personal data has expired or was revoked.",
        "Authorise access again with `youtube-mcp-auth login`.",
    )
