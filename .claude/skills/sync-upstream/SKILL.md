---
name: sync-upstream
description: vhs-decode's repo profile for the generic sync-fork procedure. Merges oyvindln/vhs-decode (a release tag, or oyvindln's vhs_decode branch) into the GDH fork on a dated chore branch. Supplies this repo's remotes, preflight flags, invariants, build and test commands, and how the fork's gdh version is derived and checked.
when_to_use: Use when asked to sync, merge, pull or update vhs-decode from upstream, or when `git log origin/main..upstream/vhs_decode` (wm and lws remote names) is non-empty.
allowed-tools:
  - Bash(git fetch *)
  - Bash(git log *)
  - Bash(git diff *)
  - Bash(git merge *)
  - Bash(git branch -m *)
  - Bash(git status *)
  - Bash(git show *)
  - Bash(git ls-remote *)
  - Bash(gdh-sync-preflight *)
  - mcp__plugin_gdh-github_github__create_pull_request
---

# vhs-decode: syncing with oyvindln/vhs-decode

The procedure is the generic **sync-fork** skill (`/gdh-skills:sync-fork`, from gdh-claude).
Load it and follow it. This file is the repo profile it asks for. It is tracked (with
`.claude/gdh.toml`; the rest of `.claude/` is local), so update it in the sync PR.

## Profile

| Field | vhs-decode |
| --- | --- |
| Remotes | Identify by URL, never by name: names can differ per host. On wm (renamed 2026-11-26) and lws: `origin` = GDH-Technologies/vhs-decode (the fork, the only push target); `upstream` = oyvindln/vhs-decode (the sync source). wm also has `happycube` = happycube/ld-decode (oyvindln merges it into `vhs_decode` himself; never a direct sync source; never push). wf1 and air0 may still carry an extra `fork` remote = GDH |
| Base | `origin/main` (the fork's GitHub default branch is `main`; `origin/vhs_decode` is a stale mirror, ignore it) |
| Default target | oyvindln's newest plain release tag (`git ls-remote --tags upstream`). He tags rarely, so the usual target is `upstream/vhs_decode`, or a nightly when Reece names one (see Nightlies). `v0.5`/`v0.6`/`v0.7` are ancient ld-decode tags that sort above `v0.4.0`: read the preflight's "release at merge-base" line, never a version sort |
| Worktree | `EnterWorktree` name `merge-upstream-YYYY-MM-DD`: Claude Code's native worktree, under `.claude/worktrees/merge-upstream-YYYY-MM-DD` on branch `worktree-merge-upstream-YYYY-MM-DD`, based on `origin/main`. Rename the branch first: `git branch -m chore/merge-upstream-YYYY-MM-DD`. Then run `git submodule update --init --depth 1 tests/data` inside it (~300 MB; without it six unit tests fail with FileNotFoundError). Check `git status --short --branch` and `git merge-base --is-ancestor origin/main HEAD` |
| Upstream-owned | The 15 inherited `.github/workflows/*.yml` (byte-identical to upstream, disabled by repo setting, see `.github/GDH_SELFHOSTED_CI.md`), `flake.nix`, `cmake_modules/*`, `ld-*` root scripts, `lddecode/ac3rf.py`, `lddecode/start_finder.py`, `lddecode/compress.py`, `lddecode/cut.py`, `lddecode/lds.py`, `tests/test_*.py` |
| Fork-only | `.claude/*`, `CLAUDE.md`, `UPSTREAM_SUBMISSION.md`, `.github/GDH_SELFHOSTED_CI.md`, `.github/workflows/deploy-self-hosted.yml`, `.github/workflows/gdh-version-bump.yml`, `scripts/gdh_version.py`, `lddecode/tbc_db.py`, `lddecode/decoder_events.py`, `lddecode/picture_metrics.py`, `vhsdecode/gpu_backend.py`, `vhsdecode/lazy_imports.py`, `scripts/benchmark_gpu_phase1.py`, `docs/user-guide/gpu-decoding.md`, and the fork's `tests/unit/test_{decoder_events,field_numbering,flac_frame_count,gpu_backend,input_format,lazy_imports,picture_metrics,setup_compiler_selection,sosfiltfilt_fallback,tbc_db_*,version_flag}.py`. A conflict in one of these is a leak |
| Agent files | Constraints live in the tracked root `CLAUDE.md` (not `.claude/CLAUDE.md`). Mirror new upstream always/never rules there, in the sync PR |
| PR | `/gdh-github:open-pr` (GitHub MCP `create_pull_request`, ready when finished), repo `GDH-Technologies/vhs-decode`, base `main`; the `gdh-github@gdh` plugin's hook appends the provenance footer. No kind labels exist and past PRs carry none; the title is `Upstream sync: <summary>`. Label each follow-on commit fork-only or upstream-bound in its message and in the PR body |

Preflight (wm and lws remote names):

```bash
gdh-sync-preflight --base origin/main --target <ref> --upstream upstream \
  --watch '.github/*' --watch 'pyproject.toml' --watch 'setup.py' --watch 'MANIFEST.in' --watch '*.md' --watch 'docs/*' \
  --watch 'tests/*' --watch 'AGENTS.md' \
  --invariant 'pyproject.toml' --invariant 'setup.py' --invariant 'lddecode/utils.py' \
  --invariant 'lddecode/core.py' --invariant 'lddecode/__init__.py' --invariant 'lddecode/main.py' \
  --invariant 'vhsdecode/*.py' --invariant 'vhsdecode/hifi/*' --invariant 'cvbsdecode/*' \
  --fork-only '.claude/*' --fork-only 'CLAUDE.md' --fork-only 'UPSTREAM_SUBMISSION.md' \
  --fork-only '.github/GDH_SELFHOSTED_CI.md' --fork-only '.github/workflows/deploy-self-hosted.yml' \
  --fork-only '.github/workflows/gdh-version-bump.yml' --fork-only 'scripts/gdh_version.py' \
  --fork-only 'lddecode/tbc_db.py' --fork-only 'lddecode/decoder_events.py' \
  --fork-only 'lddecode/picture_metrics.py' --fork-only 'vhsdecode/gpu_backend.py' \
  --fork-only 'vhsdecode/lazy_imports.py' --fork-only 'vhsdecode/disk_space.py' \
  --fork-only 'scripts/benchmark_gpu_phase1.py'
```

Fetch with `git fetch --no-tags upstream`. The fork carries upstream's 53 tags already (pushed
2026-08-31 so CI can version); never push new upstream tags to it without Reece asking.

