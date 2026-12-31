# Hosted checks and releases on the GDH fork

Fork-local notes for `GDH-Technologies/vhs-decode`. None of this exists upstream.

Two workflows run on GitHub's own runners and build vhs-decode **once**, as a release the
fleet installs through the toolkit's pin (`GDH-Technologies/digitization-toolkit`,
`config/tools.toml`). They are the first half of issue #40. The second half deletes
`deploy-self-hosted.yml` and `gdh-version-bump.yml`; until then the self-hosted workflow
still runs beside these and still deploys with pipx on every merge to `main`
(`GDH_SELFHOSTED_CI.md`).

| File | Runs on | What it does |
|---|---|---|
| `workflows/gdh-checks.yml` | every pull request to `main`; called by the release | builds both wheels and the requirements files, installs them as a host would, runs the unit tests and two decodes |
| `workflows/gdh-release.yml` | a pushed tag `v<upstream>-gdh-<major>.<minor>`; a manual run from `main` (rehearsal) | calls the checks, attests the files, publishes them through a draft |
| `workflows/actions.lock` | | pins every action those two files use to one commit |
| `gdh-ci-requirements.in`, `.txt` | | hash-locked build tools: cibuildwheel, uv, actionlint |
| `../scripts/gdh_release_requirements.py` | | writes the release's requirements files |

**Never name a self-hosted runner in either workflow.** This repo is public. GitHub's
runners cost nothing here, and a pull request from a fork gets a read-only token and no
secrets, so these files need no same-repo guard.

## What a release holds

Ten files. `<version>` is the tag's version in wheel form (`v0.4.0-gdh-1.0` →
`0.4.0+gdh.1.0`).

| Platform | Role in the toolkit's pin | File | Glob for the pin |
|---|---|---|---|
| `linux-x86_64` | `wheel` | `vhs_decode-<version>-cp315-cp315-manylinux_…_x86_64.whl` | `vhs_decode-*-cp315-cp315-manylinux*_x86_64.whl` |
| `linux-x86_64` | `requirements` | `requirements-linux-x86_64.txt` | the name |
| `linux-x86_64` | `requirements:intel` | `requirements-linux-x86_64-intel.txt` | the name |
| `linux-x86_64` | `requirements:hifi_gui_qt6` | `requirements-linux-x86_64-hifi_gui_qt6.txt` | the name |
| `linux-x86_64` | `requirements:gnuradio` | `requirements-linux-x86_64-gnuradio.txt` | the name |
| `macos-arm64` | `wheel` | `vhs_decode-<version>-cp315-cp315-macosx_27_0_arm64.whl` | `vhs_decode-*-cp315-cp315-macosx_*_arm64.whl` |
| `macos-arm64` | `requirements` | `requirements-macos-arm64.txt` | the name |
| `macos-arm64` | `requirements:hifi_gui_qt6` | `requirements-macos-arm64-hifi_gui_qt6.txt` | the name |
| `macos-arm64` | `requirements:gnuradio` | `requirements-macos-arm64-gnuradio.txt` | the name |
| | | `SHA256SUMS` | |

A host installs with the commands of `_install_wheel` in the toolkit's
`scripts/deploy/install_tools.py`, into a fresh environment on its system Python 3.15:

```bash
uv pip install --require-hashes --only-binary :all: -r requirements-<platform>.txt -r requirements-<platform>-<extra>.txt
```

```bash
uv pip install --no-deps vhs_decode-<version>-cp315-cp315-<platform tag>.whl
```

So **nothing is compiled on a host**, and every dependency must have a ready-made Python
3.15 wheel on that platform. The requirements job fails when one does not.

- **The wheel is CPython 3.15 only**, the fleet's one interpreter (`DEPLOY_PYTHON`).
- **An extra's file holds only what the extra adds.** It is resolved with the base file as
  a constraint, so the files of one platform never pin a package twice.
- **The macOS wheel needs macOS 27 or newer** (`MACOS_TARGET` in `gdh-checks.yml`, the
  `27_0` in its name), which is what `air0` runs. The macOS jobs therefore run on
  `xcode-27`, GitHub's macOS 27 image (27.0.1 on 2026-12-30), not on `macos-latest`, which
  is macOS 26 and cannot install that wheel. Keep the target at or below both that image's
  macOS and `air0`'s: `27.0`, not `27.3`. When GitHub adds a `macos-27` label, use it.
