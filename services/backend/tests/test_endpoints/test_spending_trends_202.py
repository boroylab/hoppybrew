"""How spending develops: per year, per litre and per thing bought again (#202).

All fixtures are made up: "Test ..." shops on example domains, and round prices.
"""

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from Database.Models.stock_ledger import WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct
from tests.test_endpoints.test_dashboard_summary import _batch


def _shop(db, name="Test Malt Shop", country="SK"):
    shop = ScrapingSupplier(
        name=name, website_url=f"https://{name.split()[1].lower()}.example",
        country_code=country, currency="EUR",
    )
    db.add(shop)
    db.commit()
    return shop


def _bought(db, shop, day, gross, name="Test malt", category="fermentable", reference=None,
            quantity=1, unit="kg", rate="0.25", status="received", **more):
    row = WantedItem(
        custom_name=name, category=category, quantity=quantity, unit=unit, status=status,
        ordered_from_supplier_id=shop.id if shop else None,
        order_reference=reference or f"T-{day}",
        ordered_at=datetime.fromisoformat(f"{day}T12:00:00+00:00"),
        order_cost=(Decimal(gross) / (1 + Decimal(rate))).quantize(Decimal("0.01")),
        order_cost_gross=Decimal(gross), vat_rate=Decimal(rate), **more,
    )
    db.add(row)
    db.commit()
    return row


def _spending(client, today="2026-12-27", **params):
    resp = client.get("/inventory/spending", params={"today": today, **params})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _day(text):
    return datetime.fromisoformat(f"{text}T00:00:00+00:00")


# ---------------------------------------------------------------------------
# per year
# ---------------------------------------------------------------------------

def test_a_year_has_its_own_groups_suppliers_and_countries(client, db_session):
    malt, kettles = _shop(db_session), _shop(db_session, "Test Kettle Shop", "CZ")
    _bought(db_session, malt, "2022-03-01", "40.00")
    _bought(db_session, kettles, "2022-05-01", "100.00", "Test kettle", "equipment", unit="pcs")
    _bought(db_session, malt, "2024-03-01", "60.00")
    _bought(db_session, malt, "2024-03-01", "5.00", "Shipping", "shipping", unit=None)

    summary = _spending(client)
    years = {year["key"]: year for year in summary["by_year"]}
    assert list(years) == ["2022", "2024"]

    def of(year, split):
        return {entry["label"]: entry["gross"] for entry in years[year][split]}

    assert of("2022", "by_group") == {"Equipment": 100, "Ingredients": 40}
    assert of("2022", "by_supplier") == {"Test Kettle Shop": 100, "Test Malt Shop": 40}
    assert of("2022", "by_country") == {"CZ": 100, "SK": 40}
    assert of("2024", "by_group") == {"Ingredients": 60, "Shipping and fees": 5}
    assert of("2024", "by_supplier") == {"Test Malt Shop": 65}
    # The years together are everything, however it is split.
    for split in ("by_group", "by_supplier", "by_country"):
        per_year = sum(entry["gross"] for year in years.values() for entry in year[split])
        assert per_year == sum(entry["gross"] for entry in summary[split]) == 205
    assert years["2024"]["by_supplier"][0]["supplier_id"] == malt.id


# ---------------------------------------------------------------------------
# litres
# ---------------------------------------------------------------------------

def test_litres_are_those_of_brewed_batches(client, db_session):
    _bought(db_session, _shop(db_session), "2024-01-01", "10.00")
    _batch(db_session, "as planned", "complete", _day("2024-02-01"), size=50)
    _batch(db_session, "packaged", "archived", _day("2024-05-01"), size=50, packaged_volume_l=44)
    _batch(db_session, "in the fermenter", "fermenting", _day("2026-05-01"), size=25,
           fermenter_volume_l=23.5)
    _batch(db_session, "not brewed yet", "planning", _day("2026-06-01"), size=100)
    _batch(db_session, "a date in the future", "complete", _day("2027-06-01"), size=100)

    assert _spending(client)["brewed"] == {
        "by_year": [
            {"year": 2024, "litres": 94.0, "batches": 2},
            {"year": 2026, "litres": 23.5, "batches": 1},
        ],
        "before_first_order": {"litres": 0, "batches": 0},
    }


