"""A price that includes VAT does not get it a second time (#226).

A shop's price is with VAT. Marking an item as ordered stored it as the cost
without VAT, and Orders and Spending added 23 % to 24.60 again: 30.26.
"""

from decimal import Decimal

import pytest

from Database.Models.app_settings import AppSettings
from Database.Models.stock_ledger import WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier


@pytest.fixture
def shop(db_session):
    db_session.add(AppSettings(id=1, preferences={"vatRate": 23}))
    row = ScrapingSupplier(name="Test shop", website_url="https://shop.example", country_code="SK")
    db_session.add(row)
    db_session.commit()
    return row.id


@pytest.fixture
def order(client, db_session, shop):
    def place(**cost):
        item = client.post("/inventory/wanted", json={"custom_name": "Test malt", "category": "fermentable"}).json()
        answer = client.post(f"/inventory/wanted/{item['id']}/order", json={"supplier_id": shop, **cost})
        assert answer.status_code == 200, answer.text
        return answer.json()

    return place


def _money(row):
    return tuple(None if row[k] is None else Decimal(str(row[k])) for k in ("order_cost", "order_cost_gross"))


def _spent(client):
    total = client.get("/inventory/spending").json()["all_time"]
    return total["ex_vat"], total["gross"]


def test_the_price_paid_is_the_price_with_vat(client, order):
    assert _money(order(order_cost_gross=24.60)) == (Decimal("20.00"), Decimal("24.60"))
    assert _spent(client) == (20.0, 24.6)


def test_a_cost_without_vat_still_means_that(client, order):
    assert _money(order(order_cost=20)) == (Decimal("20.00"), None)
    assert _spent(client) == (20.0, 24.6)


def test_with_no_vat_rate_both_are_what_was_paid(client, db_session, order):
    db_session.query(AppSettings).update({"preferences": {"vatRate": None}})
    db_session.commit()
    assert _money(order(order_cost_gross=24.60)) == (Decimal("24.60"), Decimal("24.60"))


def test_an_order_saved_too_high_can_be_corrected(client, order):
    row = order(order_cost=24.60)
    assert _spent(client) == (24.6, 30.26)
    fixed = client.put(f"/inventory/wanted/{row['id']}", json={"order_cost_gross": 24.60}).json()
    assert _money(fixed) == (Decimal("20.00"), Decimal("24.60"))
    assert _spent(client) == (20.0, 24.6)


def test_the_same_price_again_leaves_an_invoices_amounts(client, db_session, order):
    row = order(order_cost=10)
    # 10.00 and 12.30 to the cent, but charged as 3,100 HUF.
    db_session.query(WantedItem).update({"order_cost_gross": 12.30, "original_cost_gross": 3100, "currency": "HUF"})
    db_session.commit()
    same = client.put(f"/inventory/wanted/{row['id']}", json={"order_cost_gross": 12.30, "notes": "x"}).json()
    assert Decimal(str(same["original_cost_gross"])) == 3100
    other = client.put(f"/inventory/wanted/{row['id']}", json={"order_cost_gross": 24.60}).json()
    assert other["original_cost_gross"] is None and _money(other) == (Decimal("20.00"), Decimal("24.60"))
    gone = client.put(f"/inventory/wanted/{row['id']}", json={"order_cost_gross": None}).json()
    assert _money(gone) == (None, None)


def test_ordering_again_forgets_the_earlier_price(client, db_session, shop, order):
    row = order(order_cost_gross=24.60)
    again = client.post(f"/inventory/wanted/{row['id']}/order", json={"supplier_id": shop, "order_cost": 5}).json()
    assert _money(again) == (Decimal("5.00"), None)


def test_an_order_from_before_the_setting_keeps_its_twenty_percent(client, db_session, shop):
    old = WantedItem(custom_name="Old malt", category="fermentable", quantity=1, status="ordered",
                     order_cost=Decimal("10"), vat_rate=None, currency="EUR")
    db_session.add(old)
    db_session.commit()
    row = client.put(f"/inventory/wanted/{old.id}", json={"order_cost_gross": 24}).json()
    assert _money(row) == (Decimal("20.00"), Decimal("24.00"))
