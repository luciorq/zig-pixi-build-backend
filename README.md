# zig-pixi-build-backend

Testbed for **`pixi-build-zig`** — a [pixi build backend](https://pixi.prefix.dev/latest/build/backends/)
for projects using the Zig build system, with **cross-compilation as the core
feature**. The backend itself lives on the
[`feat/pixi-build-zig` branch of the luciorq/pixi fork](https://github.com/luciorq/pixi/tree/feat/pixi-build-zig)
(`crates/pixi_build_zig`), picking up where
[prefix-dev/pixi-build-backends#412](https://github.com/prefix-dev/pixi-build-backends/pull/412)
left off. This repo holds example packages and the scripts that prove the
backend works before anything goes upstream.

## What the backend does

For a package whose `build.zig` follows the `b.standardTargetOptions` /
`b.standardOptimizeOption` convention, the generated build script is:

```sh
export ZIG_GLOBAL_CACHE_DIR="<workspace>/.pixi/scratch-v0/zig-global-cache"
export ZIG_LOCAL_CACHE_DIR="$SRC_DIR/.zig-local-cache"
export ZIG_LOCAL_PKG_DIR="$SRC_DIR/.zig-pkg"
export SOURCE_DATE_EPOCH="1700000000"
unset ZIG_LIBCXX
mkdir -p "$SRC_DIR/.zig-cc"
cat > "$SRC_DIR/.zig-cc/cc" <<'ZIG_CC_EOF'      # and the same for c++
#!/bin/sh
for a in "$@"; do
  case "$a" in
    -) exec zig cc -target x86_64-linux-gnu.2.28 -mcpu=baseline -g0 -fno-sanitize=undefined -Wno-error=date-time "$@" ;;
    -*) ;;
    *) exec zig cc -target x86_64-linux-gnu.2.28 -mcpu=baseline -g0 -fno-sanitize=undefined -Wno-error=date-time "$@" ;;
  esac
done
exec zig cc -target x86_64-linux-gnu -mcpu=baseline -g0 -fno-sanitize=undefined -Wno-error=date-time "$@"
ZIG_CC_EOF
chmod +x "$SRC_DIR/.zig-cc/cc"
export CC="$SRC_DIR/.zig-cc/cc"
export CXX="$SRC_DIR/.zig-cc/c++"
export AR="zig ar"
export RANLIB="zig ranlib"
export CC_FOR_BUILD="zig cc"
export CXX_FOR_BUILD="zig c++"
mkdir -p "$PREFIX"
zig build --build-file "<source>/build.zig" --prefix "$PREFIX" --search-prefix "$PREFIX" \
    "-Dtarget=x86_64-linux-gnu.2.28" "-Dcpu=baseline" "-Doptimize=ReleaseFast"
```

(the default linux-64 script, taken from a hello-zig build; `strip = true`
adds an `llvm-strip --strip-debug` pass over the installed files)

- `-Dtarget` is always explicit, derived from the conda target platform, so a
  cross build takes the exact same path as a native one.
- `-Dcpu=baseline` keeps packages runnable on any machine of the target
  architecture; glibc is pinned (`.2.28`) to match the conda-forge sysroot,
  and the package gets a `__glibc >=2.28` run requirement (`__osx >=13.0`
  for macOS targets, stamped `minos 13.0`).
- `CC`/`CXX` are wrappers that compile for the same target; a compiler
  query (no input file) drops the glibc version, which zig cc would reject.
  `AR`/`RANLIB` are `zig ar`/`zig ranlib`, except on macOS build machines:
  `llvm-ar`/`llvm-ranlib` for linux/Windows targets, the system `ar` for
  macOS targets. A variable set through the backend's `env` config wins
  over each export.
- `SOURCE_DATE_EPOCH` is pinned and `ZIG_LIBCXX` unset (conda-forge's zig
  activation sets it to `shared`, which links C++ against a libc++ dylib
  without an rpath on macOS).
- Windows targets install into the conda-conventional `Library\` prefix even
  when cross-compiled from unix.

## Verified so far (linux-64 build machine; newest first)

**2026-12-31: macOS build machines and `$AR`.** An independent review
flagged the untested case of a mac build machine targeting linux or
Windows, which exported no `AR`. Measured on a native Intel mac (conda-forge
zig 0.17.1 build 1): with the system's (Apple's) `ar`/`ranlib`, a C archive
for x86_64 linux, aarch64 linux or Windows links with undefined symbols
(Apple's `ranlib` indexes only Mach-O members); conda-forge's `zig ar`
cannot create an archive at all; `llvm-ar` from `llvm-tools` works for all
three, and Apple's `ar` works for macOS targets. Cause of the `zig ar`
failure: conda-forge's macOS zig statically contains a second libc++ next
to the one `libLLVM.dylib` uses, so llvm-ar's `EC !=
errc::no_such_file_or_directory` is true for ENOENT (draft feedstock issue
in `docs/upstream/zig-feedstock-macos-zig-ar.md`). The backend now exports
`AR=llvm-ar`/`RANLIB=llvm-ranlib` (adding `llvm-tools`) on mac machines
for non-mac targets and nothing for mac targets; new `examples/ar-zig`
drives `$CC`/`$AR` from `build.zig`, and a new CI job builds on a macOS
runner. conda-forge zig moved to 0.17.1 build 4 (MinGW
`--export-all-symbols`, opt-in); every example lockfile now names it, and
the full matrix rebuilt from a cleared cache on build 4 has the same
Windows export tables and binary sizes as the build-1 set (the differing
bytes are lld-link's content-hash timestamp and PDB GUID). 63 unit tests;
matrix 19/19; verify, floors, signatures, the four demos and `demo-options`
(33 checks) pass. Upstream pixi's 11 newer commits (dependency bumps) rebase
cleanly in a test worktree; not applied here because gpg could not sign.

**2026-12-24, round 3: rebase, strip, offline URL deps, real-hardware CI.**
Fork rebased onto upstream pixi `238b45604` (pixi 0.87.0+, rattler-build
crates 0.2.31/0.1.30, `rattler_conda_types` 0.61); the zon version reader
now parses leniently, because 0.61 rejects semver prereleases
(`0.1.0-dev.3`) in strict mode. New backend options: `strip` (llvm-strip
`--strip-debug` on what the build installed, `.pdb` deletion on Windows
targets; zlib-zig's linux binary 3.7 MB → 0.48 MB, its win-64 package
880 KB → 264 KB; arm64 signatures stay valid) and `system-package-dir`
(zig's offline system package mode). A `CC`/`CXX`/`AR`/`RANLIB`/
`CC_FOR_BUILD`/`CXX_FOR_BUILD` set through `env` now wins over the
backend's export. New checks: `scripts/check-platform-floors.py` (no
binary above its `__glibc`/`__osx`, negative-tested) and
`scripts/check-macho-signature.py` (recomputes every code slot hash).
Two draft upstream issues are obsolete: zig's Mach-O linker does emit
`LC_RPATH` (0.16.0 and 0.17.1), and pixi 0.87.0 resolves run-exports of
path packages, so greet-zig uses `[package.run-exports.weak]` again and
zlib-zig links conda's `libz.dylib` dynamically on macOS. CI gains native
linux aarch64 (`ubuntu-26.04-arm`) and macOS x86_64 (`macos-26-intel`)
jobs installing from a local channel built out of `dist/`. Verified
locally: 60 unit tests, clippy and fmt clean; cache-cleared matrix 17/17;
verify, floors and signatures pass; the three demos; `demo-options` 33
checks (strip, `--system` with an unreachable URL); all lockfiles pass
`pixi lock --check`; the upstream-zig comparison shows identical `NEEDED`
sets against the official 0.17.1 and against zig master
`0.18.0-dev.2015+515fccac4`. Not verifiable here: execution on macOS,
Windows and linux aarch64 (CI).

**2026-12-24, platform floors and build time** (from the r-zig-pixi and
libs-zig-pixi findings): built packages had **no** `__glibc`/`__osx` run
requirement, and with no deployment target zig 0.17.1 stamps macOS binaries
`minos 15.0` (its `Target.zig` default), so an osx package would install on
macOS 13/14 and not start. The backend now defaults to `macos.13.0` (the
floor libs-zig-pixi and r-zig target with the same zig, and pixi's default
`__osx`), and adds `__glibc >=<glibc-version>` / `__osx >=<macos-deployment-target>`
to the run requirements; pixi's own defaults are glibc 2.28 and macOS 13.0,
so ordinary workspaces solve unchanged, and `options-zig` (glibc 2.31) now
declares `[system-requirements] libc = "2.31"`. The build script exports
`SOURCE_DATE_EPOCH=1700000000` (libs' value, D232) in place of
rattler-build's build time; the Windows PDB of zlib-zig now records
`-source-date-epoch 1700000000`. Cache-cleared matrix: 16/16 built, linux
and macOS build hashes changed (the run requirements are part of the hash),
Windows hashes unchanged; verify, the three demos and `demo-options`
pass; osx-64 `minos 13.0` binaries run natively on an Intel Mac (iota). The fixed epoch does not touch the
per-run differences of the runner gate: macOS debug maps record the object
files' mtimes (measured: unaffected by `SOURCE_DATE_EPOCH`), and Windows
PDBs of C code record zig's random temporary object names (libs' cure,
`-Xclang -object-file-name=NAME` with `-g0`, needs a compile flag the
backend cannot inject into a `build.zig`'s C compiles).

Same day, the rest of the two projects' records (read by agents, the claims
below re-measured here before acting): (1) `zig cc -target
x86_64-linux-gnu.2.28` exits 1 on `-dumpversion`, `-dumpmachine`, `-v`,
`-print-*` (exit 0 without the glibc version), so `$CC` is now a generated
wrapper that drops the version for calls without an input file; it also
prefixes `-g0 -fno-sanitize=undefined -Wno-error=date-time` (zig cc emits
DWARF at -O1+, UBSan traps without -O, and makes `__DATE__` an error at
-O1 and above: measured). zig 0.17.1's own default glibc is 2.31 (`__GLIBC_MINOR__`
without a version). (2) On iota, conda-forge zig 0.17.1 with
`ZIG_LIBCXX=shared` links C++ to `@rpath/libc++.1.dylib` with no LC_RPATH
and the binary aborts at load; the backend now unsets `ZIG_LIBCXX`. (3) On
iota, `zig ar rcs` fails ("unable to open"), so `AR`/`RANLIB` are not
exported on macOS build machines (refined 2026-12-31: `llvm-ar` for
linux/Windows targets, see above). (4) Not reproduced: r-zig's linux-aarch64
crash after rattler-build's patchelf relink (b13 F1). A libc-only aarch64
program with `atexit` was relinked (new LOAD at 0xff0000 below the
0x1000000 base, as described) and still ran under qemu-aarch64 with a 2.28
sysroot; kept as an open risk. (5) Not confirmed: "the shared global cache
is cold for another zig path"; a linux-64 build reused the build runner
(`maker`) compiled by the aarch64 build of the same package from a
different work directory. `demo-options` gained checks for the wrapper,
`$CC -dumpversion` exit 0 and `unset ZIG_LIBCXX`; the cache-cleared
matrix, verify and the three demos pass.

Re-verified 2026-12-03 on **zig 0.17.1** (conda-forge build 1) after
rebasing the fork onto upstream pixi `389b8dc71` (pixi 0.86.0,
`rattler_build_core` 0.2.27, `rattler_build_recipe` 0.1.27,
`rattler_conda_types` 0.59): backend unit tests (51), the 16-artifact
matrix below plus the `options-zig` drift test, the CI layout and
binary-format checks, the three native demos and the upstream-zig
comparison all pass. The comparison (official 0.17.1 tarball vs
conda-forge 0.17.1) now shows **no** `NEEDED` difference: the feedstock
dropped its glibc over-linking patch in October. Artifact names and hashes
are unchanged from the previous run (zig is a build dependency, which
rattler-build's hash does not cover). This rebase needed a small API port
(`VersionWithSource`, `type Recipe`, minijinja 3); the quoting, verbosity
and macOS-only libc++ follow-ups were verified with a cache-cleared matrix
(51 unit tests). Only the qemu aarch64
execution step was not reproduced locally. Previous re-verifications:
2026-10-10 on `98535e085` (core 0.2.17, recipe 0.1.18, zig 0.17.0 build
0); 2026-10-01 on `6f71156de`; 2026-09-16 on `f14af9ea8`.

| target | result | artifact |
|---|---|---|
| linux-64 (native) | ✅ builds, runs | `bin/hello-zig` — ELF x86-64, ReleaseFast |
| linux-aarch64 (cross) | ✅ builds | `bin/hello-zig` — ELF aarch64 |
| win-64 (cross) | ✅ builds | `Library/bin/hello-zig.exe` — PE32+ x86-64 |
| osx-arm64 (cross) | ✅ builds | `bin/hello-zig` — Mach-O arm64, ad-hoc code signature |
| osx-64 (cross) | ✅ builds | `bin/hello-zig` — Mach-O x86_64, unsigned (Intel macOS does not require it); runs natively on an Intel Mac (2026-12-20) |

No toolchain other than conda-forge `zig` is involved in any row.

The macOS rows work because the backend disables rattler-build's binary
relocation when cross-compiling for macOS from a non-mac machine:
rattler-build's Mach-O post-processing needs `install_name_tool`/`codesign`
(macOS-only; its builtin relinker cannot add the default `lib/` rpath), and
zig links and ad-hoc-signs its artifacts itself. The `binary-relocation`
config option overrides this in either direction.

The hello-zig example also demonstrates zon-based metadata: its
`[package]` table declares no name or version — the backend reads them
from `build.zig.zon` (`.name`/`.version`), the way the Rust backend reads
Cargo.toml. The package is `hello_zig-0.2.0-*.conda` (zon names are zig
identifiers, so no hyphens); zlib-zig keeps explicit `[package]` metadata
to cover the declared mode.

### examples/zlib-zig — conda host dependencies

A zig executable whose C part `#include <zlib.h>`s and links libz, both
resolved from the conda host environment through the backend's
`--search-prefix`. Verified (same build machine):

| target | result | linkage |
|---|---|---|
| linux-64 (native) | ✅ builds, runs in the pixi env | `NEEDED libz.so.1`, `RPATH $ORIGIN/../lib`, glibc symbols ≤ 2.28 |
| linux-aarch64 (cross) | ✅ builds | same, aarch64 |
| win-64 (cross) | ✅ builds | imports `zlib.dll`, `Library/bin/` layout |
| osx-arm64 / osx-64 (cross) | ✅ builds | `@rpath/libz.1.dylib` from conda through `LC_RPATH @loader_path/../lib` (added by `build.zig`); arm64 ad-hoc signed, x86_64 unsigned; stripped (`strip = true`); CI runs both from a local channel, libz from conda-forge |

Two findings baked into the example:

- conda-forge names the import library `zlib` on Windows and `z` elsewhere;
  `build.zig` picks per target.
- macOS binaries load conda's `@rpath/libz.1.dylib` through the
  `addRPathSpecial("@loader_path/../lib")` in `build.zig`, so they work
  although rattler-build's relocation is skipped on cross builds. Until
  2026-12-24 the example linked `libz.a` statically on macOS, because zig's
  Mach-O linker was believed to drop `-rpath`; re-tested, zig 0.16.0 and
  0.17.1 both emit `LC_RPATH` for `zig cc -Wl,-rpath`, `zig build-exe
  -rpath` and `addRPathSpecial`, with or without an `@rpath` dylib.

### examples/zon-dep-zig — build.zig.zon dependencies

An executable importing a module from a **vendored path dependency**
(`.greeter = .{ .path = "vendor/greeter" }`) — fully offline and hermetic,
the recommended way to consume zig packages in conda build environments.
Its `[package]` table is empty too (metadata from zon). Verified: native
build + run, win-64 cross.

URL dependencies were also tested empirically: the build environment is
not network-sandboxed, so `zig build` fetches them during the build
(content still pinned by the zon `hash`). Works, but makes the build
depend on the URL being reachable — vendor for reproducibility.

### examples/greet-zig — shared-library producer → consumer

`libgreet` is a zig-built **shared library** package (`lib/libgreet.so`,
`include/greet.h`; on Windows `Library/bin/greet.dll` +
`Library/lib/greet.lib` — zig produces the conda-conventional layout by
itself). `greet-cli` links it as a **path host-dependency**: pixi builds the
producer through the backend first, the consumer links it via
`--search-prefix`, and both publish jointly as a self-contained set
(`publish = true` + workspace-level `pixi publish`). Verified: native
build + run (`hello from libgreet on x86_64-linux`, `RPATH $ORIGIN/../lib`,
`SONAME libgreet.so`), win-64 cross of the whole chain.

libgreet hands itself to consumers with a weak run-export
(`[package.run-exports.weak] libgreet = { path = "." }`), so greet-cli
declares it only as a host dependency. Before pixi 0.87.0 the run-exported
path gained one extra `../` and failed to resolve, and greet-cli declared
an explicit run dependency instead; re-tested and fixed upstream
2026-12-24 (`docs/upstream/pixi-run-exports-path.md`).

### examples/options-zig — full-surface option drift test

Every `[package.build.config]` key declared once (`cpu = "x86_64_v2"`,
`optimize = "ReleaseSafe"`, `glibc-version = "2.31"`, a custom `-D` option
through `extra-args`, `env`, `extra-input-globs`, `ignore-zon-manifest`,
`shared-global-cache = false`, `strip = true`, `system-package-dir`
with a URL dependency whose URL does not resolve, plus `binary-relocation`,
`export-c-toolchain` and `toolchain-package` at their defaults, and
`windows-abi`/`macos-deployment-target` under per-target sections, which
only exercise parsing and merging because the example builds natively on
linux-64 only). `pixi run demo-options` (`scripts/check-options-example.sh`)
asserts each option's *effect*: the flags and exports in the build log, the
per-build `.zig-global-cache` in the work directory, the package name and
version coming from `[package]` rather than the (deliberately wrong)
`build.zig.zon`, no glibc symbol above 2.31 in the binary and a
`__glibc >=2.31` run requirement, no `.debug_*` section left after
stripping, and the running program reporting the `-D` value, the env
value, the optimize mode, the CPU model, the embedded asset and the value
of the vendored URL dependency. The manifest is byte-identical to the "Full
example" in the backend docs; the update skill diffs the two.

### examples/ar-zig — `$CC`/`$AR` from build.zig

`build.zig` compiles `src/add.c` with `$CC` and archives it with
`$AR`/`$RANLIB` through `addSystemCommand`, the way a make or autotools
sub-build would, then links the archive. The link fails unless `AR` can
index the target's objects, which is what decides the archiver on macOS
build machines (below). Built natively and for win-64 on linux, and
natively plus for linux-64 and win-64 on a macOS runner. The tools and the
target are passed as arguments: zig caches a system command's output by
its arguments, not its environment, so reading `$CC` inside the command
let a win-64 build reuse the ELF archive of an earlier linux-64 build
(`lld-link: unknown file type`; found while writing the example).

## Usage

The backend is not published to any channel yet, so builds point pixi at a
locally built binary via `PIXI_BUILD_BACKEND_OVERRIDE`:

```sh
pixi run build-backend          # cargo build -p pixi-build-zig in ../pixi
pixi run build-hello            # native build of examples/hello-zig
pixi run cross-hello-aarch64    # cross builds from this machine
pixi run cross-hello-win64
pixi run verify                 # extract dist/*.conda, report binary formats
```

Requires the fork checkout at `../pixi` (branch `feat/pixi-build-zig`).

## CI

`.github/workflows/matrix.yml` rebuilds the backend from the fork branch,
builds the 19-package matrix on one linux runner, checks every binary's
format and layout, checks that no binary needs a newer glibc or macOS than
its package's `__glibc`/`__osx` run requirement
(`scripts/check-platform-floors.py`) and that every arm64 Mach-O code
signature matches its bytes (`scripts/check-macho-signature.py`), then
**executes** the artifacts on real hardware: natively in pixi envs on
linux-64, on linux aarch64 (installed from a local channel built out of
`dist/`, so libz comes from conda through rattler-build's relinked RPATH),
on macOS arm64 (macOS kills invalidly signed binaries) and macOS x86_64,
and on Windows with `zlib.dll` provided via `pixi exec`. zlib-zig is built
with `strip = true` and hello-zig without, so stripped and unstripped
binaries run on every platform.

A separate job builds **on** a macOS arm64 runner, the build machine the
linux job cannot stand in for: native osx-arm64 builds of hello-zig,
zlib-zig and ar-zig installed from a local channel and run (rattler-build's
own relocation and signing; Apple's `ar`, nothing exported), and ar-zig
cross-built for linux-64 and win-64 with the backend's `AR=llvm-ar`.

Runners and pixi are pinned (ubuntu-26.04, ubuntu-26.04-arm, macos-26,
macos-26-intel, windows-2025;
`setup-pixi` with pixi 0.87.0). A runner change must rebuild
content-identical packages: dispatch the workflow with `build-runner=<old>`
and `<new>` back to back and compare the two `conda-packages` artifacts with
`scripts/diff-conda-artifacts.py`, which ignores only the build timestamps.
Builds made by different pixi versions differ by design: binaries embed
pixi's work-directory key, which hashes the pixi version and the solve.
The first gate (2026-12-15, ubuntu-24.04 vs 26.04) gave 10/17 identical
packages: all linux and pure-zig Windows ones. The other seven are never
reproducible between two runs: macOS binaries record object-file mtimes in
their debug map (`strip` removes the map, but `LC_UUID` is computed before
stripping, so 48 bytes still differ), and Windows binaries built from C
record random temporary file names in their PDB (`strip` deletes the
`.pdb`, but the binary's PDB GUID still differs). The build time no longer
contributes since the backend pins `SOURCE_DATE_EPOCH`.

Another job rebuilds the linux-64 examples with the **official, unpatched
zig** from ziglang.org (`pixi run compare-upstream`,
`scripts/compare-upstream-zig.sh`) and diffs `NEEDED` entries and sizes
against the conda-forge-zig artifacts. conda-forge patches its zig; the
measured consequences are in
[`docs/conda-forge-zig-compiler.md`](docs/conda-forge-zig-compiler.md).
The job fails if an upstream build breaks or if `NEEDED` differs
unexpectedly; since conda-forge zig 0.17.1 build 1 the expected difference
is none.

## Zig upstream is on Codeberg

All official Zig repositories moved from GitHub to
[codeberg.org/ziglang](https://codeberg.org/ziglang) on 2025-11-26. Every
`github.com/ziglang/*` repository is frozen or archived and must not be
used for releases, sources, issues or dependencies. Use
`https://ziglang.org/download/index.json` for versions and tarballs. See
[`docs/zig-upstream-is-on-codeberg.md`](docs/zig-upstream-is-on-codeberg.md).

## Known gaps / next steps

- **zig 0.17 bump done (2026-10-10)**: conda-forge `main` promoted 0.17.0
  and all example pins are `zig = "0.17.*"`; lockfiles moved to 0.17.1
  build 1 on 2026-12-03 and the comparison script defaults to the 0.17.1
  tarball. Two feedstock patches with downstream effects changed since:
  the glibc over-linking patch is gone (0.17.1 build 1) and the
  shared-libc++ probe is macOS-only and opt-in. Details in
  [`docs/conda-forge-zig-compiler.md`](docs/conda-forge-zig-compiler.md),
  "Update 2026-10-10". Since 2026-12-06 the backend redirects zig's
  `zig-pkg/` (fetched URL dependencies) out of the source tree with
  `ZIG_LOCAL_PKG_DIR`.

- **zig 0.18 readiness (2026-12-06)**: the full matrix, verify, the
  linux-64 runs and the `options-zig` drift test pass with conda-forge's
  `zig_dev` build of `0.18.0-dev.1452`, with no example or backend change;
  details in `docs/conda-forge-zig-compiler.md`, "Update 2026-12-06".
  2026-12-24: a build with the `zig_dev` nightly `0.18.0-dev.1926`
  selected through a channel-qualified `toolchain-package` (no `zig`
  build dependency) built and ran hello-zig, and
  `UPSTREAM_ZIG_VERSION=master` (`0.18.0-dev.2015`, after zig's
  `@deprecated` builtin landed) builds all five linux-64 examples with
  `NEEDED` sets identical to the conda-forge 0.17.1 artifacts.

- **conda-forge zig patches**: the feedstock's `prefer-shared-libcxx` patch
  makes `zig c++` link a shared libc++ found next to zig's lib dir instead
  of the bundled static one, giving C++ packages an undeclared runtime
  dependency. Since 2026-10-21 the probe runs only on macOS, opt-in via
  `ZIG_LIBCXX=shared` (set by the activation under `CONDA_BUILD`). Since
  2026-12-24 the backend unsets `ZIG_LIBCXX`, so C++ links zig's bundled
  static libc++; it warns on native macOS builds only when the user sets
  `ZIG_LIBCXX=shared` through `env`, and such packages need `libcxx` as a
  run dependency and an rpath to it. The glibc over-linking patch is gone
  since 0.17.1 build 1. A true
  "vanilla" build needs the upstream binary: the `toolchain-package` backend
  option lets a package repackaging the official ziglang.org build satisfy
  the zig requirement. No such package exists on conda-forge yet.

- **Upstream parity (2026-12-03)**: like the pixi 0.86.0 backends,
  `extra-args` and the source path are quoted for the script's shell
  (#7654), and `pixi -vv`/`-vvv` add `zig build --summary all`/`--verbose`
  (#7573).

- **macOS cross with conda dylib deps**: with relocation skipped, binaries
  that link `@rpath/` dylibs from conda host dependencies get no
  `LC_RPATH`; add `@loader_path/../lib` in `build.zig`
  (`addRPathSpecial`, which zig honours), as `zlib-zig` and `greet-cli`
  do since 2026-12-24 (CI runs zlib-zig against conda-forge's libz dylib
  on arm64 and Intel macs), or build on a mac. Having rattler-build's
  builtin relinker add the rpath itself stays an upstream candidate.
- **Debug info**: done 2026-12-24, `strip = true` (llvm-strip
  `--strip-debug`; `.pdb` deletion on Windows).
- **`build.zig.zon` URL dependencies**: done 2026-12-24,
  `system-package-dir` (zig's system package mode, `zig build --system
  <dir>`) builds URL dependencies offline from vendored `<dir>/<hash>/`
  copies; `options-zig` declares a dependency whose URL does not resolve
  and the drift test asserts the program prints the vendored value. zig
  does not re-hash these directories, so they are trusted as committed.
  Found on the way: zig 0.17.1 looks in `ZIG_LOCAL_PKG_DIR` even in system
  mode, ignoring `--system`, so the backend does not export it then.
  Vendored path dependencies (`examples/zon-dep-zig`) remain the other
  hermetic route.
- **zig Mach-O linker `-rpath`**: withdrawn 2026-12-24. The draft in
  `docs/upstream/zig-macho-rpath.md` does not reproduce with conda-forge
  zig 0.16.0 or 0.17.1 (every variant emits `LC_RPATH`); do not file it.

