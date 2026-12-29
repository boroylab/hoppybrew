"""POST /beer-styles/bulk-import: the shared mapping, and no renumbering (#438).

This endpoint had no tests. It is what the CSV import on the Beer Styles page
posts to, and it used to offer ``replace_existing``, which deleted a whole
source's styles and re-inserted them - renumbering every id that
``recipes.style_id`` and the ``/beer-styles/<id>`` URLs depend on.
"""

import pytest

import Database.Models as models


def _import(client, styles, **kwargs):
    payload = {"styles": styles, "source_name": "Test Guidelines", **kwargs}
    response = client.post("/beer-styles/bulk-import", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_a_page_shaped_item_lands_under_the_right_headings(client, db_session):
    _import(
        client,
        [
            {
                "name": "New Zealand-Style India Pale Ale",
                "url": "https://example.invalid/guidelines/#936",
                "color_description": "Pale gold to amber",
                "clarity": "A light haze is fine",
                "malt_aroma_flavor": "Soft bread and biscuit",
                "hop_aroma_flavor": "Strong, with stone fruit",
                "bitterness_description": "Firm to very firm",
                "fermentation_characteristics": "Fruit from the yeast is faint to strong",
                "body": "Light to medium",
                "additional_notes": "No butterscotch note",
            }
        ],
    )

    style = (
        db_session.query(models.BeerStyle)
        .filter(models.BeerStyle.name == "New Zealand-Style India Pale Ale")
        .one()
    )
    assert style.appearance == "Color: Pale gold to amber\nClarity: A light haze is fine"
    assert style.aroma == (
        "Malt aroma and flavor: Soft bread and biscuit\n"
        "Hop aroma and flavor: Strong, with stone fruit"
    )
    assert style.flavor == (
        "Bitterness: Firm to very firm\n"
        "Fermentation character: Fruit from the yeast is faint to strong"
    )
    assert style.mouthfeel == "Light to medium"
    assert style.comments == "No butterscotch note"
    assert style.source_url == "https://example.invalid/guidelines/#936"


def test_the_source_link_is_stored_instead_of_dropped(client, db_session):
    """BeerStyleBulkImportItem always carried `url`; the mapping threw it away."""
    _import(
        client,
        [
            {
                "name": "American Light Lager",
                "bjcp_id": "1A",
                "url": "https://www.bjcp.org/style/2021/1/1A/american-light-lager/",
                "aroma": "Hardly any malt on the nose",
            }
        ],
    )

    style = db_session.query(models.BeerStyle).one()
    assert style.source_url == (
        "https://www.bjcp.org/style/2021/1/1A/american-light-lager/"
    )
    assert style.style_code == "1A"


def test_an_item_that_states_a_whole_section_keeps_its_own_text(client, db_session):
    """The BJCP scrape writes sections; the pages write individual fields."""
    _import(
        client,
        [
            {
                "name": "Belgian Dubbel",
                "aroma": "Rich malty sweetness with complex esters",
                "appearance": "Dark amber to copper, good clarity",
                "flavor": "Similar to the aroma, with a dry finish",
                "mouthfeel": "Medium-full body, moderate carbonation",
                "comments": "Most are bottle conditioned",
                "history": "A Trappist tradition",
                "ingredients": "Belgian yeast, dark candi sugar",
                "style_comparison": "Darker than a Belgian blonde",
                "commercial_examples": "Westmalle Dubbel",
            }
        ],
    )

    style = db_session.query(models.BeerStyle).one()
    assert style.aroma == "Rich malty sweetness with complex esters"
    assert style.appearance == "Dark amber to copper, good clarity"
    assert style.history == "A Trappist tradition"
    assert style.comparison == "Darker than a Belgian blonde"
    assert style.examples == "Westmalle Dubbel"


def test_the_csv_description_column_is_no_longer_dropped(client, db_session):
    """The import schema had no description field at all, so it went nowhere."""
    _import(
        client,
        [{"name": "My House Pale", "description": "What I actually brew"}],
        source_name="CSV Import",
    )

    style = db_session.query(models.BeerStyle).one()
    assert style.description == "What I actually brew"


def test_importing_again_updates_in_place_and_keeps_the_id(client, db_session):
    _import(client, [{"name": "Saison", "abv_min": 5.0, "abv_max": 7.0}])
    style = db_session.query(models.BeerStyle).one()
    style_id = style.id

    result = _import(client, [{"name": "Saison", "abv_min": 5.5, "abv_max": 8.5}])

    db_session.expire_all()
    assert result["imported_count"] == 0
    assert result["updated_count"] == 1
    again = db_session.query(models.BeerStyle).one()
    assert again.id == style_id
    assert float(again.abv_min) == 5.5


def test_an_import_of_numbers_cannot_blank_the_text_already_there(client, db_session):
    """A CSV of names and gravities must not wipe a style's description."""
    _import(
        client,
        [{"name": "Saison", "description": "Dry, spicy, highly carbonated"}],
    )

    _import(client, [{"name": "Saison", "abv_min": 5.0, "abv_max": 7.0}])

    db_session.expire_all()
    style = db_session.query(models.BeerStyle).one()
    assert style.description == "Dry, spicy, highly carbonated"
    assert float(style.abv_min) == 5.0


def test_a_custom_style_is_not_overwritten_where_the_guideline_has_one(client, db_session):
    source = models.StyleGuidelineSource(name="Test Guidelines", is_active=True)
    db_session.add(source)
    db_session.flush()
    db_session.add(models.BeerStyle(guideline_source_id=source.id, name="Saison", is_custom=False))
    db_session.commit()
    custom = models.BeerStyle(
        guideline_source_id=source.id,
        name="Saison",
        is_custom=True,
        description="My own notes",
    )
    db_session.add(custom)
    db_session.commit()
    custom_id = custom.id

    result = _import(client, [{"name": "Saison", "description": "From a file"}])

    db_session.expire_all()
    assert (result["imported_count"], result["updated_count"]) == (0, 1)
    assert db_session.get(models.BeerStyle, custom_id).description == "My own notes"


def _styles(db_session):
    db_session.expire_all()
    rows = db_session.query(models.BeerStyle).order_by(models.BeerStyle.id)
    return [(row.name, float(row.abv_max), row.is_custom) for row in rows]


@pytest.mark.parametrize("source_name", ["CSV Import", "Our club"])
def test_a_style_of_one_s_own_is_updated(client, db_session, source_name):
    """It came back as a second one, locked for good (#391)."""
    body = {"name": "House ale", "abv_max": 5.0}
    if source_name == "Our club":
        source = client.post("/style-guideline-sources", json={"name": source_name}).json()
        body["guideline_source_id"] = source["id"]
    assert client.post("/beer-styles", json=body).status_code in (200, 201)

    result = _import(client, [{"name": "House Ale", "abv_max": 5.5}], source_name=source_name)

    assert (result["imported_count"], result["updated_count"]) == (0, 1)
    assert _styles(db_session) == [("House ale", 5.5, True)]


@pytest.mark.parametrize("source_name", ["CSV Import", "Our club"])
def test_a_style_from_a_file_can_be_corrected_and_deleted(client, db_session, source_name):
    _import(client, [{"name": "Farm ale", "abv_max": 55}], source_name=source_name)
    style_id = db_session.query(models.BeerStyle).one().id
    assert client.put(f"/beer-styles/{style_id}", json={"abv_max": 5.5}).status_code == 200
    # The file again still finds it.
    _import(client, [{"name": "Farm ale", "abv_max": 6}], source_name=source_name)
    assert _styles(db_session) == [("Farm ale", 6.0, True)]
    assert client.delete(f"/beer-styles/{style_id}").status_code in (200, 204)


def test_the_locked_copy_of_an_earlier_import_can_go(client, db_session):
    source = models.StyleGuidelineSource(name="CSV Import", is_active=True)
    db_session.add_all([source, models.BeerStyle(name="House ale", abv_max=5, is_custom=True)])
    db_session.flush()
    copy = models.BeerStyle(name="House ale", abv_max=5.5, is_custom=False, guideline_source_id=source.id)
    db_session.add(copy)
    db_session.commit()
    # Both are in the page's own export, and go back where they came from.
    _import(client, [{"name": "House ale", "abv_max": 5.1}, {"name": "House ale", "abv_max": 5.6}],
            source_name="CSV Import")
    assert _styles(db_session) == [("House ale", 5.1, True), ("House ale", 5.6, False)]
    assert client.delete(f"/beer-styles/{copy.id}").status_code in (200, 204)


@pytest.mark.parametrize("filled", [False, True])
def test_a_guideline_the_app_refreshes_stays_the_app_s(client, db_session, filled):
    """An export brought to a new install is filled in by a refresh, not doubled by it."""
    if filled:
        source = models.StyleGuidelineSource(name="Brewers Association 2026", is_active=True)
        db_session.add(source)
        db_session.flush()
        db_session.add(models.BeerStyle(name="Bitter", abv_max=5, is_custom=False, guideline_source_id=source.id))
        db_session.commit()
    _import(client, [{"name": "Farm ale", "abv_max": 6}], source_name="Brewers Association 2026")
    assert _styles(db_session)[-1] == ("Farm ale", 6.0, filled)


def test_replace_existing_is_gone_and_deletes_nothing(client, db_session):
    """Sending the old flag must not delete a source's styles.

    Since #430 the flag is refused by name rather than ignored: the whole
    import is a 422, so nothing is deleted and nothing is added.
    """
    _import(client, [{"name": "Saison", "description": "Keep me"}])
    style_id = db_session.query(models.BeerStyle).one().id

    response = client.post(
        "/beer-styles/bulk-import",
        json={
            "styles": [{"name": "Kolsch", "description": "A new one"}],
            "source_name": "Test Guidelines",
            "replace_existing": True,
        },
    )
    assert response.status_code == 422
    assert [e["loc"] for e in response.json()["detail"]] == [
        ["body", "replace_existing"]
    ]

    db_session.expire_all()
    names = {s.name for s in db_session.query(models.BeerStyle).all()}
    assert names == {"Saison"}
    assert db_session.get(models.BeerStyle, style_id).description == "Keep me"


def test_a_bad_row_is_skipped_and_reported_without_losing_the_rest(client, db_session):
    result = _import(
        client,
        [
            {"name": "Good One", "description": "fine"},
            {"name": "x" * 400},  # longer than the name column
            {"name": "Another Good One", "description": "also fine"},
        ],
    )

    assert result["skipped_count"] == 1
    assert result["errors"][0].endswith("name: String should have at most 255 characters")
    names = {s.name for s in db_session.query(models.BeerStyle).all()}
    assert {"Good One", "Another Good One"} <= names


def test_a_reimported_export_updates_its_styles_and_adds_none(client, db_session):
    """The page's export, imported again, matches by source + name (#550).

    The page now sends each Source in the file as its own request, so an
    exported "BJCP 2021" row lands on the BJCP 2021 style it came from. Before,
    every row went to "CSV Import" and each re-import added a copy.
    """
    source = models.StyleGuidelineSource(name="BJCP 2021", is_active=True)
    db_session.add(source)
    db_session.commit()
    ipa = models.BeerStyle(
        guideline_source_id=source.id, name="American IPA", ibu_min=40, ibu_max=70
    )
    weisse = models.BeerStyle(
        guideline_source_id=source.id, name="Berliner Weisse", ibu_min=3, ibu_max=8
    )
    db_session.add_all([ipa, weisse])
    db_session.commit()
    ids = {ipa.id, weisse.id}

    result = _import(
        client,
        [
            {"name": "American IPA", "style_code": "21A", "ibu_min": 40, "ibu_max": 70},
            {"name": "berliner  weisse", "style_code": "23A", "ibu_min": 3, "ibu_max": 7.5},
        ],
        source_name="BJCP 2021",
    )

    assert (result["imported_count"], result["updated_count"]) == (0, 2)
    db_session.expire_all()
    assert {s.id for s in db_session.query(models.BeerStyle).all()} == ids
    assert db_session.query(models.StyleGuidelineSource).count() == 1
    assert float(db_session.get(models.BeerStyle, weisse.id).ibu_max) == 7.5


def test_a_decimal_ibu_is_stored_as_sent(client, db_session):
    """IBU is NUMERIC since 0085 (#550): 7.5 used to be cut to 7."""
    _import(client, [{"name": "Gose", "ibu_min": 7.5, "ibu_max": 12.25}])

    style = db_session.query(models.BeerStyle).one()
    assert (float(style.ibu_min), float(style.ibu_max)) == (7.5, 12.25)
    response = client.get(f"/beer-styles/{style.id}")
    assert response.status_code == 200
    assert (response.json()["ibu_min"], response.json()["ibu_max"]) == (7.5, 12.25)
