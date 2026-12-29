"""Text as a search compares it: lower case and without accents.

A brewer types "zatecky" and means "Žatecký". The database cannot be asked to
ignore accents without an extension, so the letters are replaced one by one.
"""

import unicodedata

from sqlalchemy import func


def _base(letter: str) -> str:
    return unicodedata.normalize("NFD", letter)[0].lower()


# Latin letters with an accent (À to ž), and the plain letter of each. The
# capitals too: ``lower()`` of a database may know only A to Z.
_ACCENTED = "".join(
    chr(code)
    for code in range(0xC0, 0x17F)
    if len(unicodedata.normalize("NFD", chr(code))) > 1
)
_PLAIN = "".join(_base(letter) for letter in _ACCENTED)
_TABLE = str.maketrans(_ACCENTED, _PLAIN)


def plain(text: str) -> str:
    return text.translate(_TABLE).lower()


def plain_column(column, dialect: str):
    """``plain`` for a column, in PostgreSQL or SQLite."""
    if dialect == "postgresql":
        return func.lower(func.translate(column, _ACCENTED, _PLAIN))
    # SQLite has no translate(); only the letters of the app's languages, or
    # the expression would grow too deep.
    for letter in "ÁáÄäČčĎďÉéĚěÍíĹĺĽľŇňÓóÔôÖöŔŕŘřŠšŤťÚúŮůÜüÝýŽž":
        column = func.replace(column, letter, _base(letter))
    return func.lower(column)
