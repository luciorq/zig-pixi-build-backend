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
export ZIG_GLOBAL_CACHE_DIR="${ZIG_GLOBAL_CACHE_DIR:-$SRC_DIR/.zig-global-cache}"
export ZIG_LOCAL_CACHE_DIR="${ZIG_LOCAL_CACHE_DIR:-$SRC_DIR/.zig-local-cache}"

export CC="zig cc -target x86_64-linux-gnu.2.28 -mcpu=baseline"
export CXX="zig c++ -target x86_64-linux-gnu.2.28 -mcpu=baseline"
export AR="zig ar"
export RANLIB="zig ranlib"
export CC_FOR_BUILD="zig cc"
export CXX_FOR_BUILD="zig c++"

mkdir -p "$PREFIX"
zig build --build-file .../build.zig --prefix "$PREFIX" --search-prefix "$PREFIX" \
    -Dtarget=x86_64-linux-gnu.2.28 -Dcpu=baseline -Doptimize=ReleaseFast
```

- `-Dtarget` is always explicit, derived from the conda target platform, so a
  cross build takes the exact same path as a native one.
- `-Dcpu=baseline` keeps packages runnable on any machine of the target
  architecture; glibc is pinned (`.2.28`) to match the conda-forge sysroot.
- `CC`/`CXX`/`AR`/`RANLIB` route anything the build spawns through zig's C
  toolchain for the same target (`CC_FOR_BUILD` stays untargeted for cross
  builds).
- Windows targets install into the conda-conventional `Library\` prefix even
  when cross-compiled from unix.

## Verified so far (2026-08-13, linux-64 build machine)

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
| osx-64 (cross) | ✅ builds | `bin/hello-zig` — Mach-O x86_64 |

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
| osx-arm64 / osx-64 (cross) | ✅ builds | libz linked **statically** (see below), only `/usr/lib/libSystem` loaded, signed |

Two findings baked into the example:

- conda-forge names the import library `zlib` on Windows and `z` elsewhere;
  `build.zig` picks per target.
- **zig 0.16's Mach-O linker drops `-rpath`**: no `LC_RPATH` is emitted even
  by a minimal `zig cc -target aarch64-macos -Wl,-rpath,...` link (ELF
  targets keep theirs; zig uses LLD for ELF/COFF but its own self-hosted
  linker for Mach-O — upstream zig issue candidate). Combined with
  relocation being skipped on cross builds, a dynamic libz would be
  unresolvable at runtime on macOS, so the example links libz statically
  there (`preferred_link_mode = .static`) — the conda host env ships
  `libz.a`. This mirrors what r-zig-pixi found independently: its build
  leaves "all Mach-O rpath/codesign surgery" to a post-build script.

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

Found along the way: pixi's `[package.run-exports]` propagates a source
path with one extra `../` for path packages, so the consumer declares an
explicit run-dependency instead — see
`docs/upstream/pixi-run-exports-path.md` for the full analysis.

### examples/options-zig — full-surface option drift test

Every `[package.build.config]` key declared once with a non-default value
(`cpu = "x86_64_v2"`, `optimize = "ReleaseSafe"`, `glibc-version = "2.31"`,
a custom `-D` option through `extra-args`, `env`, `extra-input-globs`,
`ignore-zon-manifest`, `shared-global-cache = false`, `binary-relocation`,
`export-c-toolchain`, `toolchain-package`, plus `windows-abi` and
`macos-deployment-target` under per-target sections). Built natively on
linux-64 only; `pixi run demo-options` (`scripts/check-options-example.sh`)
asserts each option's *effect*: the flags and exports in the build log, the
per-build `.zig-global-cache` in the work directory, the package name and
version coming from `[package]` rather than the (deliberately wrong)
`build.zig.zon`, no glibc symbol above 2.31 in the binary, and the running
program reporting the `-D` value, the env value, the optimize mode, the CPU
model and the embedded asset. The manifest is byte-identical to the "Full
example" in the backend docs; the update skill diffs the two.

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
builds the full ten-artifact matrix on one linux runner, checks every
binary's format and layout, then **executes** the cross-built artifacts
where it can: natively in a pixi env on linux, under qemu for
linux-aarch64, on a real macOS arm64 runner (which also validates zig's
ad-hoc code signature — macOS kills invalidly signed binaries), and on a
Windows runner with `zlib.dll` provided via `pixi exec`.

Runners and pixi are pinned (ubuntu-26.04, macos-26, windows-2025;
`setup-pixi` with pixi 0.87.0). A runner change must rebuild
content-identical packages: dispatch the workflow with `build-runner=<old>`
and `<new>` back to back and compare the two `conda-packages` artifacts with
`scripts/diff-conda-artifacts.py`, which ignores only the build timestamps.
Builds made by different pixi versions differ by design: binaries embed
pixi's work-directory key, which hashes the pixi version and the solve.
The first gate (2026-12-15, ubuntu-24.04 vs 26.04) gave 10/17 identical
packages: all linux and pure-zig Windows ones. The other seven are never
reproducible between two runs: macOS binaries record object-file mtimes in
their debug map, and Windows binaries built from C record clang's
`-source-date-epoch` (rattler-build's build timestamp) and random temporary
file names in their PDB.

A fourth job rebuilds the linux-64 examples with the **official, unpatched
zig** from ziglang.org (`pixi run compare-upstream`,
`scripts/compare-upstream-zig.sh`) and diffs `NEEDED` entries and sizes
against the conda-forge-zig artifacts. conda-forge patches its zig; the
measured consequences are in
[`docs/conda-forge-zig-compiler.md`](docs/conda-forge-zig-compiler.md).
The job fails if an upstream build breaks or if the difference is anything
other than the feedstock's known extra glibc `NEEDED` entries.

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
  tarball. The feedstock's patch set is unchanged from 0.16,
  so the documented downstream effects still apply. Details in
  [`docs/conda-forge-zig-compiler.md`](docs/conda-forge-zig-compiler.md),
  "Update 2026-10-10". Since 2026-12-06 the backend redirects zig's
  `zig-pkg/` (fetched URL dependencies) out of the source tree with
  `ZIG_LOCAL_PKG_DIR`. Offline idea: `zig build --system <dir>`.

- **zig 0.18 readiness (2026-12-06)**: the full matrix, verify, the
  linux-64 runs and the `options-zig` drift test pass with conda-forge's
  `zig_dev` build of `0.18.0-dev.1452`, with no example or backend change;
  details in `docs/conda-forge-zig-compiler.md`, "Update 2026-12-06".
  Re-check with `UPSTREAM_ZIG_VERSION=master` when the 0.18 wave starts:
  zig master's package-management merge is newer than that nightly.

- **conda-forge zig patches**: the feedstock's `prefer-shared-libcxx` patch
  makes `zig c++` link a shared libc++ found next to zig's lib dir instead
  of the bundled static one, giving C++ packages an undeclared runtime
  dependency. Since 2026-10-21 the probe runs only on macOS, opt-in via
  `ZIG_LIBCXX=shared` (set by the activation under `CONDA_BUILD`). The
  backend warns at build time on native macOS builds when it applies
  (opt out with `env = { ZIG_LIBCXX = "static" }`). C++ consumers should declare `libcxx` as a
  host dependency. The glibc over-linking patch is gone since 0.17.1 build 1. A true
  "vanilla" build needs the upstream binary: the `toolchain-package` backend
  option lets a package repackaging the official ziglang.org build satisfy
  the zig requirement. No such package exists on conda-forge yet.

- **Upstream parity (2026-12-03)**: like the pixi 0.86.0 backends,
  `extra-args` and the source path are quoted for the script's shell
  (#7654), and `pixi -vv`/`-vvv` add `zig build --summary all`/`--verbose`
  (#7573).

- **macOS cross with conda dylib deps**: with relocation skipped, binaries
  that link dylibs from conda host dependencies keep absolute prefix paths;
  build those on a mac, or extend rattler-build's builtin relinker to
  handle rpath addition (upstream issue candidate).
- **Debug info**: zig does not strip by default (`.pdb` on Windows,
  `debug_info` in ELF); consider a `strip` config option.
- **`build.zig.zon` URL dependencies**: vendored path dependencies are the
  hermetic, recommended route (see `examples/zon-dep-zig`); URL
  dependencies work only because the build environment is not
  network-sandboxed, so they are not reproducible offline. A `zig fetch`
  pre-population step could close that gap.
- **zig Mach-O linker `-rpath`**: report the dropped `LC_RPATH` upstream on
  Codeberg (https://codeberg.org/ziglang/zig/issues, **not** GitHub); draft
  in `docs/upstream/zig-macho-rpath.md`, minimal repro in the README
  section above.

