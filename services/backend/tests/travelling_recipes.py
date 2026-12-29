"""Random recipes a brewer could have written, and what a brewer reads of one.

For the checks that a recipe survives travelling (``test_recipe_travels.py`` and
the backup's in ``test_backup_restore_postgres.py``): it is shared, exported,
imported, scaled, copied, brewed or restored, and must be the same recipe at the
other end.

- :func:`write` stores the recipe of a seed. The same seed is always the same
  recipe, so a failing case is repeated with its seed.
- :func:`read` is what is weighed, timed or read of a stored recipe, in one unit
  each and without the columns nobody sees.
- :func:`differences` holds two readings against each other, in words.
"""

import random

import Database.Models as models
import Database.Schemas as schemas
from modules import recipe_service
from modules.addition_units import recipe_unit_of
from modules.dry_hop_time import addition_minutes, hop_time, is_dry_hop
from modules.recipe_estimates import recipe_efficiency

METHODS = ("All Grain", "Partial Mash", "Extract")

MALTS = (  # name, yield %, colour SRM
    ("Pilsner malt", 81.0, 1.7), ("Pale ale malt", 80.5, 3.2), ("Mnichovský slad", 78.0, 8.1),
    ("Röstgerste", 65.0, 560.0), ("Crystal 60", 74.0, 60.0), ("Flaked oats", 70.0, 1.0),
)
EXTRACTS = (("Liquid malt extract", "Extract", 78.0, 4.0), ("Dry malt extract", "Dry Extract", 95.0, 4.0))
SUGARS = (("Table sugar", 100.0, 0.0), ("Lesní med", 79.5, 1.0), ("Lactose", 76.0, 0.0))
HOPS = (("Žatecký poloraný červeňák", 3.5, 4.4), ("Magnum", 13.25, 6.0), ("Citra", 12.8, None))
YEASTS = (("House ale", "Ale", 77.0), ("Kveik nr. 9", "Ale", 82.5), ("Český ležák", "Lager", 74.0))
NOTES = (
    None, "Keep it at 18 °C – ±1 °C, then rest.", "Prvý riadok\nDruhý riadok: 5 € & \"úvodzovky\"",
    "½ now, ½ later; don't stir (100 %)",
)


def _of(chance, *values):
    """One of ``values``, or nothing: every one of these boxes can stay empty."""
    return chance.choice(values) if chance.random() < 0.7 else None


def _malts(chance, method, size):
    """A bill of 0.12 to 0.3 kg a litre; the roasted malt a small part of it."""
    grain, extract = {"All Grain": (1, 0), "Partial Mash": (0.6, 0.4), "Extract": (0, 0.8)}[method]
    kilos = size * chance.uniform(0.12, 0.3)
    rows = []
    if grain:
        picked = chance.sample(MALTS, chance.randint(1, 4))
        parts = [chance.uniform(0.02, 0.05) if colour > 100 else chance.uniform(0.2, 1) for _, _, colour in picked]
        for (name, percent, colour), part in zip(picked, parts):
            rows.append({
                "name": name, "type": chance.choice(("Grain", "Grain", "Adjunct")),
                "amount": round(kilos * grain * part / max(sum(parts), 1), 3), "yield_": percent, "color": colour,
                "origin": _of(chance, "Česko", "Deutschland"), "notes": chance.choice(NOTES),
            })
    if extract:
        name, kind, percent, colour = chance.choice(EXTRACTS)
        rows.append({
            "name": name, "type": kind, "amount": round(kilos * extract, 2),
            "yield_": percent, "color": colour, "notes": chance.choice(NOTES),
        })
    if chance.random() < 0.5:
        name, percent, colour = chance.choice(SUGARS)
        rows.append({
            "name": name, "type": "Sugar", "amount": round(size * chance.uniform(0.005, 0.03), 3),
            "yield_": percent, "color": colour, "not_fermentable": True if name == "Lactose" else None,
            # In the fermenter: the page of the recipe leaves it out of the OG.
            "after_boil": chance.random() < 0.5, "notes": chance.choice(NOTES),
        })
    return rows


