"""Nothing a brewer enters is lost or changed on the way.

Every endpoint that writes something is sent every field its schema takes, with
ordinary and odd values, and what the app shows afterwards has to be what was sent.
A value the app cannot keep has to be refused with a message; an answer in the five
hundreds is always a fault.

The endpoints and the fields are read out of the app, so a new one is tried by
itself. When one fails here, it is one of these:

* a real fault: the entry is dropped, cut, rounded, moved or replaced;
* the check does not know what to work on or what to type: say so in
  ``tests/entries_world.py`` (``MAKERS``, ``PARTS``, ``WORDS``, ``NEEDS``);
* the app means to do it: add a line with the reason to one of the lists below.
"""

import re
from pathlib import Path

import pytest

from tests.entries_world import (
    ENDPOINTS,
    ON,
    READS,
    World,
    nullable,
    paths_of,
    resolve,
    same,
    sqlite_engine,
)

#: Nothing is entered here: it works something out, shows what would happen, starts
#: something, or signs somebody in.
KEEPS_NOTHING = {
    "POST /recipes/{recipe_id}/scale": "shows what the scaled recipe would be",
    "POST /recipes/{recipe_id}/make-it-mine/figures": "figures of a draft",
    "POST /batches/{batch_id}/packaging-check": "what the sheet warns of before it is saved",
    "POST /recipes/{recipe_id}/share": "shows what would be shared, or sends it to the collection",
    "POST /recipes/export/beerxml": "a file",
    "POST /batches/{batch_id}/fermentation/readings/delete": "says which readings to delete",
    "POST /devices/{device_id}/calibration/apply": "says which readings to work out again",
    "POST /auth/token": "signs in",
    "POST /auth/logout": "signs out",
    "POST /setup/restore": "says whose turn it is",
    "POST /yeasts/calculate-viability": "a calculator",
    "POST /suppliers/{supplier_id}/scrape": "reads a shop",
    "POST /supplier-products/{product_id}/refresh-details": "reads a shop",
    "POST /batches/{batch_id}/notifications/alarm": "a message to a phone",
    "POST /notifications/test": "a message to a phone",
    "POST /supplier-products/refresh-missing-images": "reads a shop",
    "POST /suppliers/{supplier_id}/match-all": "says how to match",
    "POST /video-library/admin/sync": "reads YouTube",
    "POST /ai/admin/test": "asks the provider",
    "POST /ai/chats/{chat_id}/stop": "stops an answer",
    "POST /ai/proposals/{proposal_id}/dismiss": "a button",
    "POST /ai/proposals/{proposal_id}/accept": "a button",
    "POST /batches/{batch_id}/fermentation/plan/take-over": "a button",
    "POST /demo": "fills an empty app with examples",
    "POST /backup": "makes a file", "POST /backup/undo": "a button",
    "POST /backup/uploads": "how large the file is", "PUT /backup/uploads/{name}": "a file",
    "POST /backup/uploads/{name}/restore": "a button",
}

