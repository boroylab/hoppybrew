"""What the app cannot keep is refused with a message, never with a 500.

The smallest cases of what ``test_entries_are_kept.py`` found. PostgreSQL refused
them with an error of its own, which came out as "Internal Server Error"; the null
was stored, and every list with that recipe in it failed from then on.
"""

import pytest
from sqlalchemy import event

from Database.what_fits import refuse_what_does_not_fit
from database import RequestSession
from tests.conftest import engine


def said(answer) -> dict:
    assert answer.status_code == 422, answer.text
    return {error["loc"][-1]: error["msg"] for error in answer.json()["detail"]}


@pytest.fixture
def pot(client):
    return client.post("/equipment-profiles", json={"name": "Pot"}).json()["id"]


@pytest.fixture
def recipe(client):
    return client.post("/recipes", json={"name": "Dark", "batch_size": 20.0}).json()["id"]


def test_a_note_longer_than_its_column_is_refused_by_name(client, pot):
    answer = client.put(f"/equipment-profiles/{pot}", json={"notes": "n" * 300})
    assert said(answer) == {"notes": "String should have at most 255 characters"}
    assert client.put(f"/equipment-profiles/{pot}", json={"notes": "n" * 255}).status_code == 200


def test_a_long_storage_place_of_a_stock_item_is_refused_by_name(client):
    """Adding an item said "Something went wrong on the server" (#468)."""
    item = {"name": "Pale malt", "category": "fermentable", "default_unit": "kg"}
    answer = client.post("/inventory/items", json={**item, "storage_location": "s" * 101})
    assert said(answer) == {"storage_location": "String should have at most 100 characters"}
    assert client.post("/inventory/items", json={**item, "storage_location": "s" * 100}).status_code < 300


def test_a_number_larger_than_its_column_is_refused_by_name(client, recipe):
    answer = client.patch(f"/recipes/{recipe}", json={"boil_time": 3_000_000_000})
    assert said(answer) == {"boil_time": "is too large to store."}


def test_a_name_cannot_be_emptied_into_a_recipe_nobody_can_open(client, recipe):
    assert list(said(client.patch(f"/recipes/{recipe}", json={"name": None}))) == ["name"]
    assert [r["name"] for r in client.get("/recipes").json()] == ["Dark"]


def test_what_was_deleted_meanwhile_is_a_conflict_with_words(client, recipe):
    """The equipment was deleted on another device while the recipe was open."""
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
    try:
        answer = client.patch(f"/recipes/{recipe}", json={"equipment_id": 987654})
    finally:
        with engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
    assert answer.status_code == 409
    assert "is not there any more" in answer.json()["detail"]


def test_every_write_of_the_app_goes_past_it():
    assert event.contains(RequestSession, "before_flush", refuse_what_does_not_fit)
