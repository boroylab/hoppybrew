"""Make it mine through the API: the plan of a recipe, and saving a version."""

import json
import math
from datetime import date, datetime
from types import SimpleNamespace

import pytest

import Database.Models as models
from api import ai_tools
from Database.Models.stock_ledger import StockItem, StockTransaction, WantedItem
from Database.Models.Suppliers import ScrapingSupplier, SupplierProduct
from modules.make_it_mine import equivalents, offers, service
from Services import currency_service


@pytest.fixture(autouse=True)
def no_exchange_rates_from_outside(monkeypatch):
    service = currency_service.CurrencyService()
    monkeypatch.setattr(service, "_fetch_ecb_rate", lambda currency: None)
    monkeypatch.setattr(currency_service, "_currency_service", service)


def _product(shop, name, sub, price, **more):
    return SupplierProduct(
        supplier_id=shop.id,
        name=name,
        product_url=f"https://shop.example/{shop.id}/{abs(hash(name))}",
        price=price,
        currency=shop.currency,
        taxonomy_category=more.pop("taxonomy_category", "ingredients"),
        taxonomy_subcategory=sub,
        **more,
    )


@pytest.fixture
def world(db_session):
    near = ScrapingSupplier(
        name="Near Shop", website_url="https://near.example", country_code="SK", currency="EUR",
        delivery={"tiers": [{"up_to_kg": 5, "price": 3.95}, {"up_to_kg": 10, "price": 4.3}],
                  "malt_max_kg": 8},
    )
    far = ScrapingSupplier(
        name="Far Shop", website_url="https://far.example", country_code="HU", currency="HUF",
    )
    shut = ScrapingSupplier(
        name="Closed Shop", website_url="https://shut.example", country_code="CZ", currency="EUR",
        is_active=False,
    )
    db_session.add_all([near, far, shut])
    db_session.flush()
    kilo = {"package_size": "1kg", "package_unit": "kg", "package_size_value": 1000}
    db_session.add_all([
        _product(near, "Slad Plzeňský", "malts", 1.25, **kilo),
        _product(near, "Slad karamelový 300", "malts", 1.9, **kilo),
        _product(near, "Kandizovaný cukor hnedý 500 g", "sugars-extracts", 4.4),
        _product(near, "Žatecký červeňák 2019, 100 g", "hops", 2.3, alpha_acid=3.2),
        _product(near, "Beerkit Pilsner Malt 1.7 kg", "malts", 19.9),
        _product(near, "Pilsner glass", "glassware", 5, taxonomy_category="dispensing"),
        _product(far, "Pilseni maláta, világos (EBC: 3-4)", "malts", 1000),
        _product(far, "LalBrew® Abbaye apátsági sörélesztő, 11 g", "yeast", 1790),
        _product(shut, "Pilsner malt 1 kg", "malts", 0.1),
    ])
    recipe = models.Recipes(
        name="Abbey Dubbel", is_batch=False, batch_size=20.0, boil_size=25.0, efficiency=75.0,
        og=1.063, fg=1.012, est_og=1.063, ibu=25, taste_notes="Theirs", brewer="Somebody",
        shared_source={"name": "Abbey Dubbel", "author": "Somebody", "licence": "CC-BY-4.0"},
        fermentables=[
            models.RecipeFermentable(name="Pilsner Malt", type="Grain", amount=5.0, color=1.8, yield_=81),
            models.RecipeFermentable(name="Candi Syrup, D-90", type="Sugar", amount=0.45, color=90, yield_=78),
        ],
        hops=[
            models.RecipeHop(name="Saaz", amount=30.0, alpha=3.5, use="Boil", form="Pellet", time=60),
            models.RecipeHop(name="Saaz", amount=20.0, alpha=3.5, use="Boil", form="Pellet", time=10),
        ],
        yeasts=[models.RecipeYeast(name="Belgian High Gravity", laboratory="Wyeast", product_id="3787",
                                   form="Liquid", amount=1, attenuation=76)],
        miscs=[models.RecipeMisc(name="Grandmother's secret", type="Spice", use="Boil", amount=3)],
    )
    shelf = StockItem(name="Pilsner Malt", category="fermentable", default_unit="g")
    db_session.add_all([recipe, shelf, StockItem(name="Saaz", category="hop", default_unit="g")])
    db_session.flush()
    db_session.add(StockTransaction(
        stock_item_id=shelf.id, transaction_type="purchase", quantity=8800, unit="g",
    ))
    db_session.commit()
    return SimpleNamespace(recipe=recipe.id, near=near.id, far=far.id, shut=shut.id, shelf=shelf.id)


def _plan(client, world):
    response = client.get(f"/recipes/{world.recipe}/make-it-mine")
    assert response.status_code == 200, response.text
    return response.json()


