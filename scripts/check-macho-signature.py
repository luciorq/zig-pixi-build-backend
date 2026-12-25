#!/usr/bin/env python3
"""Check that the ad-hoc code signature of thin 64-bit Mach-O files is intact.

Usage: check-macho-signature.py FILE...
       check-macho-signature.py --dist DIST_DIR   (every Mach-O file in DIST_DIR/*.conda;
                                                   needs the zstandard module)

arm64 macOS kills a binary whose code signature does not match its bytes
("Killed: 9"). zig's linker signs ad hoc; any later byte change (strip,
install_name_tool, a relinker) must re-sign. This recomputes every code
slot hash of the CodeDirectory and compares. Exit 1 on the first mismatch
or on an arm64 binary without a signature (x86_64 macOS runs unsigned
code, and zig signs only arm64); non-Mach-O files are an error too.
Standard library only, so it runs on any CI runner.
"""
import hashlib
import struct
import sys

MH_MAGIC_64 = 0xFEEDFACF
LC_CODE_SIGNATURE = 0x1D
CSMAGIC_EMBEDDED_SIGNATURE = 0xFADE0CC0
CSMAGIC_CODEDIRECTORY = 0xFADE0C02
CPU_TYPE_ARM64 = 0x0100000C
HASHES = {1: hashlib.sha1, 2: hashlib.sha256}


def check(path):
    return check_bytes(open(path, "rb").read())


def check_bytes(data):
    if len(data) < 32 or struct.unpack_from("<I", data)[0] != MH_MAGIC_64:
        return "not a thin 64-bit little-endian Mach-O file"
    ncmds = struct.unpack_from("<I", data, 16)[0]
    off = 32
    sig = None
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", data, off)
        if cmd == LC_CODE_SIGNATURE:
            sig = struct.unpack_from("<II", data, off + 8)
        off += size
    if sig is None:
        if struct.unpack_from("<I", data, 4)[0] == CPU_TYPE_ARM64:
            return "arm64 binary without LC_CODE_SIGNATURE"
        return None
    dataoff, datasize = sig
    blob = data[dataoff:dataoff + datasize]
    magic, _length, count = struct.unpack_from(">III", blob)
    if magic != CSMAGIC_EMBEDDED_SIGNATURE:
        return f"bad SuperBlob magic {magic:#x}"
    cds = []
    for i in range(count):
        _type, boff = struct.unpack_from(">II", blob, 12 + 8 * i)
        if struct.unpack_from(">I", blob, boff)[0] == CSMAGIC_CODEDIRECTORY:
            cds.append(boff)
    if not cds:
        return "no CodeDirectory"
    for cd in cds:
        (_m, _len, version, _flags, hash_off, _ident, _nspecial, ncode,
         code_limit, hash_size, hash_type, _plat, page_log2) = struct.unpack_from(
            ">IIIIIIIIIBBBB", blob, cd)
        if version >= 0x20300:
            limit64 = struct.unpack_from(">Q", blob, cd + 0x38)[0]
            if limit64:
                code_limit = limit64
        if hash_type not in HASHES:
            return f"unknown hash type {hash_type}"
        page = 1 << page_log2 if page_log2 else code_limit
        if code_limit != dataoff:
            return f"codeLimit {code_limit} != signature offset {dataoff}"
        for slot in range(ncode):
            start = slot * page
            chunk = data[start:min(start + page, code_limit)]
            want = blob[cd + hash_off + slot * hash_size:
                        cd + hash_off + (slot + 1) * hash_size]
            got = HASHES[hash_type](chunk).digest()[:hash_size]
            if got != want:
                return f"code slot {slot} (bytes {start}..) hash mismatch"
    return None


def main_dist(dist):
    import glob
    import io
    import tarfile
    import zipfile

    import zstandard

    bad = seen = 0
    for conda in sorted(glob.glob(f"{dist}/*.conda")):
        with zipfile.ZipFile(conda) as z:
            name = next(n for n in z.namelist() if n.startswith("pkg-") and n.endswith(".tar.zst"))
            raw = zstandard.ZstdDecompressor().decompress(z.read(name), max_output_size=1 << 31)
        with tarfile.open(fileobj=io.BytesIO(raw)) as t:
            for m in t.getmembers():
                if not m.isfile():
                    continue
                data = t.extractfile(m).read()
                if data[:4] != b"\xcf\xfa\xed\xfe":
                    continue
                seen += 1
                err = check_bytes(data)
                label = f"{conda.split('/')[-1]}:{m.name}"
                print(f"{'FAIL' if err else 'ok  '} {label}" + (f": {err}" if err else ""))
                bad += err is not None
    if not seen:
        print(f"no Mach-O files in {dist}/*.conda", file=sys.stderr)
        return 1
    return 1 if bad else 0


def main(paths):
    if paths[:1] == ["--dist"] and len(paths) == 2:
        return main_dist(paths[1])
    bad = 0
    for p in paths:
        err = check(p)
        print(f"{'FAIL' if err else 'ok  '} {p}" + (f": {err}" if err else ""))
        bad += err is not None
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
