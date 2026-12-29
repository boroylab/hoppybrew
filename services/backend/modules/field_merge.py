"""Merging a save with what is stored now, field by field (#212, #235, #284).

The same batch or the settings page is often open on two devices. A save used
to carry everything the page knew, so it wrote back old values of fields the
brewer never touched there. A save can now say in ``base`` what the page had
loaded for the fields it sends, and each field is judged by itself:

- **sent is what the page had**: the brewer did not change it, and what is
  stored stays;
- **stored is what the page had**, or already what is sent: the change goes in;
- **otherwise** somebody else changed the same field in the meantime. What is
  stored stays, and the field is a conflict for the brewer to decide.

A field ``base`` does not name goes in as it is, and a request with no
``base`` at all is an older page's: it writes everything it sends, as it
always did.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Tuple


def same_value(one: Any, other: Any) -> bool:
    """Equal, or both nothing: null, an empty text and an unticked box."""
    return one == other or (_is_nothing(one) and _is_nothing(other))


def _is_nothing(value: Any) -> bool:
    # ``is`` for False: 0 degrees is a reading.
    return value is None or value is False or value == "" or value == [] or value == {}


def merge_fields(
    stored: Mapping[str, Any], sent: Mapping[str, Any], base: Mapping[str, Any]
) -> Tuple[Dict[str, Any], List[str]]:
    """What of ``sent`` to write over ``stored``, and the fields in conflict."""
    changes: Dict[str, Any] = {}
    conflicts: List[str] = []
    for key, value in sent.items():
        if key not in base:
            changes[key] = value
        elif same_value(value, base[key]):
            continue
        elif same_value(stored.get(key), base[key]) or same_value(stored.get(key), value):
            changes[key] = value
        else:
            conflicts.append(key)
    return changes, conflicts


def merge_document(stored: Any, sent: Mapping[str, Any], base: Any) -> Dict[str, Any]:
    """``sent`` merged into a stored JSON document, at every depth.

    Only the keys in ``sent`` are looked at. Null takes a key out. A key in
    conflict keeps what is stored: the answer shows it, and that is how the
    page learns of it.
    """
    stored = stored if isinstance(stored, dict) else {}
    base = base if isinstance(base, dict) else {}
    merged = dict(stored)
    leaves = {}
    for key, value in sent.items():
        if isinstance(value, dict):
            merged[key] = merge_document(stored.get(key), value, base.get(key))
        else:
            leaves[key] = value
    changes, _ = merge_fields(stored, leaves, base)
    for key, value in changes.items():
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = value
    return merged