def test_every_line_of_the_recipe_is_in_one_need(client, world):
    plan = _plan(client, world)
    needs = {need["id"]: need for need in plan["needs"]}
    assert list(needs) == [
        "fermentable:pilsner", "fermentable:candi-syrup-dark", "hop:saaz", "yeast:westmalle",
        "misc:~grandmother s secret",
    ]
    # Two additions of one hop come out of one bag.
    assert len(needs["hop:saaz"]["lines"]) == 2
    rows = [row["id"] for part in ("fermentables", "hops", "yeasts", "miscs") for row in plan["recipe"][part]]
    assert sum(len(need["lines"]) for need in plan["needs"]) == len(rows)
    # Every option leads to a group that is in the answer.
    for need in plan["needs"]:
        assert need["options"][0]["fit"] == "same"
        for option in need["options"]:
            assert {part["group"] for part in option["parts"]} <= set(plan["groups"])


def test_offers_are_ingredients_of_open_shops_in_euros(client, world):
    groups = _plan(client, world)["groups"]
    pilsner = groups["fermentable:pilsner"]["offers"]
    assert [(o["shop_id"], o["pack"], o["price"]) for o in pilsner] == [
        (world.near, 1.0, 1.25), (world.far, 1.0, 2.6),
    ]
    # No size anywhere: sold by the kilogram.
    assert [o["loose"] for o in pilsner] == [False, True]
    candi = groups["fermentable:candi-dark"]["offers"]
    assert [(o["pack"], o["price"]) for o in candi] == [(0.5, 4.4)]
    saaz = groups["hop:saaz"]["offers"][0]
    assert (saaz["pack"], saaz["alpha"], saaz["old"]) == (100.0, 3.2, True)


def test_a_price_in_a_currency_without_a_rate_is_not_taken_for_euros(client, world, db_session):
    far = db_session.get(ScrapingSupplier, world.far)
    far.currency = "XYZ"
    far.delivery = {"tiers": [{"up_to_kg": 5, "price": 40}], "free_from": 300}
    db_session.query(SupplierProduct).filter_by(supplier_id=far.id).update({"currency": "XYZ"})
    db_session.commit()
    plan = _plan(client, world)
    offers = plan["groups"]["fermentable:pilsner"]["offers"]
    assert [(o["shop_id"], o["price"]) for o in offers] == [(world.near, 1.25), (world.far, None)]
    assert {shop["id"]: shop["delivery"] for shop in plan["shops"]}[world.far] is None


@pytest.mark.parametrize(("name", "kilos"), [
    ("Pilsner malt 5 lb", 2.268), ("Pilsner malt 10 lbs", 4.5359), ("Pilsner malt 50 dkg", 0.5),
    ("Pilsner malt 2 x 5 kg", 10.0), ("Pilsner malt 25 kg", 25.0),
])
def test_a_size_in_the_name_is_the_pack(client, world, db_session, name, kilos):
    db_session.add(_product(db_session.get(ScrapingSupplier, world.near), name, "malts", 9))
    db_session.commit()
    offers = _plan(client, world)["groups"]["fermentable:pilsner"]["offers"]
    assert [(o["pack"], o["loose"]) for o in offers if o["name"] == name] == [(kilos, False)]


@pytest.mark.parametrize(("name", "sub", "group", "pack"), [
    ("Light dry malt extract 500 g (for 5 l)", "sugars-extracts", "fermentable:extract-dry", 0.5),
    ("Light dry malt extract na 5 l, 500 g", "sugars-extracts", "fermentable:extract-dry", 0.5),
    ("US-05 11.5 g (for 20 l)", "yeast", "yeast:chico", 11.5),
    ("US-05 pre 20 l, 11,5 g", "yeast", "yeast:chico", 11.5),
    ("US-05 11.5 g, 20 l batch", "yeast", "yeast:chico", 11.5),
    ("US-05 für 20-25 l", "yeast", "yeast:chico", 11.5),
    ("US-05 20 l-hez 11,5 g", "yeast", "yeast:chico", 11.5),
    ("Pilsner malt 5 kg for 23 l", "malts", "fermentable:pilsner", 5.0),
    # Which one, nobody knows: it is not sold by the kilogram either.
    ("Pilsner malt 1 kg / 25 kg", "malts", "fermentable:pilsner", None),
    ("Pilsner malt for 23 l", "malts", "fermentable:pilsner", None),
    # A syrup's litres are its size: 1.4 l of it weighs 1.89 kg.
    ("Liquid malt extract 1.4 l", "sugars-extracts", "fermentable:extract-liquid", 1.89),
])
def test_the_litres_it_is_for_are_not_the_pack(client, world, db_session, name, sub, group, pack):
    recipe = db_session.get(models.Recipes, world.recipe)
    recipe.fermentables.append(models.RecipeFermentable(name="Dry malt extract", type="Dry Extract", amount=6))
    recipe.yeasts = [models.RecipeYeast(name="US-05", form="Dry", amount=23, amount_is_weight=True)]
    db_session.add(_product(db_session.get(ScrapingSupplier, world.near), name, sub, 6))
    db_session.commit()
    offers = _plan(client, world)["groups"][group]["offers"]
    assert [(o["pack"], o["loose"]) for o in offers if o["name"] == name] == [(pack, False)]