def test_the_litres_of_a_year_are_the_dashboards(client, db_session):
    _bought(db_session, _shop(db_session), "2026-01-01", "10.00")
    _batch(db_session, "one", "archived", _day("2026-02-01"), size=50, packaged_volume_l=44)
    _batch(db_session, "two", "fermenting", _day("2026-05-01"), size=25, fermenter_volume_l=23.5)
    board = client.get("/dashboard/summary", params={"today": "2026-12-27"}).json()
    [year] = _spending(client)["brewed"]["by_year"]
    assert year["litres"] == board["figures"]["litres_ytd"] == 67.5


def test_a_batch_from_before_the_first_order_counts_apart(client, db_session):
    _bought(db_session, _shop(db_session), "2024-03-01", "10.00")
    _batch(db_session, "old", "archived", _day("2023-02-01"), size=20)
    _batch(db_session, "the day before", "archived", _day("2024-02-29"), size=21)
    _batch(db_session, "the same day", "archived", _day("2024-03-01"), size=22)
    assert _spending(client)["brewed"] == {
        "by_year": [{"year": 2024, "litres": 22.0, "batches": 1}],
        "before_first_order": {"litres": 41.0, "batches": 2},
    }


def test_the_brew_day_is_the_brewers(client, db_session):
    """An imported brew date is local midnight: 1 January is 31 December in UTC."""
    _bought(db_session, _shop(db_session), "2024-03-01", "10.00")
    _batch(db_session, "new year", "archived", datetime(2024, 12, 31, 23, 0, tzinfo=timezone.utc))
    assert _spending(client)["brewed"]["by_year"][0]["year"] == 2024
    assert _spending(client, tz="Europe/Oslo")["brewed"]["by_year"][0]["year"] == 2025


@pytest.mark.parametrize("zone", ["America/Los_Angeles", "UTC", "Pacific/Auckland"])
def test_an_order_with_a_day_and_no_time_is_of_that_day_everywhere(client, db_session, zone):
    # Imported from an invoice of 1 January: no other day in America (#443).
    _bought(db_session, _shop(db_session), "2026-01-01", "54.30").ordered_at = _day("2026-01-01")
    db_session.commit()
    said = _spending(client, tz=zone)
    assert [year["key"] for year in said["by_year"]] == ["2026"]
    assert said["first_ordered_at"].startswith("2026-01-01")


# ---------------------------------------------------------------------------
# bought again
# ---------------------------------------------------------------------------

def _again(client):
    return {thing["name"]: thing for thing in _spending(client)["bought_again"]}


def _prices(thing, basis="gross"):
    return [order[basis] for order in thing["orders"]]


def test_a_thing_on_two_orders_has_its_price_each_time(client, db_session):
    shop = _shop(db_session)
    _bought(db_session, shop, "2022-01-01", "50.00", quantity=25)
    _bought(db_session, shop, "2024-01-01", "12.50", "TEST  Mált", quantity=5000, unit="g")
    _bought(db_session, shop, "2024-01-01", "9.00", "Bought once")

    assert list(_again(client)) == ["TEST  Mált"]
    [thing] = _again(client).values()
    assert thing["per"] == {"quantity": 1, "unit": "kg"}
    assert _prices(thing) == [2.0, 2.5]
    assert _prices(thing, "ex_vat") == [1.6, 2.0]
    assert thing["supplier"] == "Test Malt Shop"
    assert thing["product_id"] is None
    assert [o["order_reference"] for o in thing["orders"]] == ["T-2022-01-01", "T-2024-01-01"]


def test_small_amounts_are_compared_per_100(client, db_session):
    shop = _shop(db_session)
    for day, gross, quantity in (("2022-01-01", "6.00", 200), ("2023-01-01", "2.00", 50)):
        _bought(db_session, shop, day, gross, "Test hops", "hop", quantity=quantity, unit="g")
    thing = _again(client)["Test hops"]
    assert thing["per"] == {"quantity": 100, "unit": "g"}
    assert _prices(thing) == [3.0, 4.0]


def test_twice_on_one_order_is_one_price(client, db_session):
    shop = _shop(db_session)
    _bought(db_session, shop, "2022-01-01", "10.00", "Test cap", "equipment", quantity=1, unit="pcs")
    _bought(db_session, shop, "2022-01-01", "20.00", "Test cap", "equipment", quantity=4, unit="pack")
    assert _again(client) == {}
    _bought(db_session, shop, "2023-01-01", "7.00", "Test cap", "equipment", unit=None)
    assert _prices(_again(client)["Test cap"]) == [6.0, 7.0]


