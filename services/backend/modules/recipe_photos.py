"""The photo of a recipe, as a file (#214).

It used to be stored in ``recipes.image_url`` itself, as a ``data:`` URL: the
photo as the camera made it, up to 20 MB, in every answer that has the recipe
in it, once more in each batch brewed from it, and with the place where it was
taken. Now ``image_url`` holds the address of a file, and a browser asks for the
picture where it shows it.

The recipe page still sends a photo as a ``data:`` URL. :func:`kept_url` makes
the files of it the way the Tasting Journal does (``modules/journal_photos.py``):
turned upright, shrunk, nothing but its pixels, with a thumbnail beside it.

* ``<UPLOAD_DIR>/recipe-photos/<name>.jpg`` and ``<name>-thumb.jpg``, so they
  are in a backup with the other uploads.
* The name comes from the photo sent, so the same photo is stored once. A batch
  and a clone have the address of the recipe's own file. A file goes when no
  recipe and no saved version of one has its address any more.
* Everybody who is signed in may see it, as they may see the recipe.

:func:`move_stored` does the same for the photos that were in the database
already: at each start, which finds nothing to do after the first, and after a
restore, because an older backup has them in the old form.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable, Iterable, Optional, Set

from sqlalchemy import or_, update
from sqlalchemy.orm import Session

import Database.Models as models
from config import settings
from logger_config import get_logger
from modules import journal_photos
from modules.journal_photos import PhotoRefused
from utils.stored_files import stored_path

logger = get_logger(__name__)

PHOTOS_DIR = "recipe-photos"
#: What ``image_url`` starts with for a photo of ours.
URL_PREFIX = "/api/recipes/photos/"
#: A GIF could always be put on a recipe; its first picture is kept.
FORMATS = ("jpeg", "png", "webp", "gif")

_OURS = re.compile(re.escape(URL_PREFIX) + r"([0-9a-f]{32})\.jpg")
_FILE_NAME = re.compile(r"([0-9a-f]{32})(-thumb)?\.jpg(\.tmp)?")
_LEFTOVER_AGE = 24 * 3600
# One conversion at a time: at the start and after a restore.
_moving = threading.Lock()


def _root() -> Path:
    return (Path(settings.UPLOAD_DIR) / PHOTOS_DIR).resolve()


def _is_data(url: Optional[str]) -> bool:
    return isinstance(url, str) and url.lstrip()[:5].lower() == "data:"


def _bytes_of(url: str) -> bytes:
    head, comma, content = url.partition(",")
    try:
        if comma and head.lower().endswith(";base64"):
            return base64.b64decode(content)
    except (binascii.Error, ValueError):
        pass
    raise PhotoRefused("This file is not a photo. Choose a JPEG, PNG or WebP picture.")


def store(data: bytes) -> str:
    """Make the files of ``data`` unless they are there; their ``image_url``."""
    name = hashlib.sha256(data).hexdigest()[:32]
    picture, thumb = _root() / f"{name}.jpg", _root() / f"{name}-thumb.jpg"
    try:
        # As new again, so that no clean-up takes them before the recipe is saved.
        os.utime(picture)
        os.utime(thumb)
    except FileNotFoundError:
        large, small, _size = journal_photos.make_jpegs(data, FORMATS)
        picture.parent.mkdir(parents=True, exist_ok=True)
        journal_photos.write_file(thumb, small)
        journal_photos.write_file(picture, large)
    return f"{URL_PREFIX}{name}.jpg"


def kept_url(url: Optional[str], stored: Optional[str] = None) -> Optional[str]:
    """What to save as ``image_url``: a photo in it becomes files.

    An address is kept as it is, and so is what the recipe has already
    (``stored``): a photo that cannot be read does not keep the brewer from
    changing the rest of the recipe. Raises :class:`PhotoRefused`.
    """
    if url == stored or not _is_data(url):
        return url
    return store(_bytes_of(url))


def path_of(name: str, *, thumb: bool = False) -> Optional[Path]:
    """The file of the photo called ``name``, or None."""
    if not re.fullmatch(r"[0-9a-f]{32}", name):
        return None
    file = f"{PHOTOS_DIR}/{name}-thumb.jpg" if thumb else f"{PHOTOS_DIR}/{name}.jpg"
    path = stored_path(Path(settings.UPLOAD_DIR), file, PHOTOS_DIR)
    return path if path and path.is_file() else None


# --------------------------------------------------------------------------
# Photos nobody has any more
# --------------------------------------------------------------------------


def _used(db: Session, name: Optional[str] = None) -> Set[str]:
    """The names of the photos a recipe or a saved version points at."""
    like = f"%{URL_PREFIX}{name or ''}%"
    found: Set[str] = set()
    for column in (models.Recipes.image_url, models.RecipeVersion.recipe_snapshot):
        for (text,) in db.query(column).filter(column.like(like)).yield_per(100):
            found.update(_OURS.findall(text))
    return found


def _delete(name: str) -> None:
    for file in (f"{name}.jpg", f"{name}-thumb.jpg"):
        try:
            (_root() / file).unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("a deleted recipe photo's file stays: %s", exc)


def remove_if_unused(db: Session, urls: Iterable[Optional[str]]) -> None:
    """Delete the files of photos taken off a recipe, unless a batch, a copy or
    a saved version still shows them. Call it after the commit."""
    for url in set(urls):
        ours = _OURS.fullmatch(url or "")
        if ours and ours[1] not in _used(db, ours[1]):
            _delete(ours[1])


def remove_leftovers(db: Session, *, older_than: float = _LEFTOVER_AGE) -> int:
    """Delete the files nothing points at: of a save that failed after them, or
    of recipes deleted in SQL. Only a day old, and only with a name of ours."""
    root = _root()
    if not root.is_dir():
        return 0
    before = time.time() - older_than
    old = [
        (path, match[1]) for path in root.iterdir()
        if (match := _FILE_NAME.fullmatch(path.name))
        and path.is_file() and not path.is_symlink() and path.stat().st_mtime < before
    ]
    # Asked after the files were listed, so that a photo added meanwhile counts.
    used = _used(db) if old else set()
    gone = [path for path, name in old if name not in used or path.suffix == ".tmp"]
    for path in gone:
        path.unlink(missing_ok=True)
    return len(gone)


# --------------------------------------------------------------------------
# The photos that were in the database
# --------------------------------------------------------------------------


def _move(db: Session, model, column, row_id: int, change) -> bool:
    """Replace one row's value, unless somebody changed it in the meantime."""
    old = db.query(column).filter(model.id == row_id).scalar()
    if old is None:
        return False
    try:
        new = change(old)
    except PhotoRefused:
        logger.warning(
            "the photo in %s %s could not be read and stays in the database",
            model.__tablename__, row_id,
        )
        return False
    if new == old:
        return False
    values = {column.key: new}
    if hasattr(model, "updated_at"):
        # Nobody edited the recipe.
        values["updated_at"] = model.updated_at
    moved = db.execute(
        update(model).where(model.id == row_id, column == old).values(values)
        .execution_options(synchronize_session=False)
    ).rowcount
    db.commit()
    return bool(moved)