def test_a_swap_can_be_two_ingredients(client, world):
    plan = _plan(client, world)
    syrup = next(need for need in plan["needs"] if need["id"] == "fermentable:candi-syrup-dark")
    options = {option["id"]: option for option in syrup["options"]}
    both = options["candi-dark+special-b"]
    assert [part["group"] for part in both["parts"]] == ["fermentable:candi-dark", "fermentable:special-b"]
    assert both["fit"] == "close" and both["note"]
    assert plan["groups"]["fermentable:special-b"]["offers"][0]["name"] == "Slad karamelový 300"


def test_the_shelf_is_shown_in_the_units_of_the_recipe(client, world):
    groups = _plan(client, world)["groups"]
    assert groups["fermentable:pilsner"]["stock"] == [
        {"stock_item_id": world.shelf, "name": "Pilsner Malt", "amount": 8.8, "unit": "kg",
         "best_before": None}
    ]
    assert groups["hop:saaz"]["stock"] == []  # an item with nothing left


def test_shops_come_with_their_delivery(client, world):
    shops = {shop["id"]: shop for shop in _plan(client, world)["shops"]}
    assert set(shops) == {world.near, world.far}
    assert shops[world.near]["delivery"] == {
        "tiers": [{"up_to_kg": 5, "price": 3.95}, {"up_to_kg": 10, "price": 4.3}],
        "free_from": None, "malt_max_kg": 8,
    }
    assert shops[world.far]["delivery"] is None


def test_a_brewed_copy_a_cider_and_a_recipe_without_a_size_are_refused(client, world, db_session):
    recipe = db_session.get(models.Recipes, world.recipe)
    recipe.is_batch = True
    db_session.commit()
    assert client.get(f"/recipes/{world.recipe}/make-it-mine").status_code == 409
    recipe.is_batch, recipe.beverage_type = False, "cider"
    db_session.commit()
    assert client.get(f"/recipes/{world.recipe}/make-it-mine").status_code == 409
    recipe.beverage_type, recipe.batch_size = "beer", None
    db_session.commit()
    assert client.get(f"/recipes/{world.recipe}/make-it-mine").status_code == 400
    assert client.get("/recipes/999999/make-it-mine").status_code == 404


def _body(world, **changes):
    return {
        "name": "My Dubbel",
        "batch_size": 25,
        "boil_size": 31.25,
        "fermentables": [
            {"name": "Pilsner Malt", "type": "Grain", "amount": 6.25, "color": 1.8, "yield_": 81,
             "stock_item_id": world.shelf},
            {"name": "Candi sugar, brown", "type": "Sugar", "amount": 0.42, "color": 60, "yield_": 98},
        ],
        "hops": [{"name": "Saaz", "amount": 62.5, "alpha": 3.2, "use": "Boil", "form": "Pellet", "time": 60}],
        "yeasts": [{"name": "LalBrew Abbaye", "form": "Dry", "amount": 2, "attenuation": 80}],
        "miscs": [],
        "shopping": [
            {"name": "Pilsner malt", "category": "fermentable", "quantity": 7, "unit": "pkg",
             "supplier_id": world.near, "estimated_cost": 8.75},
            {"name": "Delivery from Near Shop", "category": "shipping", "quantity": 1,
             "supplier_id": world.near, "estimated_cost": 4.3},
        ],
        **changes,
    }