#: Kept as something else than it was entered as, or needing a file, a sign-in or a
#: service: the tests in the file named hold those.
ELSEWHERE = {
    "POST /batches/{batch_id}/consume-ingredients": "test_inventory_management.py",
    "POST /batches/{batch_id}/return-ingredients": "test_stock_item_delete_used.py",
    "POST /batches/{batch_id}/change-taken": "../test_modules/test_stock_at_brew.py",
    "PATCH /batches/{batch_id}/ingredient-sourcing": "test_inventory_management.py",
    "PATCH /batches/{batch_id}/ingredient-stock": "test_stock_suggestions_250.py",
    "PATCH /batches/{batch_id}/ingredients/{kind}/{ingredient_id}": "test_batch_planning_amounts.py",
    "POST /batches/{batch_id}/scale": "test_batch_planning_amounts.py",
    "POST /recipes/{recipe_id}/scale/apply": "test_recipe_scaling.py",
    "POST /recipes/{recipe_id}/make-it-mine": "test_make_it_mine.py",
    "POST /batches/{batch_id}/fermentation/readings/exclude": "test_fermentation_reading_exclude.py",
    "PUT /batches/{batch_id}/schedule": "test_batch_schedule.py",
    "PUT /batches/{batch_id}/right-final-gravity": "test_stuck_beer.py",
    "PUT /batches/{batch_id}/tasks/reorder": "test_batch_tasks.py",
    "PUT /mash/{profile_id}/steps/order": "test_mash_profiles.py",
    "POST /mash/from-template/{template_id}": "test_mash_profiles.py",
    "PUT /devices/{device_id}/calibration": "test_device_calibration.py",
    "POST /ingest/ispindel": "test_device_ingest.py",
    "PUT /settings": "test_settings.py",
    "PATCH /settings": "test_settings.py",
    "POST /auth/register": "test_users.py",
    "POST /setup/account": "test_setup.py",
    "POST /shared-recipes/{slug}/copy": "test_shared_recipes.py",
    "POST /beer-styles/bulk-import": "test_beer_styles_bulk_import.py",
    "POST /substitutes/bulk-import": "test_rest_contract_233_yeast_library.py",
    "POST /recipes/import/beerxml": "test_beerxml_endpoints.py",
    "POST /references/import": "test_references.py",
    "POST /suppliers/{supplier_id}/import-csv": "test_supplier_import.py",
    "POST /suppliers/{supplier_id}/import-json": "test_supplier_import.py",
    "POST /imports/brewfather": "test_brewfather_import.py",
    "POST /inventory/orders/import": "test_order_import_688.py",
    "POST /inventory/orders/rename": "test_orders_715_722_719.py",
    "POST /inventory/orders/{order_reference}/attachments": "test_order_attachments.py",
    "POST /recipes/{recipe_id}/attachments": "test_recipe_attachments.py",
    "PUT /journal/entries/{entry_id}/photos/{photo_id}": "test_journal.py",
    "PATCH /journal/photos/{photo_id}": "test_journal.py",
    "POST /journal/photos/{photo_id}/read": "test_journal_reading.py",
    "POST /supplier-products/from-url": "test_product_from_url.py",
    "POST /supplier-products/{product_id}/price-history": "test_styles_supplier_products_536.py",
    "POST /supplier-products/{product_id}/add-alias": "test_catalogue_api_416.py",
    "POST /suppliers/{supplier_id}/products/{product_id}/match": "test_shopping_followups_607.py",
    "POST /suppliers/{supplier_id}/products/{product_id}/link": "test_styles_supplier_products_536.py",
    "POST /video-library/admin/channels": "test_video_library.py",
    "PUT /ai/photo-consent": "test_journal_reading.py",
    "POST /ai/chat": "test_ai_chat.py",
}

#: Where to look afterwards, when it is not the thing itself.
READ_AT = {
    "PUT /mash/steps/{step_id}": "/mash/{profile_id}/steps",
    "POST /batches/{batch_id}/brew-again/recipe": "/recipes",
    "POST /recipes/{recipe_id}/version": "/recipes/{recipe_id}/versions",
}

#: The same entry under another name, or in another place.
SHOWN_AS = {
    ("PUT /batches/{batch_id}/status", "notes"): "/batches/{batch_id}/workflow notes",
    ("POST /batches/{batch_id}/package", "notes"): "/batches/{batch_id}/workflow notes",
    ("POST /inventory/wanted/{item_id}/order", "supplier_id"): "ordered_from_supplier_id",
    ("POST /inventory/wanted/{item_id}/receive", "unit"): "received_unit",
    **{
        ("POST /inventory/wanted/{item_id}/receive", name): f"/inventory/transactions {name}"
        for name in ("lot_number", "expiry_date", "manufacture_date")
    },
    ("POST /inventory/wanted/{item_id}/receive", "notes"): "/inventory/transactions notes",
    ("POST /water-profiles/{profile_id}/duplicate", "new_name"): "name",
    ("PATCH /beer-styles/{style_id}/fact-check", "notes"): "fact_check_notes",
    ("PATCH /beer-styles/{style_id}/fact-check", "status"): "fact_check_status",
}

