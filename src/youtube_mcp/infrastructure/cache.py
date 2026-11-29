"""Account-scoped metadata cache with retention and verified deletion.

Every entry belongs to one scope: ``public`` or one account. A lookup for one account can
never return another account's entry, because the scope is part of the primary key and is
derived from the ``AccountContext``, not from the cache key. Entries older than the
retention period are never returned and are deleted when found or purged.

The cache holds metadata only. Tokens are kept by ``TokenStore`` and never cached here.
"""

import json
import sqlite3
import threading
import time
from collections.abc import Callable
from pathlib import Path

from youtube_mcp.config import CACHE_RETENTION_SECONDS
from youtube_mcp.models import AccountContext

PUBLIC_SCOPE = "public"


def scope_of(account: AccountContext | None) -> str:
    if account is None:
        return PUBLIC_SCOPE
    if not isinstance(account, AccountContext):
        raise TypeError("account must be an AccountContext or None")
    return f"account:{account.account_id}"


class MetadataCache:
    """SQLite cache keyed by (scope, namespace, key). Thread-safe within a process."""

    def __init__(
        self,
        database: str | Path,
        *,
        retention_seconds: float = CACHE_RETENTION_SECONDS,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if retention_seconds <= 0:
            raise ValueError("retention_seconds must be positive")
        self.retention_seconds = retention_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._connection = sqlite3.connect(
            str(database), isolation_level=None, timeout=10, check_same_thread=False
        )
        self._connection.execute(
            "CREATE TABLE IF NOT EXISTS metadata_cache ("
            " scope TEXT NOT NULL,"
            " namespace TEXT NOT NULL,"
            " key TEXT NOT NULL,"
            " value_json TEXT NOT NULL,"
            " stored_at REAL NOT NULL,"
            " PRIMARY KEY (scope, namespace, key))"
        )

    def get(
        self, account: AccountContext | None, namespace: str, key: str
    ) -> tuple[object, float] | None:
        """Return ``(value, stored_at)`` for a fresh entry in the caller's scope, else None."""
        scope = scope_of(account)
        cutoff = self._clock() - self.retention_seconds
        with self._lock:
            row = self._connection.execute(
                "SELECT value_json, stored_at FROM metadata_cache "
                "WHERE scope = ? AND namespace = ? AND key = ?",
                (scope, namespace, key),
            ).fetchone()
            if row is None:
                return None
            if row[1] <= cutoff:
                self._connection.execute(
                    "DELETE FROM metadata_cache WHERE scope = ? AND namespace = ? AND key = ?",
                    (scope, namespace, key),
                )
                return None
        return json.loads(row[0]), row[1]

    def put(self, account: AccountContext | None, namespace: str, key: str, value: object) -> None:
        scope = scope_of(account)
        with self._lock:
            self._connection.execute(
                "INSERT OR REPLACE INTO metadata_cache "
                "(scope, namespace, key, value_json, stored_at) VALUES (?, ?, ?, ?, ?)",
                (scope, namespace, key, json.dumps(value), self._clock()),
            )

    def purge_expired(self) -> int:
        """Delete every entry past retention; return how many were removed."""
        cutoff = self._clock() - self.retention_seconds
        with self._lock:
            cursor = self._connection.execute(
                "DELETE FROM metadata_cache WHERE stored_at <= ?", (cutoff,)
            )
            return cursor.rowcount

    def count(self, account: AccountContext | None = None, *, account_id: str | None = None):
        scope = f"account:{account_id}" if account_id is not None else scope_of(account)
        with self._lock:
            return self._connection.execute(
                "SELECT COUNT(*) FROM metadata_cache WHERE scope = ?", (scope,)
            ).fetchone()[0]

    def delete_account(self, account_id: str) -> bool:
        """Delete every entry for one account and return True only if none remain.

        Usable as a disconnection purger: ``AuthManager.disconnect(id, purgers=[...])``.
        """
        scope = f"account:{account_id}"
        try:
            with self._lock:
                self._connection.execute("DELETE FROM metadata_cache WHERE scope = ?", (scope,))
                remaining = self._connection.execute(
                    "SELECT COUNT(*) FROM metadata_cache WHERE scope = ?", (scope,)
                ).fetchone()[0]
        except sqlite3.Error:
            return False
        return remaining == 0

    def close(self) -> None:
        with self._lock:
            self._connection.close()
