---
name: update-and-rebase
description: Rebase the pixi-build-zig fork (../pixi, branch feat/pixi-build-zig) onto upstream prefix-dev/pixi main, absorb dependency bumps (rattler-build crates, pixi, conda-forge zig), re-verify the full example matrix, refresh the tracking docs, push and watch CI. Use for "rebase the fork", "update dependencies", "check for upstream updates", or a periodic refresh of the zig/pixi/rattler-build status docs.
---

# Update and rebase pixi-build-zig

Two repos are involved. This testbed (`$PIXI_PROJECT_ROOT`) drives builds;
the backend source is the sibling checkout `../pixi` (fork
`luciorq/pixi`, branch `feat/pixi-build-zig`, crate `crates/pixi_build_zig`,
remote `upstream` = `prefix-dev/pixi`).

Never commit or push on the user's behalf: stage, report, and suggest a
commit message. The only exception is the rebase itself, which rewrites the
fork branch locally; the user pushes with `--force-with-lease`.

## Phase 0 — research upstream state (parallel, read-only)

Run these as independent subagents or in parallel, then reconcile:

1. **conda-forge zig**: `pixi search zig -c conda-forge`, `pixi search
   zig_linux-64 -c conda-forge`, `pixi search zig-compiler -c conda-forge`
   for the live build number; `gh pr list --repo conda-forge/zig-feedstock
   --state all --limit 15` and `gh api repos/conda-forge/zig-feedstock/
   commits?since=<last review date>` for feedstock activity; note anything
   touching `recipe/scripts/activate.*`, `zig-cc-unix.c`, variant keys, the
   Windows triple (`x86_64-windows-msvc`), or cross-target lanes.
2. **Upstream Zig**: **Codeberg only, never GitHub** (see
   `docs/zig-upstream-is-on-codeberg.md`). Versions:
   `curl -s https://ziglang.org/download/index.json | jq 'keys'`. Tags,
   milestones, issues: `https://codeberg.org/api/v1/repos/ziglang/zig/...`.
3. **pixi**: `gh release list --repo prefix-dev/pixi --limit 5`; `gh release
   view <tag> --repo prefix-dev/pixi` for build-related items
   (`pixi publish`, `--target-platform`, run-exports, backend protocol
   `PIXI_BUILD_API_VERSION_*` in `crates/pixi_build_types/src/lib.rs`).
4. **rattler-build**: `gh release list --repo prefix-dev/rattler-build
   --limit 5`; crates.io versions of `rattler_build_core` and
   `rattler_build_recipe`; whether `crates/rattler_build_core/src/macos/
   link.rs` still has the shrink-only `can_deal_with_rpath` guard (our draft
   issue in `docs/upstream/` stays valid while it does).
5. **Draft upstream issues**: search for duplicates before the user files
   them: pixi (`gh search issues --repo prefix-dev/pixi "run-exports path"`),
   rattler-build (`"LC_RPATH"`, `"install_name_tool"`), zig
   (`https://codeberg.org/api/v1/repos/ziglang/zig/issues?state=all&q=LC_RPATH&type=issues`).

Record the findings in `docs/pixi-rattler-build-status.md` (version table
+ release deltas) and, for zig-feedstock changes, as a dated "Update" section
in `docs/conda-forge-zig-compiler.md`.

## Phase 1 — rebase the fork

```sh
cd ../pixi
git status --short                      # must be clean
# insta leaves `*.pending-snap` files after a failed snapshot run; untracked,
# so a clean status still shows them as `??`. They BLOCK rebase picks
# ("untracked working tree files would be overwritten"). Remove first:
find crates/pixi_build_zig -name '*.pending-snap' -delete
git fetch upstream main
git branch -f backup/feat-pixi-build-zig-pre-rebase-$(date +%Y%m%d) HEAD
git log --format='%h %s' upstream/main..HEAD      # the fork commits (15 as of 2026-12-24, plus whatever the user committed since)
git merge-tree --write-tree --name-only HEAD upstream/main | head   # preview conflicts
GIT_EDITOR=true git rebase upstream/main
```

Expected conflict: **only `Cargo.lock`** (binary-ish merge). Resolve each
occurrence by taking upstream's lock and letting cargo re-add the zig crate:

```sh
git checkout --ours Cargo.lock          # during a rebase, --ours == upstream/main
cargo metadata --format-version 1 >/dev/null   # NOT --offline: it fails on new upstream deps
git add Cargo.lock
GIT_EDITOR=true git rebase --continue
```