def _hops(chance, size):
    rows = []
    for _ in range(chance.randint(0, 5)):
        name, alpha, beta = chance.choice(HOPS)
        use = chance.choice(("Boil", "Boil", "First Wort", "Whirlpool", "Dry Hop"))
        time = {
            "Boil": chance.choice((60, 15, 7.5, 0)), "First Wort": chance.choice((60, None)),
            "Whirlpool": chance.choice((0, 20)), "Dry Hop": chance.choice((3, 0.5, 14, None)),
        }[use]
        rows.append({
            "name": name, "alpha": alpha, "beta": beta, "use": use, "time": time,
            "amount": chance.choice((round(size * chance.uniform(0.2, 3), 1), 33.333)),
            "form": chance.choice(("Pellet", "Leaf", "Plug", "Cryo", None)),
            "origin": _of(chance, "Česko", "USA"), "notes": chance.choice(NOTES),
        })
    return rows


#: Weighed, measured, counted, and measured with a spoon: what a misc can be in.
MISC_AMOUNTS = (
    lambda chance: {"amount": round(chance.uniform(0.2, 12), 2), "amount_is_weight": True},
    lambda chance: {"amount": round(chance.uniform(0.5, 40), 1), "amount_is_weight": False},
    lambda chance: {"amount": 1, "amount_is_weight": None, "display_amount": "1 item"},
    lambda chance: {"amount": 3, "amount_is_weight": None, "display_amount": "3 items"},
    lambda chance: {"amount": 2, "amount_is_weight": None, "display_amount": "2 tsp"},
    # As other programs write a teaspoon: its millilitres, and the spoon in the text.
    lambda chance: {"amount": 4.93, "amount_is_weight": False, "display_amount": "1 tsp"},
)


def _miscs(chance, cider):
    names = (
        ("Yeast nutrient", "Nutrient", "Must", 0), ("Tannín", "Tannin", "Must", None),
        ("Sorbate", "Stabiliser", "Stabilise", None), ("Škorica", "Spice", "Secondary", 3 * 1440),
    ) if cider else (
        ("Gypsum", "Water Agent", "Mash", 60), ("Lactic acid 80 %", "Water Agent", "Mash", None),
        ("Irish moss", "Fining", "Boil", 10), ("Orange peel", "Spice", "Boil", 7.5),
        ("Coffee beans", "Flavor", "Secondary", 2 * 1440), ("Elderflower", "Herb", "Primary", 12 * 60),
    )
    rows = []
    for name, kind, use, time in chance.sample(names, chance.randint(0, 4)):
        rows.append({
            "name": name, "type": kind, "use": use, "time": time,
            "use_for": _of(chance, "Clarity", "Chuť & vôňa"), "notes": chance.choice(NOTES),
            **chance.choice(MISC_AMOUNTS)(chance),
        })
    return rows


def _yeasts(chance):
    rows = []
    for name, kind, attenuation in chance.sample(YEASTS, chance.choice((1, 1, 1, 2))):
        dry = chance.random() < 0.5
        rows.append({
            "name": name, "type": kind, "form": "Dry" if dry else "Liquid",
            **chance.choice((
                {"amount": 11.5, "amount_is_weight": True}, {"amount": 2, "amount_is_weight": False},
                {"amount": 1.5, "amount_is_weight": False}, {"amount": None, "amount_is_weight": None},
            )),
            "attenuation": chance.choice((attenuation, attenuation, None)),
            "laboratory": _of(chance, "Pivovar & syn"), "product_id": _of(chance, "Y-34/70"),
            "min_temperature": _of(chance, 9.5), "max_temperature": _of(chance, 22.0),
            "flocculation": _of(chance, "High"), "notes": chance.choice(NOTES),
        })
    return rows


