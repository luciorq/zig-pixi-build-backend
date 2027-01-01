# pixi / pixi-build backends / rattler-build — tracking note

Reviewed 2026-12-31. Companion to `conda-forge-zig-compiler.md`; records
the upstream state the pixi-build-zig fork (`../pixi`, branch
`feat/pixi-build-zig`) is measured against.

## Version table

| component | fork (`../pixi`) | upstream pixi `main` | latest published |
|---|---|---|---|
| pixi | 0.87.0+ (`238b45604`) | `369180896` (2026-12-29) | **0.87.0** (2026-12-14) |
| `pixi-build-api-version` | 7 | 7 | 7 |
| `rattler_build_core` | 0.2.31 | 0.2.31 | **0.2.31** |
| `rattler_build_recipe` | 0.1.30 | 0.1.30 | **0.1.30** |
| `rattler_build_script` | 0.2.25 | 0.2.25 | **0.2.25** |
| `rattler_conda_types` | 0.61.0 | 0.61.0 | **0.61.0** |
| `rattler` | 0.56.0 | 0.56.0 | 0.56 |
| rattler-build CLI | — | — | **0.82.0** (2026-12-21) |

Rebase onto upstream `369180896` tested 2026-12-31, not applied: the 11
new upstream commits are dependency bumps (tokio 1.55, itertools 0.16,
zip 9.10.1, fs-err 3.3.3, sevenz-rust2 0.29, lzma-rust2 0.27, cargo
patches) and docs, with no rattler or backend-framework change. In a
detached worktree all 16 fork commits replay with the usual two
Cargo.lock-only conflicts, `Cargo.toml` equals upstream's, the lock adds
only `pixi-build-zig`, and with the staged work applied 63 tests pass and
clippy is clean. Not applied because gpg could not sign in that session
(the rebase re-signs every fork commit); run it with gpg primed:
`git stash && git rebase upstream/main` (resolve Cargo.lock with
`git checkout --ours Cargo.lock && cargo metadata --format-version 1
>/dev/null && git add Cargo.lock`) `&& git stash pop --index`.

