"""A product's name without its pack size (#134).

The catalogue stores each pack (500 g, 1 kg, 25 kg) as a row of its own; this
is what their names have in common.
"""

from __future__ import annotations

import re
from typing import Optional

# Size tokens embedded in product names, e.g. "1 kg", "500g", "11 g", "5 l",
# "1ks". Stripped to derive the base product name.
_SIZE_TOKEN_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:kg|g|mg|l|ml|cl|ks|ct|pcs?|pieces?|szt|x)\b",
    re.IGNORECASE,
)
_MULTISPACE_RE = re.compile(r"\s+")


def normalize_base_name(name: Optional[str], package_size: Optional[str] = None) -> str:
    """Return a product's base name with size tokens removed, lowercased.

    Removes any inline size tokens, then the explicit ``package_size`` (if
    given) when it is still there as a whole word, plus leftover separators, so
    "Pilsner Malt 1 kg" and "Pilsner Malt 500 g" share the base "pilsner malt".

    The size tokens go first and ``package_size`` only as a whole word (#39).
    The scrapers store ``package_size`` as the bare number ("1" for "1KG",
    "500" for "500G"); replacing that text anywhere in the name took the digits
    out of "1KG" and left "KG" behind (and turned "2021" into "202"), so the
    1 kg and 500 g rows of one malt got different base names and never grouped.
    """
    base = (name or "").strip()
    base = _SIZE_TOKEN_RE.sub(" ", base)
    if package_size and str(package_size).strip():
        size = re.escape(str(package_size).strip())
        base = re.sub(rf"(?<!\w){size}(?!\w)", " ", base, flags=re.IGNORECASE)
    # Drop leftover separators left behind by a stripped size (e.g. trailing "-").
    base = re.sub(r"[\-–—,:]+", " ", base)
    base = _MULTISPACE_RE.sub(" ", base).strip(" -–—,:").lower()
    return base
