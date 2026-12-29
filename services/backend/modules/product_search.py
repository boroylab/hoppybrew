"""The product search: which listings answer what was typed (#317).

Pure functions over what ``product_words`` has read from the names and the
query, so "liquid ball lock" finds "narážeč ball lock nápoj". What only
mentions it (parts, adapters, sets) is told apart from what it is. Which
listings are one product is the catalogue's to say (``modules.catalogue``).
"""

from __future__ import annotations

import re
from typing import Iterable, List, Optional, Protocol, Tuple, TypeVar

from modules.product_words import PROPERTIES, Query, Reading, one_mistake, with_long_names

# Asked for one of these, a listing that does not say is left out. For the
# others (side, thread, hose) it stays: the page says what is not known.
_MUST_SAY = frozenset({"variety", "strain", "system", "volume", "type", "sort", "size"})


class _HasReading(Protocol):
    reading: Reading


Listing = TypeVar("Listing", bound=_HasReading)


def _has_word(text: str, word: str, kind: Optional[str] = None) -> bool:
    if any(letter.isdigit() for letter in word):
        # "100g" is "100 g", and not 1000.
        # And "34/70" is "W34/70".
        before = r"(?<![\d./])" if word[0].isdigit() else "(?<= )"
        return _written(text, word) or re.search(rf"{before}{re.escape(word)}(?!\d)", text) is not None
    if f" {word}" in text:
        return True
    if len(word) < 5:
        return False
    # "SafLager" is a lager yeast, but Caramunich is no Munich. "El Dorado" is typed in one word too.
    if kind == "yeast" and f"{word} " in text:
        return True
    if word in text.replace(" ", "") and re.search(rf"(?<= ){' ?'.join(word)}", text):
        return True
    return any(one_mistake(word, other) for other in text.split())


def _written(text: str, typed: str) -> bool:
    """Whether a name has "35l" as it was typed, or as "35 l"."""
    spaced = " ?".join(re.escape(part) for part in re.findall(r"\d+(?:[./]\d+)*|[a-z]+", typed))
    return re.search(rf"(?<![a-z0-9.]){spaced}(?![a-z0-9])", text) is not None


def answers(reading: Reading, query: Query) -> bool:
    """Whether a name is what was asked for, or names it."""
    props, kind = reading.props, reading.kind
    # Asked for no more than "stainless", a name that says nothing is no answer.
    if not query.kinds and not query.words and not any(props.get(name) or name in query.typed for name in query.props):
        return False
    if query.kinds and not {kind, *reading.also} & set(query.kinds):
        return False
    for name, asked in query.props.items():
        stated = props.get(name)
        if stated:
            if not (with_long_names(asked) if name == "variety" else set(asked)) & set(stated):
                return False
        elif name in query.typed and kind not in (PROPERTIES[name][1] or ()):
            # A cover for a 35 l kettle, a beer kit named after a hop.
            if not any(_written(reading.text, typed) for typed in query.typed[name]):
                return False
        elif name in _MUST_SAY or name == "hose" and kind == "hose":
            return False
    return all(_has_word(reading.text, word, kind) for word in query.words)


def find(listings: Iterable[Listing], query: Query) -> Tuple[List[Listing], List[Listing]]:
    """The listings that are what was asked for, and those that only name it."""
    main: List[Listing] = []
    related: List[Listing] = []
    asked = set(query.kinds)
    for listing in listings:
        if answers(listing.reading, query):
            (main if not asked or listing.reading.kind in asked else related).append(listing)
    if len(asked) > 1:
        # "airlock seal": what names both, if anything does.
        both = [m for m in main if asked <= {m.reading.kind, *m.reading.also}]
        if both:
            chosen = {id(m) for m in both}
            related += [m for m in main if id(m) not in chosen]
            main = both
    return main, related