Repeat until `Successfully rebased`. Uncommitted fork work: `git stash
push` before the rebase and `git stash pop --index` after it (keeps the
staged state). A compile error or a failing test after the rebase (not a
conflict) usually means a framework API change. 2026-12-24: #7745
(`rattler_conda_types` 0.61) made version `FromStr` strict, so semver
prerelease versions from `build.zig.zon` (`0.1.0-dev.3`) failed until the
reader switched to `VersionWithSource::from_str(raw,
ParseStrictness::Lenient)`; no compile error, only a test catches it.
2026-12-03 examples:
`MetadataProvider::version` → `VersionWithSource` (#7522), `GenerateRecipe`
needs `type Recipe = SingleOutputRecipe` (#7381), minijinja 3 renders
`minijinja::value::Serde(self)`, and the crate-level
`#![allow(clippy::disallowed_types, clippy::disallowed_macros)]` (#7622).
Also diff `crates/pixi_build_{rust,cmake}/src/build_script.*` across the
rebase for template conventions to mirror (e.g. #7654 shell quoting). Older:
a rattler type rename: 2026-10-01 `Platform` became
`Subdir` (`Subdir::current()` is `Option`, upstream uses
`.unwrap_or(Subdir::NoArch)`); mirror `crates/pixi_build_rust` on
upstream. Any conflict outside `Cargo.lock` means
upstream changed the backend framework (`crates/pixi_build_backend`,
`rattler_build_recipe` API); stop and resolve by hand, mirroring what
`crates/pixi_build_rust` or `crates/pixi_build_cmake` do on upstream.

Post-rebase invariants to check and report:

```sh
git diff upstream/main -- Cargo.toml            # must be empty
git diff upstream/main --stat -- Cargo.lock     # only additions
git diff upstream/main -- Cargo.lock | grep -E '^[-+]name = '   # only "pixi-build-zig"
grep -A1 -E '^name = "(rattler_build_core|rattler_build_recipe|rattler_conda_types)"$' Cargo.lock | grep -E '^(name|version)' | paste - -
git log -3 --format='%h %G? %s'                 # G/U = still signed; N = user must re-sign
```

`commit.gpgsign` is on and the rebase normally re-signs; if `%G?` prints
`N`, tell the user to re-run `git rebase -f upstream/main` with gpg primed.

**If the gpg agent's cache has expired** (this session cannot answer
pinentry), `git rebase --continue` hangs on `pinentry-curses` and every
retry prints `fatal: failed to write commit object`. Recovery:
1. kill the stuck processes **by PID** (`pgrep -a -x pinentry-curses`,
   `pgrep -a -x gpg`, `pgrep -a -x git`) — never `pkill -f 'git rebase'`,
   the pattern matches your own shell's command line and kills it;
2. `rm .git/rebase-merge/gpg_sign_opt` — the rebase caches `-S` there, and
   `git -c commit.gpgsign=false rebase --continue` does NOT override it;
3. continue; the result is unsigned (`N`) — say so, and give the user the
   re-sign command above. Prefer checking `echo x | timeout 10 gpg --batch
   --pinentry-mode error --clearsign >/dev/null` BEFORE starting a rebase.
Also stash uncommitted fork edits first (`git stash`), or the rebase
refuses to start.

## Phase 2 — bump crates beyond upstream (only if asked)

Upstream pixi usually trails crates.io by one rattler-build release. Staying
on upstream's pins is the default and needs no code changes. If the user
wants the latest `rattler_build_recipe`/`rattler_build_core`, known
breaking signatures to patch in `crates/pixi_build_zig/src/main.rs` (check
`docs/pixi-rattler-build-status.md` for the current list):
`topological_sort_by_dependencies` extra `include_test_dependencies` arg,
`is_skipped` returning `Result`, `parse_tests(node, ParseConfig)`,
`test_vars(.., work_dir)`.

## Phase 3 — build, test, full matrix

Run **sequentially, in the foreground** where possible: this machine's
harness kills background tasks under memory pressure, and pixi installs are
memory-hungry. Foreground commands may take up to 10 minutes each.

```sh
cd ../pixi && cargo build -p pixi-build-zig && cargo test -p pixi-build-zig   # 60 tests (2026-12-24)
cd "$PIXI_PROJECT_ROOT"
SCRATCH=/data/gamma/luciorq/workspaces/temp/zig-pixi-build-backend-scratch   # on gamma: heavy work off the root disk
mv dist "$SCRATCH/dist-prev-$(date +%Y%m%d)" 2>/dev/null; mkdir -p dist   # keep old hashes to compare
# pixi's source-build cache does NOT key on the overridden backend binary:
# without this, a backend change is silently not exercised ("artifact cache
# hit" at -vv). Gitignored build cache, safe to drop.
rm -rf examples/*/.pixi/artifacts-v0
# The build work dirs (examples/*/.pixi/bld, ~5.6 GB per 5-platform example)
# live on gamma's root disk, which runs near full (2026-12-24: 72 KB free
# mid-matrix, "No space left on device"). Check df first and drop the bld
# dirs between groups; they are rebuildable state, CI drops them too.
df -h /
pixi run cross-hello-all        # 5 platforms
pixi run cross-zlib-all         # 5 platforms
rm -rf examples/*/.pixi/bld
pixi run build-zon-dep && pixi run cross-zon-dep-win64
pixi run build-greet   && pixi run cross-greet-win64
pixi run build-ar      && pixi run cross-ar-win64
rm -rf examples/*/.pixi/bld examples/*/*/.pixi/bld
ls dist | wc -l                 # expect 18 (19 after demo-options)
bash scripts/verify-artifacts.sh | tee "$SCRATCH/verify.out"
```

Check the run requirements and the macOS floor (since 2026-12-24): every
linux package depends on `__glibc >=2.28`, every osx package on
`__osx >=13.0`, Windows packages on neither, and the macOS binaries are
stamped `minos 13.0` (`llvm-objdump --macho --private-headers`, LC_BUILD_VERSION).

Apply the same greps CI uses on `verify.out` (from
`.github/workflows/matrix.yml`, step "Verify artifact layouts"): the eight
`Library/...` Windows paths, `ELF 64-bit LSB executable, ARM aarch64`,
`Mach-O 64-bit arm64`, `Mach-O 64-bit x86_64`, `PE32+ executable`. Then
the two checks CI runs after it, both must exit 0:

```sh
pixi exec --spec python=3.12 --spec zstandard -- python -I scripts/check-platform-floors.py dist
pixi exec --spec python=3.12 --spec zstandard -- python -I scripts/check-macho-signature.py --dist dist
```

The first fails a binary needing a newer glibc/macOS than its package's
`__glibc`/`__osx`; the second recomputes every arm64 code signature (zlib-zig
is built with `strip = true`, and llvm-strip must re-sign). Strip check:
zlib-zig's linux binary is ~0.47 MB stripped vs ~3.7 MB unstripped, and the
win-64 package carries no `.pdb`.

Then the demos, one at a time, each grepping its expected line:

| task | expected |
|---|---|
| `pixi run demo-zlib` | `zlib .* on x86_64-linux` |
| `pixi run demo-zon-dep` | `greetings from a zon dependency on x86_64-linux` |
| `pixi run demo-greet` | `hello from libgreet on x86_64-linux` |
| `pixi run demo-ar` | `add(2, 3) = 5 on x86_64-linux` |

Then the upstream-zig comparison (fetches the sha-verified official
tarball into `.cache/upstream-zig/`, builds the linux-64 examples with it,
diffs `NEEDED`/size against `dist/`):

```sh
pixi run -q bash scripts/compare-upstream-zig.sh
```

Since conda-forge zig 0.17.1 build 1 the expected difference is **none**
(the feedstock dropped its `--no-as-needed` patch, which used to add
`only-conda={libdl libm libresolv librt libutil}`). Anything `only-upstream`,
reappearing extra glibc entries, or libc++/libstdc++/libunwind appearing
only on the conda side, is a regression to investigate against
`docs/conda-forge-zig-compiler.md` ("Feedstock patches"). When the zig
feedstock ships a new build, re-run this before trusting the matrix.

**New-zig readiness** (when ziglang.org lists a newer stable than the
examples' pin, or before bumping the pin): rerun the comparison against
that version — it downloads and sha-verifies the official tarball and
reports any example that no longer compiles:

```sh
UPSTREAM_ZIG_VERSION=<new version> pixi run -q bash scripts/compare-upstream-zig.sh
```

Fix examples so they compile on BOTH the conda-forge version and the new
one (conda-forge lags upstream by weeks).

`UPSTREAM_ZIG_VERSION=master` takes the latest nightly (cached under its
resolved version). To run the BACKEND against a pre-release, copy the
tracked files to `$SCRATCH` (never the root disk: a copy with its pixi
envs is ~20 GB), symlink `$SCRATCH/w/pixi -> ~/projects/pixi`, and in the
copy set every example's `zig = ">=0.N.0.dev0,<0.(N+1)"` and
`channels = ["conda-forge/label/zig_dev", "conda-forge"]` (the feedstock's
`dev` branch publishes nightlies there), delete the example lockfiles, then
run the matrix tasks, `verify-artifacts.sh <copy>/dist` and `demo-options`.
pixi envs are not relocatable: if a copy is moved, delete its `.pixi/envs`.
The examples cover `.path` zon deps only; to exercise a URL dep, build a
throwaway package with `zig fetch --save=<n> file://<tarball>` and check
that its source tree stays free of `zig-pkg/` after `pixi publish`.

**Bumping the zig pin** (when conda-forge `main` carries the new version):
change `zig = "0.N.*"` in all seven example manifests (hello, zlib,
zon-dep, libgreet, greet-cli, ar, options-zig — the last one is mirrored in the backend
doc's "Full example", keep them identical), the `UPSTREAM_ZIG_VERSION`
default in `scripts/compare-upstream-zig.sh`, and the 0.N references in
`../pixi/docs/build/backends/pixi-build-zig.md` and the crate's test
fixtures. Then **re-lock every example** — `pixi publish` solves the build
env from the pin but never updates the workspace `pixi.lock`, which would
otherwise keep naming the old zig:

```sh
for m in examples/hello-zig examples/zlib-zig examples/zon-dep-zig examples/greet-zig examples/ar-zig examples/options-zig; do
  PIXI_BUILD_BACKEND_OVERRIDE=pixi-build-zig=$PWD/../pixi/target/debug/pixi-build-zig pixi lock --manifest-path $m/pixi.toml
done
```

Artifact filenames/hashes do NOT change on a zig bump (build deps are not
part of rattler-build's hash); check the built binary's own version string
instead (`hello-zig` prints it). Also re-diff the feedstock patch list
between the two lines (the 0.16→0.17 set was identical, 35 patches). Known 0.17 traps: `a ** n` array
multiplication removed; a missing `--search-prefix` directory fails on
every version (the backend's script does `mkdir -p`, ad-hoc `zig build`
calls must too); the first `zig build` against an empty global cache
compiles the build system (~100 s), so point `ZIG_GLOBAL_CACHE_DIR` at a
reusable directory when timing things.

Not reproducible on this linux-64 machine: execution on linux aarch64,
macOS arm64, macOS x86_64 and Windows; CI runs each natively. The local
substitute is structural: `scripts/check-platform-floors.py`,
`scripts/check-macho-signature.py --dist dist`, and `llvm-objdump --macho
--private-headers` for `LC_RPATH`/`LC_LOAD_DYLIB` (zlib-zig on macOS must
show `@rpath/libz.1.dylib` and `LC_RPATH @loader_path/../lib`). To run a
package the way users get it, index `dist/` as a channel
(`scripts/make-local-channel.py dist <dir>`, then `pixi exec --spec
rattler-index -- rattler-index fs <dir>`) and `pixi exec -c <dir> -c
conda-forge --spec <pkg> -- <cmd>`.

Build hashes in `dist/` should match the previous run unless the zig build
or backend recipe changed; a hash change is worth explaining in the report.

Confirm `git status --short` shows no example `pixi.lock` drift; if a new
pixi rewrote the lockfiles, stage them and say so.

## Phase 4 — docs consistency

Update and stage (do not commit):

- `docs/pixi-rattler-build-status.md`: fork column of the version table,
  "Fork rebased <date> onto <sha>" line, action-item checkboxes.
- `docs/conda-forge-zig-compiler.md`: dated update section if the feedstock
  moved; keep earlier claims but annotate them ("as of build N").
- `README.md` "Verified so far": a re-verification paragraph with date,
  upstream sha, crate versions, zig build; fix any "Known gaps" bullet the
  work made stale.
- Memory: append a `RE-REBASED <date>` line to the `pixi-build-zig-location`
  memory note (upstream sha, crate versions, backup ref, test count).

Check that the backend doc's "Full example" is still byte-identical to the
drift-test manifest (both must change together; any new config option goes
into both, with a non-default value and an assertion in
`scripts/check-options-example.sh`):

```sh
diff <(awk '/^### Full example/{f=1} f&&/^```toml/{c=1;next} f&&c&&/^```/{exit} f&&c' \
        ../pixi/docs/build/backends/pixi-build-zig.md) examples/options-zig/pixi.toml \
  && echo "doc snippet == examples/options-zig/pixi.toml"
pixi run demo-options     # every option's effect asserted, linux-64 native
```

Grep both repos for stale claims the findings invalidate, e.g.
`grep -rn -iE 'github\.com/ziglang|global-cache-dir' README.md docs ../pixi/crates/pixi_build_zig ../pixi/docs/build/backends/pixi-build-zig.md`.

## Phase 5 — hand-off and CI

Report: rebase summary (commits absorbed/replayed, conflicts), version
before/after table, test/matrix/verify/demo results, docs touched, and:

1. `cd ../pixi && git push --force-with-lease` (user).
2. Commit the testbed (user); suggest a message.

After the user pushes, watch the testbed run in the **foreground**
(background watchers get killed):

```sh
gh run list --repo luciorq/zig-pixi-build-backend --limit 3
timeout 590 gh run watch <run-id> --repo luciorq/zig-pixi-build-backend --exit-status --interval 30
gh run view <run-id> --repo luciorq/zig-pixi-build-backend --json status,conclusion,jobs \
  --jq '"\(.status) \(.conclusion)", (.jobs[] | "\(.conclusion // .status)\t\(.name)")'
```

Expect seven green jobs: `build matrix (linux-64)`, `compare against
upstream zig (linux-64)`, `build on macOS arm64`, `execute on macOS arm64`,
`execute on Windows x64`, `execute on linux aarch64`, `execute on macOS
x86_64`. `build on macOS arm64` is the only coverage of a mac build
machine (native builds, and `AR=llvm-ar` for linux/Windows targets); a
conda-forge zig whose macOS `zig ar` can create archives again
(`docs/upstream/zig-feedstock-macos-zig-ar.md`) could go back to `zig ar`
there, re-measure before changing `archiver_for`. Runners are pinned
(ubuntu-26.04, ubuntu-26.04-arm, macos-26, macos-26-intel, windows-2025;
actionlint's label list does not know the 26.04 ones yet, run it with
`-ignore 'label "ubuntu-26.04(-arm)?" is unknown'`) and so is pixi
(`setup-pixi` `pixi-version`); bump them together with the build machines.

**Runner change gate**: the new runner must build the same packages as the
old one. Raw `.conda` bytes never match across builds (build time in
`info/index.json`, tar mtimes, zip dates); `scripts/diff-conda-artifacts.py`
ignores exactly those and compares everything else. Binaries also embed the
path of pixi's work directory `.pixi/bld/<pkg>/<key>/`, whose key hashes the
pixi version and the solved build/host packages (the Mach-O UUID, code
signature and PE GUID follow it), so both builds need the same pinned pixi
and must run back to back (same conda-forge solve). Dispatch the old and the
new runner from the same commit, then compare:

```sh
gh workflow run matrix.yml --repo luciorq/zig-pixi-build-backend --ref <branch> -f build-runner=<old label>
gh workflow run matrix.yml --repo luciorq/zig-pixi-build-backend --ref <branch> -f build-runner=<new label>
D=/data/gamma/luciorq/workspaces/temp/zig-pixi-build-backend-scratch
gh run download <old-run> --repo luciorq/zig-pixi-build-backend -n conda-packages -D $D/ci-old
gh run download <new-run> --repo luciorq/zig-pixi-build-backend -n conda-packages -D $D/ci-new
pixi exec --spec python=3.12 --spec zstandard -- python -I scripts/diff-conda-artifacts.py $D/ci-old $D/ci-new
```

Linux packages and pure-zig Windows packages must come out `same`. Two
groups differ on every run, runner or not (the script's docstring has the
details): all macOS binaries (debug-map object mtimes, then UUID and code
signature) and Windows binaries built from C sources (the PDB, or with
`strip` the binary's PDB GUID, records random temp object names; the build
time no longer does since the backend pins `SOURCE_DATE_EPOCH`). A DIFF
outside those groups fails the gate. First gate 2026-12-15: runs
49604568734 (ubuntu-24.04) vs 49604582292 (ubuntu-26.04), 10/17 `same`,
the other 7 exactly those groups. A pixi bump changes the work-dir key and
so every binary by design; a local build never matches CI (different
path). A lockfile change makes the first run
~2 min slower (cold rust-cache). If a run fails with **empty logs**, the
runner ran out of disk: read the check-run annotations
(`gh api repos/luciorq/zig-pixi-build-backend/check-runs/<job-id>/annotations`).
Record the green run id in the memory note.
