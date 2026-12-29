"""The one field mapping, and the one that reads an old row back (#438)."""

from types import SimpleNamespace

from Services.style_scrapers.legacy_rows import from_stored_row
from Services.style_scrapers.mapping import beer_style_fields
from Services.style_scrapers.models import ScrapedStyle, StyleRange


def _style(**kwargs) -> ScrapedStyle:
    base = dict(
        name="New Zealand-Style India Pale Ale",
        source_url="https://example.invalid/guidelines/#936",
        origin="Other Origin Ale Styles",
        category="Ale",
        color="Pale gold to amber",
        clarity="A light haze is fine when served cold.",
        malt_aroma_flavor="Soft bread and biscuit",
        hop_aroma_flavor="Strong, with flowers and stone fruit",
        bitterness="Firm to very firm",
        fermentation_characteristics="Fruit from the yeast is faint to strong",
        body="Light to medium, finishing dry",
        additional_notes="Butterscotch and cooked-vegetable notes are faults.",
    )
    base.update(kwargs)
    return ScrapedStyle(**base)


def test_every_field_lands_under_the_heading_it_belongs_to():
    fields = beer_style_fields(_style())

    assert fields["appearance"] == (
        "Color: Pale gold to amber\n"
        "Clarity: A light haze is fine when served cold."
    )
    assert fields["aroma"] == (
        "Malt aroma and flavor: Soft bread and biscuit\n"
        "Hop aroma and flavor: Strong, with flowers and stone fruit"
    )
    assert fields["flavor"] == (
        "Bitterness: Firm to very firm\n"
        "Fermentation character: Fruit from the yeast is faint to strong"
    )
    assert fields["mouthfeel"] == "Light to medium, finishing dry"
    assert fields["comments"] == "Butterscotch and cooked-vegetable notes are faults."
    assert fields["source_url"] == "https://example.invalid/guidelines/#936"
    assert fields["subcategory"] == "Ale"


def test_the_bitterness_and_fermentation_no_longer_go_where_they_used_to():
    """They used to land in comments and mouthfeel, under the wrong headings."""
    fields = beer_style_fields(_style())
    assert "Firm to very firm" not in (fields["comments"] or "")
    assert "Fruit from the yeast" not in (fields["mouthfeel"] or "")


def test_description_holds_the_whole_text_because_search_reads_it():
    """GET /beer-styles?search= looks in name, description and examples."""
    description = beer_style_fields(_style())["description"]
    for fragment in (
        "Origin: Other Origin Ale Styles",
        "Color: Pale gold to amber",
        "Clarity: A light haze",
        "Malt aroma and flavor: Soft bread",
        "Hop aroma and flavor: Strong, with",
        "Bitterness: Firm",
        "Fermentation character: Fruit from the yeast",
        "Body: Light to medium",
        "Additional notes: Butterscotch and cooked-vegetable",
    ):
        assert fragment in description


def test_a_missing_field_leaves_its_section_shorter_not_empty():
    fields = beer_style_fields(_style(clarity=None))
    assert fields["appearance"] == "Color: Pale gold to amber"
    assert "Clarity" not in fields["description"]


def test_a_style_with_no_text_at_all_maps_to_nulls_not_empty_strings():
    fields = beer_style_fields(
        ScrapedStyle(name="Experimental Beer", source_url="https://example.invalid/#1")
    )
    for column in ("description", "aroma", "appearance", "flavor", "mouthfeel", "comments"):
        assert fields[column] is None


def test_cider_headings_join_the_aroma_and_flavor_sections():
    fields = beer_style_fields(
        _style(
            name="Tannic Cider",
            apple_aroma_flavor="Fresh apple, clear to strong",
            tannin="Clear to firm",
        )
    )
    assert "Apple aroma and flavor: Fresh apple, clear to strong" in fields["aroma"]
    assert "Tannin: Clear to firm" in fields["flavor"]