def _snapshot_without_photo(text: str) -> str:
    try:
        recipe = json.loads(text)
    except ValueError:
        return text
    if not isinstance(recipe, dict) or not _is_data(recipe.get("image_url")):
        return text
    return json.dumps({**recipe, "image_url": kept_url(recipe["image_url"])})


def _in_container() -> bool:
    return any(os.path.exists(mark) for mark in ("/.dockerenv", "/run/.containerenv"))


def _device(path: Path) -> int:
    """What ``path`` is on, or is going to be when it is not there yet."""
    while not path.exists():
        path = path.parent
    return path.stat().st_dev


def _uploads_last() -> bool:
    """Whether the uploads outlive the container: they are on a volume or a
    folder of the host. Every compose file here has one; a container somebody
    started by hand may not, and an update would throw the photos away."""
    return not _in_container() or _device(_root()) != _device(Path("/"))


def move_stored(db: Session) -> int:
    """Make files of the photos in the database; how many rows had one.

    A row at a time, because each may have 20 MB in it. A photo that cannot be
    read stays where it is, and so do all of them while the uploads would not
    outlive the container.
    """
    if not _uploads_last():
        logger.warning(
            "the photos of recipes stay in the database: %s is not on a volume", settings.UPLOAD_DIR
        )
        return 0
    recipes, versions = models.Recipes, models.RecipeVersion
    with _moving:
        found = [
            (recipes, recipes.image_url, row_id, kept_url)
            for (row_id,) in db.query(recipes.id)
            .filter(or_(recipes.image_url.like("data:%"), recipes.image_url.like("DATA:%")))
            .order_by(recipes.id)
        ] + [
            (versions, versions.recipe_snapshot, row_id, _snapshot_without_photo)
            for (row_id,) in db.query(versions.id)
            .filter(versions.recipe_snapshot.like('%"image_url": "data:%'))
            .order_by(versions.id)
        ]
        moved = sum(_move(db, *row) for row in found)
    if moved:
        logger.info("moved the photos of %d recipe(s) out of the database", moved)
    return moved


def tidy(open_session: Callable[[], Session]) -> None:
    """:func:`move_stored` and :func:`remove_leftovers`. An error is only logged:
    the app works with the photos where they are, and the next start tries again."""
    try:
        with open_session() as db:
            move_stored(db)
            remove_leftovers(db)
    except Exception:
        logger.exception("Moving the photos of recipes to files failed")
