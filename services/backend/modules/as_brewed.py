"""The beer as brewed: the recipe's numbers, moved by what was measured on the day.

A recipe promises an OG, an FG, an ABV, a bitterness and a colour for a planned
volume. The brew day rarely hits all of them: the efficiency comes in high or
low, the boil takes off more or less than planned, the kettle leaves more
behind. Once the OG and the volumes are recorded (#457), each promise can be
re-worked from what actually happened -- which is what a brewer wants to know
while the beer ferments: where is this one heading?

Every figure is a row with the recipe's planned value beside it and a status:

``measured``      the batch's own measurement (the OG; the FG and ABV once
                  packaged).
``expected``      the recipe's figure re-worked from the measurements below.
``not_recorded``  a measurement it needs is missing, so there is no figure.
                  Never the recipe's number passed off as a result.

The plan is the recipe copy's ``og`` and ``fg`` when somebody typed them, else
its ``est_og`` and ``est_fg``: a recipe written in the app has only those.

How each one moves
------------------

- **FG**: the recipe's apparent attenuation, ``(OG - FG) / (OG - 1)``, applied
  to the measured OG. The yeast and the mash decide how far the beer
  attenuates; the brew day decides where it starts. A dry beer (a saison, a
  brut) may end at or a little under 1.000, as a cider does: alcohol is lighter
  than water.
- **ABV**: ``(OG - FG) x 131.25`` from the measured OG and that FG, as
  everywhere else in the app (``brewing_calculations.calculate_abv``). What
  went in after the boil is not in the OG and is counted on top of it
  (``batch_abv.after_the_boil``), with a note that says so.
- **Bitterness**: the recipe's IBU, scaled the two ways Tinseth says it moves.
  The isomerised alpha acid is spread over the wort in the kettle at the end
  of the boil, so the IBU goes with ``planned volume / actual volume``; and the
  utilisation falls as the boil gravity rises, by Tinseth's bigness factor
  ``0.000125 ^ (gravity - 1)``, so a higher OG than planned means slightly
  less bitterness from the same hops. The volume compared is the post-boil
  one when it was measured and the equipment profile gives the planned trub
  loss (planned post-boil = batch size + trub and chiller loss); otherwise the
  fermenter volume against the recipe's batch size, which assumes the kettle
  lost what was planned. Scaling the recipe's own IBU rather than recomputing
  it keeps the number the brewer designed the recipe with as the baseline.
- **Colour**: Morey, from the batch's grain bill, at the planned volume and at
  the volume that was actually made from it -- both computed here, so the
  difference is the brew day and not a different formula.
- **BU:GU**: bitterness over gravity points, from the two above.

A drink that is not made from wort
----------------------------------

A cider (``beverage_types.is_wort_based`` says which types) has no hops, no
grain and no kettle, so it has the first four rows only -- OG, FG, ABV and
apparent attenuation -- and ``basis`` is always null
(:func:`derive_juice_as_brewed`). One thing differs in how they are worked
out:

- **The expected FG is the recipe's FG itself**, not an attenuation applied to
  the measured OG. Juice and sugar ferment out whatever the must started at;
  what is left is what the recipe's non-fermentable rows put in, and that does
  not grow with the OG.

A cider that was back-sweetened (a ``back_sweeten`` step record) has a fifth
row, and three of the four are worked out differently, because its FG is the
sweetened one:

- **Fermented ABV** (``abv_fermented``, before ``abv``): from the measured OG
  down to the gravity just before the sweetener went in.
- **ABV** is labelled "Final ABV" and is the fermented ABV thinned by the
  litres the sweetener added, plus what has fermented since
  (``must.BackSweetening.abv``). One the brewer typed at packaging wins, with
  the worked-out one in its note. Without a gravity before, there is no
  fermented ABV and the final one is the stored figure, if there is one.
- **Attenuation** is counted to the gravity before, not to the FG.
- **FG** is the measured one, else the last reading since the sweetener, else
  the record's gravity after; never the recipe's dry FG, and never implied
  from the ABV.

Derived on read and never stored, like ``brew_losses`` and ``co2_volumes``.
Pure: ``derive_for_batch`` reads an ORM batch, ``derive_as_brewed`` and
``derive_juice_as_brewed`` plain values.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

from modules import beverage_types, must
from modules.batch_abv import after_the_boil, is_worked_out
from modules.brewing_calculations import ABV_FACTOR, calculate_abv, tinseth_bigness
from modules.colour import grist_colour_srm, srm_to_ebc
from modules.recipe_estimates import NOTHING_AFTER_THE_BOIL, AfterTheBoil, after_the_boil_note
from modules.recipe_estimates import after_the_boil as after_the_boil_planned

MEASURED = "measured"
EXPECTED = "expected"
NOT_RECORDED = "not_recorded"


def _positive(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _gravity(value: Any) -> Optional[float]:
    """A specific gravity worth computing with: above 1.000 and below 1.200."""
    number = _positive(value)
    return number if number is not None and 1.0 < number < 1.2 else None


#: The lowest final gravity read as one. A dry cider, wine or saison ends
#: between about 0.990 and 1.002; below this is a typo.
DRY_FG_FLOOR = 0.98
#: At or under this, a planned FG is "dry" (1.000 to three decimals).
DRY_FG = 1.0005


def _final_gravity(value: Any) -> Optional[float]:
    """A final gravity, which may be under that of water: 0.980 up to 1.200."""
    number = _positive(value)
    return number if number is not None and DRY_FG_FLOOR <= number < 1.2 else None


def _round(value: Optional[float], places: int) -> Optional[float]:
    return None if value is None else round(value, places)


def _row(
    key: str,
    label: str,
    unit: str,
    value: Optional[float],
    planned: Optional[float],
    status: str,
    places: int,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    if value is None:
        status = NOT_RECORDED
    return {
        "key": key,
        "label": label,
        "unit": unit,
        "value": _round(value, places),
        "planned": _round(planned, places),
        "status": status,
        "note": note,
    }


def volume_ratio(
    *,
    post_boil_l: Any,
    fermenter_l: Any,
    batch_size_l: Any,
    trub_chiller_loss_l: Any,
) -> Tuple[Optional[float], Optional[str]]:
    """``planned volume / actual volume`` and which volume it compared.

    Post-boil first: that is the wort the hops were boiled in. A trub loss of
    0 counts as unknown -- the Brewfather import left it at 0 on profiles
    nobody had measured (see ``brew_losses``).
    """
    batch_size = _positive(batch_size_l)
    if batch_size is None:
        return None, None
    post_boil = _positive(post_boil_l)
    trub = _positive(trub_chiller_loss_l)
    if post_boil is not None and trub is not None:
        return (batch_size + trub) / post_boil, "post_boil"
    fermenter = _positive(fermenter_l)
    if fermenter is not None:
        return batch_size / fermenter, "fermenter"
    return None, None


def derive_as_brewed(
    *,
    measured_og: Any,
    measured_fg: Any = None,
    measured_abv: Any = None,
    recipe_og: Any = None,
    recipe_fg: Any = None,
    recipe_ibu: Any = None,
    batch_size_l: Any = None,
    post_boil_l: Any = None,
    fermenter_l: Any = None,
    trub_chiller_loss_l: Any = None,
    grain_bill: Optional[Iterable[Tuple[Any, Any]]] = None,
    after_the_boil: AfterTheBoil = NOTHING_AFTER_THE_BOIL,
    planned_after_the_boil: AfterTheBoil = NOTHING_AFTER_THE_BOIL,
) -> Dict[str, Any]:
    """The as-brewed figures. ``grain_bill`` is ``(amount_kg, stored colour)`` pairs."""
    og = _gravity(measured_og)
    fg_measured = _final_gravity(measured_fg)
    plan_og = _gravity(recipe_og)
    plan_fg = _final_gravity(recipe_fg)
    # 0 IBU is a real recipe figure (an unhopped braggot); only "missing" is not.
    plan_ibu = _positive(recipe_ibu)
    if plan_ibu is None and recipe_ibu in (0, 0.0):
        plan_ibu = 0.0

    ratio, basis = volume_ratio(
        post_boil_l=post_boil_l,
        fermenter_l=fermenter_l,
        batch_size_l=batch_size_l,
        trub_chiller_loss_l=trub_chiller_loss_l,
    )
    basis_note = {
        "post_boil": "For the post-boil volume against the planned one.",
        "fermenter": "For the volume into the fermenter against the batch size.",
    }.get(basis or "")

    # -- Attenuation and FG ------------------------------------------------
    plan_att = None
    if plan_og is not None and plan_fg is not None and plan_fg < plan_og:
        plan_att = (plan_og - plan_fg) / (plan_og - 1.0)

    stored_abv = _positive(measured_abv)
    fg_value: Optional[float] = None
    fg_status = NOT_RECORDED
    fg_note = None
    if fg_measured is not None:
        fg_value, fg_status = fg_measured, MEASURED
    elif og is not None and stored_abv is not None:
        # An ABV recorded at packaging without its FG -- 29 of the imported
        # batches. The ABV is a measurement, so the FG it implies is one too.
        implied = og - stored_abv / ABV_FACTOR
        if 1.0 - 0.01 < implied < og:
            fg_value, fg_status = implied, MEASURED
            fg_note = "From the measured OG and ABV."
    if fg_value is None and og is not None and plan_att is not None:
        fg_value, fg_status = 1.0 + (og - 1.0) * (1.0 - plan_att), EXPECTED
        fg_note = "At the recipe's attenuation."

    att_value = None
    if og is not None and fg_value is not None and fg_value < og:
        att_value = (og - fg_value) / (og - 1.0) * 100.0

    # -- ABV ----------------------------------------------------------------
    abv_value: Optional[float] = None
    abv_status = NOT_RECORDED
    if stored_abv is not None and (fg_status == MEASURED or og is None):
        # Written from OG/FG at packaging, or a lab figure typed over it.
        abv_value, abv_status = stored_abv, MEASURED
    elif og is not None and fg_value is not None and fg_value < og:
        abv_value = calculate_abv(og + after_the_boil.gravity, fg_value)
        abv_status = MEASURED if fg_status == MEASURED else EXPECTED
    abv_note = after_the_boil_note(after_the_boil, og, fg_value, abv_value)
    plan_abv = (
        calculate_abv(plan_og + planned_after_the_boil.gravity, plan_fg)
        if plan_og is not None and plan_fg is not None and plan_fg < plan_og
        else None
    )

    # -- Bitterness ---------------------------------------------------------
    ibu_value: Optional[float] = None
    ibu_note = None
    if plan_ibu is not None and og is not None and (ratio is not None or plan_og is not None):
        factor = 1.0
        if ratio is not None:
            factor *= ratio
        if plan_og is not None:
            # The ratio of Tinseth's bigness factors at the two gravities, from
            # the one copy of the formula the recipe IBU uses (#454).
            factor *= tinseth_bigness(og) / tinseth_bigness(plan_og)
        ibu_value = plan_ibu * factor
        ibu_note = basis_note or "For the OG only: no volume recorded to compare."

    # -- Colour -------------------------------------------------------------
    plan_srm = srm = None
    batch_size = _positive(batch_size_l)
    bill = list(grain_bill or ())
    if batch_size is not None and bill:
        try:
            plan_srm = grist_colour_srm(bill, batch_size)
        except ValueError:
            plan_srm = None
        if plan_srm is not None and ratio is not None:
            # The same grain in (batch size / ratio) litres.
            srm = grist_colour_srm(bill, batch_size / ratio)
    ebc = srm_to_ebc(srm) if srm is not None else None
    plan_ebc = srm_to_ebc(plan_srm) if plan_srm is not None else None

    # -- BU:GU --------------------------------------------------------------
    bugu = ibu_value / ((og - 1.0) * 1000.0) if ibu_value is not None and og is not None else None
    plan_bugu = (
        plan_ibu / ((plan_og - 1.0) * 1000.0)
        if plan_ibu is not None and plan_og is not None
        else None
    )

    rows: List[Dict[str, Any]] = [
        _row("og", "Original gravity", "", og, plan_og, MEASURED, 3),
        _row("fg", "Final gravity", "", fg_value, plan_fg, fg_status, 3, fg_note),
        _row("abv", "ABV", "%", abv_value, plan_abv, abv_status, 1, abv_note),
        _row(
            "attenuation", "Apparent attenuation", "%", att_value,
            None if plan_att is None else plan_att * 100.0,
            fg_status, 0,
        ),
        _row("ibu", "Bitterness", "IBU", ibu_value, plan_ibu, EXPECTED, 0, ibu_note),
        _row("colour", "Colour", "EBC", ebc, plan_ebc, EXPECTED, 0, basis_note if ebc is not None else None),
        _row("bu_gu", "BU:GU", "", bugu, plan_bugu, EXPECTED, 2),
    ]
    return {"basis": basis, "figures": rows}


def derive_juice_as_brewed(
    *,
    measured_og: Any,
    measured_fg: Any = None,
    measured_abv: Any = None,
    recipe_og: Any = None,
    recipe_fg: Any = None,
    back_sweetening: Optional[must.BackSweetening] = None,
    gravity_since: Optional[float] = None,
    abv_is_typed: bool = False,
) -> Dict[str, Any]:
    """The as-brewed figures of a drink made from juice; see the module docstring.

    The same rows, statuses and rounding as :func:`derive_as_brewed`, without
    the three that need hops, grain and a kettle. ``back_sweetening`` is the
    batch's recorded back-sweetening, if it has one: it adds the fermented ABV.
    ``gravity_since`` is the last gravity known after it (``must.gravity_since``),
    and ``abv_is_typed`` says that ``measured_abv`` is the brewer's own.
    """
    og = _gravity(measured_og)
    fg_measured = _final_gravity(measured_fg)
    plan_og = _gravity(recipe_og)
    plan_fg = _final_gravity(recipe_fg)

    plan_att = None
    if plan_og is not None and plan_fg is not None and plan_fg < plan_og:
        plan_att = (plan_og - plan_fg) / (plan_og - 1.0)

    stored_abv = _positive(measured_abv)
    if back_sweetening is not None:
        return {
            "basis": None,
            "figures": _back_sweetened_rows(
                og=og,
                fg_measured=fg_measured,
                stored_abv=stored_abv,
                plan_og=plan_og,
                plan_fg=plan_fg,
                plan_att=plan_att,
                back_sweetening=back_sweetening,
                gravity_since=gravity_since,
                abv_is_typed=abv_is_typed,
            ),
        }
    fg_value: Optional[float] = None
    fg_status = NOT_RECORDED
    fg_note = None
    if fg_measured is not None:
        fg_value, fg_status = fg_measured, MEASURED
    elif og is not None and stored_abv is not None:
        implied = og - stored_abv / ABV_FACTOR
        if DRY_FG_FLOOR <= implied < og:
            fg_value, fg_status = implied, MEASURED
            fg_note = "From the measured OG and ABV."
    if fg_value is None and og is not None and plan_fg is not None and plan_fg < og:
        fg_value, fg_status = plan_fg, EXPECTED
        fg_note = (
            "Assuming it ferments dry."
            if plan_fg <= DRY_FG
            else "The recipe's FG: what its unfermentable sugar leaves."
        )

    att_value = None
    if og is not None and fg_value is not None and fg_value < og:
        att_value = (og - fg_value) / (og - 1.0) * 100.0

    abv_value: Optional[float] = None
    abv_status = NOT_RECORDED
    if stored_abv is not None and (fg_status == MEASURED or og is None):
        abv_value, abv_status = stored_abv, MEASURED
    elif og is not None and fg_value is not None and fg_value < og:
        abv_value = calculate_abv(og, fg_value)
        abv_status = MEASURED if fg_status == MEASURED else EXPECTED
    plan_abv = (
        calculate_abv(plan_og, plan_fg)
        if plan_og is not None and plan_fg is not None and plan_fg < plan_og
        else None
    )

    rows: List[Dict[str, Any]] = [
        _row("og", "Original gravity", "", og, plan_og, MEASURED, 3),
        _row("fg", "Final gravity", "", fg_value, plan_fg, fg_status, 3, fg_note),
        _row("abv", "ABV", "%", abv_value, plan_abv, abv_status, 1),
        _row(
            "attenuation", "Apparent attenuation", "%", att_value,
            None if plan_att is None else plan_att * 100.0,
            fg_status, 0,
        ),
    ]
    return {"basis": None, "figures": rows}


def _back_sweetened_rows(
    *,
    og: Optional[float],
    fg_measured: Optional[float],
    stored_abv: Optional[float],
    plan_og: Optional[float],
    plan_fg: Optional[float],
    plan_att: Optional[float],
    back_sweetening: must.BackSweetening,
    gravity_since: Optional[float],
    abv_is_typed: bool,
) -> List[Dict[str, Any]]:
    """The five rows of a cider that was back-sweetened; see the module docstring."""
    gravity_before = _final_gravity(back_sweetening.gravity_before)
    gravity_after = _final_gravity(back_sweetening.gravity_after)

    fg_value, fg_status, fg_note = None, NOT_RECORDED, None
    if fg_measured is not None:
        fg_value, fg_status = fg_measured, MEASURED
    elif _final_gravity(gravity_since) is not None:
        fg_value, fg_status = gravity_since, MEASURED
        fg_note = "The last reading since the back-sweetening."
    elif gravity_after is not None:
        fg_value, fg_status = gravity_after, MEASURED
        fg_note = "The gravity after back-sweetening."

    fermented = must.fermented_abv(og, gravity_before)
    fermented_note = None
    if fermented is None:
        fermented_note = (
            "No gravity was recorded before the back-sweetening."
            if gravity_before is None
            else None
        )
    final = back_sweetening.abv(og, gravity_since) if fermented is not None else None
    final_note = None
    if stored_abv is not None and (final is None or abv_is_typed):
        if final is not None and round(final, 1) != round(stored_abv, 1):
            final_note = f"From the packaging record. The gravities say {round(final, 1)} %."
        final = stored_abv
    elif final is not None:
        final_note = {
            (False, False): None,
            (True, False): "The fermented ABV, thinned by what the back-sweetening added.",
            (False, True): "The fermented ABV, and what has fermented since the back-sweetening.",
            (True, True): (
                "The fermented ABV, thinned by what the back-sweetening added, "
                "and what has fermented since."
            ),
        }[
            back_sweetening.volume_added_l > 0,
            back_sweetening.refermented_points(gravity_since) > 0,
        ]

    att_value = None
    att_note = None
    if og is not None and gravity_before is not None and gravity_before < og:
        att_value = (og - gravity_before) / (og - 1.0) * 100.0
        att_note = "To the gravity before back-sweetening."

    plan_abv = (
        calculate_abv(plan_og, plan_fg)
        if plan_og is not None and plan_fg is not None and plan_fg < plan_og
        else None
    )
    return [
        _row("og", "Original gravity", "", og, plan_og, MEASURED, 3),
        _row("fg", "Final gravity", "", fg_value, plan_fg, fg_status, 3, fg_note),
        _row(
            "abv_fermented", "Fermented ABV", "%", fermented, plan_abv, MEASURED, 1,
            fermented_note,
        ),
        _row("abv", "Final ABV", "%", final, plan_abv, MEASURED, 1, final_note),
        _row(
            "attenuation", "Apparent attenuation", "%", att_value,
            None if plan_att is None else plan_att * 100.0,
            MEASURED, 0, att_note,
        ),
    ]


def _planned_gravities(batch: Any) -> Tuple[Optional[float], Optional[float]]:
    """The OG and FG of the batch's own frozen recipe copy.

    The recipe's own figure when it is one, else its estimate: a recipe
    written in the app has no typed OG or FG. A batch that is planned with
    other amounts has its own (``Batches.planned_figures``).
    """
    recipe = getattr(batch, "planned_figures", None) or getattr(batch, "recipe", None)
    return (
        _gravity(getattr(recipe, "og", None)) or getattr(recipe, "est_og", None),
        _final_gravity(getattr(recipe, "fg", None)) or getattr(recipe, "est_fg", None),
    )


def expected_fg(batch: Any, measured_og: Any = None) -> Optional[float]:
    """Where the fermentation was expected to end, whatever was measured.

    The "Final gravity" of :func:`derive_for_batch` before there is one: at
    the recipe's attenuation from the measured OG, else the recipe's FG.
    """
    recipe_og, recipe_fg = _planned_gravities(batch)
    wort = beverage_types.is_wort_based(getattr(batch, "beverage_type", None))
    derive = derive_as_brewed if wort else derive_juice_as_brewed
    figures = derive(
        measured_og=measured_og or getattr(batch, "measured_og", None),
        recipe_og=recipe_og,
        recipe_fg=recipe_fg,
    )["figures"]
    fg = next(row["value"] for row in figures if row["key"] == "fg")
    return fg if fg is not None else _final_gravity(recipe_fg)


def derive_for_batch(batch: Any) -> Dict[str, Any]:
    """:func:`derive_as_brewed` for an ORM ``Batches`` row.

    The recipe numbers come from the batch's own frozen recipe copy; the grain
    bill from the same place ``brew_losses`` takes it (the batch's inventory
    rows, else the recipe copy's fermentables); the planned trub loss from the
    batch's equipment profile.

    A batch of a drink not made from wort (a cider) gets
    :func:`derive_juice_as_brewed` instead.
    """
    recipe = getattr(batch, "recipe", None)
    recipe_og, recipe_fg = _planned_gravities(batch)
    if not beverage_types.is_wort_based(getattr(batch, "beverage_type", None)):
        sweetening = must.back_sweetening_for_batch(batch)
        return derive_juice_as_brewed(
            measured_og=getattr(batch, "measured_og", None),
            measured_fg=getattr(batch, "measured_fg", None),
            measured_abv=getattr(batch, "measured_abv", None),
            recipe_og=recipe_og,
            recipe_fg=recipe_fg,
            back_sweetening=sweetening,
            gravity_since=must.gravity_since(batch, sweetening) if sweetening else None,
            abv_is_typed=(
                getattr(batch, "packaging_date", None) is not None
                and not is_worked_out(batch)
            ),
        )
    equipment = getattr(batch, "equipment_profile", None)
    planned = getattr(batch, "planned_figures", None) or recipe
    grain_bill = None
    if getattr(batch, "measured_og", None) is not None:
        rows = list(getattr(batch, "inventory_fermentables", None) or ())
        if not rows and recipe is not None:
            rows = list(getattr(recipe, "fermentables", None) or ())
        grain_bill = [
            (getattr(row, "amount", None), getattr(row, "color", None)) for row in rows
        ]
    return derive_as_brewed(
        measured_og=getattr(batch, "measured_og", None),
        measured_fg=getattr(batch, "measured_fg", None),
        measured_abv=getattr(batch, "measured_abv", None),
        recipe_og=recipe_og,
        recipe_fg=recipe_fg,
        recipe_ibu=getattr(planned, "ibu", None),
        batch_size_l=getattr(recipe, "batch_size", None),
        post_boil_l=getattr(batch, "post_boil_volume_l", None),
        fermenter_l=getattr(batch, "fermenter_volume_l", None),
        trub_chiller_loss_l=getattr(equipment, "trub_chiller_loss", None),
        grain_bill=grain_bill,
        after_the_boil=after_the_boil(batch),
        planned_after_the_boil=after_the_boil_planned(planned),
    )
