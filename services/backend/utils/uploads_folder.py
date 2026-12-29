"""May HoppyBrew write to its uploads folder? (#448)

A folder of the host that Docker made itself belongs to root. Everything starts
and works then, until somebody adds a photo or makes a backup.
"""

import errno
import os
from pathlib import Path
from typing import Optional

from config import settings

_REFUSED = (errno.EACCES, errno.EPERM, errno.EROFS)


def _user() -> int:
    return os.getuid() if hasattr(os, "getuid") else 1000


def refusal() -> str:
    return (
        "HoppyBrew may not write to its uploads folder, so photos, attachments and backups "
        f"cannot be saved. On the server, that folder has to belong to user {_user()}."
    )


def is_writable() -> bool:
    return os.access(settings.UPLOAD_DIR, os.W_OK | os.X_OK)


def help_for_the_log() -> str:
    folder = Path(settings.UPLOAD_DIR).resolve()
    return (
        f"{refusal()} In the container it is {folder}. Find the folder in your compose file "
        f"that is mounted there, and run: sudo chown -R {_user()}:{_user()} <that folder>"
    )


def why(error: BaseException) -> Optional[str]:
    """What to tell the brewer, when this error is a refused write there."""
    if not isinstance(error, OSError) or error.errno not in _REFUSED:
        return None
    if not isinstance(error.filename, (str, os.PathLike)):
        return None
    inside = Path(error.filename).resolve().is_relative_to(Path(settings.UPLOAD_DIR).resolve())
    return refusal() if inside else None
