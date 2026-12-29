"""The brewer's stock always adds up, whatever is done and in whatever order.

Each case plays a brewer for some 40 steps through the real API: he buys,
corrects, counts, orders and receives, plans batches, takes their ingredients on
brew day, changes his mind, packages, archives and deletes. Beside it the test
keeps books of its own (``Books``): plain sums of what was sent, in grams,
millilitres, pieces and packs, worked out without any code of the app. After
every step the app has to agree with them.

What is held against the app, and where it promises it:

- An item holds the sum of its movements, on the list, on its page and in its
  history (``Database/Models/stock_ledger.py``), and what came in, less what
  went out, is what the books say.
- An ingredient kept as several items is taken from all of them. None goes
  below nothing while another has some, and going below nothing is said
  (documents/features/INVENTORY_MANAGEMENT.md, #342).
- A line is taken once, however often it is sent. Putting back gives each item
  what was taken from it, once. A changed amount moves only the difference (#242).
- A phase, a size or an amount changed in a batch moves no stock by itself.
- A deleted batch gives back what it took when asked to, else it stays used (#238).
- The stock's value is what is there at the price paid for it: the newest
  purchases, as the oldest are used first (#438). The cost report and the
  Spending page count each purchase and each order line once (#226, #271).

Not promised, so not checked: stock is not reserved for a planned batch, two
planned batches both see the same bag (#381), and a batch shows no cost (#327).

A failing case prints its seed and every step up to the fault. To look for more,
raise ``SEEDS`` or ``STEPS``.
"""

import random
from collections import namedtuple

import pytest
from sqlalchemy import text

from Database.Models.Suppliers.supplier import ScrapingSupplier
from database import get_db, get_session_local
from main import app
from Services.currency_service import DEFAULT_RATES

SEEDS = range(1, 5)
STEPS = 40

#: What one of each unit is, in the unit the books are kept in. An ounce is
#: 28.349523125 g and a pound 453.59237 g (international avoirdupois, 1959).
UNITS = {
    "g": ("g", 1), "kg": ("g", 1000), "oz": ("g", 28.349523125), "lb": ("g", 453.59237),
    "ml": ("ml", 1), "l": ("ml", 1000), "L": ("ml", 1000),
    "pcs": ("pcs", 1), "items": ("pcs", 1), "item": ("pcs", 1), "pkg": ("pkg", 1),
}

#: name: category, what its stock items are counted in, about how much is bought.
INGREDIENTS = {
    "Test pale malt": ("fermentable", ("kg", "g"), 6000),
    "Test wheat malt": ("fermentable", ("lb",), 900),
    "Test hop": ("hop", ("g", "oz"), 120),
    "Test acid": ("misc", ("ml", "L"), 15),
    "Test tablet": ("misc", ("pcs", "pcs"), 4),
    "Test salt": ("misc", ("g",), 10),
    "Test yeast": ("yeast", ("pkg", "pkg"), 3),
}

RECIPE = {
    "name": "Test bitter", "type": "All Grain", "brewer": "", "asst_brewer": "", "version": 1,
    "batch_size": 20, "boil_size": 25, "boil_time": 60, "efficiency": 72,
    "fermentables": [
        {"name": "Test pale malt", "type": "Grain", "color": 5, "amount": 5},
        {"name": "Test wheat malt", "type": "Grain", "color": 4, "amount": 0.4},
    ],
    "hops": [
        {"name": "Test hop", "alpha": 6, "amount": 60, "use": "Boil", "time": 60},
        {"name": "Test hop", "alpha": 6, "amount": 40, "use": "Dry Hop", "time": 3},
    ],
    "yeasts": [{"name": "Test yeast", "type": "Ale", "form": "Dry", "amount": 2, "amount_is_weight": False}],
    "miscs": [
        {"name": "Test acid", "type": "Acid", "use": "Mash", "amount": 6.5, "amount_is_weight": False,
         "display_amount": "6.5 ml"},
        {"name": "Test tablet", "type": "Fining", "use": "Boil", "amount": 2, "display_amount": "2 items"},
        {"name": "Test salt", "type": "Water Agent", "use": "Mash", "amount": 4, "amount_is_weight": True},
    ],
}

KIND_IN_URL = {"fermentable": "fermentables", "hop": "hops", "misc": "miscs", "yeast": "yeasts"}

