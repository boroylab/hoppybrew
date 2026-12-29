"""A recipe survives travelling: shared, exported, scaled, copied and brewed again.

Every rule here is held against the random recipes of ``travelling_recipes.py``.
A failing case names its seed, and lists what a brewer would weigh or read
differently. The rules:

- what goes out as a shared recipe or a BeerXML file and comes in on another
  install is the same recipe, with the same figures;
- a Brewfather file gives the recipe that is in it;
- what a format has no place for is said, never changed in silence;
- importing a second time, or many at once, mixes nothing;
- scaled there and back it is the first recipe again, and the beer is the same
  at every size;
- a copy, a batch's own copy and "Brew again" lose nothing and leave the
  original as it was.

The backup has the same check in ``test_migrations/test_backup_restore_postgres.py``.
"""

import io
import json

import pytest

import Database.Models as models
import travelling_recipes as travelling
from config import settings
from database import Base
from modules import recipe_service
from modules import shared_recipes as library
from shared_recipes_site import BASE, Site
from travelling_recipes import differences, read

BEERS = range(24)
CIDERS = range(100, 106)


@pytest.fixture
def site(monkeypatch):
    """The public collection, empty."""
    site = Site()
    site.files = {"index.json": {"format_version": 1, "recipes": []}}
    monkeypatch.setattr(settings, "SHARED_RECIPES_URL", BASE)
    monkeypatch.setattr(library, "_http_get", site.get)
    library.clear_cache()
    yield site
    library.clear_cache()


def another_install(db):
    """Everything here is gone: the file is all that is left of the recipe."""
    db.close()
    Base.metadata.drop_all(db.get_bind())
    Base.metadata.create_all(db.get_bind())


def same(before, after, but=()):
    changed = differences(before, after, but)
    assert not changed, "\n".join(["Changed on the way:", *changed])


def one(db, recipe_id):
    db.expire_all()
    return db.get(models.Recipes, recipe_id)


# --- shared recipes ----------------------------------------------------------


def share(client, recipe_id):
    answer = client.post(f"/recipes/{recipe_id}/share", json={
        "author": "Žofia", "description": "One of the check's.", "include_notes": True,
    })
    assert answer.status_code == 200, answer.text
    return answer.json()


def copy_shared(client, db, slug):
    library.clear_cache()
    answer = client.post(f"/shared-recipes/{slug}/copy")
    assert answer.status_code == 201, answer.text
    return one(db, answer.json()["id"])


def as_a_file_holds_it(recipe):
    """``recipe``, as read, without what the format has no place for, and how many of those there are.

    "After the boil" has no field either: a line in front of the note says it.
    """
    held, lost = {**recipe, "third stage": (None, None)}, int(recipe["third stage"] != (None, None))
    for stage in ("primary", "secondary", "ageing"):
        days, temperature = recipe[stage]
        if days is None and temperature is not None:
            held[stage] = (None, None)
            lost += 1
    held["malts"] = [
        {**row, "notes": "\n".join(filter(None, ("Add after the boil.", row["notes"])))}
        if row["after the boil"] else row for row in recipe["malts"]
    ]
    return held, lost


@pytest.mark.parametrize("seed", [*BEERS, *CIDERS])
def test_a_shared_recipe_is_the_same_recipe_elsewhere(client, db_session, site, seed):
    before = read(travelling.write(db_session, seed, "cider" if seed in CIDERS else "beer"))
    shared = share(client, 1)
    if (before["ibu"] or 0) > 250:
        # More than the format takes: said, not changed and not sent.
        assert "A shared recipe can hold 250 IBU at most." in shared["problems"][0]
        assert shared["text"] is None
        return
    assert shared["problems"] == []
    held, lost = as_a_file_holds_it(before)
    assert len(shared["no_place_for"]) == lost
    slug = site.publish(shared["text"])
    another_install(db_session)
    first = copy_shared(client, db_session, slug)
    same(held, read(first))

    # A second copy is a recipe of its own, and the first stays as it is.
    untouched = travelling.columns(first)
    second = copy_shared(client, db_session, slug)
    same(held, read(second), but=("name",))
    assert travelling.columns(one(db_session, first.id)) == untouched


# --- BeerXML -----------------------------------------------------------------


def export(client, *recipe_ids):
    if len(recipe_ids) == 1:
        answer = client.get(f"/recipes/{recipe_ids[0]}/export/beerxml")
    else:
        answer = client.post("/recipes/export/beerxml", json=list(recipe_ids))
    assert answer.status_code == 200, answer.text
    return answer.content


