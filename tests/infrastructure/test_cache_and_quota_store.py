"""Account-scoped cache, retention, verified deletion and persistent daily quota."""

import threading
from datetime import UTC, datetime, timedelta

import pytest

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.cache import MetadataCache
from youtube_mcp.infrastructure.quota import (
    SEARCH_CALL_COSTS,
    YOUTUBE_UNIT_COSTS,
    QuotaLedger,
    QuotaStore,
    quota_day,
)
from youtube_mcp.models import AccessState, AccountContext

ALICE = AccountContext(account_id="alice", access_state=AccessState.AUTHORISED)
BOB = AccountContext(account_id="bob", access_state=AccessState.AUTHORISED)


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


# Cache


@pytest.fixture
def clock():
    return Clock(1_000_000.0)


@pytest.fixture
def cache(tmp_path, clock):
    store = MetadataCache(tmp_path / "cache.sqlite3", retention_seconds=60, clock=clock)
    yield store
    store.close()


def test_entries_are_scoped_to_one_account(cache):
    cache.put(ALICE, "listing", "likes:5", {"secret": "alice"})
    assert cache.get(ALICE, "listing", "likes:5")[0] == {"secret": "alice"}
    assert cache.get(BOB, "listing", "likes:5") is None
    assert cache.get(None, "listing", "likes:5") is None


def test_public_entries_are_not_account_entries(cache):
    cache.put(None, "video", "v1", {"id": "v1"})
    assert cache.get(ALICE, "video", "v1") is None
    assert cache.get(None, "video", "v1")[0] == {"id": "v1"}


def test_retention_is_enforced_on_read_and_purge(cache, clock):
    cache.put(None, "video", "v1", {"id": "v1"})
    cache.put(ALICE, "video", "v2", {"id": "v2"})
    clock.now += 59
    assert cache.get(None, "video", "v1") is not None
    clock.now += 1
    assert cache.get(None, "video", "v1") is None  # expired at exactly the retention age
    assert cache.purge_expired() == 1  # v2; v1 was already deleted on read
    assert cache.count(None) == 0 and cache.count(ALICE) == 0


def test_delete_account_is_verified_and_leaves_others(cache):
    cache.put(ALICE, "listing", "a", 1)
    cache.put(ALICE, "listing", "b", 2)
    cache.put(BOB, "listing", "a", 3)
    cache.put(None, "video", "v1", 4)
    assert cache.delete_account("alice") is True
    assert cache.count(account_id="alice") == 0
    assert cache.count(BOB) == 1 and cache.count(None) == 1


def test_delete_account_reports_failure(cache):
    cache.close()
    assert cache.delete_account("alice") is False


def test_cache_survives_reopening(tmp_path, clock):
    first = MetadataCache(tmp_path / "c.sqlite3", retention_seconds=60, clock=clock)
    first.put(ALICE, "listing", "k", [1, 2])
    first.close()
    second = MetadataCache(tmp_path / "c.sqlite3", retention_seconds=60, clock=clock)
    assert second.get(ALICE, "listing", "k")[0] == [1, 2]
    second.close()


# Quota day and persistence

# 07:59 UTC on 29 November is 23:59 on 28 November in Los Angeles (PST, UTC-8).
BEFORE_RESET = datetime(2026, 11, 29, 7, 59, tzinfo=UTC)
AFTER_RESET = BEFORE_RESET + timedelta(minutes=1)


def test_quota_day_is_pacific_time():
    assert quota_day(BEFORE_RESET).isoformat() == "2026-11-28"
    assert quota_day(AFTER_RESET).isoformat() == "2026-11-29"
    # Daylight saving time: 07:00 UTC on 1 July is midnight PDT (UTC-7).
    assert quota_day(datetime(2026, 7, 1, 7, tzinfo=UTC)).isoformat() == "2026-07-01"
    with pytest.raises(ValueError):
        quota_day(datetime(2026, 1, 1))


