"""What a column cannot hold is refused by name, before it reaches the database.

The schemas bound what makes no sense in brewing; how long a text or how large a
number a column takes is known only here. PostgreSQL refuses the rest with a
``DataError`` or an ``IntegrityError``, which the brewer saw as "Internal Server
Error": a note of 300 characters on an equipment profile, an emptied name. So
every write is held against its columns, and the refusal is the same 422 a schema
gives, naming the field. It covers a column added next year without a line here.

SQLite takes all of it. The refusal is the same on both, so a test sees it.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import BigInteger, Enum, Float, Integer, Numeric, String, inspect
from sqlalchemy.exc import DataError, IntegrityError

#: What an ``integer`` column of PostgreSQL holds.
INTEGER_MAX = 2**31 - 1

EMPTY = "cannot be empty. Send a value, or leave the field out to keep the one that is already saved."
TOO_LARGE = "is too large to store."
ODD_CHARACTER = "There is a character in this that cannot be kept. Type it again without it."


class DoesNotFit(HTTPException, ValueError):
    """422 with the fields and what is wrong with each, in the shape a schema gives."""

    def __init__(self, problems: dict[str, str]):
        self.problems = problems
        super().__init__(
            status_code=422,
            detail=[
                {"type": "does_not_fit", "loc": ["body", field], "msg": problem}
                for field, problem in problems.items()
            ],
        )

    def __str__(self) -> str:
        return "; ".join(f"{field}: {problem}" for field, problem in self.problems.items())


#: Not a fault of the server: an endpoint that answers every other exception with a
#: 500 of its own lets these through (``main.py`` has the words for the last two).
REFUSED = (DoesNotFit, DataError, IntegrityError)


def problem_with(value: Any, column) -> Optional[str]:
    """Why ``column`` cannot hold ``value``, or ``None``."""
    kind = column.type
    if isinstance(value, str) and isinstance(kind, String) and not isinstance(kind, Enum):
        if kind.length and len(value) > kind.length:
            return f"String should have at most {kind.length} characters"
        if "\x00" in value:
            return ODD_CHARACTER
    elif isinstance(value, bool) or value is None:
        return None
    elif isinstance(kind, Integer) and not isinstance(kind, BigInteger):
        if isinstance(value, int) and abs(value) > INTEGER_MAX:
            return TOO_LARGE
    elif isinstance(kind, Numeric) and not isinstance(kind, Float) and kind.precision:
        if isinstance(value, (int, float, Decimal)):
            if abs(value) >= 10 ** (kind.precision - (kind.scale or 0)):
                return TOO_LARGE
    return None


def check_fit(model, values: dict[str, Any]) -> None:
    """For a list of rows of which a bad one is left out: refuse it before it is added."""
    columns = inspect(model).columns
    problems = {name: problem_with(value, columns[name]) for name, value in values.items() if name in columns}
    if any(problems.values()):
        raise DoesNotFit({name: problem for name, problem in problems.items() if problem})


def refuse_what_does_not_fit(session, _context=None, _instances=None) -> None:
    """``before_flush``: look at what this write changes, and at nothing else."""
    problems: dict[str, str] = {}
    for row in (*session.new, *session.dirty):
        state = inspect(row)
        for attribute in state.mapper.column_attrs:
            written = state.attrs[attribute.key].history.added
            if not written:
                continue
            column = attribute.columns[0]
            problem = problem_with(written[0], column)
            # Only a row that is there: a new one gets its defaults, and the
            # numbers of what it belongs to, while it is written.
            if written[0] is None and state.persistent and not column.nullable:
                problem = EMPTY
            if problem:
                problems.setdefault(attribute.key, problem)
    if problems:
        raise DoesNotFit(problems)