@pytest.mark.parametrize("second", [
    {"name": "Test hose 1.2 m"},                    # another size
    {"unit": "kg"},                                 # weighed, not counted
    {"category": "shipping"},                       # not a thing
    {"status": "cancelled"},                        # not paid
    {"status": "wanted"},                           # not ordered
    {"gross": "0.00"},                              # a gift says nothing of the price
])
def test_what_is_not_the_same_thing_again(client, db_session, second):
    shop = _shop(db_session)
    first = {"name": "Test hose 12 m", "category": "equipment", "unit": "pcs", "gross": "5.00"}
    _bought(db_session, shop, "2022-01-01", **first)
    _bought(db_session, shop, "2023-01-01", **{**first, **second})
    assert _again(client) == {}


def test_the_same_name_in_another_shop_is_not_the_same_thing(client, db_session):
    _bought(db_session, _shop(db_session), "2022-01-01", "5.00")
    _bought(db_session, _shop(db_session, "Test Other Shop"), "2023-01-01", "6.00")
    assert _again(client) == {}


def test_one_product_under_two_names_is_one_thing(client, db_session):
    shop = _shop(db_session)
    product = SupplierProduct(
        supplier_id=shop.id, name="Test lager kit", product_url="https://malt.example/kit",
        category="kit", price=30, currency="EUR",
    )
    db_session.add(product)
    db_session.commit()
    kit = {"category": "misc", "unit": "pack"}
    # The first line has the name of the second, and no link of its own.
    _bought(db_session, shop, "2021-01-01", "20.00", "Lager kit", **kit)
    _bought(db_session, shop, "2022-01-01", "24.00", "Lager kit", product_id=product.id, **kit)
    _bought(db_session, shop, "2023-01-01", "30.00", "Kit: lager, new", product_id=product.id, **kit)
    [thing] = _again(client).values()
    assert thing["name"] == "Kit: lager, new"
    assert thing["product_id"] == product.id
    assert _prices(thing) == [20.0, 24.0, 30.0]


def test_what_is_bought_most_often_comes_first(client, db_session):
    shop = _shop(db_session)
    for name, days in {
        "Twice, long ago": ("2021-01-01", "2021-02-01"),
        "Three times": ("2021-01-01", "2021-02-01", "2021-03-01"),
        "Twice, lately": ("2021-01-01", "2025-02-01"),
    }.items():
        for day in days:
            _bought(db_session, shop, day, "5.00", name)
    assert list(_again(client)) == ["Three times", "Twice, lately", "Twice, long ago"]


def test_nothing_bought_is_an_empty_summary(client, db_session):
    _batch(db_session, "brewed", "complete", _day("2024-02-01"), size=50)
    summary = _spending(client)
    assert summary["by_year"] == [] and summary["bought_again"] == []
    assert summary["brewed"]["by_year"] == [{"year": 2024, "litres": 50.0, "batches": 1}]


# ---------------------------------------------------------------------------
# the year is the brewer's (#383)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("moment, tz, year, utc_year", [
    ("2025-12-31T23:30:00+00:00", "Europe/Oslo", "2026", "2025"),  # 1 January 00:30 there
    ("2026-01-01T02:00:00+00:00", "America/New_York", "2025", "2026"),  # 31 December 21:00 there
])
def test_an_order_around_new_year_counts_in_the_brewers_year(client, db_session, moment, tz, year, utc_year):
    row = _bought(db_session, _shop(db_session), "2026-01-01", "40.00")
    row.ordered_at = datetime.fromisoformat(moment)
    db_session.commit()
    assert [y["key"] for y in _spending(client, tz=tz)["by_year"]] == [year]
    assert _spending(client, tz=tz)["first_ordered_at"][:4] == year
    assert [y["key"] for y in _spending(client)["by_year"]] == [utc_year]


def test_a_batch_brewed_on_the_day_of_the_first_order_counts(client, db_session):
    # Ordered on 1 March at 20:00 in New York, which is 2 March in Greenwich.
    row = _bought(db_session, _shop(db_session), "2026-03-02", "40.00")
    row.ordered_at = datetime.fromisoformat("2026-03-02T01:00:00+00:00")
    _batch(db_session, "first", "complete", datetime.fromisoformat("2026-03-01T15:00:00+00:00"), size=20)
    db_session.commit()
    brewed = _spending(client, tz="America/New_York")["brewed"]
    assert brewed["before_first_order"]["batches"] == 0
    assert [(y["year"], y["litres"]) for y in brewed["by_year"]] == [(2026, 20)]
