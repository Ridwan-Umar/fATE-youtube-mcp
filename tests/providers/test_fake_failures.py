"""Injected failures and concurrent use of the fake provider."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import AccessState, AccountContext
from youtube_mcp.providers.base import PersonalReader, PublicReader
from youtube_mcp.providers.fake import READ_METHODS, CallOutcome

# One valid call per read signature.
VALID_CALLS = {
    "get_videos": lambda p, account: p.get_videos(["fATEvid0001"]),
    "get_channels": lambda p, account: p.get_channels(["UCAAAAAAAAAAAAAAAAAAAAAA"]),
    "get_channel_by_handle": lambda p, account: p.get_channel_by_handle("@python"),
    "search_video_ids": lambda p, account: p.search_video_ids("python", 5),
    "search_channel_ids": lambda p, account: p.search_channel_ids("python", 5),
    "list_upload_video_ids": lambda p, account: p.list_upload_video_ids(
        "UUAAAAAAAAAAAAAAAAAAAAAA", 5
    ),
    "get_own_channel": lambda p, account: p.get_own_channel(account),
    "list_liked_videos": lambda p, account: p.list_liked_videos(account, 5),
    "list_subscribed_channel_ids": lambda p, account: p.list_subscribed_channel_ids(account, 5),
    "list_playlists": lambda p, account: p.list_playlists(account, 5),
    "list_playlist_items": lambda p, account: p.list_playlist_items(
        account, "synthetic-account-a-playlist", 5
    ),
}


def raised_category(call):
    with pytest.raises(YouTubeMcpError) as caught:
        call()
    return caught.value.info.category


def test_every_read_signature_is_exercised():
    assert VALID_CALLS.keys() == READ_METHODS
    assert READ_METHODS == PublicReader.__abstractmethods__ | PersonalReader.__abstractmethods__


@pytest.mark.parametrize("method", sorted(VALID_CALLS))
def test_every_read_can_fail_once_and_then_recovers(provider, account_a, method):
    provider.inject_failure(method, ErrorCategory.RATE_LIMITED)

    category = raised_category(lambda: VALID_CALLS[method](provider, account_a))
    assert category == ErrorCategory.RATE_LIMITED
    assert provider.calls[-1].method == method
    assert provider.calls[-1].outcome == CallOutcome.INJECTED_FAILURE
    assert provider.calls[-1].request_made
    assert not provider.calls[-1].personal_data_accessed

    # NFR-Q1: a valid request after a failed read works.
    VALID_CALLS[method](provider, account_a)
    assert provider.calls[-1].outcome == CallOutcome.RETURNED


@pytest.mark.parametrize("category", list(ErrorCategory))
def test_injected_error_keeps_its_category_and_recovery(provider, category):
    provider.inject_failure("get_videos", category, message="Stopped.", recovery="Wait.")

    with pytest.raises(YouTubeMcpError) as caught:
        provider.get_videos(["fATEvid0001"])
    assert caught.value.info.model_dump() == {
        "category": category,
        "message": "Stopped.",
        "recovery": "Wait.",
    }


def test_failure_can_be_limited_to_one_account(provider, account_a, account_b):
    provider.inject_failure(
        "list_liked_videos",
        ErrorCategory.INSUFFICIENT_SCOPE,
        account_id=account_a.account_id,
        times=None,
    )

    for _ in range(2):
        category = raised_category(lambda: provider.list_liked_videos(account_a, 5))
        assert category == ErrorCategory.INSUFFICIENT_SCOPE
        assert len(provider.list_liked_videos(account_b, 5).items) == 1

    provider.clear_failures()
    assert len(provider.list_liked_videos(account_a, 5).items) == 1


def test_failure_affects_only_its_own_method(provider, account_a):
    provider.inject_failure("list_playlists", ErrorCategory.CHANNEL_REQUIRED)

    assert len(provider.list_liked_videos(account_a, 5).items) == 1
    category = raised_category(lambda: provider.list_playlists(account_a, 5))
    assert category == ErrorCategory.CHANNEL_REQUIRED


def test_failures_are_used_in_the_order_injected(provider):
    provider.inject_failure("search_video_ids", ErrorCategory.RATE_LIMITED, times=2)
    provider.inject_failure("search_video_ids", ErrorCategory.QUOTA_EXCEEDED)

    categories = [raised_category(lambda: provider.search_video_ids("python", 5)) for _ in range(3)]
    assert categories == [
        ErrorCategory.RATE_LIMITED,
        ErrorCategory.RATE_LIMITED,
        ErrorCategory.QUOTA_EXCEEDED,
    ]


def test_rejected_calls_do_not_consume_a_failure(provider, account_a):
    provider.inject_failure("list_liked_videos", ErrorCategory.RATE_LIMITED)
    denied = AccountContext(account_id=account_a.account_id, access_state=AccessState.DENIED)

    raised_category(lambda: provider.list_liked_videos(denied, 5))
    raised_category(lambda: provider.list_liked_videos(account_a, 0))
    category = raised_category(lambda: provider.list_liked_videos(account_a, 5))
    assert category == ErrorCategory.RATE_LIMITED


@pytest.mark.parametrize(
    ("method", "options"),
    [
        ("create_playlist", {}),
        ("get_videos", {"account_id": "synthetic-account-a"}),
        ("get_videos", {"times": 0}),
    ],
)
def test_impossible_failures_are_rejected_when_injected(provider, method, options):
    with pytest.raises(ValueError):
        provider.inject_failure(method, ErrorCategory.RATE_LIMITED, **options)


def test_concurrent_accounts_stay_isolated_and_fully_logged(provider, account_a, account_b):
    accounts = [account_a, account_b] * 100

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda account: provider.list_liked_videos(account, 5), accounts))

    for account, result in zip(accounts, results, strict=True):
        expected = "a-liked" if account is account_a else "b-liked"
        assert [video.id for video in result.items] == [expected]
    logged = [call.account_id for call in provider.calls]
    assert logged.count(account_a.account_id) == logged.count(account_b.account_id) == 100


def test_concurrent_calls_consume_exactly_the_injected_failures(provider, account_a):
    provider.inject_failure("list_liked_videos", ErrorCategory.RATE_LIMITED, times=25)

    def attempt(_):
        try:
            provider.list_liked_videos(account_a, 5)
        except YouTubeMcpError as error:
            return error
        return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        errors = [error for error in pool.map(attempt, range(100)) if error]

    # Each failure is a separate exception, never one shared between threads.
    assert len({id(error) for error in errors}) == len(errors) == 25
    outcomes = [call.outcome for call in provider.calls]
    assert outcomes.count(CallOutcome.INJECTED_FAILURE) == 25
    assert outcomes.count(CallOutcome.RETURNED) == 75
