"""Whole-workflow quota reservations; see docs/provider-writes-and-quota.md.

A workflow reserves every operation it plans before its first API call. A refused
reservation therefore means zero provider calls. Each attempt is charged to the
reservation before the request is made, and a charged unit stays spent whatever the
outcome. Releasing a reservation returns only the units that were never charged.

Costs are supplied by the caller. ``YOUTUBE_UNIT_COSTS`` records the costs Google documents
for the operations the provider performs.

With a ``QuotaStore`` the spent units survive restarts and are shared by processes that open
the same file. Spending resets at midnight Pacific Time, when YouTube resets project quota.
"""

import sqlite3
import threading
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, NonNegativeInt

from youtube_mcp.config import DAILY_QUOTA_UNITS
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import AccountContext

# Units per attempt, from Google's quota table and method pages, read 29 November 2026:
# https://developers.google.com/youtube/v3/determine_quota_cost
# Keys are provider operations. Google charges every request, including invalid ones.
# Paged reads are charged once per page (one request each).
YOUTUBE_UNIT_COSTS: Mapping[str, int] = {
    "get_videos": 1,  # videos.list, one page of up to 50 IDs
    "get_channels": 1,  # channels.list, one page of up to 50 IDs
    "get_channel_by_handle": 1,  # channels.list forHandle
    "list_upload_video_ids": 1,  # playlistItems.list, one page
    "get_own_channel": 1,  # channels.list mine=true, channel-eligibility preflight
    "list_liked_videos": 1,  # videos.list myRating=like, one page
    "list_subscribed_channel_ids": 1,  # subscriptions.list, one page
    "list_playlists": 1,  # playlists.list, one page
    "list_playlist_items": 1,  # playlistItems.list, one page
    "create_playlist": 50,  # playlists.insert
    "insert_playlist_item": 50,  # playlistItems.insert
}

# search.list has its own allowance of 100 calls per day, separate from the 10,000 units.
# Track it with a second ledger: QuotaLedger(SEARCH_CALL_COSTS, budget_units=...).
SEARCH_DAILY_CALLS = 100
SEARCH_CALL_COSTS: Mapping[str, int] = {"search_video_ids": 1, "search_channel_ids": 1}

QUOTA_TIME_ZONE = ZoneInfo("America/Los_Angeles")


def quota_day(moment: datetime) -> date:
    """The YouTube quota day containing ``moment``: midnight to midnight Pacific Time."""
    if moment.tzinfo is None:
        raise ValueError("moment must be timezone-aware")
    return moment.astimezone(QUOTA_TIME_ZONE).date()


class QuotaStore:
    """Units spent per quota day, in SQLite. Several processes may share one file.

    Only spending is stored. Open reservations belong to the running process; after a crash
    their uncharged units are available again.
    """

    def __init__(self, database: str | Path, *, ledger_name: str = "youtube") -> None:
        self._name = ledger_name
        self._lock = threading.Lock()
        self._connection = sqlite3.connect(
            str(database), isolation_level=None, timeout=10, check_same_thread=False
        )
        self._connection.execute(
            "CREATE TABLE IF NOT EXISTS quota_spending ("
            " ledger TEXT NOT NULL,"
            " day TEXT NOT NULL,"
            " spent_units INTEGER NOT NULL CHECK (spent_units >= 0),"
            " PRIMARY KEY (ledger, day))"
        )

    def spent(self, day: date) -> int:
        with self._lock:
            row = self._connection.execute(
                "SELECT spent_units FROM quota_spending WHERE ledger = ? AND day = ?",
                (self._name, day.isoformat()),
            ).fetchone()
        return row[0] if row else 0

    def add(self, day: date, units: int) -> int:
        """Add ``units`` to the day's spending atomically and return the new total."""
        with self._lock:
            self._connection.execute(
                "INSERT INTO quota_spending (ledger, day, spent_units) VALUES (?, ?, ?) "
                "ON CONFLICT (ledger, day) "
                "DO UPDATE SET spent_units = spent_units + excluded.spent_units",
                (self._name, day.isoformat(), units),
            )
            row = self._connection.execute(
                "SELECT spent_units FROM quota_spending WHERE ledger = ? AND day = ?",
                (self._name, day.isoformat()),
            ).fetchone()
        return row[0]

    def close(self) -> None:
        with self._lock:
            self._connection.close()


