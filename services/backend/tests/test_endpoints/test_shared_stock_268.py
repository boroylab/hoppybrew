"""Two ingredients that are the same stock share it (#268).

100 g of a hop on the shelf and two additions of 60 g: each line was compared
with the whole bag, so both were in stock and the missing 20 g turned up on
brew day. A yeast's grams were compared with a number of packs.
"""

from decimal import Decimal

import pytest

from Database.Models import RecipeFermentable, RecipeHop, RecipeMisc, Recipes, RecipeYeast
from Database.Models.stock_ledger import StockItem, StockTransaction
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct


@pytest.fixture
def recipe(db_session):
    row = Recipes(name="Test ale", batch_size=20)
    db_session.add(row)
    db_session.commit()
    return row


@pytest.fixture
def stock(db_session):
    def add(name, category, held, unit, **more):
        item = StockItem(name=name, category=category, default_unit=unit, is_active=True, **more)
        db_session.add(item)
        db_session.flush()
        db_session.add(StockTransaction(
            stock_item_id=item.id, transaction_type="purchase", quantity=held, unit=unit,
        ))
        db_session.commit()
        return item

    return add


@pytest.fixture
def check(client, db_session, recipe):
    def answer(*rows):
        for row in rows:
            row.recipe_id = recipe.id
            db_session.add(row)
        db_session.commit()
        lines = client.get(f"/batches/check-inventory-availability/{recipe.id}")
        assert lines.status_code == 200, lines.text
        return lines.json()

    return answer


def test_the_second_addition_is_short_of_what_the_first_took(check, stock):
    stock("Citra", "hop", 100, "g")
    first, second, other = check(
        RecipeHop(name="Citra", amount=60, use="Boil"),
        RecipeHop(name="citra", amount=60, use="Dry Hop"),
        RecipeHop(name="Saaz", amount=10),
    )
    assert (first["available_quantity"], first["is_available"]) == (100, True)
    assert (second["available_quantity"], second["is_available"]) == (40, False)
    assert second["warning_level"] == "out_of_stock"
    assert (other["available_quantity"], other["is_available"]) == (0, False)


def test_a_bag_counted_in_another_unit_is_shared_too(check, stock):
    stock("Pale malt", "fermentable", 5000, "g")
    lines = check(*(RecipeFermentable(name="Pale malt", amount=3) for _ in range(3)))
    assert [line["available_quantity"] for line in lines] == [5, 2, 0]


def test_two_bags_with_one_name_are_used_up_together(check, stock):
    stock("Citra", "hop", 50, "g")
    stock("Citra", "hop", 0.05, "kg")
    first, second = check(RecipeHop(name="Citra", amount=60), RecipeHop(name="Citra", amount=40))
    assert first["is_available"] and second["is_available"]
    assert second["available_quantity"] == 40


def test_stock_below_zero_stays_what_it_is(check, stock):
    stock("Citra", "hop", -30, "g")
    first, second = check(RecipeHop(name="Citra", amount=10), RecipeHop(name="Citra", amount=10))
    assert (first["available_quantity"], second["available_quantity"]) == (-30, -30)


def test_what_one_bag_is_below_zero_is_missing_once(check, stock):
    """70 g in all: the first line is 10 g short, and there is nothing for the second, not -10 g."""
    stock("Citra", "hop", -30, "g")
    stock("Citra", "hop", 100, "g")
    first, second = check(RecipeHop(name="Citra", amount=80), RecipeHop(name="Citra", amount=40))
    assert (first["available_quantity"], second["available_quantity"]) == (70, 0)


def test_grams_and_packs_are_not_added_up(check, stock):
    """100 g and 2 packs were "102 g", and enough for 500 g."""
    stock("Citra", "hop", 100, "g")
    stock("Citra", "hop", 2, "pkg")
    first, second = check(RecipeHop(name="Citra", amount=60), RecipeHop(name="Citra", amount=60))
    assert (first["available_quantity"], first["available_unit"], first["is_available"]) == (100, None, True)
    assert (second["available_quantity"], second["available_unit"], second["is_available"]) == (40, None, False)


def test_grams_of_yeast_are_not_missing_while_there_are_packs(check, stock):
    stock("Test ale yeast", "yeast", 2, "pkg")
    line, = check(RecipeYeast(name="Test ale yeast", amount=11.5, amount_is_weight=True))
    assert line["is_available"] and line["warning_level"] is None
    assert (line["available_quantity"], line["available_unit"]) == (2, "pkg")
    assert (line["required_quantity"], line["unit"]) == (11.5, "g")