## Nightlies

Upstream publishes pre-releases tagged `nightly-YYYY-MM-DD`. Each one is a commit on
`vhs_decode`, so merging one is a branch sync pinned to that commit.

- Take the commit from upstream and merge the SHA, not the name:
  `git ls-remote --tags upstream nightly-YYYY-MM-DD`. The fork has its own nightly tags
  (`2026-09-04`, `-06` and `-08`, on GDH commits), and upstream deletes and recreates a
  nightly that builds twice in one day.
- Compare the SHA with `git ls-remote --heads upstream vhs_decode`. If the branch is past it,
  ask Reece which to take.
- The release notes only cover the change since the previous nightly. Take the commit list from
  the preflight.
- The version doesn't move: `scripts/gdh_version.py` and `pyproject.toml` both skip `nightly-*`.
  Never push a nightly tag to the fork.
- Name the nightly and its SHA in the merge message and the PR, and say it is a pre-release.

## Invariants: where the fork's side wins, or both sides are kept

- **The `.tbc.db` DDL lives in `lddecode/tbc_db.py`.** The fork moved the inline
  `CREATE TABLE` block out of `LDdecode.build_sqlite_metadata` into `tbc_db.SCHEMA_SQL`.
  An upstream edit to the inline block conflicts against the fork's deletion: keep the
  deletion and port the change into `SCHEMA_SQL`, **and** into `migrate_schema` so
  `--resume` onto an older `.tbc.db` still works. A nullable column addition goes in
  without a `user_version` bump (upstream's own practice, and tbc-tools'). This is also a
  silent clash: upstream's INSERTs name the new columns, so skipping the port breaks every
  ld-decode run at its first field. `vhsdecode/dbwriter.py` has its own INSERT.
- **`tau = np.pi * 2` in `lddecode/utils.py`** (commit 9b5f071e). Required for the numba
  unwrap to compile. See `CLAUDE.md`.
- **`static_ffmpeg.add_paths(weak=True)`.** Weak mode only downloads static-ffmpeg when no
  ffmpeg is on PATH. Non-weak prepends static-ffmpeg's build ahead of the host's
  (wm: `/usr/local/bin/ffmpeg`) for every decode, FLAC RF reads included. Upstream's own
  code has carried `weak=True` since its `ffmpeg_static_weak` landed (synced 2026-11-11),
  behind `_find_bundled_ffmpeg()`, so the fork has no line of its own here any more. Watch
  each sync for upstream dropping `weak`: it would merge silently.
- **Qt app identity** (`vhsdecode/qt_identity.py`, fork commit 1ebdea7c, upstream-bound).
  `apply_app_identity(app, installed_identity=..., display_name=...)`: a bundle gets
  `vhs-decode`, a pip/pipx install gets the per-tool `io.github.vhs-decode.*` id that wm's
  desktop entries use. A new upstream GUI entry point that calls `apply_app_identity(app)`
  bare merges silently and gets `vhs-decode`; grep for it each sync.
- **s8 reader returns int16 × 256** (upstream's contract, Reece's call 2026-11-11). Pinned by
  `tests/unit/test_input_format.py` and upstream's `tests/test_s8_loader.py`.
