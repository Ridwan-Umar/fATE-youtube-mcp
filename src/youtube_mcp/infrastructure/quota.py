"""Whole-workflow quota reservations; see docs/provider-writes-and-quota.md.

A workflow reserves every operation it plans before its first API call. A refused
reservation therefore means zero provider calls. Each attempt is charged to the
reservation before the request is made, and a charged unit stays spent whatever the
outcome. Releasing a reservation returns only the units that were never charged.

Costs are supplied by the caller. ``YOUTUBE_UNIT_COSTS`` records the costs Google documents
for the operations the provider performs.

With a ``QuotaStore`` the spent units survive restarts, and both spending and open
reservations are shared by every process that opens the same file, so processes reserving at
the same moment cannot together exceed the budget. Spending resets at midnight Pacific Time,
when YouTube resets project quota.
"""

import sqlite3
import threading
import uuid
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

# How long a stored reservation holds its units without activity. Each charge renews it, and a
# single attempt is bounded by the 60 s tool deadline, so a live workflow never comes close. A
# process that crashes without releasing returns its units to everyone when the lease ends.
RESERVATION_LEASE_SECONDS = 15 * 60


def quota_day(moment: datetime) -> date:
    """The YouTube quota day containing ``moment``: midnight to midnight Pacific Time."""
    if moment.tzinfo is None:
        raise ValueError("moment must be timezone-aware")
    return moment.astimezone(QUOTA_TIME_ZONE).date()


class QuotaStore:
    """Spending per quota day and open reservations, in SQLite. Processes may share one file.

    Reserving checks the stored spending and every unexpired reservation of the same ledger
    name inside one write transaction, so it is atomic across processes. Each reservation has
    a lease (``RESERVATION_LEASE_SECONDS``) renewed by every charge; after a crash its uncharged
    units become available again when the lease ends.
    """

    def __init__(self, database: str | Path, *, ledger_name: str = "youtube") -> None:
        self._name = ledger_name
        self._lock = threading.Lock()
        self._connection = sqlite3.connect(
            str(database), isolation_level=None, timeout=30, check_same_thread=False
        )
        with self._lock, self._write():
            self._connection.execute(
                "CREATE TABLE IF NOT EXISTS quota_spending ("
                " ledger TEXT NOT NULL,"
                " day TEXT NOT NULL,"
                " spent_units INTEGER NOT NULL CHECK (spent_units >= 0),"
                " PRIMARY KEY (ledger, day))"
            )
            self._connection.execute(
                "CREATE TABLE IF NOT EXISTS quota_reservations ("
                " id TEXT PRIMARY KEY,"
                " ledger TEXT NOT NULL,"
                " held_units INTEGER NOT NULL CHECK (held_units >= 0),"
                " lease_expires REAL NOT NULL)"
            )

    def _write(self) -> "_Transaction":
        return _Transaction(self._connection)

    def _spent(self, day: date) -> int:
        row = self._connection.execute(
            "SELECT spent_units FROM quota_spending WHERE ledger = ? AND day = ?",
            (self._name, day.isoformat()),
        ).fetchone()
        return row[0] if row else 0

    def _held(self, now: datetime) -> tuple[int, int]:
        row = self._connection.execute(
            "SELECT COALESCE(SUM(held_units), 0), COUNT(*) FROM quota_reservations"
            " WHERE ledger = ? AND lease_expires > ?",
            (self._name, now.timestamp()),
        ).fetchone()
        return row[0], row[1]

    def spent(self, day: date) -> int:
        with self._lock:
            return self._spent(day)

    def snapshot(self, day: date, now: datetime) -> tuple[int, int, int]:
        """Spent units for ``day``, and units and count held by unexpired reservations."""
        with self._lock:
            held, count = self._held(now)
            return self._spent(day), held, count

    def add(self, day: date, units: int) -> int:
        """Add ``units`` to the day's spending atomically and return the new total."""
        with self._lock, self._write():
            self._add(day, units)
            return self._spent(day)

    def _add(self, day: date, units: int) -> None:
        self._connection.execute(
            "INSERT INTO quota_spending (ledger, day, spent_units) VALUES (?, ?, ?) "
            "ON CONFLICT (ledger, day) "
            "DO UPDATE SET spent_units = spent_units + excluded.spent_units",
            (self._name, day.isoformat(), units),
        )

    def reserve(self, day: date, now: datetime, units: int, budget: int) -> str | int:
        """Hold ``units`` and return the reservation id, or return the units available.

        The check and the insert happen in one write transaction, which SQLite serialises
        across every connection to the file.
        """
        with self._lock, self._write():
            self._connection.execute(
                "DELETE FROM quota_reservations WHERE ledger = ? AND lease_expires <= ?",
                (self._name, now.timestamp()),
            )
            held, _ = self._held(now)
            available = budget - self._spent(day) - held
            if units > available:
                return max(available, 0)
            reservation_id = uuid.uuid4().hex
            self._connection.execute(
                "INSERT INTO quota_reservations (id, ledger, held_units, lease_expires)"
                " VALUES (?, ?, ?, ?)",
                (reservation_id, self._name, units, now.timestamp() + RESERVATION_LEASE_SECONDS),
            )
            return reservation_id

    def charge(self, reservation_id: str, day: date, now: datetime, units: int) -> int:
        """Move ``units`` from the reservation to the day's spending; renew its lease.

        An expired lease can renew until a reservation has reclaimed it. Returns the new total.
        """
        with self._lock, self._write():
            updated = self._connection.execute(
                "UPDATE quota_reservations SET held_units = MAX(held_units - ?, 0),"
                " lease_expires = ? WHERE id = ? AND ledger = ?",
                (units, now.timestamp() + RESERVATION_LEASE_SECONDS, reservation_id, self._name),
            )
            if updated.rowcount == 0:
                raise YouTubeMcpError(
                    ErrorCategory.QUOTA_EXCEEDED,
                    "The workflow's quota reservation expired and was reclaimed.",
                    "Reserve the remaining work before sending another request.",
                )
            self._add(day, units)
            return self._spent(day)

    def release(self, reservation_id: str) -> None:
        with self._lock, self._write():
            self._connection.execute(
                "DELETE FROM quota_reservations WHERE id = ?", (reservation_id,)
            )

    def close(self) -> None:
        with self._lock:
            self._connection.close()


