"""Compare two directories of .conda packages by content, not by archive bytes.

Usage: python scripts/diff-conda-artifacts.py OLD_DIR NEW_DIR

Raw .conda bytes never match between two builds: rattler-build stamps the
build time into info/index.json ("timestamp"), into every tar member mtime and
into the zip entry dates. This script ignores exactly those three fields and
compares everything else: the set of packages (file names, so the build
hashes), the set of files in each package, every file's bytes, and each tar
member's mode/uid/gid. Exit status 0 means the two sets are identical apart
from build time; 1 means a real difference (printed).

Binaries also embed the absolute path of pixi's per-build work directory
`.pixi/bld/<package>/<key>/`, and the Mach-O UUID, code signature, ELF
build-id and PE/PDB GUID are computed over it. The 11-character key is an
xxh3 hash of the solved build/host packages, the backend identifier and
pixi's own config, so it changes with the pixi version or a new conda-forge
build. Compare only builds made with the same pixi version, back to back.

Known per-run differences that no runner change explains (gate 2026-12-15,
ubuntu-24.04 vs ubuntu-26.04, pixi 0.87.0, 10/17 identical):
- every macOS binary: the Mach-O debug map (N_OSO stabs) stores each object
  file's mtime, i.e. the build's wall clock; LC_UUID and the ad-hoc code
  signature hashes follow from it.
- Windows binaries compiled from C sources (zlib-zig, greet-cli): the .pdb
  records the clang -cc1 command, which carries zig's random
  `.zig-local-cache/tmp/<hex>-*.obj` names; the PDB GUID and the /Brepro PE
  timestamp follow from it. (At the time of the gate it also carried
  `-source-date-epoch <build time>`; the backend pins SOURCE_DATE_EPOCH
  since 2026-12-24. With `strip = true` the .pdb is deleted, but the
  binary's PDB GUID still differs.) Pure-zig Windows binaries match.
A runner change passes the gate when every DIFF is one of these.

Requires the zstandard module (pixi exec --spec python --spec zstandard).
"""

import hashlib
import io
import json
import sys
import tarfile
import zipfile
from pathlib import Path

import zstandard


def package_contents(path: Path) -> dict[str, tuple]:
    """Map each member of both inner tarballs to (mode, uid, gid, sha256)."""
    out = {}
    with zipfile.ZipFile(path) as z:
        for entry in z.infolist():
            data = z.read(entry)
            if not entry.filename.endswith(".tar.zst"):
                out[f"zip:{entry.filename}"] = (None, None, None, hashlib.sha256(data).hexdigest())
                continue
            raw = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(data)).read()
            with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
                for member in tar.getmembers():
                    body = b""
                    if member.isfile():
                        body = tar.extractfile(member).read()
                        if member.name == "info/index.json":
                            index = json.loads(body)
                            index.pop("timestamp", None)
                            body = json.dumps(index, sort_keys=True).encode()
                    elif member.issym() or member.islnk():
                        body = member.linkname.encode()
                    out[member.name] = (member.mode, member.uid, member.gid, hashlib.sha256(body).hexdigest())
    return out


def main() -> int:
    old_dir, new_dir = (Path(p) for p in sys.argv[1:3])
    old = {p.name for p in old_dir.glob("*.conda")}
    new = {p.name for p in new_dir.glob("*.conda")}
    status = 0
    for name in sorted(old - new):
        print(f"only in old: {name}")
        status = 1
    for name in sorted(new - old):
        print(f"only in new: {name}")
        status = 1
    for name in sorted(old & new):
        a = package_contents(old_dir / name)
        b = package_contents(new_dir / name)
        diffs = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
        if diffs:
            status = 1
            print(f"DIFF {name}: {', '.join(diffs)}")
        else:
            print(f"same {name}")
    print(f"{len(old & new)} common packages; {'identical apart from build time' if status == 0 else 'DIFFERENCES FOUND'}")
    return status


if __name__ == "__main__":
    sys.exit(main())
