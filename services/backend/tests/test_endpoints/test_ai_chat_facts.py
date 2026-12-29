"""What the AI chat is told: the figures of the pages, with their warnings."""

import json

import pytest

import Database.Models as models
from api import ai_tools
from modules.ai_chat import providers, turn
from tests.ai_fakes import Reply, compatible, sse
from tests.test_endpoints.test_ai_chat import (  # noqa: F401
    BEER, NEW_BEER, ask, events_of, fake, make, on,
)
from tests.test_endpoints.test_device_calibration import (  # noqa: F401
    INGEST, _body, _chart, _make_device, _sends, _set_unit, _ticking_clock,
)
from tests.test_endpoints.test_fermentation_plan_api import create_batch


def look(db, tool, **arguments):
    text, failed = ai_tools.run(db, ai_tools.Context(user_id=None, chat_id=1), tool, arguments)
    assert not failed, text
    return json.loads(text)


# -- the fermentation readings (#423) -----------------------------------------

def test_a_hydrometer_set_to_plato_that_sends_sg_gives_no_finished_beer(on, db_session):  # noqa: F811
    """1.050 taken for Plato is SG 1.0041: 93 % attenuation, on the first day."""
    batch_id, device_id, _ = _sends(on, "plato", [1.050, 1.040])
    assert _chart(on, batch_id)["sg_device_id"] == [device_id]

    readings = look(db_session, "get_batch", batch_id=batch_id)["fermentation_readings"]

    assert "set to degrees Plato" in readings["warnings"][0]
    assert readings["readings"] == 2 and readings["days"][0]["temperature_c"]
    assert not {"sg", "abv", "attenuation_percent"} & set(readings["days"][0])


def test_nor_do_the_readings_stored_before_the_unit_was_corrected(on, db_session):  # noqa: F811
    batch_id, device_id, _ = _sends(on, "plato", [1.050, 1.040])
    _set_unit(on, device_id, "sg")
    readings = look(db_session, "get_batch", batch_id=batch_id)["fermentation_readings"]
    assert "before" in readings["warnings"][0] and "sg" not in readings["days"][0]

    on.post(f"/devices/{device_id}/calibration/apply", json={})
    readings = look(db_session, "get_batch", batch_id=batch_id)["fermentation_readings"]
    assert "warnings" not in readings and readings["days"][0]["sg"] == 1.04


def test_what_the_page_leaves_out_is_said(on, db_session):  # noqa: F811
    batch_id, _, token = _sends(on, "sg", [1.050, 12.5])
    on.post(INGEST, json=_body(token, 88.0, gravity=1.030))
    readings = look(db_session, "get_batch", batch_id=batch_id)["fermentation_readings"]
    assert [text.split(":")[0] for text in readings["warnings"]][-2:] == [
        "Gravity left out for 1 reading", "Gravity left out for 1 reading"]
    assert readings["days"][0]["sg"] == 1.05


def test_two_fermenters_of_one_batch_are_not_mixed(on, db_session):  # noqa: F811
    batch_id, _, _ = _sends(on, "sg", [1.050, 1.030])
    device_id, token = _make_device(on, batch_id)
    _set_unit(on, device_id, "sg")
    on.put(f"/devices/{device_id}", json={"calibration_data": None})
    on.post(INGEST, json=_body(token, 50.0, gravity=1.012))

    told = look(db_session, "get_batch", batch_id=batch_id)["fermentation_readings"]

    assert [(d["from"], d["sg"]) for d in told["days"]] == [("hydrometer 1", 1.03), ("hydrometer 2", 1.012)]
    assert "iSpindel" not in json.dumps(told)


# -- what else it knows (#449) ------------------------------------------------

def test_a_colour_without_its_unit_is_ebc(on, db_session):  # noqa: F811
    """0.5 kg of malt at 150 EBC in 20 L. By hand: 150 EBC is 76.1 SRM and 56.7 °L, so with
    1.102 lb in 5.283 gal the MCU is 11.83, and 1.4922 * 11.83^0.6859 = 8.12 SRM, 16.0 EBC."""
    malt = {"grain_color": 150, "grain_weight_kg": 0.5, "batch_size_l": 20}
    told = look(db_session, "calculate", calculator="colour", inputs=malt)
    assert told == look(db_session, "calculate", calculator="colour", inputs={**malt, "color_unit": "ebc"})
    assert told["ebc"] == pytest.approx(16.0, abs=0.1)
    lovibond = look(db_session, "calculate", calculator="colour", inputs={**malt, "color_unit": "lovibond"})
    assert lovibond["ebc"] == pytest.approx(31.2, abs=0.1)


