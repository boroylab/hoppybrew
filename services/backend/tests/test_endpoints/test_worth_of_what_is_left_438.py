"""The stock is worth what was paid for what is still there (#438).

Four sacks at 0.90 a kilogram that are long brewed held the price of the one at
2.40 on the shelf down at 1.20.
"""

import pytest

from Database.Models.stock_ledger import StockTransaction


class Shelf:
    """One item, counted in kilograms, and what the app says it is worth."""

    def __init__(self, client):
        self.client = client
        self.id = client.post("/inventory/items", json={
            "name": "Test malt", "category": "fermentable", "default_unit": "kg",
        }).json()["id"]

    def _post(self, what, **body):
        body = {"stock_item_id": self.id, "unit": "kg", **body}
        answer = self.client.post(f"/inventory/transactions/{what}", json=body)
        assert answer.status_code == 200, answer.text
        return answer.json()["id"]

    def buy(self, quantity, unit_cost, **body):
        return self._post("purchase", quantity=quantity, unit_cost=unit_cost, **body)

    def use(self, quantity, **body):
        return self._post("use", quantity=quantity, **body)

    def count(self, quantity):
        return self._post("adjust", new_quantity=quantity, reason="count")

    def is_worth(self, value, average, unpriced=0):
        """The same on the item, on the list, in the total and in its category."""
        item = self.client.get(f"/inventory/items/{self.id}").json()
        (listed,) = self.client.get("/inventory/items").json()
        for row in (item, listed):
            shown = row["average_cost"]
            assert (None if shown is None else float(shown)) == (
                None if average is None else pytest.approx(average, abs=1e-7))
        dashboard = self.client.get("/inventory/dashboard").json()
        assert dashboard["total_value"] == pytest.approx(value, abs=0.005)
        assert float(dashboard["category_breakdown"]["fermentable"]["value"]) == pytest.approx(value, abs=0.005)
        assert dashboard["unpriced_count"] == unpriced
        summary = self.client.get("/dashboard/summary").json()
        assert summary["figures"]["stock"]["total_value"] == pytest.approx(value, abs=0.005)


@pytest.fixture
def shelf(client):
    return Shelf(client)


def test_the_sacks_that_are_brewed_do_not_count(shelf):
    for _ in range(4):
        shelf.buy(25, 0.90)
    shelf.buy(25, 2.40)
    # All five: (100 x 0.90 + 25 x 2.40) / 125 = 1.20.
    shelf.is_worth(150, 1.20)
    shelf.use(100)
    shelf.is_worth(60, 2.40)


def test_a_sack_that_is_half_used_counts_by_half(shelf):
    shelf.buy(20, 1)
    shelf.buy(20, 2)
    shelf.use(10)
    # 10 x 1 + 20 x 2 = 50, over 30 kg.
    shelf.is_worth(50, 50 / 30)


def test_a_use_that_names_its_lot_takes_that_one(shelf):
    shelf.buy(20, 1, lot_number="A")
    shelf.buy(20, 2, lot_number="B")
    shelf.use(20, lot_number="B")
    shelf.is_worth(20, 1)


def test_the_newest_is_by_the_day_it_was_bought(shelf):
    """An old bill entered later is still the older sack."""
    shelf.buy(10, 3, transaction_date="2026-06-01T12:00:00")
    shelf.buy(10, 1, transaction_date="2026-01-01T12:00:00")
    shelf.use(10)
    shelf.is_worth(30, 3)


def test_what_a_count_finds_is_first_of_the_newest_purchases(shelf):
    shelf.buy(20, 1)
    shelf.buy(20, 2)
    shelf.use(35)
    shelf.is_worth(10, 2)
    # Less was used than recorded: all of the newest sack and 5 kg of the other.
    shelf.count(25)
    shelf.is_worth(45, 45 / 25)
    # The next use takes the oldest first again.
    shelf.use(5)
    shelf.is_worth(40, 2)


def test_more_than_was_ever_bought_takes_the_average_of_the_rest(shelf):
    shelf.buy(10, 1)
    shelf.buy(10, 2)
    shelf.count(30)
    shelf.is_worth(45, 1.5)


def test_a_count_of_what_was_never_bought_has_no_price(shelf):
    shelf.count(5)
    shelf.is_worth(0, None, unpriced=1)


def test_a_purchase_without_a_price_takes_the_average_of_the_rest(shelf, db_session):
    """An imported stock has some."""
    shelf.buy(10, 1)
    new = shelf.buy(10, 7)
    row = db_session.get(StockTransaction, new)
    row.unit_cost = row.total_cost = None
    db_session.commit()
    shelf.is_worth(20, 1)
    # The one with a price is gone, and with it what is known.
    shelf.use(10)
    shelf.is_worth(0, None, unpriced=1)


def test_a_currency_without_a_rate_is_a_purchase_without_a_price(shelf):
    shelf.buy(10, 1)
    shelf.buy(10, 500, currency="ISK")
    shelf.is_worth(20, 1)
    shelf.use(10)
    shelf.is_worth(0, None, unpriced=1)


def test_free_goods_are_worth_nothing_and_have_a_price(shelf):
    shelf.buy(10, 2)
    shelf.buy(10, 0)
    shelf.is_worth(20, 1)
    shelf.use(10)
    shelf.is_worth(0, 0)


def test_nothing_left_is_worth_nothing_and_keeps_the_last_price(shelf):
    """The price the purchase form offers for the next sack."""
    shelf.buy(10, 1)
    shelf.buy(10, 2)
    shelf.use(20)
    shelf.is_worth(0, 2)
    shelf.use(3)
    shelf.is_worth(0, 2)
    # 3 of the next were used before it was entered.
    shelf.buy(10, 4)
    shelf.is_worth(28, 4)


def test_another_unit_changes_the_figure_and_not_the_worth(shelf):
    shelf.buy(10_000, 0.001, unit="g")
    shelf.buy(10, 3)
    shelf.use(10)
    shelf.is_worth(30, 3)
    answer = shelf.client.put(f"/inventory/items/{shelf.id}", json={"default_unit": "g"})
    assert answer.status_code == 200, answer.text
    shelf.is_worth(30, 0.003)


def test_a_corrected_or_removed_purchase_is_followed(shelf):
    old = shelf.buy(10, 1)
    new = shelf.buy(10, 2)
    shelf.use(10)
    shelf.is_worth(20, 2)
    shelf.client.put(f"/inventory/transactions/{new}", json={"unit_cost": 3})
    shelf.is_worth(30, 3)
    # 8 came, not 10: 18 less 10 used.
    shelf.client.put(f"/inventory/transactions/{new}", json={"quantity": 8, "unit": "kg"})
    shelf.is_worth(24, 3)
    shelf.buy(10, 5)
    # 10 used of the 10 + 10 that are left: the first is gone.
    assert shelf.client.delete(f"/inventory/transactions/{new}").status_code in (200, 204)
    shelf.is_worth(50, 5)
    assert shelf.client.delete(f"/inventory/transactions/{old}").status_code in (200, 204)
    shelf.is_worth(0, 5)