- **The sinc LUT builder in `lddecode/utils.py`** (`build_kaiser_lut` + ThreadPoolExecutor,
  fork commit 40360dc4, Python 3.14 import safety). Upstream keeps it commented out and loads
  `sinc_lut.npz` in `core.py`; keep both.
- **Headerless input formats.** `SAMPLE_FORMATS`, `load_unpacked_data_s8`, `--input_format`
  and the `np.frombuffer` readers (fork PR #18). Upstream fixed the same `fromstring` lines
  identically; take either.
- **Metadata writers.** `FieldInfo.seed`, the `JSONDumper` None guard, decoder events,
  picture metrics, `rfSourceSampleRateHz`, the `+gdh.` version parsing in `build_json`,
  and `fields_written_offset` in the `Took ... FPS post-setup` line.
- **`seqNo` is stamped in `writeout()` on a per-write copy** (`fi = fi.copy();
  fi["seqNo"] = len(self.fieldinfo) + 1`, all three decoders, fork commit 6b804ee2).
  Upstream still numbers in `buildmetadata()` and appends the same dict, so its
  duplicate-field filler repeats a number (the Recital shape) and its `--write_db` path
  would hit an IntegrityError. Keep the copy+stamp through every `writeout` conflict; it is
  pinned by `tests/unit/test_field_numbering.py`. `isDuplicateField` stays where upstream
  puts it (on the tripping field, with the fault bit); see `CLAUDE.md`. PR #20.
- **Toolkit log contracts** (`CLAUDE.md`): the `File Frame` lines and the
  `Took ... FPS post-setup` line keep their format; `--recheck_phase` stays deleted.
- **CLI lazy imports** (`vhsdecode/lazy_imports.py`, fork-only, 2026-12-02). `pyproject.toml`
  points `vhs-decode`, `hifi-decode` and `cvbs-decode` at its shims, not at each `main`. Each
  `main` calls `lazy_imports.finish()` right after `parse_args`. Keep both on a conflict. An
  upstream edit that moves `parse_args`, or adds a new parse site, merges silently: put the
  `finish()` call after it, or numba fails to compile on a still-lazy global. A new
  module-level `import matplotlib.pyplot` on a decode path merges silently too; move it into
  the plotting code. Pinned by `tests/unit/test_lazy_imports.py`.
- **The low-disk check in `vhsdecode/main.py`** (`vhsdecode/disk_space.py`, fork-only,
  2026-12-31, issue #44). Upstream's inline block in the decode loop (`Less than 10GB of
  free disk space is remaining, decoding paused`, a `while True: time.sleep(1)`) is replaced
  by `check_disk_space(started=True)`, and the same check runs once before any output is
  opened. Keep the fork's calls on a conflict, and port an upstream change to the threshold,
  the cadence or the two messages into `disk_space.py`. Upstream's loop waits forever, which
  hangs any decode with nobody at a terminal. `import time` in `main.py` is now unused and
  is left as upstream has it. Pinned by `tests/unit/test_low_disk.py`.
- **`pyproject.toml` / `setup.py`.** The `cuda11/12/13` extras, `setuptools_scm>=10,<11`
  with the nested gdh tables, and the `setup.py` `-flto` clang probe.
- **New upstream workflow files.** The inherited ones are disabled by repo setting, not
  by edit. A new upstream workflow file arrives enabled: after the merge, disable it with
  `gh workflow disable` unless it is `workflow_call`-only (then it cannot fire on its own).

## Verification (quote every number)

From the worktree root, with a scratch venv (`<venv>` in the git-ignored `python-build/`; `/tmp` is RAM on wm):

```bash
git submodule update --init --depth 1 tests/data
python3.15 -m venv <venv> && <venv>/bin/python -m pip install "<worktree>[test]"   # regular install: builds vhsd_rust
cd /tmp && <venv>/bin/python -c "import vhsdecode.rust_utils as r; print(r._HAS_VHSD_RUST)"   # True
cd /tmp && PATH=<venv>/bin:$PATH GITHUB_WORKSPACE=<worktree> <worktree>/tests/run_unit.sh   # what CI runs
cd /tmp && <venv>/bin/python -m pytest <worktree>/tests/test_*.py -q   # upstream's tests; CI does not run them
<venv>/bin/vhs-decode --version
```

Run the import checks from `/tmp`: inside the repo, cwd is on `sys.path` and a stale
`vhsd_rust*.so` at the repo root masks the build.

End to end: decode the same short window of a real capture with the pre-merge build
(the installed `~/.local/bin/vhs-decode`, or a venv built from the base SHA) and with
the new venv, same arguments, and compare `.tbc`, `_chroma.tbc`, `.tbc.json` and
`.tbc.db`. Default sample: `/mnt/cx_storage/Kim_Brown/VHS-C/VHS-C_03_Recital/00_CAPTURE/Recital_video_rf.flac`
(the `.u8` was compressed to FLAC; NTSC, 40 MSps cxadc). The decode log does not record its
argv, so mirror the toolkit's `build_vhs_decode_command`:
`--tape_speed=SP --ntsc --write_db --threads 4 --start 3000 --length 200` (2026-11-11 window).
An upstream DSP change can move the output; quantify it rather than expecting
bit-identity. Run each build twice first: a difference that also shows up between two
runs of one build is noise, not the merge. For chroma, measure the time shift on the
Hilbert envelope; a 4fsc carrier repeats every 4 samples, so a raw cross-correlation lag
is ambiguous.

When a check fails, run it against the pre-merge tree first.

## Version

`v<upstream>-gdh-<major>.<minor>`, carried in a git tag only; see
`.github/GDH_SELFHOSTED_CI.md`. `<upstream>` comes from `git describe`. A sync with no new
upstream release leaves it alone: `0.4.0-gdh-0.0+<n>.g<sha>` before the first gdh tag.
A sync that brings a new upstream release resets the counters to `gdh-1.0` once
`gdh-version-bump.yml` is run (dispatch, dry run by default).

After the PR merges, `deploy-self-hosted.yml` installs it on the fleet. Check:
- `python3 scripts/gdh_version.py show` on the merged `main`;
- `vhs-decode --version` on wm, wf1, lws (they queue if offline) and air0 (`/opt/homebrew/bin` pipx, user `dodge`);
- the deploy run's `_HAS_VHSD_RUST` step.

## History

Rows dated before 2026-11-26 use wm's old remote names: `origin` = oyvindln, `fork` = GDH.

| Sync | Conflicts |
| --- | --- |
| 2026-12-28, `nightly-2026-12-08` `15e480ac`, 8 commits (merge `61f347ac`) | None. Silent clashes: `MANIFEST.in` lost `prune vhs_scripts` (took upstream's; the fork's GPU benchmark moved to `scripts/`), and the JSON `system` gained values the `.tbc.db` CHECK rejects (`db_system_value`, pinned by `tests/unit/test_tbc_db_metadata.py`). Tests: unit 241 passed / 11 skipped; upstream `tests/test_*.py` 103 passed; Recital 200 frames bit-identical |
| 2026-11-11, `origin/vhs_decode` `f01cf4e3`, 77 commits (merge `d2a51fda`, PR #23) | `lddecode/utils.py` (ffmpeg block: took upstream's, now weak itself; s8 reader: took upstream's int16 x 256, Reece's call; dead duplicate `.s8` branch removed), `pyproject.toml` (setuptools>=77 + the fork's scm pin), `vhsdecode/process.py` (`_db_chroma` ported to `chroma_block_filter`/`FVideoBurstF`), `vhsdecode/hifi/main.py` (UI-task cleanup, then the zero-peak guard), `vhsdecode/decode_launcher.py` (Qt identity: upstream's call, then follow-on 1ebdea7c for per-app ids, Reece's call), `README.md`. Silent: upstream's `apply_app_identity` also hit the hifi GUI; producer- and consumer-side JSONDumper None guards (both kept). Tests: unit 229 passed / 11 skipped; upstream `tests/test_*.py` 103 passed; Recital 200 frames: metadata identical, luma identical except one field where the AGC step lands a frame earlier, chroma shifted about 157 ns (upstream's NTSC group-delay fix) |
| 2026-09-15, `origin/vhs_decode` `f75bbfe9`, 32 commits (merge `acefef62`, PR #19) | `lddecode/core.py`: imports (`ac3_pipe` → `ac3rf`), `create_db_schema` (upstream's `ac3_symbols` vs the fork's move to `SCHEMA_SQL`), `writeout` (seqNo copy vs `ac3Symbols`); `lddecode/utils.py` (the s8 reader next to the identical `frombuffer` fix). Silent clashes: `ac3_symbols` INSERT (ported to `SCHEMA_SQL` + `migrate_schema`), static_ffmpeg non-weak (restored `weak=True`). Tests: unit 165 passed / 12 skipped; upstream `tests/test_*.py` 96 passed; Recital 200 frames bit-identical |
| 2026-09-03, `b6cafaea` (PR #13, via `upstream-decode-resume`) | by hand, before this skill existed |
| 2026-07 and earlier (`228bd435`, `65948a3f`, `6764c076`, `a719cf72`, `1453c950`) | GitHub "Sync fork" merges straight onto `main`, before this skill existed |

## Never

- Never rebase `main`, never merge locally into `main`, never push `--force`.
- Never push to oyvindln/vhs-decode or happycube/ld-decode.
- Never take the fork's side of an upstream-owned file.
- Never edit an inherited workflow file to disable it; use the repo setting.