def test_saving_makes_a_recipe_of_your_own(client, world, db_session):
    response = client.post(f"/recipes/{world.recipe}/make-it-mine", json=_body(world))
    assert response.status_code == 201, response.text
    saved = response.json()
    mine = saved["recipe"]
    assert saved["shopping_rows"] == 2
    assert (mine["name"], mine["batch_size"], mine["boil_size"]) == ("My Dubbel", 25, 31.25)
    assert mine["made_from"] == {"id": world.recipe, "name": "Abbey Dubbel"}
    # Figures of the new amounts, none of the original's.
    assert mine["og"] is None and mine["fg"] is None and mine["taste_notes"] is None
    assert 1.05 < mine["est_og"] < 1.08 and mine["ibu"] and mine["est_color"]
    # The licence asks for the credit, also on a changed copy.
    assert mine["shared_source"]["author"] == "Somebody"
    rows = db_session.query(WantedItem).filter_by(recipe_id=mine["id"]).order_by(WantedItem.id).all()
    assert [(row.custom_name, row.category, row.status, float(row.estimated_cost)) for row in rows] == [
        ("Pilsner malt", "fermentable", "wanted", 8.75),
        ("Delivery from Near Shop", "shipping", "wanted", 4.3),
    ]
    assert rows[0].reason == "For My Dubbel" and rows[0].ordered_from_supplier_id == world.near
    # The shopping list can show them, and the original is as it was.
    assert client.get("/inventory/wanted").status_code == 200
    original = client.get(f"/recipes/{world.recipe}").json()
    assert (original["og"], original["batch_size"], original["made_from"]) == (1.063, 20, None)


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({"name": "Abbey Dubbel"}, 400),
        ({"name": "  "}, 422),
        ({"batch_size": 0}, 422),
        ({"made_from_recipe_id": 1}, 422),
        ({"shopping": [{"name": "Malt", "category": "fermentable", "quantity": 1, "supplier_id": 9999}]}, 409),
        ({"shopping": [{"name": "Malt", "category": "fermentable", "quantity": 1, "product_id": 9999}]}, 409),
        ({"shopping": [{"name": "Malt", "category": "discount", "quantity": 1}]}, 422),
    ],
)
def test_a_refused_save_leaves_nothing_behind(client, world, db_session, changes, status):
    before = db_session.query(models.Recipes).count()
    response = client.post(f"/recipes/{world.recipe}/make-it-mine", json=_body(world, **changes))
    assert response.status_code == status, response.text
    assert db_session.query(models.Recipes).count() == before
    assert db_session.query(WantedItem).count() == 0


def test_the_figures_shown_are_the_figures_saved(client, world, db_session):
    body = _body(world)
    draft = {key: body[key] for key in ("batch_size", "fermentables", "hops", "yeasts", "miscs")}
    before = db_session.query(models.Recipes).count()
    response = client.post(f"/recipes/{world.recipe}/make-it-mine/figures", json=draft)
    assert response.status_code == 200, response.text
    figures = response.json()
    assert db_session.query(models.Recipes).count() == before
    # The original from its ingredients, not the 1.063 and 25 IBU it came with.
    assert figures["original"]["og"] not in (None, 1.063) and figures["original"]["ibu"] != 25

    mine = client.post(f"/recipes/{world.recipe}/make-it-mine", json=body).json()["recipe"]
    yours = figures["yours"]
    assert (yours["og"], yours["fg"], yours["abv"]) == (mine["est_og"], mine["est_fg"], mine["est_abv"])
    assert yours["ibu"] == pytest.approx(mine["ibu"], abs=0.01)
    assert yours["srm"] == pytest.approx(mine["est_color"], abs=0.01)


def test_a_syrup_without_a_yield_still_counts(client, world, db_session):
    body = _body(world)
    draft = {key: body[key] for key in ("batch_size", "fermentables", "hops", "yeasts", "miscs")}
    url = f"/recipes/{world.recipe}/make-it-mine/figures"
    known = client.post(url, json=draft).json()["original"]["og"]
    syrup = db_session.query(models.RecipeFermentable).filter_by(name="Candi Syrup, D-90").one()
    syrup.yield_ = None
    db_session.commit()
    assert client.post(url, json=draft).json()["original"]["og"] == known


def test_the_recipe_page_estimates_what_make_it_mine_does(client, world, db_session):
    """#254: one estimate. A syrup without a yield left the recipe page without an OG."""
    body = _body(world)
    draft = {key: body[key] for key in ("batch_size", "fermentables", "hops", "yeasts", "miscs")}
    recipe = db_session.get(models.Recipes, world.recipe)
    recipe.og = recipe.fg = recipe.abv = None
    db_session.query(models.RecipeFermentable).filter_by(name="Candi Syrup, D-90").one().yield_ = None
    malt = db_session.query(models.RecipeFermentable).filter_by(name="Pilsner Malt").one()
    db_session.commit()
    changed = client.put(
        f"/recipes/{world.recipe}/ingredients/fermentables/{malt.id}",
        json={"name": "Pilsner Malt", "type": "Grain", "amount": 5.5, "color": 1.8, "yield_": 81},
    )
    assert changed.status_code == 200, changed.text
    page = client.get(f"/recipes/{world.recipe}").json()
    was = client.post(f"/recipes/{world.recipe}/make-it-mine/figures", json=draft).json()["original"]
    assert was["og"] is not None
    assert (page["est_og"], page["est_fg"], page["est_abv"]) == (was["og"], was["fg"], was["abv"])
    assert page["ibu"] == pytest.approx(was["ibu"])
    assert page["est_color"] == pytest.approx(was["srm"])