def import_beerxml(client, content):
    answer = client.post(
        "/recipes/import/beerxml", files={"file": ("recipes.xml", io.BytesIO(content), "application/xml")}
    )
    assert answer.status_code == 200, answer.text
    return answer.json()


@pytest.mark.parametrize("seed", BEERS)
def test_a_beerxml_file_holds_the_whole_recipe(client, db_session, seed):
    before = read(travelling.write(db_session, seed, "beer"))
    content = export(client, 1)
    another_install(db_session)
    said = import_beerxml(client, content)
    assert said["errors"] == []
    row = one(db_session, said["recipe_ids"][0])
    same(before, read(row))
    # The figures are not only the file's: worked out from what came in, they are the same.
    recipe_service.compute_figures(db_session, row)
    same(before, read(row))


def plan(client, recipe_id, size, **profiles):
    answer = client.post("/batches", json={
        "recipe_id": recipe_id, "batch_name": "Várka", "batch_number": 1, "batch_size": size,
        "brewer": "Žofia", "brew_date": "2026-12-27", **profiles,
    })
    assert answer.status_code in (200, 201), answer.text
    return answer.json()["id"]


def add_mash(db, seed):
    said = travelling.mash(seed)
    row = models.MashProfiles(
        **{**said, "steps": [models.MashStep(**step) for step in said["steps"]]}
    )
    db.add(row)
    db.commit()
    return row.id


def read_mash(row):
    return {
        "name": row.name, "ph": row.ph,
        "steps": [
            (step.name, step.type, step.step_temp, step.step_time, step.ramp_time or 0) for step in row.steps
        ],
    }


@pytest.mark.parametrize("seed", BEERS)
def test_a_beerxml_file_brings_the_mash_it_is_brewed_with(client, db_session, seed):
    size = travelling.write(db_session, seed, "beer").batch_size
    mash = add_mash(db_session, seed)
    before = read_mash(db_session.get(models.MashProfiles, mash))
    plan(client, 1, size, mash_profile_id=mash)
    content = export(client, 1)
    another_install(db_session)
    said = import_beerxml(client, content)["errors"]
    assert len(said) == 1 and before["name"] in said[0] and "no mash of its own" in said[0]
    assert read_mash(db_session.query(models.MashProfiles).one()) == before


def test_many_recipes_in_one_file_are_not_mixed_and_a_second_import_changes_nothing(client, db_session):
    before = {seed: read(travelling.write(db_session, seed, "beer")) for seed in BEERS}
    content = export(client, *range(1, len(BEERS) + 1))
    another_install(db_session)
    first = import_beerxml(client, content)
    assert first["errors"] == []
    for seed, recipe_id in zip(BEERS, first["recipe_ids"], strict=True):
        same(before[seed], read(one(db_session, recipe_id)))

    kept = [travelling.columns(row) for row in db_session.query(models.Recipes).order_by(models.Recipes.id)]
    second = import_beerxml(client, content)
    assert (second["imported_count"], second["skipped_count"]) == (0, len(BEERS))
    db_session.expire_all()
    assert kept == [
        travelling.columns(row) for row in db_session.query(models.Recipes).order_by(models.Recipes.id)
    ]


# --- Brewfather --------------------------------------------------------------


def import_brewfather(client, *recipes):
    export = {"_type": "Brewfather_Export_User_1", "data": {"recipes": list(recipes)}}
    answer = client.post(
        "/imports/brewfather", files={"file": ("export.json", json.dumps(export).encode(), "application/json")}
    )
    assert answer.status_code == 200, answer.text
    return answer.json()["stats"]


@pytest.mark.parametrize("seed", BEERS)
def test_a_brewfather_recipe_arrives_as_it_is_in_the_file(client, db_session, seed):
    before = read(travelling.write(db_session, seed, "beer"))
    another_install(db_session)
    stats = import_brewfather(client, travelling.as_brewfather(seed, before))
    assert stats["skipped"] == []
    same(before, read(one(db_session, 1)))


# --- scaling -----------------------------------------------------------------


def scale(client, recipe_id, size):
    answer = client.post(f"/recipes/{recipe_id}/scale/apply", json={"target_batch_size": size})
    assert answer.status_code == 200, answer.text


def at_size(recipe, factor, kinds=("malts", "hops", "additions", "yeasts")):
    """``recipe``, as read, for ``factor`` times the litres: the amounts and the volumes, nothing else."""
    def times(pair):
        return pair and (None if pair[0] is None else pair[0] * factor, pair[1])

    return {
        **recipe, "size": times(recipe["size"]), "boil size": times(recipe["boil size"]),
        **{kind: [{**row, "amount": times(row["amount"])} for row in recipe[kind]] for kind in kinds},
    }


