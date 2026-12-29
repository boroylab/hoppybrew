#!/usr/bin/env python3
"""Writes the licence notices of everything Python in the image, as one text.

The image build runs it after the libraries are installed, so that every copy
of the image carries the notices its libraries ask for. Each installed
distribution is listed with its version, its licence as its own metadata
states it (read the same way as the license gate, ``check_backend.py``) and
the licence, notice and author files it ships.

Usage: python scripts/licenses/notices_backend.py [more.txt ...] > out.txt

Every further file is appended as it is: the image build passes the notices of
the web app's libraries (``notices_frontend.mjs``), so there is one file.
"""

from __future__ import annotations

import re
import sys
from importlib import metadata

from check_backend import license_of

NOTICE_FILE = re.compile(r"^(licen[sc]e|copying|notice|authors)([.\-_].*)?$", re.I)
RULE = "-" * 78


def notices_of(dist: metadata.Distribution) -> list[str]:
    texts = []
    for entry in sorted(dist.files or [], key=str):
        parts = entry.parts
        # Only what is in the distribution's own metadata folder.
        if not parts or not parts[0].endswith((".dist-info", ".egg-info")):
            continue
        if not (NOTICE_FILE.match(entry.name) or "licenses" in parts[1:-1]):
            continue
        try:
            text = entry.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if text and text.strip():
            texts.append(text.replace("\r\n", "\n").rstrip())
    return texts


def main() -> int:
    found = {}
    for dist in metadata.distributions():
        name = (dist.metadata.get("Name") or "").strip()
        if name:
            found.setdefault(name.lower(), dist)
    dists = [found[key] for key in sorted(found)]

    out = [
        "Third-party notices",
        "===================",
        "",
        "HoppyBrew itself is licensed under the GNU Affero General Public License,",
        "version 3 or any later version; see LICENSE.txt and NOTICE beside this file.",
        "This file repeats the licence notices of the libraries inside the image.",
        "The packages of the operating system keep theirs in",
        "/usr/share/doc/<package>/copyright.",
        "",
        "",
        "Python libraries",
        "================",
        "",
        f"{len(dists)} distributions.",
        "",
    ]
    without = 0
    for dist in dists:
        name = dist.metadata.get("Name")
        out += [RULE, f"{name} {dist.version}", f"Licence: {license_of(dist)}",
                f"https://pypi.org/project/{name}/{dist.version}/", ""]
        texts = notices_of(dist)
        if not texts:
            without += 1
            out += ["(The distribution ships no licence file; its licence is the one named above.)", ""]
        for text in texts:
            out += [text, ""]
    sys.stdout.write("\n".join(out) + "\n")
    for extra in sys.argv[1:]:
        with open(extra, encoding="utf-8") as handle:
            sys.stdout.write("\n\n" + handle.read())
    print(f"{len(dists)} distributions, {without} without a licence file of their own", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