def test_a_profile_without_pressure_shows_none(on, db_session):  # noqa: F811
    for name, pressurized in (("Plain", False), ("Spunded", True)):
        db_session.add(models.FermentationProfiles(name=name, is_pressurized=pressurized, steps=[
            models.FermentationSteps(
                step_order=1, name="Primary", temperature=19, duration_days=5, pressure_psi=12)]))
    db_session.commit()
    rows = look(db_session, "list_profiles", kind="fermentation")["rows"]
    assert {row["name"]: row["what"] for row in rows} == {
        "Plain": "Primary: 19 °C, 5 days", "Spunded": "Primary: 19 °C, 5 days, 12 psi"}


def test_an_earlier_question_says_which_batch_it_was_about(on, fake, db_session):  # noqa: F811
    first, second = (create_batch(on, db_session, name=name) for name in ("Alpha", "Beta"))
    fake.says(compatible("It has been at 1.010 for four days, so it is finished."))
    start = events_of(ask(on, "How is it doing?", context={"kind": "batch", "id": first["id"]}))[0]
    events_of(ask(on, "Can I bottle it now?", chat_id=start["chat_id"],
                  context={"kind": "batch", "id": second["id"]}))
    _system, earlier, answer, question = fake.posts[-1]["messages"]
    assert "Alpha" in earlier["content"] and earlier["content"].endswith("How is it doing?")
    assert answer["content"].startswith("It has been") and "Beta" in question["content"]
    shown = on.get(f"/ai/chats/{start['chat_id']}").json()["messages"][0]
    assert shown["text"] == "How is it doing?"


def _tool_results(fake):  # noqa: F811
    return [m["content"] for m in fake.posts[-1]["messages"] if m["role"] == "tool"]


def test_nine_look_ups_at_once_are_eight_and_one_for_later(on, fake):  # noqa: F811
    calls = [("search_ingredients", {"query": f"malt {i}", "kind": "fermentable"}) for i in range(9)]
    fake.says(compatible(calls=calls), compatible("Here you go."))
    message = events_of(ask(on))[-1]["message"]
    assert (message["status"], message["text"]) == ("complete", "Here you go.")
    results = _tool_results(fake)
    assert len(results) == 9 and "Ask for this one again" in results[8]
    assert not any("Ask for this one again" in text for text in results[:8])


def test_calls_that_all_have_the_index_0_are_kept_apart(on, fake):  # noqa: F811
    def chunk(delta, reason=None):
        return {"choices": [{"index": 0, "delta": delta, "finish_reason": reason}]}

    def piece(**call):
        return chunk({"tool_calls": [{"index": 0, "type": "function", **call}]})

    fake.says(Reply(chunks=[*sse(
        piece(id="a", function={"name": "list_recipes", "arguments": "{\"sea"}),
        piece(function={"arguments": "rch\": \"x\"}"}),
        piece(id="b", function={"name": "list_stock", "arguments": "{}"}),
        chunk({}, "tool_calls"),
    ), b"data: [DONE]\n\n"]), compatible("Done."))
    assert events_of(ask(on))[-1]["message"]["text"] == "Done."
    assert [json.loads(text)["rows"] for text in _tool_results(fake)] == [[], []]


def test_a_proposal_is_taken_after_much_looking_up(on, fake, monkeypatch):  # noqa: F811
    monkeypatch.setattr(turn, "MAX_LOOKED_UP_CHARS", 1)
    fake.says(
        compatible(calls=[("list_recipes", {})]),
        compatible(calls=[("list_recipes", {}), ("propose_recipe", NEW_BEER)]),
        compatible("Have a look."),
    )
    events = events_of(ask(on))
    assert "No more look-ups" in _tool_results(fake)[1]
    assert [e["proposal"]["name"] for e in events if e["type"] == "proposal"] == ["Best Bitter"]