class _Transaction:
    """``BEGIN IMMEDIATE`` ... ``COMMIT``: takes SQLite's write lock before reading."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def __enter__(self) -> None:
        self._connection.execute("BEGIN IMMEDIATE")

    def __exit__(self, exc_type: object, *_: object) -> None:
        self._connection.execute("ROLLBACK" if exc_type is not None else "COMMIT")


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
    stay held across the reset. With a ``store``, spending and open reservations live in the
    shared file, so every process opening it draws from one budget and cannot overspend it.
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
        # Without a store, open reservations are counted here; with one, the store counts them.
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
        store_id: str | None = None
        with self._lock:
            self._refresh()
            if self._store is not None:
                outcome = self._store.reserve(self._day, self._clock(), units, self._budget)
                if isinstance(outcome, int):
                    self._refuse(units, outcome)
                store_id = outcome
            else:
                available = self._budget - self._spent - self._reserved
                if units > available:
                    self._refuse(units, max(available, 0))
                self._reserved += units
                self._open += 1
        account_id = account.account_id if account is not None else None
        return QuotaReservation(self, account_id, plan, units, store_id)

    @staticmethod
    def _refuse(units: int, available: int) -> None:
        raise YouTubeMcpError(
            ErrorCategory.QUOTA_EXCEEDED,
            f"The workflow needs {units} quota units but {available} are available.",
            "Reduce the request or try again after the daily quota resets.",
        )

    def status(self) -> QuotaStatus:
        with self._lock:
            self._refresh()
            reserved, open_count = self._reserved, self._open
            if self._store is not None:
                self._spent, reserved, open_count = self._store.snapshot(self._day, self._clock())
            return QuotaStatus(
                budget_units=self._budget,
                spent_units=self._spent,
                reserved_units=reserved,
                available_units=max(self._budget - self._spent - reserved, 0),
                open_reservations=open_count,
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

    def _charge(self, units: int, store_id: str | None) -> None:
        with self._lock:
            now = self._clock()
            today = quota_day(now)
            if today != self._day:
                self._day = today
                self._spent = 0
            if self._store is not None and store_id is not None:
                self._spent = self._store.charge(store_id, self._day, now, units)
            else:
                self._reserved -= units
                self._spent += units

    def _release(self, units: int, store_id: str | None) -> None:
        with self._lock:
            if self._store is not None and store_id is not None:
                self._store.release(store_id)
            else:
                self._reserved -= units
                self._open -= 1


class QuotaReservation:
    """Units held for one workflow. Use as a context manager so leftovers are released."""

    def __init__(
        self,
        ledger: QuotaLedger,
        account_id: str | None,
        plan: dict[str, int],
        units: int,
        store_id: str | None = None,
    ) -> None:
        self._ledger = ledger
        self._store_id = store_id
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
            self._ledger._charge(units, self._store_id)
            self._remaining[operation] -= 1
            self._charged_units += units

    def release(self) -> int:
        """Close the reservation and return its uncharged units. Repeat calls return 0."""
        with self._lock:
            if not self._open:
                return 0
            self._open = False
            unused = self.units - self._charged_units
            self._ledger._release(unused, self._store_id)
            return unused

    def __enter__(self) -> "QuotaReservation":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.release()