def _must(chance, size):
    rows = [{
        "name": "Jablčný mušt", "type": "Juice", "amount": round(size * chance.uniform(0.8, 1), 2),
        "amount_is_weight": False, "potential": chance.choice((1.048, 1.0525)),
        "pasteurised": chance.choice((True, False)), "has_preservatives": chance.choice((True, False)),
        "notes": chance.choice(NOTES),
    }]
    if chance.random() < 0.6:
        rows.append({
            "name": "Table sugar", "type": "Sugar", "amount": round(size * chance.uniform(0.005, 0.04), 3),
            "amount_is_weight": True, "yield_": 100, "not_fermentable": False,
        })
    if chance.random() < 0.3:
        rows.append({
            "name": "Erythritol", "type": "Sugar", "amount": 0.25, "amount_is_weight": True,
            "yield_": 100, "not_fermentable": True,
        })
    return rows


def recipe(seed, beverage_type=None):
    """The recipe of ``seed`` as ``POST /recipes`` takes it.

    Two keys more: a fermentable's ``after_boil``, which only an import writes,
    and the efficiency of the gear it is brewed with, for a recipe without one.
    """
    chance = random.Random(seed)
    cider = (beverage_type or chance.choice(("beer", "beer", "beer", "cider"))) == "cider"
    size = round(chance.uniform(5, 60), 1)
    method = chance.choice(METHODS)
    own_gravities = chance.random() < 0.3
    body = {
        "name": f"Číslo {seed}: Šťastný & Søn", "beverage_type": "cider" if cider else "beer",
        "version": 1, "batch_size": size, "notes": chance.choice(NOTES),
        "og": 1.052 if own_gravities else None, "fg": 1.011 if own_gravities else None,
        "primary_age": _of(chance, 7, 14), "primary_temp": _of(chance, 18.5, 12.0),
        "age": _of(chance, 21), "age_temp": _of(chance, 4.0),
        "carbonation_used": _of(chance, "2.4 volumes CO2"),
        "yeasts": _yeasts(chance), "miscs": _miscs(chance, cider),
    }
    if chance.random() < 0.3:
        body.update(secondary_age=5, secondary_temp=_of(chance, 20.0))
    if chance.random() < 0.2:
        body.update(tertiary_age=10, tertiary_temp=_of(chance, 15.0))
    if cider:
        return {**body, "fermentables": _must(chance, size), "hops": []}
    efficiency = chance.choice((None, 68.0, 72.5))
    return {
        **body, "type": method, "boil_size": round(size * 1.2, 1), "boil_time": chance.choice((60, 75)),
        "efficiency": efficiency, "gear": None if efficiency else chance.choice((None, 63.0)),
        "fermentables": _malts(chance, method, size), "hops": _hops(chance, size),
    }


def mash(seed):
    """A mash of ``seed``, as ``mash`` and ``mash_step`` rows hold it."""
    chance = random.Random(f"mash {seed}")
    steps = []
    for number, temperature in enumerate(sorted(chance.sample((45, 52.5, 63, 66.5, 72, 78), chance.randint(1, 4)))):
        steps.append({
            "name": f"Rasta {number + 1}", "type": "Infusion" if number == 0 else "Temperature",
            "step_temp": temperature, "step_time": chance.choice((10, 20, 60)),
            "ramp_time": chance.choice((None, 0, 8)),
        })
    return {"name": f"Mash {seed}", "ph": chance.choice((None, 5.4)), "steps": steps}


def write(db, seed, beverage_type=None):
    """Store the recipe of ``seed`` with its figures worked out; returns the row."""
    body = recipe(seed, beverage_type)
    print(f"The recipe of seed {seed}:", body)  # pytest shows it for a case that fails
    late = [row.get("after_boil", False) for row in body["fermentables"]]
    body["fermentables"] = [
        {key: value for key, value in row.items() if key != "after_boil"} for row in body["fermentables"]
    ]
    if gear := body.pop("gear", None):
        pot = models.EquipmentProfiles(name=f"Hrniec {seed}", brewhouse_efficiency=gear)
        db.add(pot)
        db.flush()
        body["equipment_id"] = pot.id
    stored = recipe_service.create_recipe(db, schemas.RecipeBase(**body), None, computed=True)
    for row, after_boil in zip(stored.fermentables, late):
        row.add_after_boil = after_boil
    recipe_service.compute_figures(db, stored)
    db.commit()
    return stored


