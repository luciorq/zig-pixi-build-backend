# zig as `${{ compiler() }}` on conda-forge — state of the world

Reviewed 2026-09-05 against zig-feedstock main (0.16.0, build 16 in
`recipe.yaml`, build 15 published) and the live conda-forge channel.
Re-checked 2026-09-16: build 17 published (2026-09-15), build 18 open as
the declared last 0.16.0 build; see "Update 2026-09-16" at the end.
Re-checked 2026-10-01: build 19 published (2026-09-24), build 20 open;
**zig 0.17.0 tagged upstream on 2026-10-01** (not yet announced); see
"Update 2026-10-01".
Re-checked 2026-10-03: **zig 0.17.0 released** (ziglang.org, 2026-10-01);
conda-forge `main` still 0.16.0 build 19; examples verified 0.17-ready; see
"Update 2026-10-03".
Re-checked 2026-10-10: **conda-forge `main` promoted to 0.17.0** (build 0
published 2026-10-10, build 1 in the recipe); project pins bumped to
`0.17.*`; see "Update 2026-10-10".
Re-checked 2026-12-03: 0.17.1 build 1 on `main`; as-needed and libc++
probe reworked; see "Update 2026-12-03".
Re-checked 2026-12-06: zig master (0.18-dev) readiness and the `zig-pkg/`
fix; see "Update 2026-12-06".
Re-checked 2026-12-24: `main` unchanged (0.17.1 build 1), `zig_dev` label
at 0.18.0-dev.1926; backend behaviour changes measured against this zig;
see "Update 2026-12-24".
Re-checked 2026-12-31: 0.17.1 build 4 on `main` (Windows-GNU lanes,
`--export-all-symbols` for MinGW), `zig_dev` at 0.18.0-dev.2038; macOS
`zig ar` cannot create archives (two libc++ copies); see "Update
2026-12-31".

> **Zig upstream is on Codeberg, not GitHub.** Every `github.com/ziglang/*`
> repository is a frozen leftover of the 2025-11-26 migration. Use
> https://codeberg.org/ziglang and https://ziglang.org/download/index.json.
> Details and API pointers: [`zig-upstream-is-on-codeberg.md`](zig-upstream-is-on-codeberg.md).

## Package architecture (since 0.16.0 build ~14/15)

The feedstock produces a full conda compiler-package family, structurally
parallel to gcc's:

| output | role |
|---|---|
| `zig_impl_<platform>` | the real toolchain: `bin/<triplet>-zig` + `lib/zig` std/libc trees |
| `zig_<target>` | "compiler package": activation scripts + a compiled **wrapper multiplexer** installed as `<triplet>-zig-{cc,cxx,ar,ranlib,asm,rc,lld,windres,force-load-cc,force-load-cxx}` |
| `zig` | user-facing meta: `bin/zig` symlink to the triplet binary |
| `zig-compiler` | toolchain metapackage: `zig` (+ `lld`/`llvm-tools` on macOS) |

The wrapper multiplexer is a compiled C program (not shell) that
translates GCC-style invocations for zig: `--target=`, `-march=`/`-mtune=`
mapping, `-Wl,` translations, `-print-sysroot`/`-print-multiarch`,
`CONDA_BUILD_SYSROOT`, `MACOSX_DEPLOYMENT_TARGET`, MinGW/MSVC library name
resolution, and glibc-versioned triples.

**Activation contract**: `zig_<target>`'s activate script exports `ZIG`,
`ZIG_CC`, `ZIG_CXX`, `ZIG_AR`, `ZIG_RANLIB`, `ZIG_ASM`, `ZIG_RC`,
`ZIG_LLD` (+ force-load variants) and pre-sets a HOME-based
`ZIG_GLOBAL_CACHE_DIR` fallback. It does **not** export `CC`/`CXX` —
recipes bridge explicitly (see below).

## Cross-compiler coverage (live packages, 0.16.0)

Cross packages are **same-OS-family only** (`xc_valid` in the recipe):

| build subdir | `zig_<target>` packages present |
|---|---|
| linux-64 | linux-64, linux-aarch64, linux-ppc64le, linux-riscv64, linux-s390x |
| win-64 | win-64, win-arm64, win-32 |
| osx-arm64 | osx-arm64, osx-64 |

Special cases (as of build 16): ppc64le routes linking through
`gcc_impl`/`binutils_impl` (LLD lacks PowerPC64 relocations); riscv64 pins
glibc 2.27 floor. **Build 17 dropped the ppc64le gcc/binutils routing
patches** in favour of a `dl_iterate_phdr` patch plus native bootstrap
(see the 2026-09-16 update).

## Target-triple policy

`zig_triplet` in the recipe derives from conda-forge's **pinning**
(`c_stdlib_version` → glibc suffix), e.g. `x86_64-linux-gnu.<glibc>`,
`aarch64-macos.<ver>-none` — and notably **`x86_64-windows-msvc`**:
conda-forge chose the MSVC ABI for Windows, where pixi-build-zig defaults
to `-gnu` (MinGW). An ecosystem divergence to track.

## `compiler('c')` integration status

- **Not** in global `conda-forge-pinning` — no `c_compiler: zig` default
  anywhere.
