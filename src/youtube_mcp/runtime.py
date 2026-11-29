"""Builds the server's runtime objects from environment settings; see docs/setup.md.

Environment variables (all optional; see .env.example):

- ``YOUTUBE_API_KEY``: API key for public reads.
- ``YOUTUBE_MCP_CLIENT_SECRETS``: OAuth client JSON for personal access.
- ``YOUTUBE_MCP_ACCOUNT``: local name of the active account, chosen at login.
- ``YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES``: expose playlist creation tools after client review.
- ``YOUTUBE_MCP_DATA_DIR``: where tokens, cache, quota and proposals are stored. It must be
  outside any Git repository. Default: the per-user application data directory.

Without an API key or OAuth client the server still starts, with resources but no provider.
"""

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from youtube_mcp.config import CACHE_RETENTION_SECONDS
from youtube_mcp.infrastructure.auth import (
    AuthManager,
    TokenStore,
    default_data_dir,
    ensure_outside_repository,
)
from youtube_mcp.infrastructure.cache import MetadataCache
from youtube_mcp.infrastructure.quota import (
    SEARCH_CALL_COSTS,
    SEARCH_DAILY_CALLS,
    YOUTUBE_UNIT_COSTS,
    QuotaLedger,
    QuotaStore,
)
from youtube_mcp.models import AccountContext
from youtube_mcp.playlists.proposals import ProposalStore
from youtube_mcp.providers.base import YouTubeProvider


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    api_key: str | None = None
    client_secrets: Path | None = None
    account_id: str | None = None
    playlist_writes_enabled: bool = False
    cache_retention_seconds: float = CACHE_RETENTION_SECONDS

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Settings":
        data_dir = env.get("YOUTUBE_MCP_DATA_DIR")
        secrets = env.get("YOUTUBE_MCP_CLIENT_SECRETS")
        write_flag = env.get("YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES", "false").strip().lower()
        if write_flag not in {"", "0", "false", "no", "1", "true", "yes"}:
            raise ValueError("YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES must be true or false")
        return cls(
            data_dir=Path(data_dir).expanduser() if data_dir else default_data_dir(),
            api_key=env.get("YOUTUBE_API_KEY") or None,
            client_secrets=Path(secrets).expanduser() if secrets else None,
            account_id=env.get("YOUTUBE_MCP_ACCOUNT") or None,
            playlist_writes_enabled=write_flag in {"1", "true", "yes"},
        )


@dataclass
class Runtime:
    settings: Settings
    auth: AuthManager
    ledger: QuotaLedger
    search_ledger: QuotaLedger
    cache: MetadataCache
    proposals: ProposalStore
    provider: YouTubeProvider | None
    _closers: list = field(default_factory=list)

    def active_account(self) -> AccountContext | None:
        """The server-side account. Clients cannot choose it."""
        if self.settings.account_id is None:
            return None
        return self.auth.account_context(self.settings.account_id)

    def disconnect(self, account_id: str, *, revoke_remote: bool = True):
        """Revoke, then delete the account's token, cached metadata, playlist proposals
        (with their versions) and creation progress, verifying each.

        The report names each kind of data: ``token``, ``state``, ``cache`` and
        ``proposals``. If any is unverified the account is blocked until a later
        disconnection succeeds; see ``AuthManager.disconnect``.
        """
        return self.auth.disconnect(
            account_id,
            revoke_remote=revoke_remote,
            purgers=[
                _named("cache", self.cache.delete_account),
                _named("proposals", self.proposals.delete_account),
            ],
        )

    def close(self) -> None:
        for close in self._closers:
            close()


def _named(name: str, purger: Callable[[str], bool]) -> Callable[[str], bool]:
    """Give a purger a distinct report name; both stores call theirs ``delete_account``."""

    def purge(account_id: str) -> bool:
        return purger(account_id)

    purge.__name__ = name
    return purge


def build_runtime(settings: Settings) -> Runtime:
    from youtube_mcp.providers.cached import CachedProvider
    from youtube_mcp.providers.youtube import GoogleServices, YouTubeApiProvider

    data_dir = ensure_outside_repository(settings.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    auth = AuthManager(TokenStore(data_dir / "tokens"), client_secrets=settings.client_secrets)
    quota_store = QuotaStore(data_dir / "quota.sqlite3")
    search_store = QuotaStore(data_dir / "quota.sqlite3", ledger_name="search")
    cache = MetadataCache(
        data_dir / "cache.sqlite3", retention_seconds=settings.cache_retention_seconds
    )
    cache.purge_expired()
    proposals = ProposalStore(data_dir / "proposals.sqlite3")
    provider = None
    if settings.api_key or settings.client_secrets:
        services = GoogleServices(api_key=settings.api_key, auth=auth)
        provider = CachedProvider(YouTubeApiProvider(services), cache)
    return Runtime(
        settings=settings,
        auth=auth,
        ledger=QuotaLedger(YOUTUBE_UNIT_COSTS, store=quota_store),
        search_ledger=QuotaLedger(
            SEARCH_CALL_COSTS, budget_units=SEARCH_DAILY_CALLS, store=search_store
        ),
        cache=cache,
        proposals=proposals,
        provider=provider,
        _closers=[quota_store.close, search_store.close, cache.close, proposals.close],
    )
