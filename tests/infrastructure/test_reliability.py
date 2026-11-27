import pytest

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.quota import QuotaLedger
from youtube_mcp.infrastructure.reliability import retry_safe_read
from youtube_mcp.models import AccessState, AccountContext
from youtube_mcp.providers.fake import FakeAccount, FakeReadProvider

A = AccountContext(account_id="a", access_state=AccessState.AUTHORISED)


@pytest.fixture
def provider():
    return FakeReadProvider(
        collected_at="2026-11-27T12:00:00Z", accounts=[FakeAccount(account_id="a")]
    )


@pytest.fixture
def sleeps():
    return []


def read_ids(provider):
    return lambda: provider.search_video_ids("python", 10)


def test_success_needs_one_attempt_and_no_sleep(provider, sleeps):
    retry_safe_read(read_ids(provider), sleep=sleeps.append)
    assert len(provider.calls) == 1
    assert sleeps == []


def test_rate_limit_is_retried_with_backoff(provider, sleeps):
    provider.inject_failure("search_video_ids", ErrorCategory.RATE_LIMITED, times=2)

    retry_safe_read(read_ids(provider), sleep=sleeps.append)

    assert len(provider.calls) == 3
    assert sleeps == [1.0, 2.0]


def test_retries_are_bounded_and_the_last_error_is_raised(provider, sleeps):
    provider.inject_failure("search_video_ids", ErrorCategory.RATE_LIMITED, times=None)

    with pytest.raises(YouTubeMcpError) as excinfo:
        retry_safe_read(read_ids(provider), retries=2, sleep=sleeps.append)

    assert excinfo.value.info.category == ErrorCategory.RATE_LIMITED
    assert len(provider.calls) == 3


@pytest.mark.parametrize(
    "category",
    [
        ErrorCategory.QUOTA_EXCEEDED,
        ErrorCategory.EXPIRED_ACCESS,
        ErrorCategory.INSUFFICIENT_SCOPE,
        ErrorCategory.UNAVAILABLE_ITEM,
    ],
)
def test_final_errors_are_not_retried(provider, sleeps, category):
    provider.inject_failure("list_liked_videos", category, times=None)

    with pytest.raises(YouTubeMcpError):
        retry_safe_read(lambda: provider.list_liked_videos(A, 10), sleep=sleeps.append)

    assert len(provider.calls) == 1


def test_access_denial_is_not_retried_and_makes_no_request(provider, sleeps):
    expired = AccountContext(account_id="a", access_state=AccessState.EXPIRED)
    with pytest.raises(YouTubeMcpError):
        retry_safe_read(lambda: provider.list_liked_videos(expired, 10), sleep=sleeps.append)
    assert [c.request_made for c in provider.calls] == [False]


def test_each_attempt_is_charged_and_unplanned_retries_are_refused(provider, sleeps):
    ledger = QuotaLedger({"search": 100}, budget_units=1_000)
    provider.inject_failure("search_video_ids", ErrorCategory.RATE_LIMITED, times=None)

    with ledger.reserve(None, {"search": 2}) as reservation:
        with pytest.raises(YouTubeMcpError) as excinfo:
            retry_safe_read(
                read_ids(provider),
                retries=5,
                reservation=reservation,
                operation="search",
                sleep=sleeps.append,
            )

    assert excinfo.value.info.category == ErrorCategory.QUOTA_EXCEEDED
    assert len(provider.calls) == 2
    assert ledger.status().spent_units == 200


@pytest.mark.parametrize(
    "kwargs",
    [
        {"retries": -1},
        {"retries": True},
        {"operation": "search"},
        {"backoff_seconds": ()},
    ],
)
def test_arguments_are_checked(provider, kwargs):
    with pytest.raises(ValueError):
        retry_safe_read(read_ids(provider), **kwargs)