def test_numbers_keep_their_types_and_missing_ends():
    fields = beer_style_fields(
        _style(
            og=StyleRange(1.060, 1.070),
            ibu=StyleRange(7.5, 70),
            srm=StyleRange(40, None),
        )
    )
    assert (fields["og_min"], fields["og_max"]) == (1.060, 1.070)
    # ibu is a NUMERIC column since 0085 (#550): a half IBU is kept, not cut.
    assert (fields["ibu_min"], fields["ibu_max"]) == (7.5, 70)
    assert (fields["color_min_srm"], fields["color_max_srm"]) == (40, None)
    assert fields["fg_min"] is None


def test_subcategory_can_be_left_out_so_a_refresh_does_not_rewrite_it():
    assert "subcategory" not in beer_style_fields(_style(), with_subcategory=False)


# --------------------------------------------------------------------------
# Reading a row an older import wrote
# --------------------------------------------------------------------------


def _stored_row(**kwargs):
    """A World Beer Cup row as the PDF import left it."""
    base = dict(
        name="Classic India Pale Ale",
        style_code="112",
        description=(
            "Body: Fairly light to medium\n\n"
            "Notes: Hard water gives this beer a sharper, drier finish."
        ),
        aroma=(
            "Malt: A modest bread-like \ufb02avor sits behind the hops\n"
            "Hop: Strong, with \ufb02oral and resin notes"
        ),
        appearance=None,
        flavor=None,
        mouthfeel="Fruit from the yeast is faint to strong. No butterscotch note.",
        comments="Firm to very firm",
        overall_impression=None,
        og_min=None,
        og_max=None,
        fg_min=None,
        fg_max=None,
        abv_min=6.3,
        abv_max=7.5,
        ibu_min=50,
        ibu_max=70,
        color_min_srm=4,
        color_max_srm=12,
        color_min_ebc=8,
        color_max_ebc=24,
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_an_old_row_is_read_back_into_the_right_fields():
    style = from_stored_row(_stored_row())

    assert style.body == "Fairly light to medium"
    assert style.additional_notes.startswith("Hard water")
    assert style.malt_aroma_flavor.startswith("A modest bread-like")
    assert style.hop_aroma_flavor.startswith("Strong, with")
    # These two were in the wrong columns.
    assert style.bitterness == "Firm to very firm"
    assert style.fermentation_characteristics.startswith("Fruit from the yeast is faint to strong")
    assert (style.ibu.min, style.ibu.max) == (50, 70)


def test_reading_an_old_row_expands_its_ligatures():
    style = from_stored_row(_stored_row())
    assert "flavor" in style.malt_aroma_flavor
    assert "floral" in style.hop_aroma_flavor
    assert "\ufb02" not in style.malt_aroma_flavor + style.hop_aroma_flavor


def test_remapping_an_old_row_moves_its_text_under_the_right_headings():
    fields = beer_style_fields(from_stored_row(_stored_row()), with_subcategory=False)

    assert fields["mouthfeel"] == "Fairly light to medium"
    assert "Fruit from the yeast" not in fields["mouthfeel"]
    assert fields["comments"].startswith("Hard water")
    assert fields["flavor"].startswith("Bitterness: Firm to very firm")
    assert "Fermentation character: Fruit from the yeast" in fields["flavor"]


def test_a_row_already_in_the_new_shape_reads_back_unchanged():
    """A second refresh must not take the new labels apart and reshuffle them."""
    first = beer_style_fields(from_stored_row(_stored_row()), with_subcategory=False)
    remapped = _stored_row(
        description=first["description"],
        aroma=first["aroma"],
        appearance=first["appearance"],
        flavor=first["flavor"],
        mouthfeel=first["mouthfeel"],
        comments=first["comments"],
    )
    second = beer_style_fields(from_stored_row(remapped), with_subcategory=False)
    assert second == first


def test_an_old_row_with_colour_in_its_appearance_keeps_it():
    row = _stored_row(
        description="Color: Pale gold to amber\n\nNotes: Something worth keeping.",
        appearance="Color: Pale gold to amber\nClarity: A light haze is fine",
    )
    style = from_stored_row(row)
    assert style.color == "Pale gold to amber"
    assert style.clarity == "A light haze is fine"


# --------------------------------------------------------------------------
# A row the PDF import damaged
# --------------------------------------------------------------------------


# An invented row in the shape of one the PDF import damaged: it ran four
# sub-styles together, so the vital-statistics table and the whole of the next
# sub-style ended up inside the Notes - ending with the words "Additional
# notes:", which is a label the new mapping writes. Names, words and figures
# are made up; only the table headings are the ones the import left behind.
_DAMAGED_NOTES = (
    "Original Gravity (Plato) 1.031-1.036 (7.8-9.0 Plato) Apparent "
    "Extract/Final Gravity (Plato) 1.005-1.011 Alcohol by Weight (Volume) "
    "2.10%-3.00% Bitterness (IBU) 18-33 Color SRM (EBC) 6-13(12-26 EBC) "
    "d . Harbour Best Ale Color: Dark gold to copper "
    "Clarity: A light haze is fine when served cold Perceived Malt "
    "Aroma & Flavor: Some sweetness from the malt should remain "
    "Perceived Bitterness: Moderate and smooth Body: Medium Additional notes:"
)


def _damaged_row(**kwargs):
    base = dict(
        name="Harbour Mild or Best Ale",
        style_code="86",
        description=(
            "Color: Amber to dark amber\n\n"
            "Body: Fairly light\n\n"
            f"Notes: {_DAMAGED_NOTES}"
        ),
        aroma=(
            "Malt: Malt leads from the first sip to the last\n"
            "Hop: Faint to mild"
        ),
        mouthfeel=(
            "A trace of butterscotch is tolerated. Fruit from the yeast is "
            "faint."
        ),
        comments="Faint to mild",
    )
    base.update(kwargs)
    return _stored_row(**base)


def test_a_run_together_row_does_not_put_the_statistics_table_on_the_page():
    """The table and the next entry are cut, not relabelled into Comments."""
    style = from_stored_row(_damaged_row())

    assert style.color == "Amber to dark amber"
    assert style.body == "Fairly light"
    assert style.additional_notes is None
    for leak in ("Original Gravity", "Perceived Malt Aroma", "Harbour Best"):
        assert leak not in (style.additional_notes or "")


def test_a_run_together_row_keeps_its_own_bitterness_and_fermentation():
    """The words "Additional notes:" inside a value are not a label.

    Reading them as one made the row look already-refreshed, which sent the
    bitterness and the fermentation characteristics - the two fields the old
    import put in the wrong columns - to None instead of to their own
    headings.
    """
    style = from_stored_row(_damaged_row())

    assert style.bitterness == "Faint to mild"
    assert style.fermentation_characteristics.startswith("A trace of butterscotch")

    fields = beer_style_fields(style, with_subcategory=False)
    assert fields["flavor"].startswith("Bitterness: Faint to mild")
    assert "Fermentation character: A trace" in fields["flavor"]
    assert "Original Gravity" not in fields["description"]


def test_a_damaged_row_still_reads_back_unchanged_the_second_time():
    first = beer_style_fields(from_stored_row(_damaged_row()), with_subcategory=False)
    remapped = _damaged_row(
        description=first["description"],
        aroma=first["aroma"],
        appearance=first["appearance"],
        flavor=first["flavor"],
        mouthfeel=first["mouthfeel"],
        comments=first["comments"],
    )
    assert beer_style_fields(from_stored_row(remapped), with_subcategory=False) == first


def test_a_styles_own_words_are_not_mistaken_for_the_statistics_table():
    """Several styles write "original gravity" in an ordinary sentence.

    Three rows of the second guideline do: cutting a style's prose at its own
    words would be a worse fault than the run-together entry this guards
    against.
    """
    row = _stored_row(
        description=(
            "Body: Medium\n\n"
            "Notes: A beer of any strength may be entered here; its original "
            "gravity does not matter, and perceived bitterness is weighed "
            "against the base beer, not on its own."
        ),
    )
    style = from_stored_row(row)

    assert style.additional_notes.endswith("not on its own.")
    assert "original gravity" in style.additional_notes
    assert "perceived bitterness" in style.additional_notes