#: A figure is kept to this many decimals, which is finer than anybody measures or
#: pays: money to the cent (what a malt costs per unit to four), a temperature,
#: a pressure, a percentage, a colour, IBU and ppm to the hundredth.
DECIMALS = {
    **dict.fromkeys((
        "price", "estimated_cost", "order_cost", "order_cost_gross", "total_cost", "temperature", "pressure_psi",
        "abv_min", "abv_max", "ibu_min", "ibu_max", "color_min_ebc", "color_max_ebc", "color_min_srm",
        "color_max_srm", "calcium", "magnesium", "sodium", "chloride", "sulfate", "bicarbonate", "ph",
        "total_alkalinity", "residual_alkalinity", "alpha_acid", "match_confidence",
    ), 2),
    **dict.fromkeys(("og_min", "og_max", "fg_min", "fg_max", "package_size_value"), 3),
    "cost_per_unit": 4,
    "price_per_unit": 8, "unit_cost": 8,
}


def _inside(sent, back):
    """Added to what was there, with a word on when it was written."""
    return str(sent or "").strip() in str(back or "")


def _one_line(sent, back):
    return same(" ".join(str(sent or "").split()), back)


def _order_number(sent, back):
    """An order's number stands in the address of its page, where a "/" would end it."""
    return same(sent, back) or same(re.sub(r"[/\\\\?#%]", "-", str(sent or "")), back)


#: What the app is meant to do with an entry instead of giving it back as it is: how
#: it should look then, or why there is nothing to compare. It is sent all the same:
#: an answer in the five hundreds is a fault here too.
EXPECTED = {
    ("*", "base"): "what the page showed, to notice that somebody else changed it",
    ("*", "expected_quantity"): "what the page showed, to notice that somebody else changed it",
    ("POST /mash/{profile_id}/steps", "mash_id"): "the path says which mash",
    ("PUT /mash/steps/{step_id}", "mash_id"): "a step stays with its mash",
    ("POST /suppliers/{supplier_id}/scraper-config", "supplier_id"): "the path says which shop",
    ("POST /substitutes/groups", "entries.group_id"): "the group is the one being made",
    ("POST /substitutes/groups/{group_id}/entries", "group_id"): "the path says which group",
    ("POST /devices", "brewfather_url"): "holds a key, so it is only shown masked",
    ("PUT /devices/{device_id}", "brewfather_url"): "holds a key, so it is only shown masked",
    ("PUT /notifications/settings", "access_token"): "a key is never shown again",
    ("PUT /video-library/admin/settings", "api_key"): "a key is never shown again",
    ("PUT /ai/admin/settings", "api_key"): "a key is never shown again",
    ("PUT /users/{user_id}", "password"): "a password is never shown again",
    ("PUT /users/{user_id}", "current_password"): "only looked at",
    ("PUT /batches/{batch_id}", "style_id"): "the style itself is shown, with its name",
    ("POST /batches/{batch_id}/package", "fg_is_last_reading"): "where the FG in the box came from",
    ("PUT /batches/{batch_id}/status", "from_status"): "what the page showed",
    ("PUT /batches/{batch_id}/status", "today"): "what day it is where the brewer is",
    ("PUT /batches/{batch_id}/status", "brew_date"): "today, wherever that is; no other day is taken",
    ("PUT /batches/{batch_id}", "status"): "has an endpoint of its own; this one says so",
    ("POST /batches/{batch_id}/steps", "wait_ends_on"): "the day of the reminder, not of the step",
    ("POST /batches/{batch_id}/steps", "only_new"): "whether a record that is there may be changed",
    ("POST /batches/{batch_id}/brew-again/recipe", "amounts"): "which amounts to copy",
    ("POST /inventory/wanted", "estimated_currency"): "the estimate is changed into euros",
    ("POST /inventory/wanted/from-product/{product_id}", "pack_amount"): "which pack: sets the price and the unit",
    ("POST /inventory/wanted/from-product/{product_id}", "pack_unit"): "which pack: sets the price and the unit",
    ("PUT /inventory/items/{item_id}", "unit_factor"): "how the stock is counted over to a new unit",
    ("POST /inventory/stock-count", "note"): "goes into the note of every line that was counted",
    ("POST /inventory/transactions/adjust", "reason"): "stands in the note",
    ("POST /inventory/transactions/adjust", "notes"): _inside,
    ("POST /inventory/transactions/use", "unit"): "counted over to the unit of the stock item",
    ("POST /inventory/transactions/adjust", "unit"): "counted over to the unit of the stock item",
    ("POST /inventory/transactions/adjust", "new_quantity"): "what is written down is the difference",
    ("POST /batches", "batch_size"): lambda sent, back: same(sent, back) or sent == 0,  # not filled in
    ("POST /batches", "recipe_id"): "a batch gets a copy of the recipe",
    ("POST /beer-styles", "is_custom"): "a style somebody adds is their own",
    ("POST /inventory/transactions/use", "quantity"): lambda sent, back: same(-sent, back),
    ("POST /inventory/transactions", "unit"): "counted over to the unit of the stock item",
    ("POST /inventory/transactions/purchase", "unit"): "counted over to the unit of the stock item",
    ("PUT /inventory/transactions/{transaction_id}", "unit"): "of the amount that is sent with it",
    ("POST /inventory/wanted/{item_id}/order", "notes"): _inside,
    ("POST /inventory/wanted/{item_id}/ship", "notes"): _inside,
    ("POST /inventory/wanted/{item_id}/receive", "rest"): "what happens to the rest of the line",
    ("POST /inventory/wanted/{item_id}/receive", "storage_location"): "where the stock item is kept",
    ("POST /inventory/wanted/{item_id}/receive", "create_stock_item"): "whether to add it to the stock list",
    ("POST /inventory/wanted/{item_id}/receive", "price_paid"): "says what the price is of",
    ("POST /inventory/wanted/{item_id}/receive", "unit_cost"): "counted over to the unit of the stock item",
    ("*", "order_reference"): _order_number,
    ("POST /video-library/videos/{video_id}/progress", "*"): "how far a video was watched, by the second",
    **{
        (f"{method} /journal/entries/{{entry_id}}", name): _one_line
        for method in ("PUT", "PATCH")
        for name in ("drink_name", "brewery", "style", "hops", "place", "trip")
    },
}