- **No `intel` file for macOS:** `intel-cmplr-lib-rt` and `icc_rt` publish no macOS wheel.
- **No `cuda13` file:** its markers leave it empty on Python 3.15 (`pyproject.toml`), and the
  helper refuses to write an empty file. When CuPy publishes cp315 wheels, add `cuda13` to
  `PLATFORMS` in the helper and to the two lists in the workflows.
- **`hifi_gnuradio` has no file of its own.** It is the same one package as `gnuradio`
  (pyzmq); a host that had `hifi_gnuradio` under pipx gets `gnuradio`.
- **The requirements are resolved at each release**, not committed: a release picks the
  newest versions that have wheels, and the install job tests exactly that set before
  anything is published. The Linux files target glibc 2.39 (Fedora 45 is newer; 2.28 resolves
  an old PyQt6). The macOS files target macOS 14, the oldest that numpy, scipy and av have wheels for;
  resolving for macOS 27 gives byte-identical files (checked 2026-12-30), so the wheel's
  higher floor changes nothing here.
- **`vhs-decode --version` prints the tag without its `v`** (`vhs-decode 0.4.0-gdh-1.0`),
  which is the pin's `version`. The install job checks it. On a machine with no `ffmpeg`
  on `PATH`, the first run of any program first downloads static-ffmpeg into the
  environment and prints three lines about it on stdout, so the version is the **last**
  line, not the only one (seen on GitHub's macOS runner; the hosts have an ffmpeg).

## The checks (`gdh-checks.yml`)

1. **lint**: actionlint over our two workflow files and `gh actions-lock --verify`.
   Upstream's workflow files are not linted: they are disabled here and kept byte-identical.
2. **wheels**: cibuildwheel, one job per platform, built **from the checkout** and never
   from the sdist (`MANIFEST.in` prunes `scripts/`, and `setup.py` loads
   `scripts/gdh_version.py`). Then it checks the wheel's version against
   `scripts/gdh_version.py show --pep440`, and on macOS that its name carries
   `MACOS_TARGET` and that `vhsd_rust`'s string table offset divides by 8 (see `CLAUDE.md`,
   "macOS 27's dyld rejects a stripped `vhsd_rust`").
3. **requirements**: `scripts/gdh_release_requirements.py`, both platforms from one Linux
   job (uv resolves for a platform it is not running on).
4. **install**: Linux in a `fedora:45` container on Fedora's own Python and uv, macOS on
   the arm64 runner. A fresh environment from the requirements files and the wheel, then
   `uv pip check`, the nine console scripts, `vhs-decode --version`, the Cython and Rust
   extensions, one `vhs_ntsc` decode and one PAL HiFi decode (the self-hosted deploy's
   smoke test), and `tests/run_unit.sh`.

Things that are easy to break:

- **The org allows only GitHub's own actions** (`allowed_actions: selected`, no patterns).
  `pypa/cibuildwheel` and `astral-sh/setup-uv` would be refused, so both tools are
  installed with `pip --require-hashes` from `gdh-ci-requirements.txt`. To change a tool,
  edit the `.in` file and run the command in its header.
- **cibuildwheel's settings are `CIBW_*` env vars in the workflow**, not
  `[tool.cibuildwheel]` in `pyproject.toml`, so that file stays upstream's. They come from
  upstream's `push_pypi.yml`. One of them overrides that file: upstream's
  `[tool.cibuildwheel.macos.environment]` sets `MACOSX_DEPLOYMENT_TARGET = "10.12"`, and
  `CIBW_ENVIRONMENT_MACOS` on the build step replaces that whole table. If upstream adds a
  second variable to it, repeat that variable in the workflow.
- **`git config --global --add safe.directory /project`** in `CIBW_BEFORE_ALL_LINUX` is
  for `scripts/gdh_version.py`. The Linux build runs in a container on a copy of the
  checkout that another user owns; git refuses such a repository, and the script's own
  `git describe` would then fail and stamp `gdh.0.0`. The version check after the build
  catches it.
