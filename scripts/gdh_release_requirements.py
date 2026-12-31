#!/usr/bin/env python3
# gdh_release_requirements.py
#
# Write the hash-locked requirements files a GDH release of vhs-decode carries.
#
# A fleet host installs a release without compiling anything
# (digitization-toolkit, scripts/deploy/install_tools.py):
#
#     uv pip install --require-hashes --only-binary :all: \
#         -r requirements-<platform>.txt [-r requirements-<platform>-<extra>.txt ...]
#     uv pip install --no-deps vhs_decode-<version>-cp315-cp315-<platform tag>.whl
#
# So every dependency must have a ready-made wheel for Python 3.15 on that
# platform, pinned with its hashes. This script resolves them with
# `uv pip compile`, once per platform:
#
#   requirements-<platform>.txt           what [project].dependencies needs
#   requirements-<platform>-<extra>.txt   what that extra adds on top of it
#
# An extra is resolved with the base file as a constraint, so no package can
# land on two versions, and only the packages the base file does not already
# pin are written to the extra's file. The files of one platform therefore never
# name a package twice.
#
# A dependency with no wheel for a platform fails the run: that is the point.
# Nothing is fetched or built on a host that this script did not pin.
#
# Usage:
#   scripts/gdh_release_requirements.py --out <dir> [--platform <name> ...]
#
# Needs `uv` on PATH (or --uv). Stdlib only.

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# The one interpreter the fleet runs (DEPLOY_PYTHON in deploy-self-hosted.yml).
PYTHON_VERSION = "3.15"


@dataclass(frozen=True)
class Platform:
    """One platform a release is built for.

    `name` is the toolkit's platform key (install_tools.py, PLATFORMS), and is
    part of every file name.
    """

    name: str
    # uv's --python-platform value.
    uv_platform: str
    extras: tuple[str, ...]
    env: dict[str, str] = field(default_factory=dict)


PLATFORMS: dict[str, Platform] = {
    platform.name: platform
    for platform in (
        Platform(
            name="linux-x86_64",
            # The fleet's Linux hosts are Fedora 45 (glibc 2.44). 2.39 is the
            # newest level that also covers the runner images, and it is new
            # enough for the current PyQt6 wheels (2.28 resolves an old PyQt6).
            uv_platform="x86_64-manylinux_2_39",
            extras=("intel", "hifi_gui_qt6", "gnuradio"),
        ),
        Platform(
            name="macos-arm64",
            uv_platform="aarch64-apple-darwin",
            # No `intel`: intel-cmplr-lib-rt and icc_rt publish no macOS wheel.
            extras=("hifi_gui_qt6", "gnuradio"),
            # numpy, scipy and av publish their arm64 wheels for macOS 14 and
            # later; uv's default target is older and finds none.
            env={"MACOSX_DEPLOYMENT_TARGET": "14.0"},
        ),
    )
}

# `name==version` at the start of a line opens a requirement; its hashes and
# `# via` comments follow on indented lines.
_PIN_RE = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)==(?P<version>[^\s\\;]+)")


class RequirementsError(RuntimeError):
    """A resolution or consistency failure with a message fit for stderr."""


def base_file_name(platform: str) -> str:
    return f"requirements-{platform}.txt"


def extra_file_name(platform: str, extra: str) -> str:
    return f"requirements-{platform}-{extra}.txt"


def normalize(name: str) -> str:
    """PEP 503 name normalisation."""
    return re.sub(r"[-_.]+", "-", name).lower()


def parse_blocks(text: str) -> dict[str, tuple[str, str]]:
    """Split uv's output into `{normalised name: (version, block text)}`.

    A block is one requirement with its `--hash` lines and annotations. Order is
    kept. Anything that is not a pin (an option line, a bare comment) is an
    error: every line of a release file must belong to a hash-locked pin.
    """
    blocks: dict[str, tuple[str, str]] = {}
    current: str | None = None
    lines: list[str] = []
    version = ""

    def close() -> None:
        if current is not None:
            blocks[current] = (version, "\n".join(lines) + "\n")

    for line in text.splitlines():
        if not line.strip():
            continue
        if line[0] in " \t":
            if current is None:
                raise RequirementsError(f"continuation line before any requirement: {line!r}")
            lines.append(line)
            continue
        match = _PIN_RE.match(line)
        if not match:
            raise RequirementsError(f"not a pinned requirement: {line!r}")
        close()
        current = normalize(match.group("name"))
        if current in blocks:
            raise RequirementsError(f"{current} is pinned twice")
        version = match.group("version")
        lines = [line]
    close()

    for name, (_, block) in blocks.items():
        if "--hash=sha256:" not in block:
            raise RequirementsError(f"{name} has no sha256 hash")
    return blocks


