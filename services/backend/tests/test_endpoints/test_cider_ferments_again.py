"""A sweetened cider: one ABV on the batch page, in the record and on the dashboard.

The figures are worked out by hand, at 131.25 % per point of gravity:

- 1.050 down to 1.000 is 6.56 %;
- 15 points that ferment again after 0.8 kg of sugar are another 1.97 %, together 8.53 %;
- the sweetened 1.012 read as an end gravity would be 4.99 %.
"""

from datetime import timedelta

import pytest

import Database.Models as models
from tests.test_endpoints import test_cider_finishing as cider

SUGAR = {
    "name": "Sugar", "type": "Sugar", "amount": 0.8, "yield_": 100, "stage": "Back-sweeten",
}


def _days_ago(days):
    return cider.now() - timedelta(days=days)


def _fermented_again(client, last=1.000, **step):
    """1.050 to 1.000, up to 1.015 with sugar twelve days ago, dry again two days ago."""
    batch_id = cider.fermenting_cider(client)["id"]
    cider.read(client, batch_id, _days_ago(14), 1.000)
    cider.sweeten(client, batch_id, SUGAR)
    cider.back_sweeten(
        client, batch_id, _days_ago(12), **{"gravity_after": 1.015, "volume_before_l": 20.0, **step}
    )
    if last is not None:
        cider.read(client, batch_id, _days_ago(2), last)
    return batch_id


def _package(client, batch_id, **fields):
    values = {"packaging_date": cider.now().date().isoformat(), "measured_fg": 1.000, **fields}
    return cider.package(client, batch_id, **values)["batch"]


def _vessel(client):
    [vessel] = cider.ok(client.get("/dashboard/summary"))["vessels"]
    return vessel["abv_pct"], vessel["attenuation_pct"]


def test_the_alcohol_of_a_second_fermentation_is_in_the_final_abv(client):
    batch_id = _fermented_again(client)

    batch = cider.get(client, batch_id)

    assert cider.chart(client, batch_id)["abv"] == [6.56, 8.53]
    assert batch["finishing"]["fermented_abv"] == 6.56
    assert batch["finishing"]["refermented_abv"] == 1.97
    assert batch["finishing"]["final_abv"] == 8.53
    rows = cider.figures(batch)
    assert (rows["abv_fermented"]["value"], rows["abv"]["value"]) == (6.6, 8.5)
    assert rows["fg"]["value"] == 1.000


def test_it_is_what_is_saved_when_the_abv_box_is_left_empty(client):
    batch_id = _fermented_again(client)

    batch = _package(client, batch_id)

    assert batch["measured_abv"] == pytest.approx(8.53125)
    assert batch["finishing"]["final_abv"] == 8.53
    assert cider.figures(batch)["abv"]["value"] == 8.5


def test_the_fg_in_the_packaging_sheet_is_a_reading_too(client):
    """No reading since the sweetener: the FG typed when it is kegged says it."""
    batch_id = _fermented_again(client, last=None)
    assert cider.get(client, batch_id)["finishing"]["final_abv"] == 6.56

    assert _package(client, batch_id)["measured_abv"] == pytest.approx(8.53125)


def test_an_fg_from_before_the_sweetener_says_nothing_about_after_it(client):
    """Kegged dry at 1.000, sweetened in the keg two days later: nothing fermented again."""
    batch_id = cider.fermenting_cider(client)["id"]
    _package(client, batch_id, packaging_date=_days_ago(5).date().isoformat())
    cider.sweeten(client, batch_id, SUGAR)
    cider.back_sweeten(client, batch_id, _days_ago(3), gravity_after=1.015)

    batch = cider.get(client, batch_id)
    assert batch["measured_abv"] == pytest.approx(6.5625)

    # Kegged and sweetened on the same day: which came first is not known.
    cider.record(client, batch_id, "back_sweeten", done_at=_days_ago(5).isoformat())
    assert cider.get(client, batch_id)["measured_abv"] == pytest.approx(6.5625)


def test_the_saved_abv_follows_a_reading_that_is_corrected(client):
    batch_id = _fermented_again(client, gravity_before=None)
    assert _package(client, batch_id, measured_fg=None)["measured_abv"] == pytest.approx(8.53125)

    before, after = cider.ok(client.get(f"/batches/{batch_id}/fermentation/readings"))
    cider.ok(client.put(f"/fermentation/readings/{after['id']}", json={"gravity": 1.005}))
    # 50 points, and 10 of the 15.
    assert cider.get(client, batch_id)["measured_abv"] == pytest.approx(7.875)

    cider.ok(client.post(
        f"/batches/{batch_id}/fermentation/readings/exclude",
        json={"reading_ids": [after["id"]], "excluded": True},
    ))
    assert cider.get(client, batch_id)["measured_abv"] == pytest.approx(6.5625)