def test_spending_resets_at_midnight_pacific():
    clock = Clock(BEFORE_RESET)
    ledger = QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=100, clock=clock)
    with ledger.reserve(ALICE, {"create_playlist": 1}) as reservation:
        reservation.charge("create_playlist")
    assert ledger.status().available_units == 50
    clock.now = AFTER_RESET
    status = ledger.status()
    assert (status.spent_units, status.available_units) == (0, 100)
    assert status.quota_day.isoformat() == "2026-11-29"


def test_open_reservations_stay_held_across_the_reset():
    clock = Clock(BEFORE_RESET)
    ledger = QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=100, clock=clock)
    reservation = ledger.reserve(ALICE, {"create_playlist": 1})
    clock.now = AFTER_RESET
    assert ledger.status().reserved_units == 50
    reservation.charge("create_playlist")
    reservation.release()
    status = ledger.status()
    assert (status.spent_units, status.reserved_units, status.available_units) == (50, 0, 50)


def test_spending_survives_restart(tmp_path):
    clock = Clock(AFTER_RESET)
    store = QuotaStore(tmp_path / "quota.sqlite3")
    ledger = QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=120, store=store, clock=clock)
    with ledger.reserve(ALICE, {"create_playlist": 2}) as reservation:
        reservation.charge("create_playlist")  # one charged, one released unused
    store.close()

    reopened = QuotaStore(tmp_path / "quota.sqlite3")
    restarted = QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=120, store=reopened, clock=clock)
    status = restarted.status()
    assert (status.spent_units, status.available_units, status.persistent) == (50, 70, True)
    with pytest.raises(YouTubeMcpError) as excinfo:
        restarted.reserve(ALICE, {"create_playlist": 2})
    assert excinfo.value.info.category == ErrorCategory.QUOTA_EXCEEDED
    reopened.close()


def test_two_ledgers_sharing_a_file_see_each_others_spending(tmp_path):
    clock = Clock(AFTER_RESET)
    first = QuotaLedger(
        YOUTUBE_UNIT_COSTS, budget_units=100, store=QuotaStore(tmp_path / "q"), clock=clock
    )
    second = QuotaLedger(
        YOUTUBE_UNIT_COSTS, budget_units=100, store=QuotaStore(tmp_path / "q"), clock=clock
    )
    with first.reserve(None, {"get_videos": 30}) as reservation:
        for _ in range(30):
            reservation.charge("get_videos")
    assert second.status().spent_units == 30


def test_search_ledger_is_separate(tmp_path):
    clock = Clock(AFTER_RESET)
    store = QuotaStore(tmp_path / "quota.sqlite3")
    units = QuotaLedger(YOUTUBE_UNIT_COSTS, store=store, clock=clock)
    search = QuotaLedger(
        SEARCH_CALL_COSTS,
        budget_units=2,
        store=QuotaStore(tmp_path / "quota.sqlite3", ledger_name="search"),
        clock=clock,
    )
    with search.reserve(None, {"search_video_ids": 2}) as reservation:
        reservation.charge("search_video_ids")
        reservation.charge("search_video_ids")
    assert search.status().available_units == 0
    assert units.status().spent_units == 0
    with pytest.raises(YouTubeMcpError):
        search.reserve(None, {"search_channel_ids": 1})


def test_concurrent_charges_on_a_store_cannot_overspend(tmp_path):
    clock = Clock(AFTER_RESET)
    store = QuotaStore(tmp_path / "quota.sqlite3")
    ledger = QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=40, store=store, clock=clock)
    granted = []

    def worker():
        try:
            with ledger.reserve(None, {"get_videos": 1}) as reservation:
                reservation.charge("get_videos")
                granted.append(1)
        except YouTubeMcpError:
            pass

    threads = [threading.Thread(target=worker) for _ in range(60)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(granted) == 40
    assert ledger.status().spent_units == 40 == store.spent(quota_day(AFTER_RESET))


def test_documented_costs():
    assert YOUTUBE_UNIT_COSTS["create_playlist"] == 50
    assert YOUTUBE_UNIT_COSTS["insert_playlist_item"] == 50
    assert YOUTUBE_UNIT_COSTS["get_videos"] == 1
    assert "search_video_ids" not in YOUTUBE_UNIT_COSTS