def test_the_yeast_is_the_calculators(client, world, db_session):
    """A litre at the recipe's gravity, as the calculator answers it (#261)."""
    plan = _plan(client, world)
    for kind, rate in (("ale", 0.75), ("lager", 1.5)):
        asked = {"og": 1.063, "volume_l": 20, "yeast_age_months": 0, "pitch_rate": rate, "yeast_form": "dry"}
        answer = client.post("/calculators/yeast-starter", json=asked).json()
        assert plan["dry_yeast_g_per_l"][kind] * 20 == pytest.approx(answer["dry_yeast_g"])
        liquid = client.post("/calculators/yeast-starter", json={**asked, "yeast_form": "liquid"}).json()
        assert math.ceil(plan["liquid_yeast_packs_per_l"][kind] * 20) == liquid["packages"]
    assert plan["yeast_og"] == 1.063
    db_session.query(models.RecipeFermentable).delete()
    recipe = db_session.get(models.Recipes, world.recipe)
    recipe.og = recipe.est_og = None
    db_session.commit()
    unknown = _plan(client, world)
    assert [unknown[key] for key in ("dry_yeast_g_per_l", "liquid_yeast_packs_per_l", "yeast_og")] == [None] * 3


def test_what_a_supermarket_sells_is_marked(client, world):
    groups = _plan(client, world)["groups"]
    assert groups["fermentable:sugar-white"]["grocery"] is True
    assert groups["fermentable:pilsner"]["grocery"] is False


def test_deleting_the_original_keeps_the_version(client, world):
    mine = client.post(f"/recipes/{world.recipe}/make-it-mine", json=_body(world)).json()["recipe"]
    assert client.delete(f"/recipes/{world.recipe}").status_code == 204
    kept = client.get(f"/recipes/{mine['id']}")
    assert kept.status_code == 200 and kept.json()["made_from"] is None


def test_a_copy_of_a_version_is_not_made_from_anything(client, world):
    mine = client.post(f"/recipes/{world.recipe}/make-it-mine", json=_body(world)).json()["recipe"]
    copy = client.post(f"/recipes/{mine['id']}/clone")
    assert copy.status_code == 201 and copy.json()["made_from"] is None


def test_a_shop_takes_delivery_prices_and_sorts_them(client, world):
    terms = {"tiers": [{"price": 18}, {"up_to_kg": 30, "price": 9}, {"up_to_kg": 10, "price": 5.5}],
             "free_from": 120}
    response = client.put(f"/suppliers/{world.far}", json={"delivery": terms})
    assert response.status_code == 200, response.text
    assert [tier["up_to_kg"] for tier in response.json()["delivery"]["tiers"]] == [10, 30, None]
    twice = {"tiers": [{"up_to_kg": 5, "price": 1}, {"up_to_kg": 5, "price": 2}]}
    assert client.put(f"/suppliers/{world.far}", json={"delivery": twice}).status_code == 422
    assert client.put(f"/suppliers/{world.far}", json={"delivery": {"tiers": []}}).status_code == 422
    assert client.put(f"/suppliers/{world.far}", json={"delivery": None}).json()["delivery"] is None


def test_a_shop_says_where_it_delivers(client, world, db_session):
    def put(countries):
        return client.put(f"/suppliers/{world.far}", json={"delivers_to": countries})

    assert client.get(f"/suppliers/{world.far}").json()["delivers_to"] is None
    assert put(["hu", " SK", "HU"]).json()["delivers_to"] == ["HU", "SK"]
    shops = {shop["id"]: shop for shop in _plan(client, world)["shops"]}
    assert shops[world.far]["delivers_to"] == ["HU", "SK"]
    assert shops[world.near]["delivers_to"] is None
    # Nowhere is an answer too: a shop that is only a counter.
    assert put([]).json()["delivers_to"] == []
    for wrong in (["Slovakia"], ["S1"], "SK", [None]):
        assert put(wrong).status_code == 422
    assert put(None).json()["delivers_to"] is None
    db_session.get(ScrapingSupplier, world.far).delivers_to = {"SK": True}
    db_session.commit()
    assert client.get(f"/suppliers/{world.far}").json()["delivers_to"] is None


def test_unreadable_delivery_prices_read_as_none(client, world, db_session):
    db_session.get(ScrapingSupplier, world.near).delivery = {"tiers": "by hand"}
    db_session.commit()
    assert client.get(f"/suppliers/{world.near}").json()["delivery"] is None
    assert {s["delivery"] is None for s in _plan(client, world)["shops"]} == {True}


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("US-05 BBE 03.2028", date(2028, 3, 31)),
        ("M47 10g BBE122025", date(2025, 12, 31)),
        ("BE-256 11.5g BBE06.24", date(2024, 6, 30)),
        ("SafLager S-189 11,5g 10.2025", date(2025, 10, 31)),
        ("BBE 13.2024", None),
        ("LalBrew Abbaye, 11 g", None),
    ],
)
def test_the_best_before_month_in_a_name(name, expected):
    assert offers.best_before_in(name) == expected