#: "Nothing" sent for one of these does not empty it, as it cannot be empty.
NEVER_EMPTY = {
    ("PUT /recipes/{recipe_id}", "beverage_type"),
    ("PATCH /recipes/{recipe_id}/attachments/{attachment_id}", "category"),
    ("PUT /inventory/transactions/{transaction_id}", "currency"),
    ("PUT /inventory/wanted/{item_id}", "category"),
    ("PUT /inventory/wanted/{item_id}", "priority"),
    ("PUT /inventory/wanted/{item_id}", "status"),
    ("PUT /notifications/settings", "enabled"),
    ("PUT /notifications/settings", "events"),
    ("PATCH /video-library/videos/{video_id}/state", "favourite"),
    ("PATCH /video-library/videos/{video_id}/state", "watch_later"),
    ("PATCH /video-library/videos/{video_id}/state", "status"),
    ("PUT /video-library/admin/settings", "nightly_sync"),
    ("PATCH /beer-styles/{style_id}/fact-check", "notes"),
    ("PUT /ai/admin/settings", "enabled"),
    ("PUT /ai/admin/settings", "daily_limit"),
}

#: Saves the whole thing: a field that is not sent is a field that was emptied.
REPLACES = {
    "PUT /inventory/hops/{hop_id}",
    "PUT /inventory/miscs/{misc_id}",
    "PUT /inventory/yeasts/{yeast_id}",
    "PUT /inventory/fermentables/{fermentable_id}",
    "PUT /recipes/{recipe_id}",
    "PUT /recipes/{recipe_id}/ingredients/hops/{ingredient_id}",
    "PUT /recipes/{recipe_id}/ingredients/fermentables/{ingredient_id}",
    "PUT /recipes/{recipe_id}/ingredients/miscs/{ingredient_id}",
    "PUT /recipes/{recipe_id}/ingredients/yeasts/{ingredient_id}",
    "PUT /style-guidelines/{guideline_id}",
    "PUT /references/{reference_id}",
}

