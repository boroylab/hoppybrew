"""Where the app's own pages are, and the texts they are translated with."""

from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

_BACKEND = Path(__file__).resolve().parent.parent


def spa_directory() -> Optional[Path]:
    """The generated SPA directory, or None when this build has no SPA.

    The image copies ``nuxt generate``'s ``.output/public`` next to the backend
    code; HOPPYBREW_STATIC_DIR overrides that. A directory without an
    ``index.html`` is treated as absent - a half-copied image should fall back
    to a working API rather than serve 404s that look like routing bugs.
    """
    configured = os.getenv("HOPPYBREW_STATIC_DIR")
    candidate = Path(configured) if configured else _BACKEND / "static"
    if (candidate / "index.html").is_file():
        return candidate
    return None


@lru_cache(maxsize=8)
def _catalogue(directory: Path, language: str) -> Dict[str, Any]:
    try:
        words = json.loads((directory / f"{language}.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return words if isinstance(words, dict) else {}


def said_in(language: Any, text: str, params: Sequence[Any] = ()) -> str:
    """``text`` as the app shows it in ``language``; English where it lacks one.

    For what the server sends to a brewer who has no page open to translate it.
    Reads the app's own files (docs/translating.md), or, in a checkout without
    a built app, the ones it is built from.
    """
    said = text
    if isinstance(language, str) and re.fullmatch(r"[a-z]{2}", language):
        built = spa_directory()
        directory = (built or _BACKEND.parent / "nuxt3-shadcn" / "public") / "locales"
        found = _catalogue(directory, language).get(text)
        if isinstance(found, dict):  # one form for each plural
            found = found.get("other")
        if isinstance(found, str):
            said = found
    return re.sub(
        r"\{(\d+)\}",
        lambda place: str(params[int(place[1])]) if int(place[1]) < len(params) else place[0],
        said,
    )
