"""Explicit, bounded retries for safe reads; see docs/provider-writes-and-quota.md.

Only reads may be retried here. Writes are never retried automatically: an uncertain write
is settled by read evidence or manual inspection, by the playlist module's policy.
"""

import time
from collections.abc import Callable, Sequence

from youtube_mcp.config import MAX_SAFE_READ_RETRIES
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.quota import QuotaReservation

# Temporary conditions only. Access, input, quota and missing-item errors are final.
RETRYABLE_READ_CATEGORIES = frozenset({ErrorCategory.RATE_LIMITED})
DEFAULT_BACKOFF_SECONDS = (1.0, 2.0)


def retry_safe_read[T](
    read: Callable[[], T],
    *,
    retries: int = MAX_SAFE_READ_RETRIES,
    reservation: QuotaReservation | None = None,
    operation: str | None = None,
    backoff_seconds: Sequence[float] = DEFAULT_BACKOFF_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Call ``read`` once, then at most ``retries`` more times after a retryable error.

    With a reservation, every attempt charges ``operation`` first, so each retry must have
    been planned in the reservation. A refused charge raises ``QUOTA_EXCEEDED`` and stops
    the retries without another request. The last error is raised unchanged.
    """
    if isinstance(retries, bool) or not isinstance(retries, int) or retries < 0:
        raise ValueError("retries must be a non-negative integer")
    if (reservation is None) != (operation is None):
        raise ValueError("reservation and operation must be given together")
    if not backoff_seconds and retries:
        raise ValueError("backoff_seconds needs at least one delay when retrying")
    attempt = 0
    while True:
        if reservation is not None:
            reservation.charge(operation)
        try:
            return read()
        except YouTubeMcpError as error:
            if error.info.category not in RETRYABLE_READ_CATEGORIES or attempt >= retries:
                raise
        sleep(backoff_seconds[min(attempt, len(backoff_seconds) - 1)])
        attempt += 1