def test_and_after_the_last_round(on, fake):  # noqa: F811
    fake.says(
        *[compatible(calls=[("list_recipes", {})]) for _ in range(turn.MAX_ROUNDS)],
        compatible("This is what I would brew.", calls=[("propose_recipe", NEW_BEER)]),
    )
    events = events_of(ask(on))
    assert [e["type"] for e in events if e["type"] in ("proposal", "error")] == ["proposal"]
    assert (events[-1]["message"]["status"], events[-1]["message"]["notice"]) == ("complete", None)


# -- small faults (#458) ------------------------------------------------------

def test_an_answer_that_stops_after_the_look_up_says_so(on, fake):  # noqa: F811
    fake.says(compatible("Let me look at your recipes first.", calls=[("list_recipes", {})]), compatible(""))
    message = events_of(ask(on))[-1]["message"]
    assert (message["status"], message["notice"]["code"]) == ("complete", "empty")
    assert message["text"] == "Let me look at your recipes first."


def test_a_proposal_without_a_last_word_is_an_answer(on, fake):  # noqa: F811
    fake.says(compatible("I have an idea.", calls=[("propose_recipe", NEW_BEER)]), compatible(""))
    assert events_of(ask(on))[-1]["message"]["notice"] is None


def test_the_count_is_of_all_there_are(on, db_session):  # noqa: F811
    for number in range(230):
        db_session.add(models.Recipes(name=f"R{number}", batch_size=20, is_batch=False, beverage_type="beer"))
        db_session.add(models.LibraryMisc(name=f"Spice {number}", type="Spice", is_active=True))
    db_session.commit()
    recipes = look(db_session, "list_recipes")
    assert (len(recipes["rows"]), recipes["not_shown"]) == (40, 190)
    miscs = look(db_session, "search_ingredients", query="Spice", kind="misc")
    assert (len(miscs["rows"]), miscs["not_shown"]) == (12, 218)


def test_an_amount_nobody_filled_in_is_not_zero_and_stays_empty(on, fake, db_session):  # noqa: F811
    """Nor is a number without a unit a count of pieces."""
    recipe = make(on, {
        **BEER, "miscs": [{"name": "Mystery", "use": "Boil", "amount": 5, "time": 10}],
        "fermentables": [*BEER["fermentables"], {"name": "Wheat", "type": "Grain", "yield_": 80}]})

    told = look(db_session, "get_recipe", recipe_id=recipe["id"])

    wheat, mystery = told["fermentables"][1], told["miscs"][0]
    assert wheat["amount"].startswith("not filled in") and "amount_kg" not in wheat
    assert mystery["amount"] == 5 and "not known" in mystery["amount_unit"] and "amount_items" not in mystery
    fake.says(compatible(calls=[("propose_recipe", {"recipe_id": recipe["id"], "reason": "x", "recipe": {
        "fermentables": [{"name": "Pale malt", "type": "Grain", "amount_kg": 4.6},
                         {"name": "Wheat", "type": "Grain", "amount_kg": 0}],
        "miscs": [{"name": "Mystery", "type": "Other", "use": "Boil", "amount_items": 5}],
    }})]), compatible("Have a look."))
    [card] = [e["proposal"] for e in events_of(ask(on)) if e["type"] == "proposal"]
    assert [c["label"] for c in card["changes"]] == ["Pale malt"]
    on.post(f"/ai/proposals/{card['id']}/accept", json={"mode": "update"})
    saved = on.get(f"/recipes/{recipe['id']}").json()
    assert saved["fermentables"][1]["amount"] is None
    assert (saved["miscs"][0]["amount"], saved["miscs"][0]["display_amount"]) == (5, None)


@pytest.mark.parametrize("code, words, status, expected", [
    ("requests rate_limit_exceeded",
     "Rate limit reached on requests per min (RPM): Limit 3, Used 3, Requested 1. Please try again in 20s. You can "
     "increase your rate limit by adding a payment method at https://example.org/account/billing.",
     429, "rate_limited"),
    ("insufficient_quota", "You exceeded your current quota, please check your plan and billing details.",
     429, "no_credit"),
    ("billing_error", "There is an issue with your billing.", 400, "no_credit"),
    ("exceed_context_size_error", "the request exceeds the available context size, try increasing it",
     400, "too_long"),
])
def test_what_a_provider_says_is_explained_right(code, words, status, expected):
    assert providers.error_from(code, words, status).code == expected