#: The rates without the internet, which no test has: the stock is valued in euros.
IN_EURO = {"EUR": 1, "CZK": float(DEFAULT_RATES["CZK"])}

#: Amounts agree to a hundredth of a gram, millilitre, piece or pack.
CLOSE = 0.01


def base(quantity, unit):
    """``quantity`` in the unit the books are kept in."""
    return quantity * UNITS[unit][1]


class Item:
    """One stock item in the books."""

    def __init__(self, name, unit):
        self.name, self.unit = name, unit
        self.held = 0.0
        self.in_use = True
        self.bought = {}  # id of the purchase: [amount, price of one g/ml/piece/pack]

    @property
    def average(self):
        """Of the newest purchases that make up what is held; the last one's when nothing is."""
        purchases = [self.bought[key] for key in sorted(self.bought, reverse=True)]
        if not purchases:
            return None
        if self.held <= CLOSE / 1000:
            return purchases[0][1]
        left, amount, paid = self.held, 0, 0
        for quantity, price in purchases:
            there = min(quantity, left)
            left, amount, paid = left - there, amount + there, paid + there * price
        return paid / amount

    @property
    def value(self):
        return max(self.held, 0) * (self.average or 0) if self.in_use else 0


#: What a line of a batch took: how much in all, and from which items.
Taken = namedtuple("Taken", "amount, unit, shares")


class Batch:
    def __init__(self, status="planning"):
        self.status = status
        self.taken = {}  # (kind, id of the line): Taken
        self.by_hand = {}  # id of the stock item: amount
        self.chosen = {}  # name of the ingredient: the stock item the brewer says it is


