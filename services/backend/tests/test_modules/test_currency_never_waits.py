"""Nobody waits for the exchange rates when the internet is blocked (#219)."""

import threading
import time
from datetime import date
from decimal import Decimal

import httpx
import pytest

from Services import currency_service
from Services.currency_service import DEFAULT_RATES, CurrencyService


class SlowEcb:
    """Swallows requests until ``open`` is set, then says 25 to the euro."""

    def __init__(self):
        self.open = threading.Event()
        self.asked = []

    def __call__(self, request):
        self.asked.append(request.url.path.split("/")[-1].split(".")[1])
        if not self.open.wait(10):
            raise httpx.ConnectTimeout("blocked", request=request)
        return httpx.Response(200, json={"dataSets": [
            {"series": {"0:0:0:0:0": {"observations": {"0": [25]}}}}
        ]})


@pytest.fixture
def ecb(monkeypatch):
    monkeypatch.setattr(currency_service, "WAIT_SECONDS", 0.2)
    slow = SlowEcb()
    yield slow
    slow.open.set()


def _service(ecb, **kwargs):
    return CurrencyService(transport=httpx.MockTransport(ecb), **kwargs)


def _took(call):
    start = time.perf_counter()
    answer = call()
    return answer, time.perf_counter() - start


def _until(condition):
    for _ in range(200):
        if condition():
            return True
        time.sleep(0.01)
    return False


def test_a_price_is_shown_at_once_and_the_new_rates_come_later(ecb):
    service = _service(ecb, last_known={"CZK": Decimal("0.05")})
    prices, took = _took(lambda: [service.to_eur(100, c) for c in ("CZK", "PLN", "HUF")])
    assert prices == [5, 100 * DEFAULT_RATES["PLN"], 100 * DEFAULT_RATES["HUF"]]
    assert took < 0.15
    assert _until(lambda: sorted(ecb.asked) == ["CZK", "HUF", "PLN"])  # all together

    ecb.open.set()
    assert _until(lambda: service.to_eur(100, "CZK") == 4)
    assert _until(lambda: service.to_eur(100, "HUF") == 4)


def test_a_purchase_waits_a_moment_once_and_not_for_every_line(ecb):
    service = _service(ecb, last_known={"CZK": Decimal("0.05")})

    def an_order():
        return [
            service.to_eur(100, currency, on=day)
            for currency in ("CZK", "PLN", "HUF")
            for day in (date.today(), date(2026, 1, 5))
        ]

    costs, took = _took(an_order)
    assert costs[0] == costs[1] == 5
    assert took < 0.45


def test_the_page_that_asks_for_rates_gets_the_last_known_ones(ecb):
    service = _service(ecb, last_known={"CZK": Decimal("0.05")})
    rates, took = _took(lambda: service.rates_per_eur(["CZK"]))
    assert rates == {"CZK": 20.0}
    assert took < 0.15


def test_a_new_rate_is_remembered_with_the_others(ecb):
    kept = []
    service = _service(ecb, last_known={"PLN": Decimal("0.2")}, remember=kept.append)
    ecb.open.set()
    assert service.get_rate("CZK", wait=True) == Decimal("0.04")
    assert kept == [{"PLN": Decimal("0.2"), "CZK": Decimal("0.04")}]


def test_the_last_rates_survive_a_restart(client, monkeypatch):
    # Two starts of the app: the service is made afresh.
    monkeypatch.setattr(currency_service, "_currency_service", None)
    currency_service._store_rates({"CZK": Decimal("0.0412")})
    assert currency_service.get_currency_service()._cache["CZK"] == (Decimal("0.0412"), None)


def test_without_a_database_there_are_no_last_rates(monkeypatch):
    monkeypatch.setattr("database.get_session_local", lambda: 1 / 0)
    assert currency_service._stored_rates() == {}
    currency_service._store_rates({"CZK": Decimal("0.04")})


def test_a_currency_with_no_built_in_rate_is_not_taken_one_to_one(ecb):
    ecb.open.set()
    assert _service(ecb).convert(100, "RON") == 4
