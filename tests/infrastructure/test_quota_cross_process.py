"""Reservations held in a shared QuotaStore bind every process that opens the file."""

import subprocess
import sys
import textwrap
import threading
from datetime import UTC, datetime, timedelta

import pytest

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.quota import (
    RESERVATION_LEASE_SECONDS,
    YOUTUBE_UNIT_COSTS,
    QuotaLedger,
    QuotaStore,
    quota_day,
)

NOW = datetime(2026, 12, 4, 12, tzinfo=UTC)


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def ledger_on(path, clock, budget=100):
    return QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=budget, store=QuotaStore(path), clock=clock)


def test_a_reservation_in_one_process_is_held_for_every_process(tmp_path):
    clock = Clock(NOW)
    first = ledger_on(tmp_path / "q", clock)
    second = ledger_on(tmp_path / "q", clock)
    held = first.reserve(None, {"create_playlist": 1})  # 50 of 100
    status = second.status()
    assert (status.reserved_units, status.available_units, status.open_reservations) == (50, 50, 1)
    with pytest.raises(YouTubeMcpError) as excinfo:
        second.reserve(None, {"get_videos": 51})
    assert excinfo.value.info.category == ErrorCategory.QUOTA_EXCEEDED
    assert "50 are available" in excinfo.value.info.message
    held.release()
    assert second.status().available_units == 100
    with second.reserve(None, {"get_videos": 51}):
        pass


def test_charging_moves_units_from_held_to_spent_for_everyone(tmp_path):
    clock = Clock(NOW)
    first = ledger_on(tmp_path / "q", clock)
    second = ledger_on(tmp_path / "q", clock)
    with first.reserve(None, {"get_videos": 10}) as reservation:
        for _ in range(4):
            reservation.charge("get_videos")
        status = second.status()
        assert (status.spent_units, status.reserved_units, status.available_units) == (4, 6, 90)
    status = second.status()
    assert (status.spent_units, status.reserved_units, status.open_reservations) == (4, 0, 0)


def test_separate_connections_racing_cannot_overspend(tmp_path):
    clock = Clock(NOW)
    ledgers = [ledger_on(tmp_path / "q", clock, budget=40) for _ in range(6)]
    granted = []
    barrier = threading.Barrier(60)

    def worker(index):
        barrier.wait()
        try:
            reservation = ledgers[index % 6].reserve(None, {"get_videos": 1})
        except YouTubeMcpError:
            return
        granted.append(reservation)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(60)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(granted) == 40
    assert ledgers[0].status().available_units == 0


def test_units_held_by_a_crashed_process_return_after_the_lease(tmp_path):
    clock = Clock(NOW)
    store = QuotaStore(tmp_path / "q")
    crashed = QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=100, store=store, clock=clock)
    crashed.reserve(None, {"create_playlist": 2})  # never released
    store.close()

    survivor = ledger_on(tmp_path / "q", clock)
    assert survivor.status().available_units == 0
    clock.now = NOW + timedelta(seconds=RESERVATION_LEASE_SECONDS - 1)
    assert survivor.status().available_units == 0
    clock.now = NOW + timedelta(seconds=RESERVATION_LEASE_SECONDS + 1)
    status = survivor.status()
    assert (status.available_units, status.open_reservations) == (100, 0)


def test_each_charge_renews_the_lease(tmp_path):
    clock = Clock(NOW)
    first = ledger_on(tmp_path / "q", clock)
    second = ledger_on(tmp_path / "q", clock)
    reservation = first.reserve(None, {"get_videos": 3})
    clock.now = NOW + timedelta(seconds=RESERVATION_LEASE_SECONDS - 10)
    reservation.charge("get_videos")
    clock.now = NOW + timedelta(seconds=RESERVATION_LEASE_SECONDS + 10)
    assert second.status().reserved_units == 2
    reservation.release()
    assert second.status().reserved_units == 0


def test_a_charge_after_lease_expiry_is_still_counted_as_spent(tmp_path):
    clock = Clock(NOW)
    ledger = ledger_on(tmp_path / "q", clock)
    reservation = ledger.reserve(None, {"get_videos": 2})
    clock.now = NOW + timedelta(seconds=RESERVATION_LEASE_SECONDS + 1)
    reservation.charge("get_videos")
    reservation.release()
    status = ledger.status()
    assert (status.spent_units, status.reserved_units) == (1, 0)


def test_reclaimed_lease_cannot_spend_another_workflows_budget(tmp_path):
    clock = Clock(NOW)
    first = ledger_on(tmp_path / "q", clock, budget=1)
    second = ledger_on(tmp_path / "q", clock, budget=1)
    with first.reserve(None, {"get_videos": 1}) as stale:
        clock.now += timedelta(seconds=RESERVATION_LEASE_SECONDS)
        with second.reserve(None, {"get_videos": 1}) as current:
            with pytest.raises(YouTubeMcpError) as excinfo:
                stale.charge("get_videos")
            assert excinfo.value.info.category == ErrorCategory.QUOTA_EXCEEDED
            assert stale.charged_units == 0 and stale.remaining == {"get_videos": 1}
            assert second.status().spent_units == 0
            current.charge("get_videos")
    assert first.status().spent_units == 1


def test_reservations_are_separate_per_ledger_name(tmp_path):
    clock = Clock(NOW)
    units = ledger_on(tmp_path / "q", clock)
    search = QuotaLedger(
        {"search_video_ids": 1},
        budget_units=2,
        store=QuotaStore(tmp_path / "q", ledger_name="search"),
        clock=clock,
    )
    units.reserve(None, {"get_videos": 100})
    with search.reserve(None, {"search_video_ids": 2}):
        assert units.status().reserved_units == 100


def test_real_processes_cannot_overspend(tmp_path):
    """Four interpreters race for a 10-unit budget, 5 attempts each."""
    database = tmp_path / "quota.sqlite3"
    script = textwrap.dedent(
        """
        import sys
        from youtube_mcp.errors import YouTubeMcpError
        from youtube_mcp.infrastructure.quota import YOUTUBE_UNIT_COSTS, QuotaLedger, QuotaStore
        ledger = QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=10, store=QuotaStore(sys.argv[1]))
        granted = 0
        for _ in range(5):
            try:
                reservation = ledger.reserve(None, {"get_videos": 1})
            except YouTubeMcpError:
                continue
            reservation.charge("get_videos")
            granted += 1
        print(granted)
        """
    )
    processes = [
        subprocess.Popen(
            [sys.executable, "-c", script, str(database)], stdout=subprocess.PIPE, text=True
        )
        for _ in range(4)
    ]
    total = sum(int(process.communicate(timeout=60)[0]) for process in processes)
    assert all(process.returncode == 0 for process in processes)
    assert total == 10
    store = QuotaStore(database)
    assert store.spent(quota_day(datetime.now(UTC))) == 10
    store.close()