class QuotaStatus(BaseModel):
    """Budget view for diagnostics and the quota-status resource."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    budget_units: NonNegativeInt
    # Charged to attempts, whatever their outcome.
    spent_units: NonNegativeInt
    # Held by open reservations and not yet charged.
    reserved_units: NonNegativeInt
    available_units: NonNegativeInt
    open_reservations: NonNegativeInt
    # The Pacific Time day the spending belongs to.
    quota_day: date
    # Whether spending is stored across restarts.
    persistent: bool = False


class QuotaLedger:
    """One process-wide budget shared by every account and workflow.

    YouTube quota belongs to the Google Cloud project, not to the signed-in account, so all
    accounts draw from this one budget. The account on a reservation records who it is for
    and binds writes to that account. All state changes share one lock, so concurrent
    reservations cannot overspend.

    Spending starts again when the Pacific Time day changes. Units held by open reservations
    stay held across the reset. With a ``store``, units charged by other processes sharing
    the file are seen on the next ``reserve`` or ``status``.
    """

    def __init__(
        self,
        costs: Mapping[str, int],
        *,
        budget_units: int = DAILY_QUOTA_UNITS,
        store: QuotaStore | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if isinstance(budget_units, bool) or not isinstance(budget_units, int) or budget_units < 0:
            raise ValueError("budget_units must be a non-negative integer")
        for operation, units in costs.items():
            if not isinstance(operation, str) or not operation:
                raise ValueError("operation names must be nonblank text")
            if isinstance(units, bool) or not isinstance(units, int) or units < 1:
                raise ValueError(f"cost of {operation!r} must be a positive integer")
        self._costs = dict(costs)
        self._budget = budget_units
        self._store = store
        self._clock = clock
        self._day = quota_day(clock())
        self._spent = store.spent(self._day) if store is not None else 0
        self._reserved = 0
        self._open = 0
        self._lock = threading.Lock()

    def cost_of(self, operation: str) -> int:
        """Units for one attempt of ``operation``. Unknown operations are invalid input."""
        if operation not in self._costs:
            raise YouTubeMcpError(
                ErrorCategory.INVALID_INPUT,
                f"No quota cost is configured for {operation!r}.",
                "Configure a verified cost before planning this operation.",
            )
        return self._costs[operation]

    def reserve(
        self, account: AccountContext | None, operations: Mapping[str, int]
    ) -> "QuotaReservation":
        """Hold the units for every planned attempt, or refuse without holding any.

        ``operations`` maps each operation to its number of planned attempts. Planned
        retries must be included here; none are added automatically.
        """
        if account is not None and not isinstance(account, AccountContext):
            raise YouTubeMcpError(
                ErrorCategory.INVALID_INPUT,
                "The account must be an account context or None for public work.",
                "Supply the active account context.",
            )
        plan: dict[str, int] = {}
        for operation, count in operations.items():
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise YouTubeMcpError(
                    ErrorCategory.INVALID_INPUT,
                    "Planned attempt counts must be non-negative integers.",
                    "Correct the workflow plan.",
                )
            self.cost_of(operation)
            if count:
                plan[operation] = count
        if not plan:
            raise YouTubeMcpError(
                ErrorCategory.INVALID_INPUT,
                "A reservation must plan at least one attempt.",
                "Include every operation the workflow will attempt.",
            )
        units = sum(self._costs[operation] * count for operation, count in plan.items())
        with self._lock:
            self._refresh()
            available = self._budget - self._spent - self._reserved
            if units > available:
                raise YouTubeMcpError(
                    ErrorCategory.QUOTA_EXCEEDED,
                    f"The workflow needs {units} quota units but {max(available, 0)} are "
                    "available.",
                    "Reduce the request or try again after the daily quota resets.",
                )
            self._reserved += units
            self._open += 1
        account_id = account.account_id if account is not None else None
        return QuotaReservation(self, account_id, plan, units)

    def status(self) -> QuotaStatus:
        with self._lock:
            self._refresh()
            return QuotaStatus(
                budget_units=self._budget,
                spent_units=self._spent,
                reserved_units=self._reserved,
                available_units=max(self._budget - self._spent - self._reserved, 0),
                open_reservations=self._open,
                quota_day=self._day,
                persistent=self._store is not None,
            )

    def _refresh(self) -> None:
        """Move to the current quota day and pick up stored spending. Hold the lock."""
        today = quota_day(self._clock())
        if today != self._day:
            self._day = today
            self._spent = 0
        if self._store is not None:
            self._spent = self._store.spent(self._day)

    # Called by QuotaReservation while it holds no lock of its own.

    def _charge(self, units: int) -> None:
        with self._lock:
            today = quota_day(self._clock())
            if today != self._day:
                self._day = today
                self._spent = 0
            self._reserved -= units
            if self._store is not None:
                self._spent = self._store.add(self._day, units)
            else:
                self._spent += units

    def _release(self, units: int) -> None:
        with self._lock:
            self._reserved -= units
            self._open -= 1


class QuotaReservation:
    """Units held for one workflow. Use as a context manager so leftovers are released."""

    def __init__(
        self, ledger: QuotaLedger, account_id: str | None, plan: dict[str, int], units: int
    ) -> None:
        self._ledger = ledger
        self.account_id = account_id
        self.planned: Mapping[str, int] = dict(plan)
        self.units = units
        self._remaining = dict(plan)
        self._charged_units = 0
        self._open = True
        self._lock = threading.Lock()

    @property
    def remaining(self) -> dict[str, int]:
        """Attempts still allowed, per operation."""
        with self._lock:
            return dict(self._remaining) if self._open else {}

    @property
    def charged_units(self) -> int:
        with self._lock:
            return self._charged_units

    @property
    def is_open(self) -> bool:
        with self._lock:
            return self._open

    def charge(self, operation: str) -> None:
        """Spend one planned attempt of ``operation`` before its request is made.

        Raises QUOTA_EXCEEDED, without changing anything, when the reservation is closed or
        has no attempt of this operation left.
        """
        units = self._ledger.cost_of(operation)
        with self._lock:
            if not self._open or self._remaining.get(operation, 0) < 1:
                raise YouTubeMcpError(
                    ErrorCategory.QUOTA_EXCEEDED,
                    f"The reservation has no remaining attempt of {operation!r}.",
                    "Reserve a new plan that includes this attempt.",
                )
            self._remaining[operation] -= 1
            self._charged_units += units
            self._ledger._charge(units)

    def release(self) -> int:
        """Close the reservation and return its uncharged units. Repeat calls return 0."""
        with self._lock:
            if not self._open:
                return 0
            self._open = False
            unused = self.units - self._charged_units
            self._ledger._release(unused)
            return unused

    def __enter__(self) -> "QuotaReservation":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.release()
