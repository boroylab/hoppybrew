# Test fixtures

## `ba_styles_sample.html`, `wbc_styles_sample.html`

Two invented guideline pages for the parsers in `Services/style_scrapers/`
(#438). Every style name, sentence and figure in them is made up. Only the
markup follows the two public pages the parsers read, because the parsers have
to be tested against that shape and not against tidy markup of our own.

The publishers' own pages, or excerpts of them, must not be committed here:
their text is theirs. If a page changes its markup, add the new shape to the
sample by hand, with made-up words and numbers.

What the samples hold, so that the tests keep meaning something:

- first page: four styles under four origin headings (an ale, a lager and a
  hybrid heading among them); `&#038;` in the field headings; values padded
  with long runs of tabs; a colour given as a word with an open-ended figure
  ("41+(82+ EBC)"); gravities with their trailing zeros dropped ("1.05-1.06");
  a style with text and no numbers at all, whose notes hold `<br />` and `<em>`.
- second page: a table of contents that carries the category and the origin;
  single-quoted attributes; several `<li>` on one line; the "fl" and "fi"
  ligatures; a category heading with lettered sub-styles and no text of its
  own; a category and its first sub-style with the same name; the same anchor
  on three headings, each repeating the same three sub-styles; a style whose
  old number no longer exists on the page; alcohol written as a floor
  ("6.1%+ (7.7%+)", ">6.1% (>7.7%)") and as a ceiling ("<0.3% abw (<0.4%
  abv)"); a bare "<=" inside a sentence; inline `<i>` in a value; and a cider
  with the apple and tannin headings, an empty statistics block and its
  alcohol range inside the notes.

To check the parsers against the pages as they are today, without saving
anything, run the refresh as a dry run:

```bash
python -m tools.refresh_beer_styles --dry-run
```

The second publisher's address serves a newer edition than the one the parser
was first written for (seen 2026-12-07): styles are renumbered, the ciders are
reorganised and some figures are written differently ("6.4% or higher",
"Alcohol by Volume (ABV): 3.0%-10.0%"). Those shapes are covered by
`test_parse_abv_shapes` and `test_prose_abv_in_the_2027_cider_markup` in
`tests/test_modules/test_style_scrapers_parsers.py`.

## `beerxml_required_only.xml`

A BeerXML 1.0 recipe written for #499 with only the elements the standard
requires, in every record type it has (RECIPE, STYLE, HOP, FERMENTABLE, MISC,
YEAST, WATER, MASH, MASH_STEP). No NOTES anywhere. Both importers have to take
it: the backend's (`tests/test_endpoints/test_beerxml_optional_elements.py`)
and the import page's preview in the frontend
(`services/nuxt3-shadcn/test/components/beerxmlPreview.spec.ts`, which reads
this file by relative path).

## `brewfather_export_reimport.json`

A small Brewfather "Export all" file (`Brewfather_Export_User_1`, v3.0.0
shape) written for `tests/test_endpoints/test_brewfather_reimport.py` (#566):
importing it twice must add nothing and leave stock unchanged. Every id in it
is made up (`fx...`, `hx...`, `bx...`); nothing comes from a real account. It
holds the cases a name-based match would get wrong -- two inventory lots both
called "Pilsner Malt" from different maltsters, two batches both called
"Batch" (Brewfather's default name) -- plus an item with a price but no stock,
one with neither, and a batch with no brew date (only `_created`).
