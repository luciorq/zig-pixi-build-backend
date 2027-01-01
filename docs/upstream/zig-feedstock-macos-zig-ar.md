# Draft issue for conda-forge/zig-feedstock — macOS `zig ar` cannot create an archive (two libc++ copies)

Status: **DRAFT, not filed** (2026-12-31). No duplicate among the
feedstock's issues (searched "ar", "archive", "ranlib", "mac", "osx").
Measured on osx-64 (Intel, macOS 26.6.2) with `zig 0.17.1` build 1 from
conda-forge; osx-arm64 not measured (no arm64 machine at hand; the build
layout is the same).

The pixi-build-zig backend works around it: on macOS build machines it
never exports `AR="zig ar"` (system `ar` for macOS targets, `llvm-ar` from
`llvm-tools` for linux/Windows targets).

## Title

macOS: `zig ar` fails to create archives ("unable to open ... No such file
or directory") because zig bundles a second libc++ next to libLLVM's

## Body

### What happens

```console
$ pixi exec --spec zig=0.17.1 -c conda-forge -- zig cc -c f.c -o f.o
$ pixi exec --spec zig=0.17.1 -c conda-forge -- zig ar rcs libf.a f.o
ar: error: unable to open 'libf.a': No such file or directory
```

- Every way of creating a new archive fails: relative or absolute path,
  `--format=gnu`, `q` instead of `r`.
- Operations on an existing archive work (`zig ar t`, `zig ar rcs` into
  an existing archive, `zig ranlib`).
- The official ziglang.org `zig-x86_64-macos-0.17.1` creates the archive.
- conda-forge's linux zig 0.17.1 creates it too.
- `zig build-lib -static` works (zig's own archiver, not llvm-ar).

So every make/cmake/autotools build that uses `AR="zig ar"` on macOS
fails at the first static library.

### Cause

`llvm/tools/llvm-ar/llvm-ar.cpp` (release/22.x, `performOperation`):

```cpp
ErrorOr<std::unique_ptr<MemoryBuffer>> Buf = MemoryBuffer::getFile(ArchiveName, ...);
std::error_code EC = Buf.getError();
if (EC && EC != errc::no_such_file_or_directory)
  fail("unable to open '" + ArchiveName + "': " + EC.message());
```

The error is ENOENT (its message says so), yet the comparison with
`errc::no_such_file_or_directory` is false, so the "archive does not exist
yet, create it" path is never taken. `std::error_code` equality compares
category objects by address, and there are two:

```console
$ otool -L $(which zig) | grep -iE 'c\+\+|LLVM'
	@rpath/libLLVM.22.1.dylib ...
$ otool -L $CONDA_PREFIX/lib/libLLVM.22.1.dylib | grep c++
	@rpath/libc++.1.dylib ...
$ nm $(which zig) | grep generic_category
000000010002afc0 t __ZNSt3__116generic_categoryEv        # private copy in zig
$ nm $(which zig) | grep -c NSt3__1
4359
```

- The `EC` comes from `MemoryBuffer::getFile` inside `libLLVM.22.1.dylib`,
  with the category of conda's `libc++.1.dylib`.
- The comparison is compiled into zig's binary (zig's `ar` driver), with
  the category of the libc++ statically linked into zig.

Any other `std::error_code` / `std::error_condition` comparison across
the zig ↔ libLLVM boundary is affected the same way (lld and clang driver
paths included), so `ar` may only be the visible case.

### Suggested fix

Use one C++ runtime on macOS:

- link zig's C++ objects against the shared `libc++.1.dylib` that libLLVM
  uses (do not link zig's bundled static libc++ when LLVM is shared); or
- link LLVM/clang/lld statically into zig on macOS, as the upstream build
  does.

Then `zig ar rcs new.a x.o` creating a new archive is a one-line test for
the recipe.

### Environment

- zig 0.17.1 build 1 (conda-forge), osx-64; LLVM 22.1 shared
  (`libLLVM.22.1.dylib`), libc++ from conda-forge.
- Reproduction: the commands above, in an empty directory with any
  one-function `f.c`.