Fork rebased 2026-12-24 onto upstream `238b45604` (71 commits absorbed, 15
fork commits replayed and still signed, Cargo.lock-only conflicts). One
port: #7745 moved `rattler_conda_types` to 0.61, whose `FromStr` for
versions is strict and rejects `-`; zig versions are semver, so a
`build.zig.zon` version like `0.1.0-dev.3` failed. The zon reader now
parses with `ParseStrictness::Lenient` like the rust, python, r and ros
backends (`-` reads as `_`), with a test. #7707 (`default_variants` gained
parameters) does not affect the zig crate, which does not override it.
rattler-build 0.82.0 notes: build scripts use the build env's bash when
present (#3007); no backend change needed. `cargo test -p pixi-build-zig`:
60 passed (new: `strip` and `system-package-dir` options, `env` precedence
for the C toolchain variables, lenient versions); clippy and fmt clean. Backup ref:
`backup/feat-pixi-build-zig-pre-rebase-20261224`.

Fork rebased 2026-12-03 onto upstream `389b8dc71` (274 commits absorbed,
13 fork commits replayed, Cargo.lock-only conflicts on 2 picks). Unlike
the October rebases this one is **not** dependency-only: the backend
framework changed under the crate, and three compile errors were ported
in one new (staged, uncommitted) change, mirroring `pixi_build_rust` /
`pixi_build_cmake`:

- #7522 "keep package versions as written": `MetadataProvider::version`
  returns `Option<VersionWithSource>` (zon `version` kept verbatim).
- #7381 "multi-output recipes": `GenerateRecipe` gained an associated
  `type Recipe`; single-output backends set `SingleOutputRecipe`.
- minijinja 3 (via #7652 crate bump): `Template::render` needs
  `minijinja::value::Serde(self)` for a `Serialize` context.
- #7622 forbids `miette::Report` in library crates via `clippy.toml`;
  binaries opt out with a crate-level
  `#![allow(clippy::disallowed_types, clippy::disallowed_macros)]`.

`cargo test -p pixi-build-zig`: 46 passed after the port; 51 after the
parity follow-ups below; clippy and fmt clean.
`macos/link.rs` changed once (#2854, 2026-10-12, keep the code-signing
identifier when re-signing) but the shrink-only `can_deal_with_rpath`
guard is still there: the `LC_RPATH` draft stays valid.

**Signing note**: gpg had no pinentry in this session, so the 13 replayed
commits are **unsigned** (`%G?` = N). Re-sign before pushing:
`git rebase -f upstream/main` with gpg primed (or
`git rebase --exec 'git commit --amend --no-edit -S' upstream/main`). If a
rebase stops on the pinentry, delete `.git/rebase-merge/gpg_sign_opt`
before `--continue`; `-c commit.gpgsign=false` does not override it.
Backup ref: `backup/feat-pixi-build-zig-pre-rebase-20261203`.

Previous rebases: 2026-10-10 onto `98535e085` (core 0.2.17, recipe 0.1.18,
dependency-only); 2026-10-01 onto `6f71156de` (`Platform`→`Subdir`
port); 2026-09-16 onto `f14af9ea8`.

## pixi 0.81.0 → 0.86.0 (2026-09-15 → 2026-12-03)

Build-relevant items only.

- **0.82.0**: `backend.channels` replaces deprecated
  `package.build.channels` (#7076); deterministic source-record ordering
  in the lockfile (#7011); source build caches invalidated on model and
  config changes (#7148); immutable git build artifacts reused (#6887).
- **0.84.0**: lockfile hash fix in rattler, so locks written by older pixi
  may need one `pixi lock`; multi-output recipes from backends (#7381);
  `pixi publish --path` no longer needs `publish = true` (#7355) and
  builds with the workspace `exclude-newer` (#7386).
- **0.85.0**: lockfile format change again (re-lock with old/new pixi);
  `verbosity` backend config for ros/python/rust/cmake (#7573) and
  verbosity forwarded to backends (#7552); "keep package versions as
  written" (#7522); outputs built with the variants of the siblings they
  pin (#7466).
- **0.86.0**: backends quote paths and `extra-args` in generated build
  scripts (#7654, new `pixi_build_backend::shell_quote` with
  `quote_literal` / `quote_arg` minijinja filters); `pixi lock
  --with-constraint` (#7464).
- Unchanged: backend protocol v7, `PIXI_BUILD_BACKEND_OVERRIDE`,
  `--target-platform`, run-exports, `pixi_build_backend` lib 0.1.7.
- In-tree backend versions on `main`: cmake 0.4.9, rust 0.5.9, python
  0.8.9, rattler-build 0.4.9, mojo 0.2.10, ros 0.8.0, r 0.2.2.

Parity follow-ups, done the same day (staged with the port):
- #7654 quoting: `build_script.j2` uses `pixi_build_backend::shell_quote`
  (`--build-file` path via `quote_literal`, every `zig build` arg via
  `quote_arg`); `render()` now returns `Result` (a line break in a cmd.exe
  arg is an error). Generated `-D` flags are now quoted too, which does
  not change artifact hashes (16/16 identical after a cache-cleared run).
- #7573 verbosity: not a config key upstream but derived from the log
  level via `pixi_build_backend::cli::build_tool_verbosity_flag()`. Zig
  mapping: `pixi -vv` → `--summary all`, `pixi -vvv` → `--summary all
  --verbose`; verified end to end with `pixi publish -vv/-vvv`.
- Shared libc++ warning (as of 2026-12-03): only on native macOS builds
  and only when `ZIG_LIBCXX=shared` at run time; it probed
  `libc++.1.dylib`/`libc++.dylib`. Superseded 2026-12-24: the backend
  unsets `ZIG_LIBCXX` and warns only when the user sets it to `shared`
  through `env`; there is no dylib probe any more.

**Testing gotcha**: pixi caches source builds in
`examples/*/.pixi/artifacts-v0` and the key does **not** include the
overridden backend binary, so after a backend change `pixi publish`
returns the old artifact ("artifact cache hit", visible at `-vv`). Clear
those directories before re-running the matrix.

## pixi 0.79.0 → 0.81.0 (2026-09-03 → 2026-09-15)

- **0.79.0**: `__glibc` default 2.39 on linux-riscv64 (#6914; the same
  commit bumped the rattler-build crates to core 0.2.13 / recipe 0.1.14),
  `pixi workspace dependencies`, `pixi install --script`, static MSVC CRT
  restored on Windows builds (#6919).
- **0.80.0**: conda-script only (experimental inline script metadata).
  No build changes.
- **0.81.0**: cross-compile dispatcher fixes by @hunger, all relevant to
  `pixi publish --target-platform`:
  - #6984 `PrefixPlatformMismatchError` for source build prefixes;
  - #6985/#6986 derived environments track their platform explicitly and
    nested ones stay on the **build** platform;
  - #6987 build platform shown for nested derived environments;
  - #6988 docs: a source package under `build-dependencies` is built
    natively for the build platform; under `host-`/`run-dependencies` it
    is built for the target. A package that is both published and a build
    dependency of a sibling is built twice in a cross `pixi publish`.
- Unchanged: backend protocol (v7 since 0.77.0, `conda/outputs` +
  `conda/build_v1`), `PIXI_BUILD_BACKEND_OVERRIDE` /
  `PIXI_BUILD_BACKEND_OVERRIDE_ALL`, `pixi publish`, run-exports,
  lockfile format, `[package]` schema.
- Unreleased on `main` after 0.81.0: PGO release builds only.

## Backends

- `prefix-dev/pixi-build-backends` is **archived** (read-only since
  2026-01-20). PR #412 "feat: introduce zig build-backend" was closed
  unmerged the same day ("we can use this as starting point for another
  attempt"). Branch `feat/pixi-build-zig` there is frozen at `3189d3b1`
  (2025-11-10).
- All backends live in `prefix-dev/pixi/crates/`. **No `pixi_build_zig`
  anywhere** (monorepo, conda-forge, prefix.dev channel). New first-party
  backend since our last look: `pixi_build_r` (0.1.7) — the freshest
  in-tree template for a new backend crate.
- Published versions (conda-forge == prefix.dev/pixi-build-backends):
  cmake 0.4.6, rust 0.5.6, python 0.8.6, rattler-build 0.4.6, mojo 0.2.7,
  ros 0.7.5, r 0.1.7; `pixi_build_backend` lib 0.1.7. Only ros moved in
  the window. #6862 removed the backends channel from pixi; backends
  resolve from conda-forge.
- Open PRs worth watching: #7011 (deterministic source record ordering,
  fixes #7000), #6993 (`pin-compatible` against path deps in lock check),
  #6960 (pixi-build-rust: scope cross-compile C flags), #6887 (reuse
  immutable git build artifacts).

## rattler-build crates 0.2.14/0.1.15 → 0.2.15/0.1.16 (2026-09-14 → 2026-09-30)

Crate-only publishes (#2776 on 09-14, #2821 on 09-30); no CLI release after
0.76.1. Commits in between: Python test-platform independence (#2826),
retry empty/truncated source downloads (#2823), `exclude-newer` policies
for Python builds/tests/debug (#2801), rattler + sigstore dependency bumps
(#2829, #2834), `cc` pinned to 1.4.7 (#2835), docs for `compiler()` values
(#2832). `macos/link.rs` still last touched 2026-08-05: the `LC_RPATH`
draft issue stays valid.

## rattler-build 0.74.0 → 0.76.1 (2026-08-17 → 2026-09-14)

### Mach-O relinker — no change (our draft issue still valid)

`crates/rattler_build_core/src/macos/link.rs` last touched 2026-08-05
(#2718, preserve `@executable_path`-relative rpaths; already in the fork's
0.2.12). The builtin relinker still refuses any rpath addition/removal or
lengthening (`can_deal_with_rpath`) and falls back to `install_name_tool`;
`RATTLER_BUILD_BUILTIN_CODESIGN` is still opt-in. The full `arwen` crate
(which can add load commands) is published (0.0.5) but rattler-build
depends only on `arwen-codesign`. Related stale PRs: #2358
(`@loader_path` support), #2208 (code signing). No issue about
`LC_RPATH` addition exists; `docs/upstream/rattler-build-relinker-rpath-add.md`
remains unfiled and unduplicated.

Only relink-adjacent change: #2787 runs link *checks* even when
relocation is disabled (per-file guard instead of global early return).

### Crate API changes the fork will hit when bumping

- recipe 0.1.15 (#2796): `topological_sort_by_dependencies` gained a 4th
  `include_test_dependencies: bool` parameter.
- recipe 0.1.15 (#2783): `is_skipped` returns `Result<bool, ParseError>`;
  malformed `skip` expressions are hard errors.
- recipe 0.1.15 (#2813): `parse_tests` / `parse_test_item` take
  `ParseConfig`.
- core 0.2.14: `test_vars()` takes `work_dir: &Path`; `SRC_DIR` is the
  test workdir at test time; new `check_overlapping_files` /
  `check_unused_staging_files`.
- Matching upstream pixi `main` (core 0.2.13 / recipe 0.1.14) avoids all
  of the above; going to 0.2.14 / 0.1.15 does not.

### Behaviour changes

- #2784 `files: []` now packages nothing.
- #2810 `CROSSCOMPILING_EMULATOR` forwarded from the shell env and always
  part of the variant/hash when configured.
- #2802/#2804 `use_keys` / `ignore_keys` propagate to outputs and staging;
  `down_prioritize_variant` inheritance preserved.
- #2775 `__glibc` 2.39 default on linux-riscv64 (mirrors pixi #6914).
- No change to `compiler()` / `stdlib()` / `c_compiler` rendering,
  `CONDA_BUILD_SYSROOT`, `target_platform` vs `build_platform`, or
  `--target-platform`. Zero zig awareness in rattler-build. New open
  issues #2792 (`pin_compatible(compiler('c'))`) and #2791 (staging →
  inheriting output `pin_compatible`) are compiler-adjacent.

## Draft upstream issues (`docs/upstream/`) — status

| draft | duplicate upstream? | still reproduces on latest? |
|---|---|---|
| pixi run-exports path off-by-one | none found (searched 2026-12-24) | **no: fixed upstream**, works on 0.87.0 (re-tested 2026-12-24; `examples/greet-zig` uses the run-export again) |
| rattler-build relinker `LC_RPATH` add | none (searched 2026-12-24; #2717 is the closed `@executable_path` one) | yes, guard unchanged (`macos/link.rs` last touched 2026-10-12) |
| zig Mach-O `-rpath` dropped | none on Codeberg | **no: withdrawn 2026-12-24**, zig 0.16.0 and 0.17.1 emit `LC_RPATH` in every variant |

## Action items

1. ~~Rebase the fork onto upstream `main`~~ — done 2026-12-24 onto
   `238b45604` (see above).
2. ~~Re-test the run-exports off-by-one before filing~~ — 2026-12-24:
   fixed upstream (pixi 0.87.0); draft marked, example switched back.
3. ~~If bumping straight to recipe 0.1.15, patch the three signature
   changes above~~ — upstream itself is on recipe 0.1.27 now.
4. ~~Port #7654 shell quoting~~ — done 2026-12-03 (`install_prefix`
   stays double-quoted, it holds `$PREFIX`/`%LIBRARY_PREFIX%`).
5. ~~`verbosity` (#7573)~~ — done 2026-12-03, log-level derived.
6. ~~Restrict the shared-libc++ warning to macOS~~ — done 2026-12-03.
7. ~~`strip` option~~ — done 2026-12-24 (llvm-strip `--strip-debug`,
   `.pdb` deletion on Windows targets).
8. ~~Withdraw the zig Mach-O `-rpath` draft~~ — 2026-12-24, not
   reproducible on zig 0.16.0/0.17.1.
9. ~~Offline URL dependencies~~ — done 2026-12-24, `system-package-dir`.
10. ~~Mac build machines targeting linux/Windows~~ — done 2026-12-31:
    `AR=llvm-ar`/`RANLIB=llvm-ranlib` (with `llvm-tools`), measured on a
    native Intel mac; `examples/ar-zig` and the `build on macOS arm64` CI
    job cover it.
11. File `docs/upstream/zig-feedstock-macos-zig-ar.md` on
    conda-forge/zig-feedstock (user's call). Once a build creates archives
    again, re-measure before switching mac machines back to `zig ar`.