class Books:
    """The brewer, the app they use, and what the books say it should hold."""

    def __init__(self, client, rng, supplier_id):
        self.client, self.rng, self.supplier_id = client, rng, supplier_id
        self.items, self.batches = {}, {}
        self.orders = {}  # id of the order line: what it cost
        self.currency = {}  # id of a purchase: what it was paid in
        self.received = {}  # id of a received line: (item, purchase)
        self.recipe_id = self.ask("post", "/recipes", RECIPE)["id"]
        for name, (_, units, _) in INGREDIENTS.items():
            for unit in units:
                self.new_item(name, unit)

    # -- the app ----------------------------------------------------------

    def ask(self, method, url, body=None, status=(200, 201, 204)):
        answer = getattr(self.client, method)(url, **({} if body is None else {"json": body}))
        assert answer.status_code in ((status,) if isinstance(status, int) else status), (
            f"{method} {url} {body}: {answer.status_code} {answer.text}"
        )
        return answer.json() if answer.content else None

    def levels(self):
        """What the list of stock items says, in the books' units."""
        listed = self.ask("get", "/inventory/items?active_only=false&limit=500")
        return {i["id"]: base(i["current_stock"], i["default_unit"]) for i in listed}

    def lines(self, batch_id):
        return self.ask("get", f"/batches/{batch_id}/stock")

    # -- choosing ---------------------------------------------------------

    def some_item(self, in_use=True):
        found = [i for i, item in self.items.items() if item.in_use or not in_use]
        return self.rng.choice(found)

    def some_batch(self, *statuses):
        found = [i for i, b in self.batches.items() if not statuses or b.status in statuses]
        return self.rng.choice(found) if found else None

    def some_amount(self, name, times=1.0):
        """An amount as somebody types it, in any unit the item can be counted in."""
        usual = INGREDIENTS[name][2] * times * self.rng.uniform(0.3, 1.5)
        kind = UNITS[INGREDIENTS[name][1][0]][0]
        unit = self.rng.choice([u for u in ("g", "kg", "oz", "lb", "ml", "L", "pcs", "pkg") if UNITS[u][0] == kind])
        digits = 0 if kind in ("pcs", "pkg") else self.rng.choice((1, 3))
        return max(round(usual / UNITS[unit][1], digits), 1 if digits == 0 else 0.1), unit

    # -- the shelf --------------------------------------------------------

    def new_item(self, name=None, unit=None):
        name = name or self.rng.choice(list(INGREDIENTS))
        unit = unit or self.rng.choice(INGREDIENTS[name][1])
        made = self.ask("post", "/inventory/items", {
            "name": name, "category": INGREDIENTS[name][0], "default_unit": unit})
        self.items[made["id"]] = Item(name, unit)
        return f"new item {made['id']}: {name} in {unit}"

    def buy(self):
        item_id = self.some_item(in_use=False)
        item = self.items[item_id]
        quantity, unit = self.some_amount(item.name)
        cost, currency = self.rng.choice((0, 0.0375, 1.45, 3.9)), self.rng.choice(("EUR", "EUR", "CZK"))
        made = self.ask("post", "/inventory/transactions/purchase", {
            "stock_item_id": item_id, "quantity": quantity, "unit": unit, "unit_cost": cost, "currency": currency})
        item.bought[made["id"]] = [base(quantity, unit), cost * IN_EURO[currency] / UNITS[unit][1]]
        self.currency[made["id"]] = currency
        item.held += base(quantity, unit)
        item.in_use = True
        return f"buy {quantity} {unit} of item {item_id} at {cost} {currency}"

    def some_purchase(self):
        found = [(i, p) for i, item in self.items.items() for p in item.bought]
        return self.rng.choice(found) if found else (None, None)

    def correct_purchase(self):
        item_id, purchase = self.some_purchase()
        if purchase is None:
            return None
        item = self.items[item_id]
        was = item.bought[purchase]
        if self.rng.random() < 0.6:
            quantity, unit = self.some_amount(item.name)
            body = {"quantity": quantity, "unit": unit}
            item.held += base(quantity, unit) - was[0]
            item.in_use = item.in_use or base(quantity, unit) > was[0]
            was[0] = base(quantity, unit)
        else:
            body = {"unit_cost": self.rng.choice((0, 0.5, 2.25)), "unit": item.unit}
            was[1] = body["unit_cost"] * IN_EURO[self.currency[purchase]] / UNITS[item.unit][1]
        for _ in range(self.rng.choice((1, 2))):
            self.ask("put", f"/inventory/transactions/{purchase}", body)
        return f"correct purchase {purchase} of item {item_id}: {body}"

    def remove_purchase(self):
        item_id, purchase = self.some_purchase()
        if purchase is None:
            return None
        self.ask("delete", f"/inventory/transactions/{purchase}")
        self.ask("delete", f"/inventory/transactions/{purchase}", status=404)
        self.items[item_id].held -= self.items[item_id].bought.pop(purchase)[0]
        return f"remove purchase {purchase} of item {item_id}"

    def use_by_hand(self):
        item_id = self.some_item()
        quantity, unit = self.some_amount(self.items[item_id].name, times=0.3)
        batch_id = self.rng.choice((None, self.some_batch()))
        self.ask("post", "/inventory/transactions/use", {
            "stock_item_id": item_id, "quantity": quantity, "unit": unit, "batch_id": batch_id})
        self.items[item_id].held -= base(quantity, unit)
        if batch_id:
            by_hand = self.batches[batch_id].by_hand
            by_hand[item_id] = by_hand.get(item_id, 0) + base(quantity, unit)
        return f"use {quantity} {unit} of item {item_id} for batch {batch_id}"

    def adjust(self):
        item_id = self.some_item()
        quantity, unit = self.some_amount(self.items[item_id].name)
        quantity = self.rng.choice((0, quantity))
        body = {"stock_item_id": item_id, "new_quantity": quantity, "unit": unit, "reason": "count"}
        self.ask("post", "/inventory/transactions/adjust", body, status=(200, 400))
        # The same again finds nothing to adjust.
        self.ask("post", "/inventory/transactions/adjust", body, status=400)
        self.items[item_id].held = base(quantity, unit)
        return f"adjust item {item_id} to {quantity} {unit}"

    def count(self):
        """The whole shelf: most is as the app says, some is not."""
        counted = []
        for listed in self.ask("get", "/inventory/items?limit=500"):
            item, shown = self.items[listed["id"]], listed["current_stock"]
            found = max(round(shown * self.rng.choice((1, 1, 1, 0.9, 1.2)), 3), 0)
            counted.append({"stock_item_id": listed["id"], "counted_quantity": found, "expected_quantity": shown})
            item.held = base(found, item.unit)
        self.ask("post", "/inventory/stock-count", {"items": counted})
        again = [{**line, "expected_quantity": None} for line in counted]
        assert self.ask("post", "/inventory/stock-count", {"items": again})["adjusted"] == 0
        return "count the shelf"

    def change_unit(self):
        item_id = self.some_item()
        item = self.items[item_id]
        unit = self.rng.choice([u for u in ("g", "kg", "oz", "lb", "ml", "L") if UNITS[u][0] == UNITS[item.unit][0]]
                               or [item.unit])
        for _ in range(2):
            self.ask("put", f"/inventory/items/{item_id}", {"default_unit": unit})
        item.unit = unit
        return f"count item {item_id} in {unit}"

    def off_the_list(self):
        item_id = self.some_item()
        gone = self.items[item_id].held <= CLOSE / 10
        self.ask("put", f"/inventory/items/{item_id}", {"is_active": False}, status=200 if gone else 409)
        self.items[item_id].in_use = not gone
        return f"take item {item_id} off the list: {'done' if gone else 'refused'}"

    def delete_item(self):
        item_id = self.some_item(in_use=False)
        name = self.items[item_id].name
        # Another first: SQLite would give the id of the last one again, Postgres never does.
        new = self.new_item(name)
        used = any(
            item_id in batch.by_hand or any(item_id in taken.shares for taken in batch.taken.values())
            for batch in self.batches.values()
        )
        self.ask("delete", f"/inventory/items/{item_id}", status=409 if used else 200)
        if not used:
            del self.items[item_id]
        return f"{new}, delete item {item_id}: {'refused' if used else 'done'}"

    # -- orders -----------------------------------------------------------

    def order_and_receive(self):
        """Order something, and get all of it or a part."""
        item_id = self.some_item()
        item = self.items[item_id]
        quantity, unit = self.some_amount(item.name)
        cost = round(self.rng.uniform(1, 40), 2)
        fresh = self.rng.random() < 0.3  # typed by name: it joins the item of that name, or makes one
        line = self.ask("post", "/inventory/wanted", {
            **({"custom_name": item.name} if fresh else {"stock_item_id": item_id}),
            "category": INGREDIENTS[item.name][0], "quantity": quantity, "unit": unit})["id"]
        self.ask("post", f"/inventory/wanted/{line}/order", {
            "supplier_id": self.supplier_id, "order_reference": f"T-{line}", "order_cost_gross": cost})
        self.orders[line] = cost
        rest = self.rng.choice((None, None, "to_come", "not_paid", "paid"))
        arrived = quantity if rest is None else quantity / 2
        paid = cost if rest in (None, "paid") else cost / 2
        body = {"received_quantity": arrived, "unit": unit, "unit_cost": round(paid / arrived, 8), "rest": rest}
        answer = self.ask("post", f"/inventory/wanted/{line}/receive", body)
        self.ask("post", f"/inventory/wanted/{line}/receive", body, status=409)
        if rest == "to_come":
            # The two lines cost what the one did.
            self.orders[answer["rest"]["id"]] = cost - round(paid + 1e-9, 2)
        if rest in ("to_come", "not_paid"):
            self.orders[line] = round(paid + 1e-9, 2)
        if fresh:
            named = [
                (not kept.in_use, known) for known, kept in self.items.items()
                if kept.name == item.name and UNITS[kept.unit][0] == UNITS[unit][0]
            ]
            if named:
                item_id = min(named)[1]
                item = self.items[item_id]
            else:
                item_id = answer["stock_item_id"]
                assert item_id not in self.items
                item = self.items[item_id] = Item(item.name, unit)
        assert answer["stock_item_id"] == item_id
        item.bought[answer["transaction_id"]] = [base(arrived, unit), paid / arrived / UNITS[unit][1]]
        item.held += base(arrived, unit)
        self.received[line] = (item_id, answer["transaction_id"])
        self.currency[answer["transaction_id"]] = "EUR"
        return f"order {quantity} {unit} for item {item_id} at {cost}, {arrived} came, the rest: {rest}"

    def correct_order_price(self):
        """The price of a received line, and of its stock while that cost the same."""
        if not self.received:
            return None
        line = self.rng.choice(list(self.received))
        item_id, purchase = self.received[line]
        bought = self.items[item_id].bought.get(purchase) if item_id in self.items else None
        cost = round(self.rng.uniform(1, 40), 2)
        if bought and abs(bought[0] * bought[1] - self.orders[line]) < 0.0101:
            bought[1] = cost / bought[0]
        self.ask("put", f"/inventory/wanted/{line}", {"order_cost_gross": cost})
        self.orders[line] = cost
        return f"order line {line} cost {cost}"

    # -- batches ----------------------------------------------------------

    def plan(self):
        if len(self.batches) > 2:
            return None
        return self.new_batch()

    def new_batch(self):
        size = self.rng.choice((10, 20, 25))
        made = self.ask("post", "/batches", {
            "recipe_id": self.recipe_id, "batch_name": f"Batch {len(self.batches) + 1}", "batch_number": 1,
            "batch_size": size, "brewer": "Tester", "brew_date": "2026-12-01"})
        self.batches[made["id"]] = Batch()
        return f"plan batch {made['id']} of {size} l"

    def stock_of(self, name, batch=None):
        """The items an ingredient can come from: what the brewer said it is for the
        batch, and those of its name that are in use, or else the old ones."""
        named = {i: item for i, item in self.items.items() if item.name == name}
        found = {i: item for i, item in named.items() if item.in_use} or named
        chosen = batch.chosen.get(name) if batch else None
        if chosen in self.items and self.items[chosen].in_use:
            found = {chosen: self.items[chosen], **{i: item for i, item in found.items() if item.in_use}}
        return found

    def moved(self, sources, amount, came_from=None):
        """``amount`` of an ingredient left ``sources`` for a batch: how much each.

        How the app shares it out is its own business. That the shares add up
        to the amount, and leave no item below nothing beside one that has
        some, is not.
        """
        now = self.levels()
        shares = {i: item.held - now[i] for i, item in self.items.items() if abs(item.held - now[i]) > CLOSE / 10}
        assert set(shares) <= set(sources), f"something else moved: {shares}"
        assert sum(shares.values()) == pytest.approx(amount, abs=CLOSE), f"moved: {shares}"
        assert all((share > 0) == (amount > 0) for share in shares.values()), f"moved both ways: {shares}"
        # Taking: none goes below nothing while another has some. Putting back: none that
        # still lacks what the line took from it stays there while another gets some.
        owed = shares if amount > 0 else [i for i, share in came_from.items() if share + shares.get(i, 0) > CLOSE]
        with_some = {i: now[i] for i in (sources if amount > 0 else shares) if now[i] > CLOSE}
        for i in owed:
            assert now[i] >= -CLOSE or not with_some, f"item {i} is at {now[i]}, while {with_some} have some"
        for i, share in shares.items():
            self.items[i].held -= share
        return shares

    def say_which_stock(self):
        """"Use this stock" on the planning card, or taking that back: here for one of
        the two malts, whose bags are counted in the same kind of unit."""
        batch_id = self.some_batch()
        if batch_id is None:
            return None
        malts = [i for i, item in self.items.items() if INGREDIENTS[item.name][0] == "fermentable"]
        name, item_id = "Test wheat malt", self.rng.choice([None, *malts])
        self.ask("patch", f"/batches/{batch_id}/ingredient-stock", {
            "ingredient_type": "fermentable", "ingredient_name": name, "stock_item_id": item_id})
        self.batches[batch_id].chosen[name] = item_id
        return f"in batch {batch_id}, {name} is item {item_id}"

    def alike(self, name):
        """All items of its kind and measure, whatever they are called."""
        category, units, _ = INGREDIENTS[name]
        return [i for i, item in self.items.items() if INGREDIENTS[item.name][0] == category
                and UNITS[item.unit][0] == UNITS[units[0]][0]]

    def as_the_page_sends_it(self, line):
        """What "Take from stock" sends for an open line, or ``None``: its amount less
        what was recorded by hand (``batchStockList.ts``)."""
        if not line["stock_item"] or not line["amount"] or not line["unit"]:
            return None
        by_hand = base(line["by_hand"]["quantity"], line["by_hand"]["unit"]) if line["by_hand"] else 0
        quantity = round(line["amount"] - by_hand / UNITS[line["unit"]][1], 3)
        if quantity <= 0:
            return None
        return {
            "inventory_item_type": line["inventory_item_type"], "inventory_item_id": line["inventory_item_id"],
            "quantity_used": quantity, "unit": line["unit"],
            # The one the page proposes, or the one the brewer picks instead.
            "stock_item_id": self.rng.choice([line["stock_item"]["id"]] * 4 + self.alike(line["name"]))}

    def take(self):
        """Brew day: some or all of what is still to take, now and then sent twice."""
        batch_id = self.some_batch()
        if batch_id is None:
            return self.new_batch()
        everything = self.rng.random() < 0.7
        said = []
        for line in self.lines(batch_id):
            sent = self.as_the_page_sends_it(line) if line["status"] == "open" else None
            if sent is None or not (everything or self.rng.random() < 0.5):
                continue
            answer = self.ask("post", f"/batches/{batch_id}/consume-ingredients", {"ingredients": [sent]})
            assert answer["consumed_count"] == 1 and not answer["ledger_skipped"], answer
            # Another item than the ingredient's own is the only one taken from.
            own, picked = self.stock_of(line["name"], self.batches[batch_id]), sent["stock_item_id"]
            shares = self.moved(own if picked in own else [picked], base(sent["quantity_used"], sent["unit"]))
            below = any(self.items[i].held < -CLOSE for i in shares)
            assert bool(answer["ledger_warnings"]) == below, f"{line['name']}: below nothing is {below}, said: {answer}"
            key = (line["inventory_item_type"], line["inventory_item_id"])
            self.batches[batch_id].taken[key] = Taken(
                base(sent["quantity_used"], sent["unit"]), sent["unit"], shares)
            if self.rng.random() < 0.3:
                again = self.ask("post", f"/batches/{batch_id}/consume-ingredients", {"ingredients": [sent]})
                assert again["consumed_count"] == 0
            said.append(f"{sent['quantity_used']} {sent['unit']} of {line['name']} from {sorted(shares)}")
        return f"batch {batch_id} takes {'; '.join(said) or 'nothing'}"

    def put_back(self):
        batch_id = self.some_batch()
        taken = self.batches[batch_id].taken if batch_id else None
        if not taken:
            return None
        keys = self.rng.sample(sorted(taken), self.rng.randint(1, len(taken)))
        body = {"ingredients": [{"inventory_item_type": k, "inventory_item_id": i} for k, i in keys]}
        assert self.ask("post", f"/batches/{batch_id}/return-ingredients", body)["returned_count"] == len(keys)
        assert self.ask("post", f"/batches/{batch_id}/return-ingredients", body)["returned_count"] == 0
        for key in keys:
            self.give_back(taken.pop(key))
        return f"batch {batch_id} puts back {keys}"

    def give_back(self, taken):
        for item_id, share in taken.shares.items():
            self.items[item_id].held += share
            self.items[item_id].in_use = True

    def change_taken(self):
        """More or less than was taken: what the batch asks for now, or another amount."""
        batch_id = self.some_batch()
        taken = self.batches[batch_id].taken if batch_id else None
        if not taken:
            return None
        key = self.rng.choice(sorted(taken))
        line = next(row for row in self.lines(batch_id)
                    if (row["inventory_item_type"], row["inventory_item_id"]) == key)
        was = taken[key]
        now = line["taken"]["wanted"] or round(line["taken"]["quantity"] * self.rng.choice((0.4, 0.8, 1.5, 3)), 3)
        body = {"ingredients": [{"inventory_item_type": key[0], "inventory_item_id": key[1],
                                 "quantity_used": now, "unit": was.unit}]}
        answer = self.ask("post", f"/batches/{batch_id}/change-taken", body)
        assert len(answer["changed"]) == 1, answer
        amount = base(now, was.unit)
        own = self.stock_of(line["name"], self.batches[batch_id])
        sources = {*was.shares, *(own if set(own) & set(was.shares) else ())}
        shares = self.moved(sources, amount - was.amount, came_from=was.shares)
        for i in shares:
            if shares[i] < 0:
                self.items[i].in_use = True
        together = {i: was.shares.get(i, 0) + shares.get(i, 0) for i in {*was.shares, *shares}}
        assert all(share > -CLOSE for share in together.values()), f"an item got more than it gave: {together}"
        taken[key] = Taken(amount, was.unit, {i: share for i, share in together.items() if share > 1e-6})
        self.ask("post", f"/batches/{batch_id}/change-taken", body)
        return f"batch {batch_id} took {now} {was.unit} of {line['name']}, not {was.amount}: {shares}"

    def scale(self):
        batch_id = self.some_batch()
        if batch_id is None:
            return None
        size = self.rng.choice((10, 15, 20, 40))
        self.ask("post", f"/batches/{batch_id}/scale", {"target_batch_size": size})
        return f"scale batch {batch_id} to {size} l"

    def change_amount(self):
        batch_id = self.some_batch()
        if batch_id is None:
            return None
        lines = self.lines(batch_id)
        if not lines:
            return None
        line = self.rng.choice(lines)
        amount = round((line["amount"] or 1) * self.rng.choice((0, 0.5, 1.3)), 2)
        kind = KIND_IN_URL[line["inventory_item_type"]]
        self.ask("patch", f"/batches/{batch_id}/ingredients/{kind}/{line['inventory_item_id']}", {"amount": amount})
        return f"batch {batch_id} needs {amount} {line['unit']} of {line['name']}"

    def move(self):
        """Forward or back a phase, bottling and archiving included."""
        batch_id = self.some_batch("planning", "brewing", "fermenting", "conditioning", "complete")
        if batch_id is None:
            return None
        batch = self.batches[batch_id]
        to = self.rng.choice({
            "planning": ["brewing"], "brewing": ["fermenting", "planning"],
            "fermenting": ["conditioning", "conditioning", "brewing", "planning"],
            "conditioning": ["complete", "fermenting", "planning"], "complete": ["archived", "conditioning"],
        }[batch.status])
        if (batch.status, to) == ("fermenting", "conditioning"):
            self.ask("post", f"/batches/{batch_id}/package", {
                "packaging_date": "2026-12-20", "package_type": self.rng.choice(("keg", "bottles")),
                "packaged_volume_l": 19})
        else:
            self.ask("put", f"/batches/{batch_id}/status", {"status": to})
        batch.status = to
        return f"batch {batch_id} is {to}"

    def delete_batch(self):
        batch_id = self.some_batch()
        if batch_id is None:
            return None
        self.new_batch()  # So that SQLite gives no id a second time.
        put_back = self.rng.random() < 0.5
        self.ask("delete", f"/batches/{batch_id}?return_stock={str(put_back).lower()}")
        batch = self.batches.pop(batch_id)
        for taken in batch.taken.values() if put_back else ():
            self.give_back(taken)
        return f"delete batch {batch_id}, {'put back' if put_back else 'keep as used'}"

    # -- the rules --------------------------------------------------------

    def check(self):
        self.check_items()
        self.check_money()
        for batch_id, batch in self.batches.items():
            self.check_batch(batch_id, batch)
        self.check_new_batch()

    def check_items(self):
        listed = {i["id"]: i for i in self.ask("get", "/inventory/items?active_only=false&limit=500")}
        assert set(listed) == set(self.items)
        history = {item_id: 0 for item_id in self.items}
        for movement in self.ask("get", "/inventory/transactions?limit=500"):
            assert movement["unit"] == self.items[movement["stock_item_id"]].unit
            history[movement["stock_item_id"]] += movement["quantity"]
        for item_id, item in self.items.items():
            row = listed[item_id]
            assert (row["default_unit"], row["is_active"]) == (item.unit, item.in_use), f"item {item_id}"
            shown = base(row["current_stock"], item.unit)
            assert shown == pytest.approx(item.held, abs=CLOSE), f"item {item_id} on the list"
            assert history[item_id] == pytest.approx(row["current_stock"], abs=1e-6), f"item {item_id}: its history"
            average = None if row["average_cost"] is None else float(row["average_cost"]) / UNITS[item.unit][1]
            paid = None if item.average is None else pytest.approx(item.average, rel=1e-4, abs=1e-7)
            assert average == paid, f"item {item_id}: its average price"
        # Its own page says the same; one item a step is enough.
        item_id = self.rng.choice(list(self.items))
        page = self.ask("get", f"/inventory/items/{item_id}")
        assert {key: page[key] for key in ("current_stock", "average_cost", "default_unit")} == {
            key: listed[item_id][key] for key in ("current_stock", "average_cost", "default_unit")}

    def check_money(self):
        dashboard = self.ask("get", "/inventory/dashboard")
        value = sum(item.value for item in self.items.values())
        assert dashboard["total_value"] == pytest.approx(value, abs=0.01 + value * 1e-4), "value of the stock"
        parts = sum(float(part["value"]) for part in dashboard["category_breakdown"].values())
        assert parts == pytest.approx(dashboard["total_value"], abs=0.01)

        purchases = [q * price for item in self.items.values() for q, price in item.bought.values()]
        report = self.ask("get", "/inventory/analytics/costs")
        # Each is stored in whole cents.
        assert report["total_purchases"] == pytest.approx(sum(purchases), abs=0.006 * len(purchases) + 0.001)

        spending = self.ask("get", "/inventory/spending")["all_time"]
        assert spending["gross"] == pytest.approx(sum(self.orders.values()), abs=0.011), "Spending"

    def check_batch(self, batch_id, batch):
        lines = self.lines(batch_id)
        shown = {(row["inventory_item_type"], row["inventory_item_id"]): row for row in lines}
        assert {key for key, row in shown.items() if row["status"] == "taken"} == set(batch.taken)
        for key, row in shown.items():
            on_hand = sum(item.held for item in self.stock_of(row["name"], batch).values())
            # Less than one yeast has no unit: BeerXML writes kilograms there.
            unit = row["on_hand_unit"] or row["unit"] or "pkg"
            assert base(row["on_hand"], unit) == pytest.approx(on_hand, abs=CLOSE), f"batch {batch_id}: {row}"
            if row["matched_by"] == "name" and row["stock_item"]:
                first = self.items[row["stock_item"]["id"]].held
                fullest = max(item.held for item in self.stock_of(row["name"], batch).values())
                assert first == pytest.approx(fullest, abs=CLOSE), f"batch {batch_id} takes from a smaller one: {row}"
            if key not in batch.taken:
                continue
            taken = batch.taken[key]
            assert base(row["taken"]["quantity"], row["taken"]["unit"]) == pytest.approx(taken.amount, abs=CLOSE)
            assert taken.amount == pytest.approx(sum(taken.shares.values()), abs=CLOSE)

        # Each use once, whatever number of records it has.
        tracking = self.ask("get", f"/batches/{batch_id}/ingredient-tracking")["consumption"]
        used = sum(-base(use["stock_quantity"], use["stock_unit"]) for use in tracking)
        books = sum(taken.amount for taken in batch.taken.values()) + sum(batch.by_hand.values())
        assert used == pytest.approx(books, abs=CLOSE * 10), f"batch {batch_id}: what it used"

    def check_new_batch(self):
        """New Batch: what one line needs is not there for the next (#268)."""
        left = {name: sum(i.held for i in self.stock_of(name).values()) for name in INGREDIENTS}
        for row in self.ask("get", f"/batches/check-inventory-availability/{self.recipe_id}?batch_size=20"):
            available = base(row["available_quantity"], row["available_unit"] or row["unit"])
            needed = base(row["required_quantity"], row["unit"])
            assert available == pytest.approx(left[row["name"]], abs=CLOSE), f"New Batch: {row}"
            assert row["is_available"] == (available >= needed), f"New Batch: {row}"
            left[row["name"]] = min(available, max(available - needed, 0))