- **The version is resolved before the build.** cibuildwheel leaves `wheelhouse/` behind,
  and `gdh_version.py show` counts an untracked file as a dirty tree.
- **After adding or changing a `uses:` line**, run
  `gh actions-lock .github/workflows/gdh-checks.yml .github/workflows/gdh-release.yml` and
  commit the workflow and `actions.lock` together (`gh extension install
  github/gh-actions-lock` once). Always name the two files: with no argument the tool
  scans and fixes every workflow, upstream's included. It notes that it cannot check the
  install job's container image, which is named by tag on purpose.
- **The install job mirrors the toolkit.** If `_install_wheel` changes there, change the
  "Install the way the toolkit does" step here.

## A release (`gdh-release.yml`)

**This repo's releases are immutable** (Settings → Releases; `gh api
repos/GDH-Technologies/vhs-decode/immutable-releases`). Once published, the files and the
tag cannot change, and **a tag name can never be used again**, not even after the release
is deleted. So everything that can fail happens while the release is a draft:

1. `build`: `gdh-checks.yml`, called as it is. A release is built by the steps a pull
   request was checked with.
2. `release`, in the `release` environment (only `main` and tags `v*-gdh-*` may use it):
   checks that exactly the nine files are there and that the wheels carry the tag's
   version, writes `SHA256SUMS`, attests all ten files, creates a **draft** release,
   compares the draft's file names with the built ones (a wheel's name holds a `+`), runs
   `gh attestation verify --deny-self-hosted-runners` on each file, **publishes**, then runs
   `gh release verify` and `gh release verify-asset`.

The attest step is in `gdh-release.yml` and must stay there. An attestation made inside a
called workflow is signed as that workflow, and the toolkit's plain
`gh attestation verify <file> -R GDH-Technologies/vhs-decode` would then fail without
`--signer-workflow`.

### Cutting one

1. **Rehearse.** A manual run from `main` goes down the same path with a draft named
   `rehearsal-<run id>`, deletes it at the end and publishes nothing. A draft makes no tag.

   ```bash
   gh workflow run gdh-release.yml -R GDH-Technologies/vhs-decode --ref main
   ```

2. **Tag `main`** from a clean checkout of it. The push starts the release.

   ```bash
   python3 scripts/gdh_version.py bump --level auto --push --remote origin
   ```

   Check `git remote -v` first: the remote must be the GDH fork. The **GDH version bump**
   workflow cannot be used for this: it pushes the tag with the built-in token, and GitHub
   starts no workflow from such a push.

3. **Pin it in the toolkit** (`scripts/deploy/bump_tool.py` there, `docs/runbooks/tool-pins.md`).

If the run fails before "Publish", fix the cause and run it again: the next run replaces
the draft. A fix that needs a new commit needs a new tag, because the tag is where the
workflow file is read from. Delete the unpublished tag (`git push origin :refs/tags/<tag>`)
only while no release was published for it.

### Checking a release by hand

```bash
gh release verify v0.4.0-gdh-1.0 -R GDH-Technologies/vhs-decode
```

```bash
gh release verify-asset v0.4.0-gdh-1.0 <file> -R GDH-Technologies/vhs-decode
```

```bash
gh attestation verify <file> -R GDH-Technologies/vhs-decode --deny-self-hosted-runners
```

## Not covered

- The macOS install and decodes run on GitHub's arm64 runner, not on `air0`.
- The Linux wheel is built with the manylinux image's GCC; the pipx installs on the hosts
  were built with Fedora's clang.
- The Qt programs are installed but never opened. `--use-gpu` falls back to the CPU on 3.15.
- numba's cache is cold after an install. Warming it is the toolkit deploy's job.
- **uv writes no `.pyc` files at install**, where pip (and so pipx) does. The first start
  of each program compiles its imports (wm, 2026-12-30: `vhs-decode --help` 2.4 s, then
  0.9 s), and where `PYTHONDONTWRITEBYTECODE` is set every start pays it. The installer can
  pass `--compile-bytecode`. With bytecode cached, the release wheel decoded `vhs_ntsc` as
  fast as wm's pipx build (10.3 s against 10.0 to 10.3 s), with byte-identical output.
- The checks are not required on `main`, and Dependabot does not update `actions.lock` or
  `gdh-ci-requirements.txt`.
