"""Thousands of short rows at once.

The list of products looks at every listing the shops have. Fetched as rows,
nine thousand of them with ten columns are ninety thousand values the driver
converts one by one, which takes most of a second. The database packs them
into one JSON text instead, which Python reads in a few hundredths.
"""

from __future__ import annotations

import json
from collections import namedtuple
from typing import Any, Dict, List

from sqlalchemy import JSON, func, literal_column
from sqlalchemy.orm import Query, Session


def fetch(db: Session, query: Query, columns: Dict[str, Any]) -> List[Any]:
    """The rows of ``query`` with ``columns`` (name -> expression), as named
    tuples in the order of the first column. Numbers come as float, a boolean
    may come as 0 or 1, JSON as what it holds."""
    values = list(columns.values())
    if db.get_bind().dialect.name == "sqlite":
        packed = func.json_group_array(func.json_array(*(
            func.json(value) if isinstance(value.type, JSON) else value for value in values)))
    else:
        packed = func.json_agg(func.json_build_array(*values))
    found = query.with_entities(func.coalesce(packed, literal_column("'[]'")).label("rows")).scalar()
    row = namedtuple("row", list(columns))  # type: ignore[misc]
    found = json.loads(found) if isinstance(found, str) else found
    return sorted(map(row._make, found), key=lambda one: one[0])