#: What a brewer does, and how often.
STEPS_TAKEN = {
    Books.buy: 6, Books.correct_purchase: 3, Books.remove_purchase: 1, Books.use_by_hand: 3, Books.adjust: 2,
    Books.count: 1, Books.change_unit: 2, Books.off_the_list: 2, Books.delete_item: 1, Books.order_and_receive: 4,
    Books.correct_order_price: 1, Books.plan: 2, Books.say_which_stock: 2, Books.take: 6,
    Books.put_back: 3, Books.change_taken: 5, Books.scale: 2, Books.change_amount: 2, Books.move: 5,
    Books.delete_batch: 2,
}


def one_session():
    session = get_session_local()()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def supplier_id(client, db_session):
    """A shop to order from. SQLite follows foreign keys here, as Postgres always
    does: a deleted batch leaves its uses without a batch. And the tables are not
    looked for again before each request, which took most of the time."""
    app.dependency_overrides[get_db] = one_session
    supplier = ScrapingSupplier(name="Test shop", website_url="https://shop.test", country_code="SK")
    db_session.add(supplier)
    db_session.commit()
    db_session.execute(text("PRAGMA foreign_keys=ON"))
    db_session.commit()
    yield supplier.id
    db_session.execute(text("PRAGMA foreign_keys=OFF"))
    db_session.commit()


@pytest.mark.parametrize("seed", SEEDS)
def test_the_stock_adds_up_after_every_step(client, supplier_id, seed):
    rng = random.Random(seed)
    books = Books(client, rng, supplier_id)
    done = []
    for _ in range(STEPS):
        step = rng.choices(list(STEPS_TAKEN), STEPS_TAKEN.values())[0]
        try:
            said = step(books)
            if said is None:
                continue
            done.append(said)
            books.check()
        except AssertionError as fault:
            steps = "\n".join(f"{n:3}. {what}" for n, what in enumerate(done, 1))
            pytest.fail(f"seed {seed}, in or after {step.__name__}: {fault}\nSteps:\n{steps}", pytrace=False)
