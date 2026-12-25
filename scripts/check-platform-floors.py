#!/usr/bin/env python3
"""Check that no binary in a .conda package needs more than the package declares.

Usage: check-platform-floors.py DIST_DIR

For every package in DIST_DIR/*.conda:
- ELF files: the highest GLIBC_x.y symbol version they need must be at most
  the `__glibc >=V` run requirement, and a dynamically linked glibc binary
  must declare one at all (static and musl binaries need none).
- Mach-O files (thin or fat): every slice's minimum macOS (LC_BUILD_VERSION
  or LC_VERSION_MIN_MACOSX) must be at most the `__osx >=V` run requirement,
  which must exist.
A binary above its declared floor installs on a machine where it cannot
load (glibc: "version `GLIBC_2.xx' not found"; macOS: dyld refuses it).
Exit 1 on any violation. Needs the zstandard module.
"""
import io
import json
import re
import struct
import sys
import tarfile
import zipfile
from pathlib import Path

import zstandard

SHT_GNU_VERNEED = 0x6FFFFFFE
LC_VERSION_MIN_MACOSX = 0x24
LC_BUILD_VERSION = 0x32
PLATFORM_MACOS = 1


def vtuple(s):
    return tuple(int(x) for x in s.split("."))


def tar_of(z, prefix):
    name = next(n for n in z.namelist() if n.startswith(prefix) and n.endswith(".tar.zst"))
    raw = zstandard.ZstdDecompressor().decompress(z.read(name), max_output_size=1 << 31)
    return tarfile.open(fileobj=io.BytesIO(raw))


def elf_glibc_versions(data):
    """Return (set of GLIBC versions needed, dynamically links libc)."""
    is64 = data[4] == 2
    end = "<" if data[5] == 1 else ">"
    if is64:
        shoff, = struct.unpack_from(end + "Q", data, 0x28)
        shentsize, shnum = struct.unpack_from(end + "HH", data, 0x3A)
        shfmt = end + "IIQQQQIIQQ"
    else:
        shoff, = struct.unpack_from(end + "I", data, 0x20)
        shentsize, shnum = struct.unpack_from(end + "HH", data, 0x2E)
        shfmt = end + "IIIIIIIIII"
    sections = [struct.unpack_from(shfmt, data, shoff + i * shentsize) for i in range(shnum)]
    versions, links_libc = set(), False
    for sh in sections:
        _name, sh_type, _fl, _addr, off, _size, link, info = sh[:8]
        if sh_type != SHT_GNU_VERNEED:
            continue
        stroff = sections[link][4]

        def cstr(o):
            return data[stroff + o:data.index(b"\0", stroff + o)].decode()

        pos = off
        for _ in range(info):
            _ver, cnt, vfile, aux, nxt = struct.unpack_from(end + "HHIII", data, pos)
            if cstr(vfile).startswith("libc.so"):
                links_libc = True
            apos = pos + aux
            for _ in range(cnt):
                _h, _f, _o, vname, anext = struct.unpack_from(end + "IHHII", data, apos)
                m = re.fullmatch(r"GLIBC_(\d+(?:\.\d+)+)", cstr(vname))
                if m:
                    versions.add(m.group(1))
                apos += anext
            if not nxt:
                break
            pos += nxt
    return versions, links_libc


def macho_slices(data):
    magic, = struct.unpack_from(">I", data)
    if magic in (0xCAFEBABE, 0xCAFEBABF):  # fat; arch entries are big-endian
        n, = struct.unpack_from(">I", data, 4)
        wide = magic == 0xCAFEBABF
        for i in range(n):
            if wide:
                _ct, _cs, off, size = struct.unpack_from(">iiQQ", data, 8 + i * 32)
            else:
                _ct, _cs, off, size = struct.unpack_from(">iiII", data, 8 + i * 20)
            yield data[off:off + size]
    else:
        yield data


def macho_minos(data):
    """Minimum macOS version of a thin Mach-O slice, or None."""
    magic, = struct.unpack_from("<I", data)
    if magic not in (0xFEEDFACF, 0xFEEDFACE):
        return None
    ncmds, = struct.unpack_from("<I", data, 16)
    off = 32 if magic == 0xFEEDFACF else 28
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", data, off)
        if cmd == LC_BUILD_VERSION:
            platform, minos = struct.unpack_from("<II", data, off + 8)
            if platform == PLATFORM_MACOS:
                return f"{minos >> 16}.{(minos >> 8) & 0xFF}"
        elif cmd == LC_VERSION_MIN_MACOSX:
            minos, = struct.unpack_from("<I", data, off + 8)
            return f"{minos >> 16}.{(minos >> 8) & 0xFF}"
        off += size
    return None


def floor(depends, name):
    for dep in depends:
        m = re.fullmatch(rf"{re.escape(name)} >=(\d+(?:\.\d+)*)", dep.strip())
        if m:
            return m.group(1)
    return None


def check_package(path):
    problems, notes = [], []
    with zipfile.ZipFile(path) as z:
        index = json.load(tar_of(z, "info-").extractfile("info/index.json"))
        payload = tar_of(z, "pkg-")
        glibc_floor = floor(index.get("depends", []), "__glibc")
        osx_floor = floor(index.get("depends", []), "__osx")
        for member in payload.getmembers():
            if not member.isfile():
                continue
            data = payload.extractfile(member).read()
            if data[:4] == b"\x7fELF":
                versions, links_libc = elf_glibc_versions(data)
                if not versions:
                    notes.append(f"{member.name}: no glibc symbol versions (static or non-glibc)")
                    continue
                need = max(versions, key=vtuple)
                notes.append(f"{member.name}: needs GLIBC_{need}, declares {glibc_floor}")
                if glibc_floor is None:
                    problems.append(f"{member.name} needs GLIBC_{need} but the package has no __glibc requirement")
                elif vtuple(need) > vtuple(glibc_floor):
                    problems.append(f"{member.name} needs GLIBC_{need} > declared __glibc >={glibc_floor}")
                elif links_libc is False:
                    notes.append(f"{member.name}: glibc versions without libc.so NEEDED")
            elif data[:4] in (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe"):
                for sl in macho_slices(data):
                    minos = macho_minos(sl)
                    if minos is None:
                        continue  # not a Mach-O slice (a java class file shares cafebabe)
                    notes.append(f"{member.name}: minos {minos}, declares {osx_floor}")
                    if osx_floor is None:
                        problems.append(f"{member.name} has minos {minos} but the package has no __osx requirement")
                    elif vtuple(minos) > vtuple(osx_floor):
                        problems.append(f"{member.name} minos {minos} > declared __osx >={osx_floor}")
    return index.get("subdir"), problems, notes


def main(dist):
    condas = sorted(Path(dist).glob("*.conda"))
    if not condas:
        print(f"no .conda files in {dist}", file=sys.stderr)
        return 1
    bad = 0
    for c in condas:
        subdir, problems, notes = check_package(c)
        print(f"{'FAIL' if problems else 'ok  '} {c.name} ({subdir})")
        for n in notes:
            print(f"       {n}")
        for p in problems:
            print(f"   !!  {p}")
        bad += bool(problems)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "dist"))