def test_the_ai_hears_what_is_for_sale_but_not_where_or_for_how_much(db_session, world):
    context = ai_tools.Context(user_id=None, chat_id=1)
    text, failed = ai_tools.run(db_session, context, "what_can_be_bought", {"recipe_id": world.recipe})
    assert not failed, text
    for secret in ("Shop", "shop.example", "EUR", "price", "1.25"):
        assert secret not in text, secret
    rows = {row["name"]: row for row in json.loads(text)["ingredients"]}
    pilsner = rows["Pilsner Malt"]
    assert pilsner["for_sale"] is True
    assert pilsner["in_stock"] == [{"name": "Pilsner Malt", "amount": 8.8, "unit": "kg"}]
    syrup = rows["Candi Syrup, D-90"]
    assert syrup["for_sale"] is False
    assert any(option["for_sale"] for option in syrup["replacements"])
    assert {option["how_near"] for option in syrup["replacements"]} <= {"close", "makeshift"}
    assert rows["Grandmother's secret"] == {
        "name": "Grandmother's secret", "kind": "misc", "known_to_the_app": False, "for_sale": False,
    }


def test_the_ai_is_told_why_a_recipe_cannot_be_converted(db_session, world):
    context = ai_tools.Context(user_id=None, chat_id=1)
    text, failed = ai_tools.run(db_session, context, "what_can_be_bought", {"recipe_id": 999999})
    assert failed and "error in the app" not in text


@pytest.mark.parametrize("kind", ["fermentable", "hop", "yeast", "misc"])
def test_every_group_of_the_table_can_be_shown(kind):
    """Some makers state no attenuation, temperature or alpha acid for a product."""
    entries = equivalents.table()[f"{kind}s"]
    assert entries
    for entry in entries:
        service._describe(kind, entry["key"], entry["name"])
        service._options(kind, entry["key"])


def test_a_plan_with_a_yeast_whose_attenuation_nobody_states(client, db_session):
    recipe = models.Recipes(
        name="Clean Ale", is_batch=False, batch_size=20.0, boil_size=25.0, efficiency=75.0,
        fermentables=[models.RecipeFermentable(name="Pale Malt", type="Grain", amount=5.0, color=3, yield_=80)],
        yeasts=[models.RecipeYeast(name="LalBrew London", amount=11, attenuation=70)],
    )
    db_session.add(recipe)
    db_session.commit()
    answer = client.get(f"/recipes/{recipe.id}/make-it-mine")
    assert answer.status_code == 200, answer.text
    group = {g["key"]: g for g in answer.json()["groups"].values()}["lalbrew-london"]
    assert group["attenuation"] is None and group["temp_low"] is None


def test_what_was_bought_for_a_version_is_in_stock_for_its_batch(client, world, db_session):
    """The shop's name is not the recipe's, and the delivery still counts."""
    malt = db_session.query(SupplierProduct).filter_by(name="Slad Plzeňský").one()
    hop = db_session.query(SupplierProduct).filter(SupplierProduct.name.like("Žatecký%")).one()
    body = _body(world, shopping=[
        {"name": malt.name, "category": "fermentable", "quantity": 7, "unit": "pkg", "product_id": malt.id,
         "supplier_id": world.near},
        {"name": hop.name, "category": "hop", "quantity": 1, "unit": "pkg", "product_id": hop.id,
         "supplier_id": world.near},
    ])
    # The malt of the body is taken from the shelf: that link stays the one that counts.
    second = {"name": "Pilsner", "type": "Grain", "amount": 1, "color": 1.8, "yield_": 81}
    body["fermentables"].append(second)
    mine = client.post(f"/recipes/{world.recipe}/make-it-mine", json=body).json()["recipe"]

    batch = client.post("/batches", json={
        "recipe_id": mine["id"], "batch_name": "One", "batch_number": 1, "batch_size": 25,
        "brewer": "Me", "brew_date": "2026-12-25T10:00:00Z",
    }).json()
    linked = db_session.get(models.Batches, batch["id"]).ingredient_sourcing
    assert linked == {"fermentable": {"Pilsner": malt.id}, "hop": {"Saaz": hop.id}}

    for row in db_session.query(WantedItem).filter_by(recipe_id=mine["id"], category="hop"):
        assert client.post(f"/inventory/wanted/{row.id}/order", json={"supplier_id": world.near}).status_code == 200
        got = client.post(f"/inventory/wanted/{row.id}/receive", json={
            "received_quantity": 100, "unit": "g", "unit_cost": 0.023, "create_stock_item": True,
        })
        assert got.status_code == 200, got.text
    stock = {line["name"]: line for line in client.get(f"/batches/{batch['id']}/stock").json()}
    assert (stock["Saaz"]["on_hand"], stock["Saaz"]["matched_by"]) == (100, "product")