@pytest.mark.parametrize("seed", [*BEERS, *CIDERS])
@pytest.mark.parametrize("size", [7, 150])
def test_a_scaled_recipe_is_the_same_drink_and_comes_back(client, db_session, seed, size):
    row = travelling.write(db_session, seed, "cider" if seed in CIDERS else "beer")
    before, own_size, text = read(row), row.batch_size, [misc.display_amount for misc in row.miscs]

    scale(client, 1, size)
    row = one(db_session, 1)
    same(at_size(before, size / own_size), read(row))
    # And the figures follow from the new amounts, they are not only carried along.
    recipe_service.compute_figures(db_session, row)
    same(at_size(before, size / own_size), read(row))
    db_session.rollback()

    scale(client, 1, own_size)
    row = one(db_session, 1)
    same(before, read(row))
    assert [misc.display_amount for misc in row.miscs] == text


def amounts_of(batch):
    kinds = ("inventory_fermentables", "inventory_hops", "inventory_miscs", "inventory_yeasts")
    return [(row.name, row.amount) for kind in kinds for row in getattr(batch, kind)], [
        row.display_amount for row in batch.inventory_miscs if row.amount_is_weight is not True
    ]


@pytest.mark.parametrize("seed", [*BEERS, *CIDERS])
def test_a_batch_scaled_there_and_back_is_the_batch_it_was(client, db_session, seed):
    size = travelling.write(db_session, seed, "cider" if seed in CIDERS else "beer").batch_size
    batch = plan(client, 1, size)
    amounts, texts = amounts_of(db_session.get(models.Batches, batch))
    for litres in (size / 7.5, size * 3, size):
        assert client.post(f"/batches/{batch}/scale", json={"target_batch_size": litres}).status_code == 200
    db_session.expire_all()
    after, texts_after = amounts_of(db_session.get(models.Batches, batch))
    assert after == [(name, pytest.approx(amount)) for name, amount in amounts]
    assert texts_after == texts


# --- copies ------------------------------------------------------------------


@pytest.mark.parametrize("seed", [*BEERS, *CIDERS])
def test_a_copy_loses_nothing_and_leaves_the_original(client, db_session, seed):
    row = travelling.write(db_session, seed, "cider" if seed in CIDERS else "beer")
    before, untouched = read(row), travelling.columns(row)
    answer = client.post("/recipes/1/clone")
    assert answer.status_code == 201, answer.text
    copy = answer.json()["id"]
    same(before, read(one(db_session, copy)), but=("name",))
    # The copy is a recipe of its own: what is done to it stays there.
    scale(client, copy, 99)
    assert travelling.columns(one(db_session, 1)) == untouched


def start(client, batch_id):
    answer = client.put(f"/batches/{batch_id}/status", json={"status": "brewing"})
    assert answer.status_code == 200, answer.text


def brew_again(client, batch_id, amounts, name):
    answer = client.post(f"/batches/{batch_id}/brew-again/recipe", json={"amounts": amounts, "name": name})
    assert answer.status_code == 201, answer.text
    return answer.json()["id"]


@pytest.mark.parametrize("seed", [*BEERS, *CIDERS])
@pytest.mark.parametrize("factor", [1, 1.3])
def test_a_brew_and_brew_again_keep_the_recipe(client, db_session, seed, factor):
    row = travelling.write(db_session, seed, "cider" if seed in CIDERS else "beer")
    before, untouched, size = read(row), travelling.columns(row), row.batch_size * factor
    batch = plan(client, 1, size)
    snapshot = one(db_session, db_session.get(models.Batches, batch).recipe_id)
    same(before, read(snapshot))

    start(client, batch)
    # The yeast is pitched by the pack: planning a bigger batch does not add to it.
    brewed = at_size(before, factor, kinds=("malts", "hops", "additions"))
    same(brewed, read(one(db_session, snapshot.id)))
    looked = client.get(f"/batches/{batch}/brew-again").json()
    assert looked["changes"] == []

    again = brew_again(client, batch, "brewed", "Znova")
    same(brewed, read(one(db_session, again)), but=("name",))
    original = brew_again(client, batch, "original", "Ako pôvodný")
    same(before, read(one(db_session, original)), but=("name",))
    assert travelling.columns(one(db_session, 1)) == untouched