def test_no_pack_left_is_missing(check, stock):
    stock("Test ale yeast", "yeast", 0, "pkg")
    line, = check(RecipeYeast(name="Test ale yeast", amount=11.5, amount_is_weight=True))
    assert not line["is_available"]


def test_packs_of_yeast_are_counted_as_packs(check, stock):
    stock("Test ale yeast", "yeast", 1, "pkg")
    line, = check(RecipeYeast(name="Test ale yeast", amount=2, amount_is_weight=False))
    assert (line["unit"], line["available_quantity"], line["is_available"]) == ("pkg", 1, False)


def test_a_pack_of_known_weight_is_compared_in_grams(check, stock, db_session):
    shop = ScrapingSupplier(name="Test Shop", website_url="https://shop.example", country_code="SK")
    db_session.add(shop)
    db_session.flush()
    product = SupplierProduct(
        supplier_id=shop.id, product_url="https://shop.example/yeast", name="Test ale yeast",
        category="yeast", package_size="11.5g", package_unit="g", package_size_value=Decimal("11.5"),
    )
    db_session.add(product)
    db_session.flush()
    stock("Test ale yeast", "yeast", 2, "pkg", product_id=product.id)
    line, = check(RecipeYeast(name="Test ale yeast", amount=30, amount_is_weight=True))
    assert (line["available_quantity"], line["available_unit"]) == (23, None)
    assert not line["is_available"]


def test_a_liquid_addition_is_compared_in_its_own_unit(check, stock):
    stock("Lactic acid", "misc", 0.1, "L")
    line, = check(RecipeMisc(name="Lactic acid", amount=4, display_amount="4 ml"))
    assert (line["unit"], line["available_quantity"], line["is_available"]) == ("ml", 100, True)


def test_tablets_of_a_recipe_are_the_pieces_of_the_stock(check, stock):
    """1 tablet for 3 "items" was enough, because nobody compared them (#378)."""
    stock("Finings", "misc", 1, "pcs")
    line, = check(RecipeMisc(name="Finings", amount=3, display_amount="3 items"))
    assert (line["available_quantity"], line["available_unit"]) == (1, None)
    assert (line["is_available"], line["warning_level"]) == (False, "out_of_stock")


def test_two_additions_of_a_tablet_are_added_up(check, stock):
    stock("Finings", "misc", 3, "pcs")
    first, second = check(
        RecipeMisc(name="Finings", amount=2, display_amount="2 items"),
        RecipeMisc(name="Finings", amount=2, display_amount="2 items"),
    )
    assert (first["is_available"], second["available_quantity"], second["is_available"]) == (True, 1, False)


def test_a_bigger_batch_needs_more_of_all_but_the_yeast(client, db_session, recipe, check, stock):
    """5.5 kg for 20 L are 11 kg for 40 L, and 6 kg are not enough (#354)."""
    stock("Pale malt", "fermentable", 6, "kg")
    rows = check(
        RecipeFermentable(name="Pale malt", amount=5.5),
        RecipeYeast(name="Ale yeast", amount=11.5, amount_is_weight=True, form="Dry"),
    )
    assert [(row["required_quantity"], row["warning_level"]) for row in rows] == [
        (5.5, "low_stock"), (11.5, "out_of_stock"),
    ]
    url = f"/batches/check-inventory-availability/{recipe.id}?batch_size="
    malt, yeast = client.get(url + "40").json()
    assert (malt["required_quantity"], malt["available_quantity"], malt["is_available"]) == (11, 6, False)
    assert yeast["required_quantity"] == 11.5
    # Nothing typed is the recipe's own size, as for the batch.
    assert client.get(url + "0").json() == rows


def test_an_amount_counted_in_another_unit_is_enough_for_itself(client, check, stock):
    """50 g on the scale, of a hop counted in ounces: they were 49.999997 g, and not enough."""
    item = stock("Citra", "hop", 1, "oz")
    answer = client.post("/inventory/transactions/adjust", json={
        "stock_item_id": item.id, "new_quantity": 50, "unit": "g", "reason": "count"})
    assert answer.status_code == 200, answer.text
    line, = check(RecipeHop(name="Citra", amount=50))
    assert (line["available_quantity"], line["is_available"]) == (50, True)


def test_an_ingredient_without_a_name_does_not_stop_the_check(check, stock):
    """An imported recipe can have one; the whole check failed on it."""
    stock("Citra", "hop", 100, "g")
    rows = check(RecipeHop(name=None, amount=10), RecipeHop(name="Citra", amount=50))
    assert {(row["name"], row["is_available"]) for row in rows} == {(None, False), ("Citra", True)}
