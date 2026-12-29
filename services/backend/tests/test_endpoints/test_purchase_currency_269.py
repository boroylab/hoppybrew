"""A purchase in another currency is worth its euros in stock (#269).

10 kg at 50 CZK put 500 on the value of the stock, and in the average cost and
the cost report, while the purchase itself read as 20 euros.
"""

from datetime import date, datetime, timezone
from decimal import Decimal

import httpx
import pytest

from Database.Models.stock_ledger import StockTransaction
from modules import purchase_currency
from Services import currency_service
from Services.currency_service import CurrencyService


class Ecb:
    """25 CZK to the euro today, 20 in 2020; ``down`` for no answer."""

    def __init__(self):
        self.down = False
        self.asked = []

    def __call__(self, request):
        self.asked.append(dict(request.url.params))
        if self.down:
            return httpx.Response(503)
        rate = 20 if request.url.params.get("endPeriod", "").startswith("2020") else 25
        return httpx.Response(200, json={"dataSets": [
            {"series": {"0:0:0:0:0": {"observations": {"0": [rate]}}}}
        ]})


@pytest.fixture
def ecb(monkeypatch):
    fake = Ecb()
    monkeypatch.setattr(
        currency_service, "_currency_service",
        CurrencyService(transport=httpx.MockTransport(fake)),
    )
    return fake


@pytest.fixture
def malt(client):
    return client.post("/inventory/items", json={
        "name": "Test malt", "category": "fermentable", "default_unit": "kg",
    }).json()["id"]


def _buy(client, item, currency="CZK", **body):
    answer = client.post("/inventory/transactions/purchase", json={
        "stock_item_id": item, "quantity": 10, "unit": "kg", "unit_cost": 50,
        "currency": currency, **body,
    })
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_the_stock_counts_the_euros_and_the_purchase_keeps_the_price(client, ecb, malt):
    row = _buy(client, malt)

    assert float(row["total_cost"]) == 20
    assert float(row["unit_cost"]) == 2
    assert row["currency"] == "CZK"
    assert float(row["original_total_cost"]) == 500
    assert float(row["original_unit_cost"]) == 50
    assert float(client.get(f"/inventory/items/{malt}").json()["average_cost"]) == 2
    assert client.get("/inventory/dashboard").json()["total_value"] == 20
    assert client.get("/inventory/analytics/costs").json()["total_purchases"] == 20


def test_a_purchase_in_euros_has_no_second_price(client, ecb, malt):
    row = _buy(client, malt, currency="EUR")
    assert (float(row["total_cost"]), row["original_total_cost"]) == (500, None)
    assert ecb.asked == []


def test_the_amount_and_its_price_change_unit_together(client, ecb, malt):
    row = _buy(client, malt, quantity=500, unit="g", unit_cost="0.05")
    assert float(row["original_unit_cost"]) == 50  # per kg
    assert float(row["unit_cost"]) == 2
    assert float(row["total_cost"]) == 1


def test_a_purchase_of_long_ago_has_the_rate_of_that_day(client, ecb, malt):
    row = _buy(client, malt, transaction_date="2020-05-04T12:00:00Z")
    assert float(row["total_cost"]) == 25


def test_the_other_way_to_add_a_purchase_converts_too(client, ecb, malt):
    row = client.post("/inventory/transactions", json={
        "stock_item_id": malt, "transaction_type": "purchase", "quantity": 10,
        "unit": "kg", "total_cost": 500, "currency": "czk",
    }).json()
    assert float(row["total_cost"]) == 20
    assert float(row["original_total_cost"]) == 500


def test_a_currency_with_no_rate_has_no_price_rather_than_a_wrong_one(client, ecb, malt):
    row = _buy(client, malt, currency="XTS")
    assert row["total_cost"] is None
    assert float(row["original_total_cost"]) == 500
    _buy(client, malt, currency="EUR", unit_cost=3)
    assert float(client.get(f"/inventory/items/{malt}").json()["average_cost"]) == 3


def _moved_by_0118(db, item, currency="CZK"):
    row = StockTransaction(
        stock_item_id=item, transaction_type="purchase", quantity=10, unit="kg",
        currency=currency, original_unit_cost=Decimal("50"), original_total_cost=Decimal("500"),
        transaction_date=datetime(2020, 5, 4, 12, tzinfo=timezone.utc),
    )
    db.add(row)
    db.commit()
    return row


def test_an_older_purchase_gets_the_rate_of_the_day_it_was_bought(client, db_session, ecb, malt):
    row = _moved_by_0118(db_session, malt)
    assert purchase_currency.fill_missing_euros(db_session) == 1
    assert (row.unit_cost, row.total_cost) == (Decimal("2.5"), Decimal("25"))
    assert row.original_total_cost == 500
    assert ecb.asked[0]["endPeriod"] == "2020-05-04"
    # Once is enough.
    assert purchase_currency.fill_missing_euros(db_session) == 0


def test_without_an_answer_it_stays_unknown_and_is_asked_again(client, db_session, ecb, malt):
    ecb.down = True
    first, second = _moved_by_0118(db_session, malt), _moved_by_0118(db_session, malt)
    unknown = _moved_by_0118(db_session, malt, "XTS")
    assert purchase_currency.fill_missing_euros(db_session) == 0
    assert len(ecb.asked) == 1  # not once for each purchase
    assert first.total_cost is None

    ecb.down = False
    assert purchase_currency.fill_missing_euros(db_session) == 2
    assert second.total_cost == 25
    assert unknown.total_cost is None


def test_a_built_in_rate_never_counts_as_the_rate_of_a_day():
    offline = CurrencyService(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    assert offline.rate_on("CZK", date(2020, 5, 4)) is None
    assert offline.get_rate("CZK") == currency_service.DEFAULT_RATES["CZK"]
