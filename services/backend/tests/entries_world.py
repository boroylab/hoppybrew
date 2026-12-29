"""A small brewery to try every write endpoint on, and what to type into it.

Used by ``tests/test_endpoints/test_entries_are_kept.py``. Nothing here knows an
endpoint: the endpoints, their fields and the types come from the app itself
(``app.openapi()``), so a new one is tried without anybody adding it here. What a
new endpoint may need is an object to work on (``World.build``) or a word that
means something to it (``WORDS``); the check says so when it does.
"""

from __future__ import annotations

import contextlib
import io
import math
import re
import uuid
from datetime import datetime, timezone

from PIL import Image
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from tests.conftest import api_client  # first: it says that this is a test

from auth import create_access_token
from Database.Models.users import UserRole, Users
from Database.Models.video_library import Video, VideoChannel
from database import Base, RequestSession, get_db
from main import app

SPEC = app.openapi()
WRITES = ("post", "put", "patch")


# --------------------------------------------------------------------------- #
# The endpoints, read out of the app
# --------------------------------------------------------------------------- #


def resolve(schema: dict) -> dict:
    """The schema behind a ``$ref``, and behind "this or nothing"."""
    while True:
        if "$ref" in schema:
            schema = SPEC["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]]
        elif "allOf" in schema and len(schema["allOf"]) == 1:
            schema = schema["allOf"][0]
        elif "anyOf" in schema:
            kinds = [s for s in schema["anyOf"] if s.get("type") != "null"]
            number = [s for s in kinds if s.get("type") in ("number", "integer")]
            outer = {k: v for k, v in schema.items() if k in ("minimum", "maximum")}
            schema = {**resolve((number or kinds)[0]), **outer}
            if len(kinds) == 1 or number:
                return schema
        else:
            return schema


def nullable(schema: dict) -> bool:
    return any(s.get("type") == "null" for s in schema.get("anyOf", []))


class Endpoint:
    """One way to write something: ``PUT /batches/{batch_id}`` and its fields."""

    def __init__(self, method: str, path: str, operation: dict):
        self.method, self.path = method, path.removeprefix("/api")
        self.name = f"{method.upper()} {self.path}"
        content = operation.get("requestBody", {}).get("content", {})
        self.form = "application/json" not in content and bool(content)
        body = next(iter(content.values()), {}).get("schema", {})
        self.body = resolve(body) if body else {}
        # What is typed can also stand in the address: the name of a copy.
        self.in_the_address = not content
        if not content:
            asked = [p for p in operation.get("parameters", []) if p["in"] == "query"]
            self.body = {
                "type": "object",
                "properties": {p["name"]: p["schema"] for p in asked},
                "required": [p["name"] for p in asked if p.get("required")],
            }

    def __repr__(self):
        return self.name


ENDPOINTS = [
    Endpoint(method, path, operation)
    for path, operations in SPEC["paths"].items()
    for method, operation in operations.items()
    if method in WRITES
]
READS = {path.removeprefix("/api") for path, ops in SPEC["paths"].items() if "get" in ops}


# --------------------------------------------------------------------------- #
# What to type
# --------------------------------------------------------------------------- #

#: A field that takes only certain words, where the type says no more than "text".
WORDS = {
    "email": ["Brewer.Zofia@example.org"],
    "currency": ["CZK"],
    "price_currency": ["CZK"],
    "estimated_currency": ["CZK"],
    "country_code": ["SVK"],
    "unit": ["g", "kg"],
    "default_unit": ["g"],
    "website_url": ["https://shop.example/a?b=1&c=ž"],
    "product_url": ["https://shop.example/a?b=1&c=ž"],
    "step_key": ["boil"],
    "inventory_item_type": ["hop"],
    "username": ["Zofia"],
    "key": ["lemon", "pine"],
    "request_headers": [{"Accept-Language": "sk"}],
    "profile_type": ["target", "source"],
    "transaction_type": ["purchase"],
}

TEXTS = [
    "Žltý ležiak č. 5 <b>\"x\"</b> & 'y' 🍺",
    "first line\nsecond line\n\n- a list, 50 % off; 1,5 l",
    "0",
    "007",
    "x" * 60,
    "y" * 300,
    "z" * 5000,
]
NUMBERS = [0, 0.5, 1.055, 12.345, 33.333, 7, 98.76543, 1234.5, -1.5, 123456789.125, 1e12]
INTEGERS = [0, 1, 3, 37, 2024, -2, 3_000_000_000]
DATES = ["2026-03-29", "2024-02-29", "2026-12-31", "2027-01-01", "1999-10-31"]
#: Instants that are another day, or another hour, for somebody else.
TIMES = [
    "2026-03-29T00:30:00+01:00",
    "2026-10-25T02:30:00+02:00",
    "2026-12-31T23:30:00-05:00",
    "2026-06-30T23:59:59Z",
    "2024-02-29T12:00:00.250Z",
]


def _fitting(texts: list, schema: dict) -> list:
    """The texts, those the type itself allows first."""
    fits = [t for t in texts if len(t) <= schema.get("maxLength", math.inf)]
    if not fits:
        fits = ["ž" * schema["maxLength"]]
    return fits + [t for t in texts if t not in fits]


def values_for(name: str, schema: dict) -> list:
    """What to type into a field, the most ordinary value first."""
    known = WORDS.get(name)
    plain = resolve(schema)
    kind = plain.get("type")
    if "enum" in plain:
        return list(plain["enum"])
    if known:
        return known + (["a word nobody knows"] if kind == "string" else [])
    if kind == "boolean":
        return [True, False]
    if kind in ("number", "integer"):
        low, high = plain.get("minimum"), plain.get("maximum")
        low = plain.get("exclusiveMinimum", low)
        found = list(INTEGERS if kind == "integer" else NUMBERS)
        inside = [
            v for v in found if (low is None or v >= low) and (high is None or v <= high)
        ]
        if low is not None and high is not None:
            middle = (low + high) / 2
            inside.insert(0, int(middle) if kind == "integer" else round(middle, 3))
        found = inside + [v for v in found if v not in inside]
        ordinary = next((v for v in found if v and v in inside), found[0])
        return [ordinary] + [v for v in found if v != ordinary]
    if kind == "string":
        if plain.get("format") == "date-time":
            return TIMES
        if plain.get("format") == "date":
            return DATES
        return _fitting(TEXTS, plain)
    if kind == "array":
        item = plain.get("items", {})
        if not item:
            return [["one", "two"]]
        return [[v] for v in values_for(name, item)]
    if kind == "object":
        return [{"key": "value", "n": 1.5}]
    return ["text"]


#: The number of something that exists, in a body: where it is made.
THINGS = {
    "recipe_id": "/recipes",
    "batch_id": "/batches",
    "source_batch_id": "/batches",
    "equipment_id": "/equipment-profiles",
    "mash_profile_id": "/mash",
    "mash_id": "/mash",
    "water_profile_id": "/water-profiles",
    "source_water_profile_id": "/water-profiles",
    "target_water_profile_id": "/water-profiles",
    "fermentation_profile_id": "/fermentation-profiles",
    "device_id": "/devices",
    "style_id": "/beer-styles",
    "guideline_source_id": "/style-guideline-sources",
    "category_id": "/style-categories",
    "parent_category_id": "/style-categories",
    "yeast_strain_id": "/yeast-strains",
    "parent_harvest_id": "/yeast-harvests",
    "source_inventory_id": "/inventory/yeasts",
    "owner_id": "/auth/register",
    "stock_item_id": "/inventory/items",
    "product_id": "/supplier-products",
    "supplier_product_id": "/supplier-products",
    "preferred_supplier_id": "/suppliers",
    "ordered_from_supplier_id": "/suppliers",
    "supplier_id": "/suppliers",
    "library_fermentable_id": "/library/fermentables",
    "library_hop_id": "/library/hops",
    "library_yeast_id": "/library/yeasts",
    "library_misc_id": "/library/miscs",
}

#: What stands for a ``{...}`` in a path, where it is not made by a POST to the
#: path in front of it.
PARTS: dict = {
    "/mash/steps/{step_id}": "/mash/{profile_id}/steps",
    "/fermentation-steps/{step_id}": "/fermentation-profiles/{profile_id}/steps",
    "/fermentation/readings/{reading_id}": "/batches/{batch_id}/fermentation/readings",
    "/users/{user_id}": "/auth/register",
    "/substitutes/entries/{entry_id}": "/substitutes/groups/{group_id}/entries",
    "/inventory/items/from-product/{product_id}": "/supplier-products",
    "/inventory/wanted/from-product/{product_id}": "/supplier-products",
    "/journal/entries/{entry_id}": "a journal entry",
    "/journal/photos/{photo_id}": "a photo",
    "/recipes/{recipe_id}/attachments/{attachment_id}": "an attachment",
    "/video-library/videos/{video_id}": "a video",
    "/recipes/{recipe_id}/ingredients/{ingredient_type}": lambda world: "hop",
    "/recipes/{recipe_id}/ingredients/{ingredient_type}/{ingredient_id}":
        "/recipes/{recipe_id}/ingredients/hops",
    "/batches/{batch_id}/ingredients/{kind}": lambda world: "hops",
    "/batches/{batch_id}/ingredients/{kind}/{ingredient_id}": lambda world: world.read(
        "/batches/{batch_id}")["inventory_hops"][0]["id"],
}


def _fermenting(world) -> int:
    """A batch of its own that is in the fermenter, for the packaging sheet."""
    batch = world.new("/batches")
    for status in ("brewing", "fermenting"):
        world.make("PUT", f"/batches/{batch}/status", {"status": status})
    return batch


def _ordered(world) -> int:
    line = world.new("/inventory/wanted")
    world.make("POST", f"/inventory/wanted/{line}/order", {
        "supplier_id": world.one("/suppliers"), "order_reference": "HB-1", "order_cost_gross": 3,
    })
    return line


def _brewer(world) -> int:
    """Who registers may only look at first, and can be given nothing (#459)."""
    user = world.one("/auth/register")
    with world.session() as db:
        db.get(Users, user).role = UserRole.brewer
        db.commit()
    return user


def _shipping_line(world) -> int:
    return world.make("POST", "/inventory/wanted", {"custom_name": "Post", "category": "shipping"})["id"]


def _hop_in_stock(world) -> int:
    item = world.make("POST", "/inventory/items", {"name": "Hop", "category": "hop"})["id"]
    world.make("POST", "/inventory/transactions/purchase", {
        "stock_item_id": item, "quantity": 500, "unit": "g", "unit_cost": 0.05,
    })
    return item


def _scraped_shop(world) -> int:
    shop = world.new("/suppliers")
    world.make("POST", f"/suppliers/{shop}/scraper-config", {
        "scraper_type": "generic", "base_url": "https://shop.example", "supplier_id": shop,
    })
    return shop


def _journal_entry(world) -> str:
    entry = "6d1f0d6e-3b0f-5c62-9b37-9d5a3b1f0a01"
    world.make("PUT", f"/journal/entries/{entry}", {"drink_name": "Something dark"})
    return entry


def _attachment(world) -> int:
    recipe = world.one("/recipes")
    return world.make(
        "POST", f"/recipes/{recipe}/attachments", files={"file": ("p.jpg", picture(), "image/jpeg")}
    )["id"]


def _photo(world) -> int:
    entry, photo = world.one("a journal entry"), str(uuid.uuid4())
    return world.make(
        "PUT", f"/journal/entries/{entry}/photos/{photo}", files={"file": ("p.jpg", picture(), "image/jpeg")}
    )["photos"][0]["id"]


def _video(world) -> int:
    with world.session() as db:
        channel = VideoChannel(handle="@brewing", youtube_channel_id="UC1", title="Brewing")
        db.add(channel)
        db.flush()
        video = Video(channel_id=channel.id, youtube_video_id="abc", title="A brew day")
        db.add(video)
        db.commit()
        return video.id


#: How something is made that needs more than a POST to its own path.
MAKERS: dict = {
    "a batch in the fermenter": _fermenting,
    "an order line": _ordered,
    "a shipping line": _shipping_line,
    "a brewer": _brewer,
    "a hop in stock": _hop_in_stock,
    "a scraped shop": _scraped_shop,
    "a journal entry": _journal_entry,
    "an attachment": _attachment,
    "a photo": _photo,
    "a video": _video,
}

#: What an endpoint works on, where not every one of its kind will do.
ON = {
    "POST /batches/{batch_id}/package": {"batch_id": "a batch in the fermenter"},
    "POST /batches/{batch_id}/brew-again/recipe": {"batch_id": "a batch in the fermenter"},
    "POST /batches/{batch_id}/packaging-check": {"batch_id": "a batch in the fermenter"},
    "PUT /suppliers/{supplier_id}/scraper-config": {"supplier_id": "a scraped shop"},
    "POST /users/{user_id}/adopt-unowned": {"user_id": "a brewer"},
    "POST /users/{user_id}/adopt-unowned-profiles": {"user_id": "a brewer"},
    "POST /inventory/wanted/{item_id}/ship": {"item_id": "an order line"},
    "POST /inventory/wanted/{item_id}/receive": {"item_id": "an order line"},
    "POST /inventory/wanted/{item_id}/receive-without-stock": {"item_id": "a shipping line"},
}

#: What to type into a field of one endpoint, where a word or a number of its kind
#: will not do.
VALUES: dict = {
    ("PUT /recipes/{recipe_id}/ingredients/{ingredient_type}/{ingredient_id}/link", "stock_item_id"):
        lambda world: [world.one("a hop in stock"), 987654],
    ("PUT /batches/{batch_id}/status", "status"): ["brewing", "nonsense"],
    ("PATCH /beer-styles/{style_id}/fact-check", "status"): ["verified", "disputed", "nonsense"],
    ("PUT /ai/admin/settings", "base_url"): ["https://models.example/v1", "not an address"],
}

#: What an endpoint needs besides the fields its schema calls required.
NEEDS: dict = {
    "POST /recipes": {
        "batch_size": 20.0, "boil_size": 25.0, "boil_time": 60, "efficiency": 75.0,
        "hops": [{"name": "Hop", "alpha": 5, "amount": 30, "use": "Boil", "time": 60}],
        "fermentables": [{"name": "Malt", "amount": 4.5, "color": 3, "yield_": 80}],
        "miscs": [{"name": "Moss", "amount": 5, "use": "Boil", "time": 10}],
        "yeasts": [{"name": "Yeast", "amount": 11.5, "attenuation": 78}],
    },
    "POST /batches/{batch_id}/fermentation/readings": {"gravity": 1.02},
    "POST /batches/{batch_id}/tastings": {"rating": 70},
    "PUT /batches/{batch_id}/tastings/{tasting_id}": {"rating": 70},
    "POST /inventory/wanted": {"custom_name": "Something to buy"},
    "PATCH /batches/{batch_id}/ingredient-stock": lambda world: {
        "ingredient_type": "hop", "ingredient_name": "Hop", "stock_item_id": world.one("a hop in stock")},
    "PATCH /batches/{batch_id}/ingredient-sourcing": {"ingredient_type": "hop", "ingredient_name": "Hop"},
    "PUT /batches/{batch_id}/status": {"status": "brewing"},
    "PUT /ai/admin/settings": {"provider": "compatible"},
    "POST /equipment-profiles": lambda world: {"name": f"Pot {len(world.ids)}"},
    "PATCH /beer-styles/{style_id}/fact-check": {"status": "verified"},
    "PUT /devices/{device_id}/calibration": {"points": [{"gravity_sg": 1.05, "angle": 60}]},
    "POST /supplier-products/{product_id}/link":
        lambda world: {"library_hop_id": world.one("/library/hops")},
    "POST /inventory/transactions/adjust": {"new_quantity": 12.5},
    "POST /inventory/orders/import": {"supplier": "Shop", "total_gross": 0.5},
    "PUT /journal/entries/{entry_id}": {"drink_name": "Something dark"},
}


# --------------------------------------------------------------------------- #
# Is what comes back what went in?
# --------------------------------------------------------------------------- #

EMPTY = (None, "", [], {})
_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d")


def _instant(text: str) -> datetime:
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def same(sent, back) -> bool:
    """The same entry, whatever it looks like on the way back.

    A number may come back as text ("12.50"), a time in another time zone, an
    empty text as nothing, and spaces around a text may go. Nothing else.
    """
    if sent in EMPTY and back in EMPTY and not isinstance(sent, bool):
        return True
    if isinstance(sent, bool) or isinstance(back, bool):
        return sent is back
    if isinstance(sent, (int, float)):
        try:
            return math.isclose(float(back), sent, rel_tol=1e-9, abs_tol=1e-12)
        except (TypeError, ValueError):
            return False
    if isinstance(sent, dict):
        return isinstance(back, dict) and all(k in back and same(v, back[k]) for k, v in sent.items())
    if isinstance(sent, list):
        return (
            isinstance(back, list)
            and len(sent) == len(back)
            and all(same(a, b) for a, b in zip(sent, back))
        )
    if isinstance(sent, str) and isinstance(back, str):
        if _TIME.match(sent) and _TIME.match(back):
            return _instant(sent) == _instant(back)
        return sent.strip() == back.strip()
    return sent == back


# --------------------------------------------------------------------------- #
# The brewery
# --------------------------------------------------------------------------- #


def sqlite_engine():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    # pysqlite opens its transactions by itself and forgets savepoints; every try
    # below is a savepoint that is taken back.
    @event.listens_for(engine, "connect")
    def _no_transactions_of_its_own(connection, _record):
        connection.isolation_level = None
        connection.execute("PRAGMA foreign_keys=ON")

    @event.listens_for(engine, "begin")
    def _begin(connection):
        connection.exec_driver_sql("BEGIN")

    return engine


class World:
    """The app on a database of its own, with one of everything in it."""

    def __init__(self, engine):
        Base.metadata.create_all(engine)
        self.connection = engine.connect()
        self._all = self.connection.begin()
        self.client = api_client(raise_server_exceptions=False)
        self.ids: dict = {}
        self.named = 0
        with self.session() as db:
            db.add(Users(
                username="brewer", email="brewer@example.org", hashed_password="none",
                role=UserRole.admin, is_active=True,
            ))
            db.commit()
        token = create_access_token({"sub": "brewer"})
        self.client.headers["Authorization"] = f"Bearer {token}"

    def session(self) -> Session:
        return RequestSession(
            self.connection, autoflush=False, join_transaction_mode="create_savepoint"
        )

    def _get_db(self):
        with self.session() as db:
            yield db

    @contextlib.contextmanager
    def open(self):
        """The app uses this database."""
        before = app.dependency_overrides.get(get_db)
        app.dependency_overrides[get_db] = self._get_db
        try:
            yield self
        finally:
            app.dependency_overrides.pop(get_db)
            if before:
                app.dependency_overrides[get_db] = before

    @contextlib.contextmanager
    def try_out(self):
        """Whatever is done inside has not happened afterwards."""
        point, there = self.connection.begin_nested(), dict(self.ids)
        try:
            yield
        finally:
            point.rollback()
            self.ids = there

    def close(self):
        self._all.rollback()
        self.connection.close()

    # ----------------------------------------------------------------- #

    def call(self, method: str, path: str, **kwargs):
        return self.client.request(method.upper(), path, **kwargs)

    def read(self, path: str):
        response = self.call("get", self.url(path))
        assert response.status_code == 200, f"{path}: {response.status_code} {response.text}"
        return response.json()

    def one(self, collection: str) -> int:
        """The id of something from ``collection``, made there the first time."""
        if collection not in self.ids:
            make = MAKERS.get(collection)
            self.ids[collection] = make(self) if make else self.new(collection)
        return self.ids[collection]

    def new(self, collection: str) -> int:
        endpoint = next((e for e in ENDPOINTS if e.method == "post" and e.path == collection), None)
        assert endpoint, f"nothing makes one of {collection}: say how in MAKERS"
        return self.id_in(self.make("POST", self.url(endpoint.path), self.body(endpoint)))

    def make(self, method: str, url: str, body=None, **kwargs) -> dict:
        response = self.call(method, url, json=body, **kwargs) if body is not None else (
            self.call(method, url, **kwargs)
        )
        assert response.status_code < 300, f"{method} {url} {body}: {response.status_code} {response.text}"
        return response.json()

    @staticmethod
    def id_in(answer):
        while isinstance(answer, dict) and "id" not in answer:
            answer = next((v for v in answer.values() if isinstance(v, dict)), None)
        return answer and answer["id"]

    def url(self, path: str, on: dict | None = None) -> str:
        """``/batches/{batch_id}/tasks`` with the ids of things that exist."""
        done = ""
        for part in path.strip("/").split("/"):
            if part.startswith("{"):
                template = path[: path.index(part) + len(part)]
                other = (on or {}).get(part.strip("{}"))
                done += f"/{self.one(other) if other else self.part(template)}"
            else:
                done += f"/{part}"
        return done

    def part(self, template: str):
        """What to write for the last ``{...}`` of a path."""
        if template in PARTS:
            made = PARTS[template]
            return made(self) if callable(made) else self.one(made)
        return self.one(template.rsplit("/", 1)[0])

    def body(self, endpoint: Endpoint) -> dict:
        """The least the endpoint takes."""
        needs = NEEDS.get(endpoint.name, {})
        for (name, field), values in VALUES.items():
            if name == endpoint.name and field in endpoint.body.get("required", []):
                needs = {**needs, field: (values(self) if callable(values) else values)[0]}
        return {**self.fill(endpoint.body), **(needs(self) if callable(needs) else needs)}

    def fill(self, schema: dict, row: int = 0) -> dict:
        """What the type calls required; another ``row`` of a list is about something else."""
        plain = resolve(schema)
        if plain.get("type") == "array":
            return [self.fill(plain["items"])]
        return {
            name: self.values(name, plain["properties"][name])[row if name == "key" else 0]
            for name in plain.get("required", [])
        }

    def values_of(self, endpoint: Endpoint, path: tuple, schema: dict) -> list:
        """What to type into this field of this endpoint."""
        known = VALUES.get((endpoint.name, ".".join(path)))
        if known:
            return list(known(self) if callable(known) else known)
        return self.values(path[-1], schema)

    def values(self, name: str, schema: dict) -> list:
        """What to type into a field, the most ordinary value first."""
        if name in THINGS and resolve(schema).get("type") == "integer":
            return [self.one(THINGS[name]), 987654]
        if name == "name" and "enum" not in resolve(schema):
            self.named += 1
            return [f"Thing {self.named}", *values_for(name, schema)]
        plain = resolve(schema)
        if plain.get("type") == "array" and resolve(plain.get("items", {})).get("properties"):
            return [[self.fill(plain["items"])], [self.fill(plain["items"]), self.fill(plain["items"], 1)]]
        if plain.get("properties"):
            return [self.fill(plain)]
        return values_for(name, schema)


def paths_of(schema: dict, depth: int = 0):
    """Every field, also those of a row in a list: ``("hops", "alpha")``."""
    for name, field in resolve(schema).get("properties", {}).items():
        yield (name,), field
        inner = resolve(field)
        if inner.get("type") == "array":
            inner = resolve(inner.get("items", {}))
        if inner.get("properties") and depth < 2:
            for path, deeper in paths_of(inner, depth + 1):
                yield (name, *path), deeper


def picture() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 30), "red").save(out, format="JPEG")
    return out.getvalue()
