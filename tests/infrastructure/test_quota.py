import threading

import pytest

from youtube_mcp.config import DAILY_QUOTA_UNITS
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.quota import QuotaLedger
from youtube_mcp.models import AccessState, AccountContext

# Synthetic costs for tests only; they are not claims about YouTube.
COSTS = {"create_playlist": 7, "insert_playlist_item": 3, "get_videos": 1}
ACCOUNT = AccountContext(account_id="a", access_state=AccessState.AUTHORISED)


def category_of(excinfo):
    return excinfo.value.info.category


def test_default_budget_is_the_course_budget():
    assert QuotaLedger(COSTS).status().budget_units == DAILY_QUOTA_UNITS


def test_reservation_holds_every_planned_attempt():
    ledger = QuotaLedger(COSTS, budget_units=100)
    reservation = ledger.reserve(ACCOUNT, {"create_playlist": 1, "insert_playlist_item": 4})

    assert reservation.units == 7 + 4 * 3
    assert reservation.account_id == "a"
    assert reservation.remaining == {"create_playlist": 1, "insert_playlist_item": 4}
    status = ledger.status()
    assert (status.reserved_units, status.spent_units, status.available_units) == (19, 0, 81)
    assert status.open_reservations == 1


def test_insufficient_budget_refuses_and_holds_nothing():
    ledger = QuotaLedger(COSTS, budget_units=18)

    with pytest.raises(YouTubeMcpError) as excinfo:
        ledger.reserve(ACCOUNT, {"create_playlist": 1, "insert_playlist_item": 4})

    assert category_of(excinfo) == ErrorCategory.QUOTA_EXCEEDED
    assert "19" in excinfo.value.info.message and "18" in excinfo.value.info.message
    assert ledger.status().available_units == 18
    assert ledger.status().open_reservations == 0


def test_exact_fit_is_allowed():
    ledger = QuotaLedger(COSTS, budget_units=19)
    ledger.reserve(ACCOUNT, {"create_playlist": 1, "insert_playlist_item": 4})
    assert ledger.status().available_units == 0


@pytest.mark.parametrize(
    "plan",
    [{}, {"create_playlist": 0}, {"unknown": 1}, {"create_playlist": -1}, {"get_videos": True}],
)
def test_invalid_plans_are_rejected(plan):
    ledger = QuotaLedger(COSTS, budget_units=100)
    with pytest.raises(YouTubeMcpError) as excinfo:
        ledger.reserve(ACCOUNT, plan)
    assert category_of(excinfo) == ErrorCategory.INVALID_INPUT
    assert ledger.status().reserved_units == 0


@pytest.mark.parametrize("costs", [{"x": 0}, {"x": -1}, {"x": 1.5}, {"": 1}, {"x": True}])
def test_costs_must_be_positive_integers(costs):
    with pytest.raises(ValueError):
        QuotaLedger(costs)


def test_public_work_may_reserve_without_an_account():
    reservation = QuotaLedger(COSTS).reserve(None, {"get_videos": 2})
    assert reservation.account_id is None


def test_charge_moves_units_from_reserved_to_spent():
    ledger = QuotaLedger(COSTS, budget_units=100)
    reservation = ledger.reserve(ACCOUNT, {"create_playlist": 1, "insert_playlist_item": 2})

    reservation.charge("create_playlist")
    reservation.charge("insert_playlist_item")

    assert reservation.remaining == {"create_playlist": 0, "insert_playlist_item": 1}
    assert reservation.charged_units == 10
    status = ledger.status()
    assert (status.spent_units, status.reserved_units, status.available_units) == (10, 3, 87)


@pytest.mark.parametrize("operation", ["create_playlist", "get_videos"])
def test_an_unplanned_or_used_up_attempt_is_refused(operation):
    ledger = QuotaLedger(COSTS, budget_units=100)
    reservation = ledger.reserve(ACCOUNT, {"create_playlist": 1})
    reservation.charge("create_playlist")

    with pytest.raises(YouTubeMcpError) as excinfo:
        reservation.charge(operation)

    assert category_of(excinfo) == ErrorCategory.QUOTA_EXCEEDED
    assert ledger.status().spent_units == 7


def test_release_returns_only_uncharged_units():
    ledger = QuotaLedger(COSTS, budget_units=100)
    reservation = ledger.reserve(ACCOUNT, {"create_playlist": 1, "insert_playlist_item": 4})
    reservation.charge("create_playlist")
    reservation.charge("insert_playlist_item")

    assert reservation.release() == 9
    assert reservation.release() == 0
    status = ledger.status()
    assert (status.spent_units, status.reserved_units, status.available_units) == (10, 0, 90)
    assert status.open_reservations == 0
    assert not reservation.is_open
    assert reservation.remaining == {}


def test_charge_after_release_is_refused():
    ledger = QuotaLedger(COSTS, budget_units=100)
    reservation = ledger.reserve(ACCOUNT, {"create_playlist": 1})
    reservation.release()

    with pytest.raises(YouTubeMcpError) as excinfo:
        reservation.charge("create_playlist")
    assert category_of(excinfo) == ErrorCategory.QUOTA_EXCEEDED
    assert ledger.status().spent_units == 0


def test_context_manager_releases_even_after_an_error():
    ledger = QuotaLedger(COSTS, budget_units=100)
    with pytest.raises(RuntimeError):
        with ledger.reserve(ACCOUNT, {"create_playlist": 1, "insert_playlist_item": 1}) as r:
            r.charge("create_playlist")
            raise RuntimeError("workflow stopped")
    status = ledger.status()
    assert (status.spent_units, status.reserved_units, status.open_reservations) == (7, 0, 0)


def test_concurrent_reservations_cannot_overspend():
    ledger = QuotaLedger(COSTS, budget_units=100)
    barrier = threading.Barrier(40)
    granted, refused = [], []

    def worker():
        barrier.wait()
        try:
            granted.append(ledger.reserve(ACCOUNT, {"create_playlist": 1}))
        except YouTubeMcpError:
            refused.append(1)

    threads = [threading.Thread(target=worker) for _ in range(40)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(granted) == 100 // 7
    assert len(refused) == 40 - 100 // 7
    assert ledger.status().reserved_units == 7 * len(granted)


def test_concurrent_charges_on_one_reservation_cannot_exceed_its_plan():
    ledger = QuotaLedger(COSTS, budget_units=100)
    reservation = ledger.reserve(ACCOUNT, {"insert_playlist_item": 5})
    barrier = threading.Barrier(20)
    charged = []

    def worker():
        barrier.wait()
        try:
            reservation.charge("insert_playlist_item")
            charged.append(1)
        except YouTubeMcpError:
            pass

    threads = [threading.Thread(target=worker) for _ in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(charged) == 5
    assert ledger.status().spent_units == 15
