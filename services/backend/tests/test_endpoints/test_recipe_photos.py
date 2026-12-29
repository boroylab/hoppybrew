"""A recipe's photo is a file, not megabytes in every list (#214)."""

import base64
import io
import json
import os
import time

import pytest
from PIL import Image

import Database.Models as models
from config import settings
from modules import recipe_photos
from modules.shared_recipe_format import SharedRecipe

REAL_UPLOADS_LAST = recipe_photos._uploads_last


@pytest.fixture(autouse=True)
def uploads(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    # The tests themselves run in a container without a volume.
    monkeypatch.setattr(recipe_photos, "_uploads_last", lambda: True)
    return tmp_path


def photo(size=(3000, 2000), colour="green", fmt="JPEG", *, place=False) -> bytes:
    """As a camera makes it: large, and with the place it was taken."""
    image = Image.new("RGB", size, colour)
    exif = Image.Exif()
    if place:
        exif[0x010F] = "TestPhone"
        exif.get_ifd(0x8825)[1] = "N"
    out = io.BytesIO()
    image.save(out, format=fmt, **({"exif": exif} if place else {}))
    return out.getvalue()


def as_url(data: bytes, kind="jpeg") -> str:
    return f"data:image/{kind};base64," + base64.b64encode(data).decode()


def files(root):
    return sorted(p.name for p in (root / "recipe-photos").glob("*"))


@pytest.fixture
def recipe(client):
    return client.post("/recipes", json={"name": "Photo", "version": 1, "batch_size": 20}).json()


def put_on(client, recipe, data, status=200):
    response = client.patch(f"/recipes/{recipe['id']}", json={"image_url": as_url(data)})
    assert response.status_code == status, response.text
    return response.json()


def get(client, url):
    # The test client is at the API's own root.
    return client.get(url.removeprefix("/api"))


def test_the_list_has_the_address_and_not_the_photo(client, recipe, uploads):
    noise = Image.frombytes("RGB", (1200, 900), os.urandom(1200 * 900 * 3))
    out = io.BytesIO()
    noise.save(out, format="JPEG", quality=95)
    empty = len(client.get("/recipes").content)
    saved = put_on(client, recipe, out.getvalue())

    assert len(out.getvalue()) > 1_000_000
    assert len(client.get("/recipes").content) < empty + 100
    assert saved["image_url"].startswith("/api/recipes/photos/")
    assert len(files(uploads)) == 2


def test_it_is_shrunk_and_nothing_but_its_pixels_is_kept(client, recipe):
    original = photo(place=True)
    assert b"TestPhone" in original
    url = put_on(client, recipe, original)["image_url"]

    large, small = get(client, url), get(client, url + "?size=thumb")
    assert large.headers["content-type"] == small.headers["content-type"] == "image/jpeg"
    for answer, edge in ((large, 2000), (small, 400)):
        image = Image.open(io.BytesIO(answer.content))
        assert max(image.size) == edge
        assert not image.getexif()
        assert b"TestPhone" not in answer.content


@pytest.mark.parametrize("fmt", ["PNG", "WEBP", "GIF"])
def test_the_other_pictures_a_browser_shows(client, recipe, fmt):
    url = put_on(client, recipe, photo((50, 40), fmt=fmt))["image_url"]
    assert get(client, url).status_code == 200


@pytest.mark.parametrize("data", [b"hello", photo((50, 40))[:200], b""])
def test_what_is_not_a_photo_is_refused_in_words(client, recipe, uploads, data):
    detail = put_on(client, recipe, data, 422)["detail"]
    assert "photo" in detail and detail.endswith(".")
    assert client.get(f"/recipes/{recipe['id']}").json()["image_url"] is None
    assert files(uploads) == []


def test_the_words_before_the_photo_may_be_in_capitals(client, recipe):
    url = as_url(photo((50, 40))).replace("data:image/jpeg;base64", "DATA:image/jpeg;name=a;BASE64")
    assert put_on(client, recipe, photo((50, 40)))["image_url"] == recipe_photos.kept_url(url)


def test_an_address_is_kept_as_it_is(client, recipe, uploads):
    for url in ("https://example.com/a.jpg", "users/x/images/y.jpeg", None):
        response = client.patch(f"/recipes/{recipe['id']}", json={"image_url": url})
        assert response.json()["image_url"] == url
    assert files(uploads) == []


def test_a_new_recipe_and_a_whole_one_take_a_photo_too(client):
    body = {"name": "Whole", "version": 1, "image_url": as_url(photo((50, 40)))}
    made = client.post("/recipes", json=body).json()
    assert made["image_url"].startswith("/api/recipes/photos/")
    # A page opened before the photo was a file sends the old form back.
    again = client.put(f"/recipes/{made['id']}", json={**body, "notes": "n"}).json()
    assert again["image_url"] == made["image_url"]


def test_another_photo_replaces_the_file_and_removing_it_deletes_it(client, recipe, uploads):
    first = put_on(client, recipe, photo((50, 40)))["image_url"]
    second = put_on(client, recipe, photo((50, 40), "blue"))["image_url"]
    assert get(client, first).status_code == 404
    assert get(client, second).status_code == 200
    client.patch(f"/recipes/{recipe['id']}", json={"image_url": None})
    assert files(uploads) == []


def test_batches_and_copies_share_the_file_until_the_last_is_gone(client, recipe, uploads):
    url = put_on(client, recipe, photo((50, 40)))["image_url"]
    clone = client.post(f"/recipes/{recipe['id']}/clone").json()
    batch = client.post("/batches", json={
        "recipe_id": recipe["id"], "batch_name": "B", "batch_number": 1, "batch_size": 20,
        "brewer": "x", "brew_date": "2026-12-01T10:00:00Z",
    }).json()
    brewed = client.get(f"/recipes/{batch['recipe_id']}").json()
    assert clone["image_url"] == brewed["image_url"] == url
    assert len(files(uploads)) == 2

    client.patch(f"/recipes/{recipe['id']}", json={"image_url": None})
    assert client.delete(f"/recipes/{clone['id']}").status_code == 204
    assert get(client, url).status_code == 200, "the batch still shows it"
    assert client.delete(f"/batches/{batch['id']}").status_code == 204
    assert files(uploads) == []


def test_a_saved_version_keeps_its_photo(client, recipe):
    url = put_on(client, recipe, photo((50, 40)))["image_url"]
    made = client.post(f"/recipes/{recipe['id']}/version", json={"version_name": "v"})
    assert made.status_code in (200, 201), made.text
    client.patch(f"/recipes/{recipe['id']}", json={"image_url": None})
    assert get(client, url).status_code == 200


@pytest.mark.parametrize("name", ["..%2f..%2fsecret", "0" * 31, "g" * 32, "0" * 32])
def test_only_a_photo_can_be_asked_for(client, uploads, name):
    (uploads / "secret.jpg").write_bytes(b"x")
    assert client.get(f"/recipes/photos/{name}.jpg").status_code == 404


def test_a_link_that_leads_out_of_the_folder_is_not_followed(client, uploads, tmp_path):
    name = "ab" * 16
    (tmp_path / "secret.jpg").write_bytes(b"x")
    (uploads / "recipe-photos").mkdir(parents=True, exist_ok=True)
    (uploads / "recipe-photos" / f"{name}.jpg").symlink_to(tmp_path / "secret.jpg")
    assert client.get(f"/recipes/photos/{name}.jpg").status_code == 404


def test_a_shared_recipe_has_no_photo():
    assert "image_url" not in SharedRecipe.model_fields


# -- the photos that were there already --------------------------------------------


def old(db, name, url, **columns):
    row = models.Recipes(name=name, image_url=url, **columns)
    db.add(row)
    db.commit()
    return row


def test_photos_in_the_database_become_files_once(db_session, uploads):
    big, other = as_url(photo(place=True)), as_url(photo((50, 40), "blue"), "png")
    first = old(db_session, "One", big)
    batch = old(db_session, "One", big, is_batch=True)
    second = old(db_session, "Two", other)
    link = old(db_session, "Three", "https://example.com/a.jpg")
    db_session.add(models.RecipeVersion(
        recipe_id=first.id, version_number=1,
        recipe_snapshot=json.dumps({"name": "Oné", "image_url": big}),
    ))
    db_session.commit()
    before = first.updated_at

    assert recipe_photos.move_stored(db_session) == 4
    db_session.expire_all()

    assert first.image_url == batch.image_url != second.image_url
    assert first.updated_at == before, "nobody edited it"
    assert link.image_url == "https://example.com/a.jpg"
    assert len(files(uploads)) == 4
    snapshot = json.loads(db_session.query(models.RecipeVersion).one().recipe_snapshot)
    assert snapshot == {"name": "Oné", "image_url": first.image_url}
    assert recipe_photos.move_stored(db_session) == 0


def test_the_photos_stay_in_the_database_when_the_uploads_would_not_last(
    db_session, uploads, monkeypatch
):
    monkeypatch.setattr(recipe_photos, "_uploads_last", lambda: False)
    url = as_url(photo((50, 40)))
    row = old(db_session, "One", url)
    assert recipe_photos.move_stored(db_session) == 0
    db_session.expire_all()
    assert row.image_url == url
    assert files(uploads) == []


@pytest.mark.parametrize("contained, uploads_on, lasts", [
    (False, "disk", True), (True, "container", False), (True, "volume", True),
])
def test_what_lasts_is_on_its_own_mount_in_a_container(monkeypatch, contained, uploads_on, lasts):
    monkeypatch.setattr(recipe_photos, "_in_container", lambda: contained)
    monkeypatch.setattr(
        recipe_photos, "_device", lambda path: "container" if str(path) == "/" else uploads_on
    )
    assert REAL_UPLOADS_LAST() is lasts


def test_an_old_photo_that_cannot_be_read_stays_and_the_recipe_can_be_changed(client, db_session):
    broken = "data:image/svg+xml;base64,PHN2Zy8+"
    row = old(db_session, "Drawing", broken, version=1)
    assert recipe_photos.move_stored(db_session) == 0
    body = {"name": "Drawing", "version": 1, "image_url": broken, "notes": "new"}
    changed = client.put(f"/recipes/{row.id}", json=body)
    assert changed.status_code == 200, changed.text
    assert (changed.json()["image_url"], changed.json()["notes"]) == (broken, "new")


def test_leftovers_go_after_a_day_and_nothing_else(client, recipe, uploads):
    kept = put_on(client, recipe, photo((50, 40)))["image_url"]
    lost = recipe_photos.store(photo((50, 40), "blue"))
    fresh = recipe_photos.store(photo((50, 40), "red"))
    folder = uploads / "recipe-photos"
    (folder / "mine.txt").write_text("x")
    long_ago = time.time() - 3 * 24 * 3600
    for path in folder.iterdir():
        if not path.name.startswith(fresh.split("/")[-1][:32]):
            os.utime(path, (long_ago, long_ago))

    from database import SessionLocal

    with SessionLocal() as db:
        assert recipe_photos.remove_leftovers(db) == 2
    assert get(client, kept).status_code == get(client, fresh).status_code == 200
    assert get(client, lost).status_code == 404
    assert (folder / "mine.txt").exists()