def test_what_was_bought_still_counts_when_the_product_is_deleted(client, world, db_session):
    hop = db_session.query(SupplierProduct).filter(SupplierProduct.name.like("Žatecký%")).one()
    body = _body(world, shopping=[
        {"name": hop.name, "category": "hop", "quantity": 1, "unit": "pkg", "product_id": hop.id,
         "supplier_id": world.near},
    ])
    mine = client.post(f"/recipes/{world.recipe}/make-it-mine", json=body).json()["recipe"]
    row = db_session.query(WantedItem).filter_by(recipe_id=mine["id"], category="hop").one()
    got = client.post(f"/inventory/wanted/{row.id}/receive", json={
        "received_quantity": 100, "unit": "g", "unit_cost": 0.023, "create_stock_item": True,
    })
    assert got.status_code == 200, got.text
    assert client.delete(f"/supplier-products/{hop.id}?delete_price_history=true").status_code == 204
    db_session.expire_all()

    batch = client.post("/batches", json={
        "recipe_id": mine["id"], "batch_name": "One", "batch_number": 1, "batch_size": 25,
        "brewer": "Me", "brew_date": "2026-12-25T10:00:00Z",
    }).json()
    assert db_session.get(models.Batches, batch["id"]).ingredient_sourcing == {
        "stock_items": {"hop": {"Saaz": got.json()["stock_item_id"]}},
    }
    stock = {line["name"]: line for line in client.get(f"/batches/{batch['id']}/stock").json()}
    assert stock["Saaz"]["on_hand"] == 100


def test_a_batch_of_a_recipe_nothing_was_bought_for_has_no_links(client, world, db_session):
    batch = client.post("/batches", json={
        "recipe_id": world.recipe, "batch_name": "One", "batch_number": 1, "batch_size": 20,
        "brewer": "Me", "brew_date": "2026-12-25T10:00:00Z",
    }).json()
    assert db_session.get(models.Batches, batch["id"]).ingredient_sourcing is None


def test_unmalted_wheat_is_offered_as_what_it_is(client, world, db_session):
    near = db_session.get(ScrapingSupplier, world.near)
    recipe = db_session.get(models.Recipes, world.recipe)
    recipe.fermentables.append(models.RecipeFermentable(name="Wheat malt", type="Grain", amount=3.0))
    db_session.add_all([
        _product(near, "Wheat malt 1 kg", "malts", 2.2), _product(near, "Unmalted wheat 5 kg", "malts", 1.5),
    ])
    db_session.commit()
    plan = _plan(client, world)
    names = {key: [o["name"] for o in group["offers"]] for key, group in plan["groups"].items()}
    assert names["fermentable:wheat-pale"] == ["Wheat malt 1 kg"]
    assert names["fermentable:unmalted-wheat"] == ["Unmalted wheat 5 kg"]
    need = next(n for n in plan["needs"] if n["name"] == "Wheat malt")
    assert {o["id"]: o["fit"] for o in need["options"]}["unmalted-wheat"] == "makeshift"


@pytest.mark.parametrize(("name", "maker", "pack", "liquid", "unknown"), [
    # Makers of liquid yeast sell dry ones too.
    ("White Labs WLP001 California Ale Dry Yeast 11 g", None, 11.0, False, False),
    ("Omega Yeast Lutra OYL-071DRY", None, 11.5, False, False),
    ("West Coast Ale I OYL-004 11 g", "Omega Yeast", 11.0, False, False),
    ("Omega OYL-004 West Coast Ale I", None, 1.0, True, False),
    ("White Labs WLP001 California Ale 35 ml", None, 1.0, True, False),
    # Makers of nothing but liquid yeast.
    ("Escarpment Labs Cali Ale", None, 1.0, True, False),
    ("Wyeast 1056 American Ale 125 g", None, 1.0, True, False),
    ("SafAle US-05", None, 11.5, False, False),
    ("Fermentis Safale American na 20 l", None, 11.5, False, False),
    ("West Coast Ale I OYL-004 folyékony", None, 1.0, True, False),
    # Nobody says: counted as dry, and the page asks.
    ("Lutra Kveik", "Some Small Lab", 11.5, False, True),
    ("Lutra Kveik 11 g", "Some Small Lab", 11.0, False, False),
])
def test_dry_and_liquid_yeast_are_told_apart(client, world, db_session, name, maker, pack, liquid, unknown):
    db_session.get(models.Recipes, world.recipe).yeasts = [
        models.RecipeYeast(name=one, form="Dry", amount=1) for one in ("US-05", "Lutra")]
    db_session.add(_product(db_session.get(ScrapingSupplier, world.near), name, "yeast", 7, manufacturer=maker))
    db_session.commit()
    groups = _plan(client, world)["groups"]
    offers = {o["name"]: o for key in ("yeast:chico", "yeast:lutra") for o in groups[key]["offers"]}
    assert [(o["pack"], o["liquid"], o["form_unknown"]) for o in offers.values() if o["name"] == name] == [
        (pack, liquid, unknown)]


def _additions(db_session, world, *rows):
    db_session.get(models.Recipes, world.recipe).miscs = [
        models.RecipeMisc(type="Water Agent", use="Mash", **row) for row in rows]
    db_session.commit()


