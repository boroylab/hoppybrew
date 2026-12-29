"""``GET /inventory/transactions`` takes whole days, both included.

``to_date`` was compared with the timestamp, so a list "to 30 April" ended at
the midnight that 30 April starts with and left out what was bought that day.
"""

import pytest


@pytest.fixture
def bought(client):
    item = client.post("/inventory/items", json={
        "name": "Pale Malt", "category": "fermentable", "default_unit": "kg",
    }).json()
    for kilos, when in enumerate(("04-14T23:59:59", "04-15T09:00:00", "04-15T21:00:00", "04-16T00:00:00"), 1):
        answer = client.post("/inventory/transactions/purchase", json={
            "stock_item_id": item["id"], "quantity": kilos, "unit": "kg", "unit_cost": "1.00",
            "transaction_date": f"2026-{when}",
        })
        assert answer.status_code == 200, answer.text


@pytest.mark.parametrize("period, kilos", [
    ({"from_date": "2026-04-15", "to_date": "2026-04-15"}, {2, 3}),
    ({"to_date": "2026-04-15"}, {1, 2, 3}),
    ({"from_date": "2026-04-15"}, {2, 3, 4}),
])
def test_both_days_are_in_the_period(client, bought, period, kilos):
    rows = client.get("/inventory/transactions", params=period).json()
    assert {row["quantity"] for row in rows} == kilos