- **Live per-feedstock**, today, for platforms without a conventional
  toolchain:
  - `sbcl-feedstock`: `c_compiler: zig` (+ `c_compiler_version: 0.15.2`)
    on linux-riscv64-class platforms **and win-arm64**
  - `aiomqtt-feedstock`: same for linux-riscv64-class
- The naming contract is what makes this work: `${{ compiler('c') }}`
  renders `<c_compiler>_<target_platform>` → `zig_linux-riscv64` etc.,
  which exist.
- The missing half is bridged in the recipe body:
  `export CC="${ZIG_CC}"` (one line in sbcl's build.sh).

## Roadmap signals

- Open experimental PR #175: **"ZIG-based LLVM (self-dependent zig)"** —
  the feedstock building its own LLVM with zig (self-hosting; directly
  overlaps flang-pixi's stage-1 `llvm-zig`).
- Rapid iteration: builds 13→17 within two weeks; build-18 PR open (#188,
  "last planned build for 0.16.0"); a `zig_dev` label carries 0.17.0
  prereleases.
- Maintainers: MementoRC (driving), xmnlab, **tdejager** (prefix.dev;
  author of the original pixi-build-zig PR) — the conda-forge and
  pixi-build efforts share people.

## Interactions with pixi-build-zig (verified 2026-09-03/05)

- The backend's contract (`zig build` + explicit `-Dtarget`/`-Dcpu`,
  `CC="zig cc …"`) works unchanged through both the plain binary and the
  wrappers.
- The activation's `ZIG_GLOBAL_CACHE_DIR` pre-set defeated the backend's
  conditional cache default; fixed by exporting unconditionally
  (fork commit "export zig cache dirs unconditionally").
- The conda wrappers cannot replace the backend's cross story: they exist
  same-OS-family only, while raw `zig cc -target` crosses OS boundaries
  (our linux→win/osx artifacts run on real hardware in CI).

## Update 2026-09-16

Delta against the 2026-09-05 review. Everything not listed here is
unchanged (wrapper design, activation contract and exported variables,
`CC`/`CXX` not exported, MSVC Windows triple, same-OS-family cross
matrix, maintainers, PR #175 still draft).

### zig-feedstock

- **Build 17 published 2026-09-15** on every subdir (linux-64
  `zig-0.16.0-hcf03e5e_17`, `zig_linux-64 hb5c597f_17`,
  `zig_impl_linux-64 h0addc32_17`, `zig-compiler habf4d11_17`), via PR #176
  "MNT: v0.16.0 17 fine tuning" (30 commits). Hash-affecting changes:
  - variant key renamed `cross_target_platform_` → `xtarget_` across all
    `.ci_support` lanes;
  - `zig_compiler` / `zig_compiler_version` variant keys **removed** from
    `recipe/variants.yaml`.
  - ppc64le: the gcc/binutils link-routing patches and `_lld_bundle.sh`
    were dropped in favour of a `dl_iterate_phdr` patch plus a native
    bootstrap script; `zig-cc-unix.c` shim reworked but same design.
  - dev-test now reads `ZIG_GLOBAL_CACHE_DIR` instead of parsing `zig env`
    (confirms the env var is the contract the feedstock relies on).
- **PR #188 "MNT: v0.16.0 18 ppc64le bootstrap"** open (2026-09-15),
  body says "Last planned build for 0.16.0". Bootstraps ppc64le from the
  published `zig_impl_linux-aarch64`; splits `build.sh` into helper
  scripts. Not yet published.
- **`dev` branch (0.17.0)**: daily `zig master` snapshot bumps
  (now `2127+e90365cd5`, PR #187 → `2131+d08989840` open); LLVM 22.1.6
  (main is 21.1.8). PR #182 fixed Windows ARM64 executable and wrapper
  packaging, and `dev` now hosts **native win-arm64** lanes
  (`win_arm64_xtarget_win-{32,64,arm64}`). Only on the `zig_dev` label;
  no 0.17.x on `main`, and win-arm64 on 0.16.0 is still cross-built
  from win-64.
- Issue #179 (seed win-arm64 from the official Zig archive instead of a
  source build) closed as not planned.
- Activation scripts untouched since 2026-05-26.

### Ecosystem adoption — flat

- Still absent from `conda-forge-pinning`, every CFEP, and
  conda-forge.github.io.
- Still exactly two `c_compiler: zig` feedstocks (sbcl, aiomqtt), both
  still pinned to `c_compiler_version: 0.15.2`, neither bumped to 0.16.0.
- In flight, same author (MementoRC): `ocaml-feedstock` PR #103
  "[experimental] FEA: Add win zig port", `admin-requests` #2335 "ADD: zig
  win-arm64" and #2338 "ADD: ocaml win-arm64", conda-smithy #2688
  (binfmt_misc on linux-aarch64 runners). All open.
- `ncdu-feedstock` uses `zig >=0.15.2,<0.16` as a plain build dependency
  (upstream ncdu is written in Zig); merged 2026-09-05.

### Upstream ziglang/zig

- **GitHub is not upstream**: ziglang/zig moved to Codeberg 2025-11-26 and
  every `github.com/ziglang/*` repo is frozen or archived; the GitHub
  releases API stops at 0.15.1. Poll
  `https://ziglang.org/download/index.json` or codeberg.org/ziglang/zig.
  See [`zig-upstream-is-on-codeberg.md`](zig-upstream-is-on-codeberg.md).
- No 0.16.x point release; 0.16.0 (2026-04-13) remains latest stable.
  0.17.0 has no date (master `0.17.0-dev.2131`, milestone 24 open issues).
- Master changes relevant to the backend:
  - `--global-cache-dir` was **removed from `zig fetch` and `zig build`**
    (2026-08-04/05): "must be set with an env var now". `ZIG_GLOBAL_CACHE_DIR`
    is the supported mechanism (and still a flag for `zig cc` /
    `build-exe`). Our unconditional export is the right shape for 0.17.
  - `zig cc` now passes CPU model/features to the assembler (PR #36383,
    2026-08-05) — affects `-march`/`-mcpu` cross builds.
  - glibc 2.44, Linux headers 7.2, macOS SDK 27.0 headers on master.
  - No change to the Windows MSVC-vs-GNU default. LLVM/LLD removal is
    post-0.17.

### Implications for pixi-build-zig

- Nothing in build 17 changes the backend contract. The removed
  `zig_compiler*` variant keys only mattered to recipes rendering
  `${{ compiler('zig') }}`-style variants, which we do not use.
- For 0.17 readiness: any code path that passes `--global-cache-dir` to
  `zig build` or `zig fetch` will break; rely on `ZIG_GLOBAL_CACHE_DIR`
  only (already the case after the "export zig cache dirs
  unconditionally" change, but worth a grep before bumping the
  `zig = "0.16.*"` pin in the examples).
- The MSVC/GNU Windows divergence persists; still an open ecosystem
  question, not something the feedstock is moving on.

## Update 2026-10-01

Delta against 2026-09-16.

### zig-feedstock

- **Build 19 published 2026-09-24** (`zig-0.16.0-h8b992aa_19` on linux-64),
  via PR #190 "MNT: v0.16.0 19 brush interpreter": recipe build/test
  scripts now run under `brush` instead of bash (seven `m2-bash` deps
  replaced). No change to the wrapper design, patches or activation
  contract; `recipe.yaml` on main reads `build_number: 19`. Build 18 was
  not the last 0.16.0 build after all.
- **PR #198 "MNT: v0.16.0 build 20 mingw CRT coverage"** open: test-only
  (import-lib assertions for `libarm64/`/`lib32/`), no build-logic change.
- `dev` branch: `version: "0.17.0"`, `build_number: 23200` (snapshot-style
  numbering), LLVM 22.1.6; daily snapshot bumps continue (PRs #189–#202),
  latest `2320+1e770dbef`. PR #203 relocates maintainer docs.

### Upstream ziglang/zig

- **Tag `0.17.0` created on Codeberg 2026-10-01 14:58 -07:00**
  (commit `7647adab80`). As of this check `ziglang.org/download/index.json`
  still lists only `master` (`0.17.0-dev.2384`) and 0.16.0 as latest
  stable, the release notes URL 404s and there is no news post. Treat as
  "release in progress"; expect the feedstock `dev` line to become the
  `main` line soon after, with the `cross_target_platform_`→`xtarget_`
  lane layout and native win-arm64 hosting carried over.
- Backend readiness items for 0.17 remain as listed under 2026-09-16
  (`ZIG_GLOBAL_CACHE_DIR` only; no `--global-cache-dir` on `zig build`).
  The examples pin `zig = "0.16.*"`; bump once 0.17.0 reaches the
  conda-forge `main` label.

## Update 2026-10-03 — zig 0.17.0 released; readiness check

- **Released**: `index.json` lists 0.17.0 (date 2026-10-01), news post
  `/news/0.17.0-released/`, release notes live. Toolchain: LLVM/Clang
  22.1.8, glibc 2.44, musl 1.2.5, Linux 7.2 headers, macOS 27.0 headers,
  new MinGW-w64 snapshot with many functions now provided by zig's own libc.
  Loop vectorization remains disabled (LLVM regression workaround). Drops
  `powerpc64-linux-gnu` (big-endian) and `powerpc-linux-gnueabi[hf]`;
  ppc64le unaffected. Minimum Linux kernel 5.10, Windows 10.
- **conda-forge**: `main` label still `zig-0.16.0 build 19`; no 0.17.0 PR
  against `main` yet. The `zig_dev` label carries 0.17.0 *pre-tag*
  snapshot builds (`0.17.0-bdf2b7b_2320_1e770dbef_23200`, 2026-09-29,
  LLVM 22.1.6). Expect a rebuild on the final tag and LLVM 22.1.8 before
  promotion.
- **Build-system changes relevant to the backend** (release notes, "Build
  System"): `zig build` is now split into a *configurer* (runs `build.zig`)
  and an optimised *maker* (package management + build graph); the
  configuration is serialised and the old "override the build runner" hook
  is gone (Build Server Protocol replaces it). Package management (`zig
  fetch`, `zig build`, `zig libc`, …) moved out of the compiler into the
  build system. Cache format is now binary (`zig cache-cat` to inspect);
  cache directories are still selected through `ZIG_GLOBAL_CACHE_DIR` /
  `ZIG_LOCAL_CACHE_DIR` — observed: `zig build` forwards them to
  `build-exe` as `--global-cache-dir`/`--cache-dir`, so the backend's
  unconditional exports keep working. New `--pkg-dir` (written `--pkg-path`
  here until 2026-12-06; the source says `--pkg-dir`) / `ZIG_LOCAL_PKG_DIR`
  for overriding package locations (candidate for an offline zon story).
- **Prefix handling (correction, re-tested 2026-10-03)**: both 0.16 and
  0.17 create a missing `--prefix`; what fails on both (`unable to open
  prefix directory … FileNotFound`) is a missing `--search-prefix`. Not a
  0.17 change. The backend passes `--search-prefix` on the install prefix
  and `mkdir -p`s it first, so packages are unaffected; ad-hoc invocations
  that pass `--search-prefix` must create the directory.
- **First-use build-system compile (measured)**: because the maker,
  configurer and package-management code now ship as source, the first
  `zig build` against an empty *global* cache compiles them:
  **108 s wall / 1.08 GB RSS cold vs 13.6 s warm** on this machine (0.16
  cold: 22 s). The compiled artifacts land in `ZIG_GLOBAL_CACHE_DIR`
  (64 MB). With the backend's former per-build global cache every package
  build would have paid this; the backend now shares the global cache
  across a workspace's builds through pixi's per-workspace scratch
  directory (`.pixi/scratch-v0/zig-global-cache`), with
  `shared-global-cache = false` restoring the per-build layout. The local
  cache stays per build. This mirrors what the feedstock's own
  activation does (XDG → `$HOME/.local/share` → `$TMPDIR` fallback for
  `ZIG_GLOBAL_CACHE_DIR`) and what its C wrappers do
  (`init_zig_global_cache_dir()`), for the same reason.
- **Maker/configurer argument split**: the feedstock's `build.sh` keeps
  `ZIG_MAKER_ARGS` (non-`-D` flags: `--search-prefix`, `--maxrss`,
  `--verbose-link`, `-fqemu`, `--libc`) ahead of `ZIG_PKG_OPTS` (`-D*`).
  Tested on the 0.17.0 CLI: ordering is **not** enforced — maker flags
  after `-D` options work, and an unknown `-D` is still rejected by the
  configurer. The backend already emits non-`-D` flags first and
  `extra-args` last; no change needed, but the split is the right mental
  model.
- **`lib/zig/compiler`, `lib/zig/build-web`, `lib/zig/init` are runtime
  requirements of `zig build`** on 0.17 (the feedstock `dev` recipe lists
  them explicitly in `zig_impl_*`). The backend never trims `lib/zig`; a
  `toolchain-package` substitute must ship them too.
- **Feedstock `dev` branch state** (verified): tracks master snapshots via
  daily bump PRs (latest merged `0.17.0-dev.2320+1e770dbef`,
  `build_number: 23200`, LLVM 22.1.6); adds
  `build.zig-03-compiler-step-zig-lib-dir.patch` and uses `ZIG_LIB_DIR`
  in the staged bootstrap since `--zig-lib-dir` is gone; packages the
  build-system sources; carries the same LLD/libc++/mingw patch stack as
  `main` plus a `bootstrap_via_upstream` switch. Its `conda-forge.yml`
  lists `dev` under `bot.abi_migration_branches` and has **no**
  `feedstock_name`; the README's `zig-feedstock-0.17-feedstock` links are
  a conda-smithy rendering artifact (no such repository exists). So there
  is no evidence yet of a separate 0.17 feedstock; the realistic paths are
  promotion of `dev` to `main` or continued publication under the
  `zig_dev` label.
- **Language change that hit an example**: array multiplication
  (`"literal" ** 8`) is removed in favour of `@splat`. `examples/zlib-zig`
  used it; replaced with a comptime `repeat()` helper that compiles on both
  0.16 and 0.17 (the demo output is unchanged, 360 → 57 bytes). No other
  removed syntax (`void{}`, `errdefer |e|`, `@cImport`, `i0`) in the
  examples.
- **Readiness result with the official 0.17.0 tarball** (sha256-verified,
  `UPSTREAM_ZIG_VERSION=0.17.0 pixi run -q bash scripts/compare-upstream-zig.sh`):
  all five linux-64 example builds succeed; cross builds of hello-zig and
  zon-dep-zig succeed for `x86_64-windows-gnu`, `aarch64-macos`,
  `x86_64-macos` and `aarch64-linux-gnu.2.28` with the backend's exact
  `-Dtarget`/`-Dcpu`/`-Doptimize` flags. The NEEDED diff against the
  conda-forge 0.16 artifacts is the usual as-needed delta only.
- **Opting into the `zig_dev` label today** (verified 2026-10-03 with
  hello-zig, built and ran "hello from zig 0.17.0"): pixi's string form
  `"conda-forge/label/zig_dev::zig>=0.17"` is **rejected** ("expected a
  version specifier but looks like a matchspec"); use the table form and
  add the label to the workspace channels, or the solve fails with
  "requested unavailable channel":

  ```toml
  [workspace]
  channels = ["conda-forge/label/zig_dev", "conda-forge"]

  [package.build-dependencies]
  zig = { version = ">=0.17", channel = "conda-forge/label/zig_dev" }
  ```

  The label only carries zig packages, so putting it first is safe under
  strict channel priority. Expect ~2 min for the first build of a
  workspace (cold maker compile into the shared global cache).
- **Still to do when conda-forge promotes 0.17.0**: bump `zig = "0.16.*"`
  in the four example manifests, bump `UPSTREAM_ZIG_VERSION` default in
  `scripts/compare-upstream-zig.sh`, re-run the matrix (build hashes do
  **not** change: `zig` is a build dependency and rattler-build's hash
  covers host dependencies and variants only), and re-check the
  feedstock's patch set — the maker/configurer
  split and the libc changes may invalidate or add patches (watch
  `recipe/PATCH_MANIFEST.yaml`).

## Update 2026-10-10 — 0.17.0 everywhere; pins bumped

- **conda-forge `main`**: `zig-0.17.0-92359f8_0` / `zig_linux-64-0.17.0-82eaa98_0`
  published 2026-10-10 01:06 UTC via PR #206 "MNT: zig 0.17.0 release";
  PR #207 "zig 0.17.0 build 1, bootstrap from conda-forge" merged the same
  day (`build_number: 1`, not yet published at check time). The recipe
  pins `llvm_src_version: 22.1.6`, but the published build links against
  conda-forge's libllvm/LLD 22.1.8: binaries built with it carry
  `Linker: LLD 22.1.8` in `.comment`, identical to the official tarball's. 0.16.0 (build 20) and
  0.15.2 remain on `main` for pinning. Branches now: `main`, `dev`,
  `experimental`, `v0.15.2`.
- **PyPI** `ziglang` 0.17.0 published 2026-10-08. Upstream `master` is
  `0.18.0-dev.146+35accc06e`.
- **Patch set on the 0.17 line is identical to the 0.16 line**: 35 patches,
  none removed, none added (the `dev`-only `build.zig-03-compiler-step-
  zig-lib-dir` was already counted). All six downstream-affecting patches
  from the measured table below remain (`as-needed`, `prefer-shared-libcxx`,
  `fuse-ld`, `libunwind`, `shr-exact`, `allow-so-scripts`), so the
  consequences for pixi-build-zig are unchanged and the comparison lane's
  expected delta stands. `PATCH_MANIFEST.yaml` anchor is now "zig 0.17.0
  release | build 0 | llvm_version 22": 24 DEFENSIBLE, 11 UNDEFENDED.
- **Project changes**: `zig = "0.17.*"` in all six example manifests
  (hello, zlib, zon-dep, libgreet, greet-cli, options-zig — the latter
  mirrored in the backend doc's "Full example"); `UPSTREAM_ZIG_VERSION`
  default `0.17.0` in `scripts/compare-upstream-zig.sh`; backend doc and
  test fixtures reference 0.17; example `pixi.lock` files re-locked
  (`pixi publish` does not update the workspace lockfile, so a pin bump
  needs an explicit `pixi lock` per example — the stale locks still named
  0.16.0 build 15). Artifact filenames/hashes are unchanged by design (see
  above). No backend code change was required: the
  shared global cache (2026-10-03) absorbs the first-use maker compile, and
  the `zig build` contract is unchanged.

## Update 2026-12-03 — 0.17.1 build 1; as-needed and libc++ probe reworked

- **conda-forge `main`**: zig 0.17.1 (upstream release 2026-11-02),
  `zig-0.17.1-*_1` / `zig_impl_linux-64-0.17.1-409414a_1`. PR #244
  (2026-11-12) moved to 0.17.1 and dropped the
  `Sema.zig-shr-exact-safety-downgrade` patch (0.17.1 emits `.shr` itself);
  PR #261 (2026-11-27) is build 1: zstd 1.6 rebuild and bootstrap from
  conda-forge `zig_impl` 0.17.1. `dev` keeps getting daily
  `0.18.0-dev` snapshot bumps (#260–#267).
- **As-needed patch replaced** (PR #212, 2026-10-13, fixes feedstock
  #209): `linux/Lld.zig-no-unconditional-as-needed-glibc-bundled` is gone;
  `Lld.zig-glibc-libs-honour-no-as-needed` keeps the default `--as-needed`
  and only brackets glibc stubs the caller asked for under
  `--no-as-needed`, on every host. **Measured**: the comparison lane against
  the official 0.17.1 tarball now shows *identical* `NEEDED` sets for all
  five linux-64 examples (zlib-zig, greet-cli:
  `ld-linux-x86-64.so.2 libc.so.6 libpthread.so.0` + their own libs). The
  `only-conda={libdl libm libresolv librt libutil}` delta recorded below
  no longer appears.
- **Shared libc++ probe now macOS-only and opt-in** (PR #222,
  2026-10-21, fixes #220): default is zig's static libc++ everywhere;
  the probe is darwin-only with a target-arch slice check, and the osx
  activation sets `ZIG_LIBCXX=shared` only under `CONDA_BUILD`
  (rattler-build sets it). Linux and Windows no longer probe. The
  backend's `warn_shared_libcxx` check (bash, native builds, looks for
  `libc++.so*` *and* `libc++*.dylib`) was therefore a false alarm on
  linux. Changed the same day: the warning is generated for native macOS
  builds only and fires only when `ZIG_LIBCXX=shared` at run time and
  `libc++.1.dylib`/`libc++.dylib` is in `$BUILD_PREFIX/lib`;
  `env = { ZIG_LIBCXX = "static" }` opts out (the activation only sets the
  variable when it is empty). Verified against the patch source
  (`libcxx_shared.zig`: `isDarwin`, exact `"shared"`, Mach-O cputype
  check) and rattler-build's activation (`CONDA_BUILD=1`); not executed on
  a mac.
- **Windows C++** (PRs #214, #217): win-64 `zig c++` defaults to
  `x86_64-windows-msvc` with libc++ on vcruntime (no libc++abi); the
  MinGW libstdc++ route is opt-in via `ZIG_WIN_ABI=gnu`. The backend
  passes an explicit `-gnu` triple, so its C++ path is unaffected.
- `PATCH_MANIFEST.yaml`: 34 patches (24 DEFENSIBLE, 12 UNDEFENDED rows);
  its anchor still reads "zig 0.17.0 release | build 0", so the scores
  predate the 0.17.1 changes.
- **Project changes**: example `pixi.lock` files updated to 0.17.1 build
  1; `UPSTREAM_ZIG_VERSION` default `0.17.1`. Artifact filenames and
  hashes unchanged (16/16), as expected for a build-dep change.

## Update 2026-12-06 — zig master (0.18-dev) readiness; `zig-pkg/` fix

Checked against `0.18.0-dev.1452+1261d08ff` (ziglang.org nightly of
2026-12-04; the same build is on conda-forge label `zig_dev` as
`zig-0.18.0-*_1452_1261d08ff_14520`). zig master's package-management
merge (#37435 "package conflict resolution", 2026-12-04) and the commits
after it (188 by 2026-12-06) are newer than this nightly.

- **Official tarball** (`UPSTREAM_ZIG_VERSION=master pixi run -q bash
  scripts/compare-upstream-zig.sh`): all five linux-64 examples build
  unchanged. LLVM/LLD 23.1.4 (0.17: 22.1.8); binaries ~6% larger (hello
  3.93 → 4.19 MB); `NEEDED` sets identical to the conda 0.17.1 builds.
- **Through the backend with conda zig 0.18-dev** (testbed copy with
  `zig = ">=0.18.0.dev0,<0.19"` and `channels = ["conda-forge/label/zig_dev",
  "conda-forge"]`): the full 16-artifact matrix builds; verify-artifacts
  and the CI greps pass; package names and hashes equal the 0.17 ones (zig
  is a build dependency); the four linux-64 binaries run (`hello-zig`
  reports `zig 0.18.0`); the `options-zig` drift test passes (25 checks).
  No example source change and no backend change was needed for 0.18
  itself.
- **API churn reported by the r-zig sessions** (Dir walker,
  `Target.isBSD` deprecated, `Dependency.builder` → `Dependency.package`
  at codeberg 632311d): none of the testbed examples uses them.
- **`zig-pkg/` in the source tree — a 0.17 bug, fixed in the backend.**
  Since 0.17 `zig build` unpacks fetched (URL) dependencies into
  `<build root>/zig-pkg/<name>-<hash>/`, and the build root is the
  package's source tree, which the backend builds in place. Reproduced
  with a `file://` URL dependency through `pixi publish` on the pushed
  backend: the build wrote `zig-pkg/greeter-…/build.zig.zon` into the
  checkout, and the next `pixi publish` with no user change rebuilt
  (the backend's `**/build.zig.zon` input glob matched the new file). The
  backend now exports `ZIG_LOCAL_PKG_DIR="$SRC_DIR/.zig-pkg"` (suppressed
  when the user sets it in `env`) and adds `!**/zig-pkg/**` to the input
  globs. Re-tested: the source tree stays clean, the second publish is an
  artifact cache hit, and a hand-made `zig-pkg/` does not invalidate it.
  Fetched tarballs stay in the global cache (`p/<name>-<hash>.tar.gz`),
  so the per-build directory re-extracts without network. The path-dep
  example `zon-dep-zig` never fetches, which is why the matrix missed it.
- **Offline idea, not built**: both 0.17.1 and 0.18-dev accept
  `zig build --system <dir>`, a read-only package directory that disables
  fetching. Conda packages that ship zig packages into a prefix directory
  plus a backend option passing `--system` would give URL dependencies a
  hermetic path.

## Update 2026-12-24 — backend changes measured against 0.17.1 build 1

- **conda-forge**: `main` still 0.17.1 build 1 (no commits since
  2026-11-27). The `zig_dev` label is at `0.18.0-dev.1926+f34eb1057`
  (2026-12-21); a pixi 0.87.0 build of hello-zig selected it through a
  channel-qualified `toolchain-package = "conda-forge/label/zig_dev::zig>=0.18.0.dev0"`
  (workspace channels `conda-forge/label/zig_dev`, `conda-forge`, no `zig`
  build dependency) and the binary printed `hello from zig 0.18.0`. Dev
  branch PRs #272–#280 add unix-hosted `win-64-gnu`/`win-arm64-gnu`
  variants and an opt-in mingw mode; nothing touches `activate.sh`,
  `ZIG_LIBCXX` or `zig ar`, and the backend's explicit `-gnu` triples are
  unaffected.
- **`ZIG_LIBCXX` is now unset by the backend.** Measured on an Intel Mac
  with 0.17.1: under `ZIG_LIBCXX=shared` (which the activation sets inside
  rattler-build) `zig c++` links `@rpath/libc++.1.dylib` with no
  `LC_RPATH`, and the binary aborts at load. The `$BUILD_PREFIX/lib` probe
  described in the 2026-12-03 update is gone; the warning fires only when
  the user sets `ZIG_LIBCXX=shared` through `env`.
- **macOS `zig ar` cannot create archives** (`zig ar rcs` fails with
  "unable to open", same Mac); `AR`/`RANLIB` are no longer exported on
  macOS build machines.
- **`zig cc` with a glibc-versioned triple exits 1 on compiler queries**
  (`-dumpversion`, `-dumpmachine`, `-v`, `-print-*`); `$CC`/`$CXX` are now
  wrappers that drop the version for calls without an input file. Also
  measured: `__DATE__` is an error at `-O1` and above
  (`-Werror=date-time`), fine at `-O0`; zig cc emits DWARF at `-O1`+
  without `-g`. The wrappers prefix `-g0 -fno-sanitize=undefined
  -Wno-error=date-time`.
- **`zig objcopy` cannot strip** (0.17.1: "unimplemented" for every strip
  flag on ELF; Mach-O and PE rejected with `InvalidElfMagic`). The new
  `strip` option uses conda-forge `llvm-tools` (23.1.7): `llvm-strip
  --strip-debug` works on all three formats and re-signs ad-hoc-signed
  Mach-O files (code slot hashes recomputed and compared). zig's Mach-O
  linker ignores `ZERO_AR_DATE`, so the debug map's object mtimes still
  reach `LC_UUID`.
- **Mach-O `-rpath` works**: `zig cc -Wl,-rpath`, `zig build-exe -rpath`,
  an `@rpath` dylib link and `addRPathSpecial` all emit `LC_RPATH` with
  0.16.0 and 0.17.1; the old draft upstream issue is withdrawn.
- **System package mode** (`zig build --system <dir>`, 0.17.1): never
  fetches, takes URL dependencies from `<dir>/<hash>/`; but an exported
  `ZIG_LOCAL_PKG_DIR` overrides the `--system` directory (zig looks only
  there). The backend's `system-package-dir` therefore drops its
  `ZIG_LOCAL_PKG_DIR` export.
- **zig master** `0.18.0-dev.2015+515fccac4` (LLD 23.1.4): all five
  linux-64 examples build, `NEEDED` identical to the conda-forge 0.17.1
  artifacts.

## Update 2026-12-31 — 0.17.1 build 4; macOS `zig ar` broken

- **Builds 2–4** (2026-12-25 → 12-30): a linux-aarch64-hosted win-64 MSVC
  lane (build 2), unix-hosted `zig_win-64` GNU variants on linux-64 and
  linux-aarch64 with windows-gnu linker fixups in the native Windows
  wrapper (build 3), and `--export-all-symbols` forwarded to lld-link for
  MinGW exe and dll (build 4; new patch `Lld.zig-mingw-export-all-symbols`,
  opt-in through the linker flag, off by default). No other patch was added
  or changed; the new MSVC libc activation scripts install only for
  `-windows-msvc` cross-compiler packages and the GNU triple remap only for
  the `zig_win-64` GNU variant, neither of which the backend uses (it runs
  the plain `zig` package with `-Dtarget`). Effect on this testbed's artifacts, all five examples rebuilt from
  a cleared cache on build 4 and compared with the build-1 set: identical
  export tables (exes 0, `greet.dll` 8) and identical sizes on every
  win-64 binary; the only differing bytes of `hello-zig.exe` are the PE
  timestamp and PDB GUID, which lld-link derives from a content hash that
  covers the PDB's embedded work-directory path. All example lockfiles
  moved to build 4.
- **macOS `zig ar` cannot create an archive** (osx-64, build 1; measured on
  a native Intel mac): `zig ar rcs new.a x.o` fails with "unable to open
  'new.a': No such file or directory", whatever the path or format;
  updating an existing archive, `zig ar t`, `zig ranlib` and `zig build-lib
  -static` work, and the official ziglang.org 0.17.1 creates the archive.
  Cause: the conda zig binary contains a private static libc++ (4359
  `std::__1` symbols, a local `std::generic_category()`), while the
  shared `libLLVM.22.1.dylib` it loads links conda's `libc++.1.dylib`; the
  ENOENT from libLLVM's `MemoryBuffer::getFile` carries the other
  category, so llvm-ar's `EC != errc::no_such_file_or_directory` is true
  and the create path is never taken. Other `std::error_code` comparisons
  across that boundary are exposed the same way. Draft issue:
  `docs/upstream/zig-feedstock-macos-zig-ar.md`.
- **Apple `ar` + `ranlib` on ELF/COFF objects** (same mac): `ranlib` warns
  "not a mach-o file" and writes no usable index; zig's ld.lld and lld-link
  then report undefined symbols. `llvm-ar`/`llvm-ranlib` from conda-forge's
  `llvm-tools` work for linux and Windows targets. The backend exports them
  on mac build machines for non-mac targets (adding `llvm-tools`) and
  leaves macOS targets to Apple's `ar`.

## Feedstock patches: downstream impact (measured 2026-09-30)

The feedstock carries ~30 patches (`recipe/PATCH_MANIFEST.yaml`, scored
against build 17). Most only affect building zig itself (max_rss, CMake
LLVM library lists, MSVC CRT for the zig binary, doctest plumbing) and are
invisible to consumers. Six change what the compiler emits. Measured by
compiling identical C, C++ and Zig programs with conda-forge
`zig 0.16.0 build 17` and the official `zig-x86_64-linux-0.16.0.tar.xz`
from `ziglang.org/download/index.json` (sha256 verified), on linux-64.

| patch (selector) | measured effect |
|---|---|
| `linux/Lld.zig-no-unconditional-as-needed-glibc-bundled` (linux; **removed** 2026-10-13, see Update 2026-12-03) | **every dynamically linked linux binary gains `NEEDED` libm, libresolv, libpthread, libdl, librt, libutil**. Upstream: libc only (plus ld-linux/libpthread for Zig binaries). Our `zlib-zig` and `greet-cli` artifacts show this. Harmless at runtime (all glibc), but it is overlinking and it is what rattler-build's linkage checks see. Rationale (NOTES.md 1.4): keep `-lm` in `DT_NEEDED` so `dlsym(sin)` works. |
| `Lld.zig-prefer-shared-libcxx` (unconditional as measured; **darwin-only, opt-in via `ZIG_LIBCXX=shared`** since 2026-10-21) | **if a `libc++.so*`/`libc++*.dylib` is resolvable next to `zig_lib_dir`, `zig c++` links it dynamically instead of the bundled static libc++.** Measured: 4.8 MB self-contained binary → 1.5 MB with `NEEDED libc++.so.1`. Fires for native *and* explicit same-arch targets (`-Dtarget=x86_64-linux-gnu.2.28` on a linux-64 host), so the backend's always-explicit target does not avoid it. Absent libc++: identical to upstream (318 libc++ symbols bundled). |
| `main.zig-fuse-ld-lld-cc-path` (unconditional) | `zig cc -fuse-ld=lld` switches to LLD silently and forwards unknown linker flags as `-Wl,`. Upstream warns "argument unused" and ignores it. Only matters for C build steps passing linker flags. |
| `linux/target.zig-glibc-needs-libunwind` (linux) | libunwind forced for all glibc link modes. No measurable size or symbol difference in the probes. |
| `linux/link.zig-01/02/03` ld-script trio (linux) | conda's glibc sysroot (2.17 when measured; conda-forge defaults to 2.28 now) ships `libc.so` as a linker script. Inert for us (we link zig's bundled glibc via the `.2.28` triple suffix). `allow_so_scripts` default flip is reversible with `-fno-allow-so-scripts`. |
| `linux/Sema.zig-shr-exact-safety-downgrade` (linux; **dropped** in 0.17.1) | codegen change in safe modes for all LLVM targets. A minimal `@shrExact` violation panicked identically on both toolchains (fold did not reproduce). Cannot affect the backend's `ReleaseFast` default. |

Cross outputs for `aarch64-macos` and `x86_64-windows-gnu` were identical in
size, dylib references and DLL imports between the two toolchains: the
Windows-only patches (`non_unix/*`, incl. the mingw CRT edits) apply only to
the zig binary built *on* Windows, so a linux host cross-compiling to win-64
uses upstream's mingw sources while a Windows host uses patched ones.

Non-patch differences: the conda wrappers default Windows to
`x86_64-windows-msvc` (we default to `-gnu`), and the activation pre-sets
`ZIG_GLOBAL_CACHE_DIR` (the backend overrides it). Both already tracked.

### Consequences for pixi-build-zig

- **libc++ hazard.** In pixi-build the build prefix (`bld/`, where `zig`
  lives) and the host prefix are separate directories, so the probe only
  fires when something puts conda `libcxx` into the *build* prefix (e.g. a
  `build-dependencies` entry on `libcxx`, `clangxx`, or an LLVM-based tool
  that pulls it). The resulting package then depends on `libc++.so.1` at
  runtime without declaring it. (As of 2026-09-30; superseded: since
  0.17.1 build 1 the probe is macOS-only and opt-in through
  `ZIG_LIBCXX=shared`, and since 2026-12-24 the backend unsets
  `ZIG_LIBCXX`, so C++ links zig's static libc++ unless the user sets it
  through `env`; see "Update 2026-12-24".)
- **DT_NEEDED overlinking** was unavoidable with the conda binary up to
  0.17.0 build 0. Fixed by the feedstock in October 2026: no extra glibc
  entries on 0.17.1 build 1.
- **A "vanilla upstream" build cannot be a flag**: none of the above except
  the ld-script default is runtime-toggleable. It can only mean running the
  official binary. Implemented as the `toolchain-package` backend option,
  which lets a conda package that repackages upstream zig (must provide a
  `zig` executable on `PATH`) satisfy the requirement instead of
  conda-forge `zig`. The backend does not download tarballs: that would
  forfeit pinning, offline reproducibility and any path to conda-forge use.
- **CI comparison lane**: `scripts/compare-upstream-zig.sh` (pixi task
  `compare-upstream`) builds the linux-64 examples with the sha-pinned
  official tarball and diffs `NEEDED`/size against the conda artifacts in
  `dist/`, so conda-patch regressions surface on every run. The expected
  steady-state diff was the as-needed patch's extra glibc entries; since
  0.17.1 build 1 it is no `NEEDED` difference at all.