def added_by_extra(
    base: dict[str, tuple[str, str]], full: dict[str, tuple[str, str]], extra: str
) -> dict[str, tuple[str, str]]:
    """The blocks of `full` (base plus one extra) that `base` does not pin.

    The base file is a constraint for the extra's resolution, so a package in
    both must sit on the same version; anything else means the two files could
    not be installed together.
    """
    added: dict[str, tuple[str, str]] = {}
    for name, (version, block) in full.items():
        if name not in base:
            added[name] = (version, block)
        elif base[name][0] != version:
            raise RequirementsError(
                f"the extra {extra!r} moves {name} from {base[name][0]} to {version}"
            )
    if not added:
        raise RequirementsError(
            f"the extra {extra!r} adds no package; it needs no requirements file"
        )
    return added


def render(header: list[str], blocks: dict[str, tuple[str, str]]) -> str:
    return "".join(f"# {line}\n" if line else "#\n" for line in header) + "".join(
        block for _, block in blocks.values()
    )


def uv_version(uv: str) -> str:
    result = subprocess.run([uv, "--version"], capture_output=True, text=True, check=True)
    return result.stdout.strip()


def compile_requirements(
    uv: str, platform: Platform, out_dir: Path, extra: str | None = None
) -> str:
    """Run `uv pip compile` for the base set, or for the base set plus `extra`."""
    command = [
        uv, "pip", "compile", "pyproject.toml",
        "--python-version", PYTHON_VERSION,
        "--python-platform", platform.uv_platform,
        # Wheels only: a host never builds a dependency.
        "--only-binary", ":all:",
        "--generate-hashes",
        "--no-header",
        "--quiet",
    ]
    if extra is not None:
        command += ["--extra", extra, "--constraint", str(out_dir / base_file_name(platform.name))]
    result = subprocess.run(
        command,
        # From the repo root, so the annotations read `# via vhs-decode
        # (pyproject.toml)` on every machine.
        cwd=REPO_ROOT,
        env={**os.environ, **platform.env},
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        what = f"the extra {extra!r}" if extra else "the base dependencies"
        raise RequirementsError(
            f"{platform.name}: uv could not resolve {what} from wheels alone:\n"
            f"{result.stderr.strip()}"
        )
    # `# via -c <path>` names the constraint file by its full path; keep the
    # file name and drop the runner's folder.
    return result.stdout.replace(str(out_dir) + os.sep, "")


def write_platform(uv: str, platform: Platform, out_dir: Path, label: str) -> list[Path]:
    """Write one platform's files into `out_dir`; returns them, base file first."""
    tool = uv_version(uv)
    what = f"vhs-decode {label}" if label else "vhs-decode"
    install = (
        "uv pip install --require-hashes --only-binary :all: "
        f"-r {base_file_name(platform.name)}"
    )

    base = parse_blocks(compile_requirements(uv, platform, out_dir))
    base_path = out_dir / base_file_name(platform.name)
    base_path.write_text(
        render(
            [
                f"{what}: dependencies for {platform.name}, Python {PYTHON_VERSION}.",
                f"Written by scripts/gdh_release_requirements.py with {tool}. Do not edit.",
                "",
                f"Install: {install}",
                "then the wheel itself with --no-deps.",
            ],
            base,
        ),
        encoding="utf-8",
    )
    written = [base_path]

    for extra in platform.extras:
        full = parse_blocks(compile_requirements(uv, platform, out_dir, extra))
        added = added_by_extra(base, full, extra)
        path = out_dir / extra_file_name(platform.name, extra)
        path.write_text(
            render(
                [
                    f"{what}: what the extra `{extra}` adds for {platform.name}, "
                    f"Python {PYTHON_VERSION}.",
                    f"Written by scripts/gdh_release_requirements.py with {tool}. Do not edit.",
                    "",
                    f"Install with the base file: {install} -r {path.name}",
                ],
                added,
            ),
            encoding="utf-8",
        )
        written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Write the hash-locked requirements files of a GDH vhs-decode release."
    )
    parser.add_argument("--out", type=Path, required=True, help="folder to write into")
    parser.add_argument(
        "--platform",
        action="append",
        choices=sorted(PLATFORMS),
        help="a platform to write (default: every platform); repeat",
    )
    parser.add_argument("--label", default="", help="version to name in each file's header")
    parser.add_argument("--uv", default="uv", help="the uv program (default: uv on PATH)")
    args = parser.parse_args(argv)

    uv = shutil.which(args.uv)
    if uv is None:
        print(f"gdh_release_requirements: {args.uv} is not on PATH", file=sys.stderr)
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    out_dir = args.out.resolve()
    try:
        for name in args.platform or sorted(PLATFORMS):
            for path in write_platform(uv, PLATFORMS[name], out_dir, args.label):
                pins = len(parse_blocks(_strip_header(path.read_text(encoding="utf-8"))))
                print(f"{path.name}: {pins} package{'s' if pins != 1 else ''}")
    except RequirementsError as exc:
        print(f"gdh_release_requirements: {exc}", file=sys.stderr)
        return 1
    return 0


def _strip_header(text: str) -> str:
    """Drop the leading comment lines this script writes."""
    lines = text.splitlines()
    while lines and lines[0].startswith("#"):
        lines.pop(0)
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