# --------------------------------------------------------------------------
# What a brewer reads
# --------------------------------------------------------------------------

#: How far two numbers may be apart and still be one figure on the page or the scale:
#: a gram of malt, a hundredth of a gram of hops or salt, a tenth of an EBC.
STEPS = {"kg": 0.0005, "L": 0.005, "g": 0.005, "ml": 0.005, "colour": 0.03, "og": 0.00006, "fg": 0.00006,
         "abv": 0.02, "ibu": 0.06, "time": 0.01}


def _misc_amount(row):
    """In grams, millilitres or pieces; a spoon is its millilitres."""
    if row.amount is None:
        return None
    unit = recipe_unit_of(row)
    if unit == "tsp":
        return row.amount * 4.92892, "ml"
    return row.amount, {"item": "items"}.get(unit, unit)


def read(row):
    """What is weighed, timed or read of a stored recipe or a copy of one."""
    return {
        "name": row.name, "drink": row.beverage_type, "method": row.type,
        "size": (row.batch_size, "L"), "boil size": (row.boil_size, "L"), "boil time": row.boil_time,
        "efficiency": recipe_efficiency(row), "notes": row.notes or None,
        "primary": (row.primary_age, row.primary_temp), "secondary": (row.secondary_age, row.secondary_temp),
        "third stage": (row.tertiary_age, row.tertiary_temp), "ageing": (row.age, row.age_temp),
        "carbonation": row.carbonation_used,
        # As the recipe page shows them: the brewer's own, else the estimate.
        "og": row.og or row.est_og, "fg": row.fg or row.est_fg, "abv": row.abv or row.est_abv,
        "ibu": row.ibu, "colour": row.est_color,
        "malts": [{
            "name": r.name, "type": r.type,
            "amount": None if r.amount is None else (r.amount, "L" if r.amount_is_weight is False else "kg"),
            "yield": r.yield_, "potential": r.potential, "colour": r.color, "origin": r.origin,
            "after the boil": bool(r.add_after_boil), "stays sweet": bool(r.not_fermentable),
            "pasteurised": r.pasteurised, "preservatives": r.has_preservatives, "notes": r.notes or None,
        } for r in row.fermentables],
        "hops": [{
            "name": r.name, "amount": None if r.amount is None else (r.amount, "g"), "alpha": r.alpha,
            "beta": r.beta, "form": r.form, "use": r.use, "time": hop_time(r),
            "in": "days" if is_dry_hop(r.use) else "minutes", "origin": r.origin, "notes": r.notes or None,
        } for r in row.hops],
        "additions": [{
            "name": r.name, "type": r.type, "use": r.use, "amount": _misc_amount(r),
            "time": addition_minutes(r.time, r.display_time), "for": r.use_for, "notes": r.notes or None,
        } for r in row.miscs],
        "yeasts": [{
            "name": r.name, "type": r.type, "form": r.form,
            "amount": None if r.amount is None else (r.amount, "g" if r.amount_is_weight else "packs"),
            "attenuation": r.attenuation, "laboratory": r.laboratory, "product": r.product_id,
            "coldest": r.min_temperature, "warmest": r.max_temperature, "flocculation": r.flocculation,
            "notes": r.notes or None,
        } for r in row.yeasts],
    }


def _same(place, one, other):
    if isinstance(one, tuple) and isinstance(other, tuple) and len(one) == len(other):
        unit = one[1] if isinstance(one[1], str) else place
        return all(_same(unit, a, b) for a, b in zip(one, other))
    if isinstance(one, (int, float)) and isinstance(other, (int, float)):
        return abs(one - other) <= STEPS.get(place, 1e-6)
    return one == other


