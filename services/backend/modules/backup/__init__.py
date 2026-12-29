"""Backup and restore from Settings (docs/backup.md).

``archive``  the file: what is in it, writing one, looking into one.
``restore``  replacing the install's data with a file's, all or nothing.
``folder``   the working folder beside the uploads, and swapping the uploads.
``guard``    one job at a time, and no other request while data is replaced.
"""

import errno


class BackupError(Exception):
    """Something the administrator has to know, in words for them."""

    def __init__(self, detail: str, status: int = 422):
        super().__init__(detail)
        self.detail = detail
        self.status = status


DAMAGED = "This file is damaged or incomplete. Nothing was changed."
NOT_A_BACKUP = "This is not a HoppyBrew backup. Nothing was changed."
NO_ADMIN = "This backup has no administrator who could sign in. Nothing was changed."
NO_SPACE = "There is not enough free space on the server."
BUSY = "A backup or a restore is already running. Try again in a moment."
IN_USE = "HoppyBrew is busy right now. Nothing was changed. Try again in a moment."
FAILED = "The backup could not be restored. Nothing was changed."
NOT_MADE = "The backup could not be made."
NOT_SUPPORTED = "Backups from Settings need PostgreSQL."
UPLOAD_GONE = "The uploaded file is gone. Choose it again."
NOTHING_TO_UNDO = "There is no restore to undo."


def unreadable(name: str) -> BackupError:
    # A name that is not text could not be sent.
    shown = name.encode("utf-8", "replace").decode()
    return BackupError(f"HoppyBrew may not read this file in the uploads folder: {shown}", 500)


def in_the_way(name: str) -> BackupError:
    shown = name.encode("utf-8", "replace").decode()
    return BackupError(
        f"HoppyBrew may not move this folder in the uploads folder: {shown}. Nothing was changed.", 500
    )


def no_space(error: BaseException) -> bool:
    """Is a full disk, or a used up quota, the reason?"""
    return isinstance(error, OSError) and error.errno in (errno.ENOSPC, errno.EDQUOT)


def newer(version: str) -> BackupError:
    return BackupError(
        f"This backup comes from a newer HoppyBrew ({version}). Nothing was changed. "
        "Update HoppyBrew first, then restore it."
    )


def too_big(limit: int) -> BackupError:
    return BackupError(
        f"The file is too large. The maximum size is {limit / 1024**3:g} GB.", 413
    )