def test_an_addition_in_millilitres_stays_in_millilitres(client, world, db_session):
    near = db_session.get(ScrapingSupplier, world.near)
    db_session.add_all([
        _product(near, "Lactic acid 80% 250 ml", "water-treatment", 6),
        _product(near, "Lactic acid 80% 1.2 kg", "water-treatment", 15),
    ])
    shelf = StockItem(name="Lactic acid 80%", category="misc", default_unit="ml")
    db_session.add(shelf)
    db_session.flush()
    db_session.add(StockTransaction(stock_item_id=shelf.id, transaction_type="purchase", quantity=100, unit="ml"))
    _additions(db_session, world, {"name": "Lactic acid", "amount": 6.5, "amount_is_weight": False})
    group = _plan(client, world)["groups"]["misc:lactic-acid"]
    assert group["unit"] == "ml"
    # 1.2 kg at 1.2 g per ml is a litre.
    assert [(o["pack"], o["weight_kg"]) for o in group["offers"]] == [(250, 0.3), (1000, 1.2)]
    assert [(s["amount"], s["unit"]) for s in group["stock"]] == [(100, "ml")]


def test_what_replaces_an_acid_has_no_made_up_amount(client, world, db_session):
    _additions(db_session, world, {"name": "Lactic acid", "amount": 6.5, "amount_is_weight": False})
    need = next(n for n in _plan(client, world)["needs"] if n["kind"] == "misc")
    assert [(o["id"], o["parts"][0]["factor"]) for o in need["options"]] == [
        ("lactic-acid", 1), ("acidulated-malt", None)]


def test_an_addition_that_is_sold_as_a_malt_or_a_sugar_is_found(client, world, db_session):
    """#375: shops have acidulated malt among the malts, and lactose among the sugars."""
    near = db_session.get(ScrapingSupplier, world.near)
    db_session.add_all([
        _product(near, "Acidulated malt 1 kg", "malts", 2.4), _product(near, "Acidulated malt", "malts", 2.1),
        _product(near, "Lactose 500 g", "sugars-extracts", 4.4),
    ])
    _additions(
        db_session, world, {"name": "Lactic acid", "amount": 6.5, "amount_is_weight": False},
        {"name": "Lactose", "amount": 250, "amount_is_weight": True},
    )
    plan = _plan(client, world)
    sour, lactose = plan["groups"]["misc:acidulated-malt"], plan["groups"]["misc:lactose"]
    assert (sour["unit"], lactose["unit"]) == ("g", "g")
    assert sorted((o["pack"], o["loose"], o["price"], o["weight_kg"]) for o in sour["offers"]) == [
        (1000, False, 2.4, 1), (1000, True, 2.1, 1)]
    assert [(o["pack"], o["price"]) for o in lactose["offers"]] == [(500, 4.4)]
    assert "fermentable:acidulated" not in plan["groups"]


def test_a_solution_of_calcium_chloride_is_a_replacement_with_its_own_amount(client, world, db_session):
    near = db_session.get(ScrapingSupplier, world.near)
    db_session.add(_product(near, "Calcium chloride solution 33% 250 ml", "water-treatment", 5))
    _additions(db_session, world, {"name": "Calcium chloride", "amount": 5, "amount_is_weight": True})
    plan = _plan(client, world)
    dry, liquid = plan["groups"]["misc:calcium-chloride"], plan["groups"]["misc:calcium-chloride-solution"]
    assert (dry["unit"], dry["offers"]) == ("g", [])
    assert liquid["unit"] == "ml" and [o["pack"] for o in liquid["offers"]] == [250]
    need = next(n for n in plan["needs"] if n["kind"] == "misc")
    assert need["options"][1]["fit"] == "close"
    # 5 g of the dihydrate hold 3.77 g of calcium chloride: 11.4 g of the solution, 8.7 ml.
    assert 5 * need["options"][1]["parts"][0]["factor"] == pytest.approx(8.67, abs=0.05)
    # Asked for in ml, it is the solution from the start.
    _additions(db_session, world, {"name": "Calcium chloride", "amount": 9, "amount_is_weight": False})
    plan = _plan(client, world)
    assert next(n for n in plan["needs"] if n["kind"] == "misc")["id"] == "misc:calcium-chloride-solution"
    assert plan["groups"]["misc:calcium-chloride-solution"]["unit"] == "ml"


def test_a_shops_prices_are_as_old_as_the_oldest_one_shown(client, world, db_session):
    rows = db_session.query(SupplierProduct).filter_by(supplier_id=world.near).all()
    for row in rows:
        row.last_seen_at = datetime(2026, 5, 7)
    rows[-1].last_seen_at = datetime(2026, 12, 27)
    db_session.commit()
    near, = (shop for shop in _plan(client, world)["shops"] if shop["id"] == world.near)
    assert near["prices_from"].startswith("2026-05-07")