#: When it was saved, which is another moment each time.
SAVED_AT = ("updated_at", "verified_at", "last_seen_at")

MISSING = object()


def merged(world, schema, wanted: dict) -> dict:
    """A body with these ``{path: value}``, and what a row needs beside them."""
    body: dict = {}
    deeper: dict = {}
    for path, value in wanted.items():
        if len(path) == 1:
            body[path[0]] = value
        else:
            deeper.setdefault(path[0], {})[path[1:]] = value
    for name, inside in deeper.items():
        inner = resolve(resolve(schema)["properties"][name])
        rows = inner.get("type") == "array"
        inner = resolve(inner["items"]) if rows else inner
        row = {**world.fill(inner), **merged(world, inner, inside)}
        body[name] = [row] if rows else row
    return body


def at(value, path):
    for name in path:
        if isinstance(value, list):
            value = value[0] if value else None
        if not isinstance(value, dict) or name not in value:
            return MISSING
        value = value[name]
    return value


def objects(doc):
    if isinstance(doc, dict):
        yield doc
        doc = list(doc.values())
    if isinstance(doc, list):
        for value in doc:
            yield from objects(value)


class Try:
    """One endpoint, tried with one thing after another."""

    def __init__(self, world, endpoint):
        self.world, self.endpoint = world, endpoint
        self.url = world.url(endpoint.path, ON.get(endpoint.name))
        self.least = world.body(endpoint)
        self.values = {
            path: [*world.values_of(endpoint, path, schema), *([None] if nullable(schema) else [])]
            for path, schema in paths_of(endpoint.body)
        }
        self.taken = {path: 0 for path in self.values}
        self.found: dict = {}

    def about(self, table, path):
        """What a table says of a field: by its whole name, its own, or for all."""
        for endpoint in (self.endpoint.name, "*"):
            for name in (".".join(path), path[-1], "*"):
                if (endpoint, name) in table:
                    return table[endpoint, name]
        return None

    def kept(self, path, sent, back):
        rule = self.about(EXPECTED, path)
        if callable(rule):
            return rule(sent, back)
        if sent is None and self.may_stay(path):
            return True
        decimals = DECIMALS.get(path[-1])
        if decimals and isinstance(sent, (int, float)) and not isinstance(sent, bool) and back is not None:
            return abs(float(back) - sent) <= 0.5001 * 10 ** -decimals
        return same(sent, back)

    def may_stay(self, path):
        """Nothing sent to something new is "not filled in", and gets the default."""
        return self.endpoint.method == "post" or (self.endpoint.name, ".".join(path)) in NEVER_EMPTY

    def say(self, path, what):
        self.found.setdefault(".".join(path), []).append(what)

    def send(self, wanted: dict):
        body = {**self.least, **merged(self.world, self.endpoint.body, wanted)}
        if self.endpoint.in_the_address:
            typed = {name: value for name, value in body.items() if value is not None}
            return self.world.call(self.endpoint.method, self.url, params=typed)
        return self.world.call(self.endpoint.method, self.url, json=body)

    # --- where the answer is --------------------------------------------- #

    def read_again(self, answer):
        """The thing as the app shows it: in the answer, and asked for afterwards."""
        name, path = self.endpoint.name, self.endpoint.path
        number = self.world.id_in(answer)
        if self.endpoint.method != "post" and self.url.rsplit("/", 1)[1].isdigit():
            number = int(self.url.rsplit("/", 1)[1])
        if number is None:
            number = next((int(p) for p in reversed(self.url.split("/")) if p.isdigit()), None)
        yield "the answer", number, answer
        for (whose, _field), shown in SHOWN_AS.items():
            if whose == name and " " in shown:
                other = shown.split()[0]
                yield f"GET {other}", None, self.world.call("get", self.world.url(other, ON.get(name))).json()
        template = READ_AT.get(name)
        below = f"{path}/{{"
        if template:
            url = self.world.url(template)
        elif self.endpoint.method == "post" and number is not None and any(
            r.startswith(below) and r.endswith("}") and "/" not in r[len(below):] for r in READS
        ):
            template, url = f"{path}/{{id}}", f"{self.url}/{number}"
        else:
            template, url = path, self.url
            while template and template not in READS:
                template, url = template.rsplit("/", 1)[0], url.rsplit("/", 1)[0]
        if template:
            again = self.world.call("get", url)
            yield f"GET {template}", number, again.json() if again.status_code == 200 else None

    def shown(self, path, answers):
        renamed = SHOWN_AS.get((self.endpoint.name, ".".join(path)))
        if renamed:
            place, _, name = renamed.rpartition(" ")
            path = (name,)
            if place:
                answers = [a for a in answers if a[0] == f"GET {place}"]
        keys: set = set()
        for place, number, doc in answers:
            keys = keys or {k for o in objects(doc) if o.get("id") == number for k in o}
            mine = [
                o for o in objects(doc)
                if at(o, path) is not MISSING and (number is None or o.get("id", number) == number)
            ]
            if mine:
                yield place, at(max(mine, key=lambda o: len(keys & set(o))), path)

    # --- the tries --------------------------------------------------------- #

    def attempt(self, wanted: dict, first: dict | None = None):
        """Send these fields together; what is refused or wrong, one by one."""
        if not wanted:
            return
        with self.world.try_out():
            if first:
                self.send(first)
            answer = self.send(wanted)
            answers = list(self.read_again(answer.json())) if answer.status_code < 300 else []
        if answer.status_code >= 300:
            if len(wanted) > 1:
                named: set = set()
                detail = answer.json().get("detail")
                for error in detail if isinstance(detail, list) else []:
                    loc = tuple(p for p in error["loc"][1:] if isinstance(p, str))
                    named |= {p for p in wanted if p == loc[:len(p)] and error["msg"]}
                if named:  # refused by name, with a message: that is as it should be
                    self.attempt({p: v for p, v in wanted.items() if p not in named}, first)
                    return
                items = list(wanted.items())
                self.attempt(dict(items[: len(items) // 2]), first)
                self.attempt(dict(items[len(items) // 2:]), first)
                return
            path, value = next(iter(wanted.items()))
            if answer.status_code >= 500:
                self.say(path, f"{value!r:.40}: {answer.status_code}")
            elif not answer.json().get("detail"):
                self.say(path, f"{value!r:.40}: refused without a word")
            return
        for path, value in wanted.items():
            seen = list(self.shown(path, answers))
            if isinstance(self.about(EXPECTED, path), str):
                self.taken[path] += 1
                continue
            wrong = [(place, back) for place, back in seen if not self.kept(path, value, back)]
            if (wrong or not seen) and len(wanted) > 1:
                self.attempt({path: value}, first)
                continue
            self.taken[path] += 1
            if not seen:
                self.say(path, "is not shown anywhere")
            for place, back in wrong:
                self.say(path, f"{value!r:.40} is {back!r:.40} in {place}")

    def everything(self):
        with self.world.try_out():
            first = self.send({})
        if first.status_code >= 300:
            return {"cannot be tried": [f"{self.least} -> {first.status_code} {first.text[:300]}"]}
        groups: dict = {}
        for path, values in self.values.items():
            groups.setdefault(path[:-1], {})[path] = values
        for group in groups.values():
            filled = {p: v[0] for p, v in group.items()} if self.endpoint.method != "post" else None
            for n in range(max(map(len, group.values()))):
                wanted = {p: v[n] for p, v in group.items() if n < len(v) and v[n] is not None}
                self.attempt(wanted)
            self.attempt({p: None for p, v in group.items() if v[-1] is None}, filled)
        for path, times in self.taken.items():
            if not times and not isinstance(self.about(EXPECTED, path), str):
                self.say(path, "no value was taken")
        return self.found

    def saved_again(self):
        """What changes when it is saved once more with nothing else filled in."""
        for path, values in self.values.items():
            if len(path) == 1 and path[0] not in self.least:
                self.send({path: values[0]})
        before = [(place, dict(leaves(doc))) for place, _, doc in self.read_again({})]
        self.send({})
        after = [dict(leaves(doc)) for _, _, doc in self.read_again({})]
        return [
            f"{'.'.join(map(str, path))}: {was[path]!r:.40} is {now.get(path)!r:.40} in {place}"
            for (place, was), now in zip(before, after) for path in was
            if was[path] != now.get(path) and path[-1] not in SAVED_AT
        ]


def leaves(doc, path=()):
    """Every single value in an answer, with the way to it."""
    if isinstance(doc, (dict, list)):
        for name, value in doc.items() if isinstance(doc, dict) else enumerate(doc):
            yield from leaves(value, (*path, name))
    else:
        yield path, doc


# --------------------------------------------------------------------------- #
# The tests
# --------------------------------------------------------------------------- #

NAMES = {endpoint.name for endpoint in ENDPOINTS}
TRIED = [
    endpoint for endpoint in ENDPOINTS
    if not endpoint.name.startswith("POST /calculators/")  # work something out and keep nothing
    and endpoint.name not in KEEPS_NOTHING and endpoint.name not in ELSEWHERE
]


@pytest.fixture(scope="module")
def brewery():
    engine = sqlite_engine()
    world = World(engine)
    yield world
    world.close()
    engine.dispose()


@pytest.fixture
def world(brewery):
    with brewery.open():
        yield brewery


@pytest.fixture(autouse=True)
def setup_and_teardown():
    """Instead of the one in conftest: making every table anew for every endpoint
    would take most of the time, and nothing here is on that database."""


@pytest.mark.parametrize("endpoint", TRIED, ids=repr)
def test_what_is_entered_is_what_is_shown_afterwards(world, endpoint):
    assert not endpoint.form, "takes a file: name the test that holds it in ELSEWHERE"
    faults = Try(world, endpoint).everything()
    assert not faults, "\n" + "\n".join(
        f"{endpoint}  {field}: {fault}" for field, found in faults.items() for fault in found
    )


CHANGES_A_PART = [
    e for e in TRIED
    if e.method != "post" and e.name not in REPLACES and len(e.body.get("properties", {})) > 1
]


@pytest.mark.parametrize("endpoint", CHANGES_A_PART, ids=repr)
def test_a_field_that_is_not_sent_stays_as_it_was(world, endpoint):
    with world.try_out():
        changed = Try(world, endpoint).saved_again()
    assert not changed, f"{endpoint}\n" + "\n".join(changed)


def test_every_exception_is_still_about_something():
    """An exception for an endpoint or a field that is gone would hide the next one."""
    listed = [*KEEPS_NOTHING, *ELSEWHERE, *READ_AT, *REPLACES]
    listed += [name for table in (SHOWN_AS, EXPECTED, NEVER_EMPTY) for name, _ in table if name != "*"]
    assert not {name for name in listed if name not in NAMES}

    fields = {
        endpoint.name: {".".join(path) for path, _ in paths_of(endpoint.body)} for endpoint in ENDPOINTS
    }
    fields["*"] = set().union(*fields.values())
    gone = {
        (name, field) for table in (SHOWN_AS, EXPECTED, NEVER_EMPTY) for name, field in table
        if field != "*" and field not in fields[name]
    }
    assert not gone


def test_what_is_held_elsewhere_is_held_there():
    here = Path(__file__).parent
    for name, file in ELSEWHERE.items():
        assert (here / file).is_file(), f"{name}: there is no {file}"
        # "/batches/{batch_id}/scale" is written there as f"/batches/{batch['id']}/scale".
        last = next(part for part in reversed(name.split("/")) if not part.startswith("{"))
        assert last in (here / file).read_text(), f"{name}: {file} does not mention {last}"