def differences(before, after, but=()):
    """What is not the same, a line each: ``"hops 2, amount: (30, 'g') is now (3, 'g')"``.

    ``but`` names what may differ, as the lines name it without the number of
    the row: ``"name"`` or ``"malts, notes"``.
    """
    found = []
    for key in before:
        one, other = before[key], after[key]
        if key in but:
            continue
        if not isinstance(one, list):
            if not _same(key, one, other):
                found.append(f"{key}: {one!r} is now {other!r}")
            continue
        if len(one) != len(other):
            found.append(f"{key}: {len(one)} rows are now {len(other)}")
        for number, (row, now) in enumerate(zip(one, other), start=1):
            found += [
                f"{key} {number}, {field}: {row[field]!r} is now {now[field]!r}"
                for field in row
                if f"{key}, {field}" not in but and not _same(field, row[field], now[field])
            ]
    return found


def columns(row):
    """Every column of a recipe and of its rows, for "nobody touched it"."""
    def all_of(item):
        return {key: getattr(item, key) for key in item.__table__.columns.keys() if key != "updated_at"}

    kinds = ("fermentables", "hops", "miscs", "yeasts")
    return {**all_of(row), **{kind: [all_of(item) for item in getattr(row, kind)] for kind in kinds}}


# --------------------------------------------------------------------------
# The same recipe as another program writes it
# --------------------------------------------------------------------------


def as_brewfather(seed, recipe):
    """``recipe``, as :func:`read` gives it, as an entry of Brewfather's own export.

    Written from the names and units Brewfather uses: malt in kilograms, hops
    in grams, a dry hop and an addition with ``timeIsDays`` in days, a yeast and
    a misc with their unit beside the number, and one figure each for the OG,
    the FG and the alcohol.
    """
    def unit(row):
        amount, name = row["amount"] or (None, None)
        return {"amount": amount, "unit": {"packs": "pkg"}.get(name, name)}

    def time(row):
        days = row["use"] in ("Primary", "Secondary") and row["time"]
        return {"time": row["time"] / 1440, "timeIsDays": True} if days else {"time": row["time"]}

    steps = [
        {"type": kind, "stepTime": days, "stepTemp": temperature}
        for kind, (days, temperature) in (
            ("Primary", recipe["primary"]), ("Secondary", recipe["secondary"]), ("Tertiary", recipe["third stage"]),
            ("Conditioning", recipe["ageing"]),
        )
        if days is not None or temperature is not None
    ]
    return {
        "_id": f"bf{seed}", "name": recipe["name"], "type": recipe["method"], "notes": recipe["notes"],
        "batchSize": recipe["size"][0], "boilSize": recipe["boil size"][0], "boilTime": recipe["boil time"],
        "efficiency": recipe["efficiency"], "og": recipe["og"], "fg": recipe["fg"], "abv": recipe["abv"],
        "ibu": recipe["ibu"], "color": recipe["colour"], "carbonation": 2.4 if recipe["carbonation"] else None,
        "fermentation": {"name": f"Stages {seed}", "steps": steps} if steps else None,
        "fermentables": [{
            "name": row["name"], "type": row["type"], "amount": row["amount"][0], "origin": row["origin"],
            "potentialPercentage": row["yield"], "color": row["colour"], "notes": row["notes"],
            "notFermentable": row["stays sweet"], "addAfterBoil": row["after the boil"],
        } for row in recipe["malts"]],
        "hops": [{
            "name": row["name"], "amount": row["amount"][0], "alpha": row["alpha"], "beta": row["beta"],
            "type": row["form"], "use": row["use"], "time": row["time"], "origin": row["origin"], "notes": row["notes"],
        } for row in recipe["hops"]],
        "miscs": [{
            "name": row["name"], "type": row["type"], "use": row["use"], "useFor": row["for"], "notes": row["notes"],
            **unit(row), **time(row),
        } for row in recipe["additions"]],
        "yeasts": [{
            "name": row["name"], "type": row["type"], "form": row["form"], "attenuation": row["attenuation"],
            "laboratory": row["laboratory"], "productId": row["product"], "minTemp": row["coldest"],
            "maxTemp": row["warmest"], "flocculation": row["flocculation"], "description": row["notes"], **unit(row),
        } for row in recipe["yeasts"]],
    }
