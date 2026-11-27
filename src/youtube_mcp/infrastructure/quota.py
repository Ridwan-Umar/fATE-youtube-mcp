"""Whole-workflow quota reservations; see docs/provider-writes-and-quota.md.

A workflow reserves every operation it plans before its first API call. A refused
reservation therefore means zero provider calls. Each attempt is charged to the
reservation before the request is made, and a charged unit stays spent whatever the
outcome. Releasing a reservation returns only the units that were never charged.

Method costs are supplied by the caller. None are recorded here, because actual YouTube
costs must be verified before live use (SRS 5.5).
"""

import threading
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, NonNegativeInt

from youtube_mcp.config import DAILY_QUOTA_UNITS
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import AccountContext


class QuotaStatus(BaseModel):
    """Budget view for diagnostics and the planned quota-status resource."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    budget_units: NonNegativeInt
    # Charged to attempts, whatever their outcome.
    spent_units: NonNegativeInt
    # Held by open reservations and not yet charged.
    reserved_units: NonNegativeInt
    available_units: NonNegativeInt
    open_reservations: NonNegativeInt


class QuotaLedger:
    """One process-wide budget shared by every account and workflow.

    YouTube quota belongs to the Google Cloud project, not to the signed-in account, so all
    accounts draw from this one budget. The account on a reservation records who it is for
    and binds writes to that account. All state changes share one lock, so concurrent
    reservations cannot overspend.

    Not yet included: persistence across restarts and the daily reset.
    """

    def __init__(self, costs: Mapping[str, int], *, budget_units: int = DAILY_QUOTA_UNITS) -> None:
        if isinstance(budget_units, bool) or not isinstance(budget_units, int) or budget_units < 0:
            raise ValueError("budget_units must be a non-negative integer")
        for operation, units in costs.items():
            if not isinstance(operation, str) or not operation:
                raise ValueError("operation names must be nonblank text")
            if isinstance(units, bool) or not isinstance(units, int) or units < 1:
                raise ValueError(f"cost of {operation!r} must be a positive integer")
        self._costs = dict(costs)
        self._budget = budget_units
        self._spent = 0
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
            available = self._budget - self._spent - self._reserved
            if units > available:
                raise YouTubeMcpError(
                    ErrorCategory.QUOTA_EXCEEDED,
                    f"The workflow needs {units} quota units but {available} are available.",
                    "Reduce the request or try again after the daily quota resets.",
                )
            self._reserved += units
            self._open += 1
        account_id = account.account_id if account is not None else None
        return QuotaReservation(self, account_id, plan, units)

    def status(self) -> QuotaStatus:
        with self._lock:
            return QuotaStatus(
                budget_units=self._budget,
                spent_units=self._spent,
                reserved_units=self._reserved,
                available_units=self._budget - self._spent - self._reserved,
                open_reservations=self._open,
            )

    # Called by QuotaReservation while it holds no lock of its own.

    def _charge(self, units: int) -> None:
        with self._lock:
            self._reserved -= units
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
