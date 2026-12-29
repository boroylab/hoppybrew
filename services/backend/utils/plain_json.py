"""Numbers that JSON has no word for."""

import math
from typing import Any


def without_nan(value: Any) -> Any:
    """``value`` with every NaN and infinity in it as None.

    Python reads and writes them as bare words, which neither the answers of the
    API nor a JSON column of PostgreSQL take.
    """
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: without_nan(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [without_nan(item) for item in value]
    return value