def test_the_last_reading_before_the_sweetener_is_the_gravity_before_everywhere(client):
    batch_id = _fermented_again(client, last=1.015, gravity_before=None)

    batch = cider.get(client, batch_id)
    assert cider.chart(client, batch_id)["abv"][-1] == 6.56
    assert batch["finishing"]["gravity_before"] == 1.000
    assert batch["finishing"]["final_abv"] == 6.56
    assert cider.figures(batch)["attenuation"]["value"] == 100
    # Not the 4.6 % of 1.050 down to 1.015.
    assert _package(client, batch_id, measured_fg=1.015)["measured_abv"] == pytest.approx(6.5625)


@pytest.mark.parametrize("before, percent", [
    (1.000, 100),  # 50 of 50 points, and not (50 + 15) / 50 = 130 %
    (0.998, 104),  # 52 of 50: alcohol is lighter than water, so "apparent" passes 100
    (1.010, 80),
])
def test_the_attenuation_is_one_figure_everywhere(client, db_session, before, percent):
    batch_id = _fermented_again(client, last=None, gravity_before=before)
    cider.hydrometer(db_session, batch_id, [(120, 1.000)])

    assert cider.chart(client, batch_id)["attenuation"][-1] == percent
    assert _vessel(client)[1] == percent
    assert cider.figures(cider.get(client, batch_id))["attenuation"]["value"] == percent
    _package(client, batch_id)
    assert cider.ok(client.get("/dashboard/summary"))["figures"]["attenuation"]["mean_pct"] == percent


def _hydrometer_after_sweetening(db_session, batch_id):
    """Four days of 1.012, every two hours, since the sweetener went in."""
    cider.hydrometer(db_session, batch_id, [(120 * n, 1.012) for n in range(1, 48)])


@pytest.mark.parametrize("by_hand", [True, False])
def test_the_dashboard_s_abv_holds_when_the_reading_before_is_long_ago(client, db_session, by_hand):
    batch_id = cider.fermenting_cider(client)["id"]
    _hydrometer_after_sweetening(db_session, batch_id)
    cider.read(client, batch_id, _days_ago(5), 1.000)
    if not by_hand:
        device = db_session.query(models.Device).one()
        reading = db_session.query(models.FermentationReadings).filter_by(source="manual").one()
        reading.device_id, reading.source = device.id, "device"
        db_session.commit()
    cider.record(client, batch_id, "back_sweeten", done_at=_days_ago(4.5).isoformat())

    chart = cider.chart(client, batch_id)

    assert _vessel(client) == (6.56, 100.0)
    assert (chart["abv"][-1], chart["attenuation"][-1]) == (6.56, 100.0)


def test_a_flat_hydrometer_or_a_hidden_reading_is_not_the_gravity_before(client, db_session):
    batch_id = cider.fermenting_cider(client)["id"]
    _hydrometer_after_sweetening(db_session, batch_id)
    device = db_session.query(models.Device).one()
    cider.read(client, batch_id, _days_ago(7), 1.000)
    db_session.add_all([
        models.FermentationReadings(
            batch_id=batch_id, device_id=device.id, source="device", gravity=1.030,
            timestamp=_days_ago(6) + timedelta(minutes=n), raw={"angle": 88.0},
        )
        for n in range(60)
    ])
    db_session.add(models.FermentationReadings(
        batch_id=batch_id, source="manual", gravity=1.040, timestamp=_days_ago(5), excluded=True,
    ))
    db_session.commit()
    cider.record(client, batch_id, "back_sweeten", done_at=_days_ago(4.5).isoformat())

    assert _vessel(client) == (6.56, 100.0)
    assert cider.get(client, batch_id)["finishing"]["gravity_before"] == 1.000


def test_a_cider_whose_gravity_before_is_not_known_is_left_out_of_the_averages(client):
    dry = cider.fermenting_cider(client, "Dry")["id"]
    _package(client, dry)
    sweet = cider.fermenting_cider(client, "Sweet", batch_number=2)["id"]
    cider.record(client, sweet, "back_sweeten", done_at=_days_ago(3).isoformat())
    batch = _package(client, sweet, measured_fg=1.012)
    assert cider.figures(batch)["attenuation"]["value"] is None

    figures = cider.ok(client.get("/dashboard/summary"))["figures"]

    assert figures["attenuation"] == {"sample_size": 1, "mean_pct": 100.0}
    assert (figures["fg"]["sample_size"], figures["fg"]["mean_delta"]) == (1, 0.0)


@pytest.mark.parametrize("juice_l, worked_out", [(2.0, 5.97), (None, 6.56)])
def test_an_abv_that_was_typed_is_the_final_abv_on_every_card(client, juice_l, worked_out):
    batch_id = cider.fermenting_cider(client)["id"]
    if juice_l:
        cider.sweeten(client, batch_id, {**cider.SWEET_JUICE, "amount": juice_l})
    cider.back_sweeten(client, batch_id, _days_ago(1), gravity_after=1.005, volume_before_l=20.0)

    batch = _package(client, batch_id, measured_fg=1.005, measured_abv=5.0)

    row = cider.figures(batch)["abv"]
    assert (batch["measured_abv"], row["value"]) == (5.0, 5.0)
    assert row["note"] == f"From the packaging record. The gravities say {round(worked_out, 1)} %."
    assert batch["finishing"]["final_abv"] == worked_out
