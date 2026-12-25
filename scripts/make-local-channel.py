#!/usr/bin/env python3
"""Lay out .conda packages as a channel: DEST/<subdir>/<file>, plus noarch/.

Usage: make-local-channel.py DIST_DIR DEST

Index the result with `rattler-index fs DEST`; then `pixi exec -c DEST
-c conda-forge --spec <pkg> -- <cmd>` installs a package the way users
get it (dependencies from conda-forge, rattler-build's RUNPATH/rpath in
effect), instead of running an extracted binary against whatever the
runner happens to provide. Needs the zstandard module.
"""
import io
import json
import shutil
import sys
import tarfile
import zipfile
from pathlib import Path

import zstandard


def subdir_of(conda):
    with zipfile.ZipFile(conda) as z:
        name = next(n for n in z.namelist() if n.startswith("info-") and n.endswith(".tar.zst"))
        raw = zstandard.ZstdDecompressor().decompress(z.read(name), max_output_size=1 << 30)
    with tarfile.open(fileobj=io.BytesIO(raw)) as t:
        return json.load(t.extractfile("info/index.json"))["subdir"]


def main(dist, dest):
    dest = Path(dest)
    (dest / "noarch").mkdir(parents=True, exist_ok=True)
    for conda in sorted(Path(dist).glob("*.conda")):
        sub = dest / subdir_of(conda)
        sub.mkdir(exist_ok=True)
        shutil.copy2(conda, sub / conda.name)
        print(f"{sub.name}/{conda.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
