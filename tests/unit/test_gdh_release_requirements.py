"""scripts/gdh_release_requirements.py: the release's requirements files.

A fleet host installs a release with `uv pip install --require-hashes
--only-binary :all:` from one base file and one file per extra, so every line
of every file must be a hash-locked pin, and a platform's files must agree with
each other. These tests cover the splitting that guarantees it; the resolution
itself is uv's and runs in the hosted checks (.github/workflows/gdh-checks.yml).
"""
import importlib.util
import tomllib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load():
    """Load the script by path, as tests load gdh_version.py (it is not packaged)."""
    path = REPO_ROOT / "scripts" / "gdh_release_requirements.py"
    spec = importlib.util.spec_from_file_location("gdh_release_requirements", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


reqs = _load()

BASE = """\
numpy==2.5.5 \\
    --hash=sha256:aaaa \\
    --hash=sha256:bbbb
    # via
    #   vhs-decode (pyproject.toml)
    #   scipy
scipy==1.18.1 \\
    --hash=sha256:cccc
    # via vhs-decode (pyproject.toml)
"""

WITH_EXTRA = BASE + """\
PyQt6_sip==13.13.2 \\
    --hash=sha256:dddd
    # via pyqt6
pyqt6==6.12.2 \\
    --hash=sha256:eeee
    # via vhs-decode (pyproject.toml)
"""


def test_parse_blocks_keeps_each_pin_with_its_hashes_and_notes():
    blocks = reqs.parse_blocks(BASE)

    assert list(blocks) == ["numpy", "scipy"]
    version, block = blocks["numpy"]
    assert version == "2.5.5"
    assert block.count("--hash=sha256:") == 2
    assert "#   scipy" in block
    # Joined back together, the blocks are the file uv wrote.
    assert "".join(block for _, block in blocks.values()) == BASE


def test_parse_blocks_normalises_names():
    assert list(reqs.parse_blocks(WITH_EXTRA)) == ["numpy", "scipy", "pyqt6-sip", "pyqt6"]


@pytest.mark.parametrize(
    "text, message",
    [
        # --require-hashes refuses a pin without one; fail when writing, not on a host.
        ("numpy==2.5.5\n    # via scipy\n", "no sha256 hash"),
        # An unpinned line, an option line or a URL has no place in a release file.
        ("numpy>=2\n", "not a pinned requirement"),
        ("--index-url https://example.invalid/simple\n", "not a pinned requirement"),
        ("    --hash=sha256:aaaa\n", "before any requirement"),
        (BASE + BASE, "pinned twice"),
    ],
)
def test_parse_blocks_refuses_what_a_host_could_not_install(text, message):
    with pytest.raises(reqs.RequirementsError, match=message):
        reqs.parse_blocks(text)


def test_extra_file_holds_only_what_the_extra_adds():
    base = reqs.parse_blocks(BASE)
    added = reqs.added_by_extra(base, reqs.parse_blocks(WITH_EXTRA), "hifi_gui_qt6")

    assert list(added) == ["pyqt6-sip", "pyqt6"]
    assert not set(added) & set(base)


def test_extra_that_moves_a_base_pin_is_refused():
    # The base file is a constraint for the extra, so this cannot happen unless
    # the constraint was dropped. Installed together, the two files would clash.
    moved = WITH_EXTRA.replace("numpy==2.5.5", "numpy==2.4.0")

    with pytest.raises(reqs.RequirementsError, match="moves numpy from 2.5.5 to 2.4.0"):
        reqs.added_by_extra(reqs.parse_blocks(BASE), reqs.parse_blocks(moved), "hifi_gui_qt6")


def test_extra_that_adds_nothing_is_refused():
    # cuda13 on Python 3.15 is the live case: its markers leave it empty. An
    # empty file would look like a locked extra and install nothing.
    with pytest.raises(reqs.RequirementsError, match="adds no package"):
        reqs.added_by_extra(reqs.parse_blocks(BASE), reqs.parse_blocks(BASE), "cuda13")


def test_render_writes_a_comment_header_then_the_pins():
    text = reqs.render(["first line", "", "last line"], reqs.parse_blocks(BASE))

    assert text.startswith("# first line\n#\n# last line\nnumpy==2.5.5")
    assert reqs.parse_blocks(reqs._strip_header(text)) == reqs.parse_blocks(BASE)


def test_platforms_match_the_toolkit_and_pyproject():
    # The toolkit's install_tools.py knows exactly these platform keys, and its
    # pin finds each file by these names.
    assert set(reqs.PLATFORMS) == {"linux-x86_64", "macos-arm64"}
    assert reqs.base_file_name("macos-arm64") == "requirements-macos-arm64.txt"
    assert (
        reqs.extra_file_name("linux-x86_64", "hifi_gui_qt6")
        == "requirements-linux-x86_64-hifi_gui_qt6.txt"
    )

    with (REPO_ROOT / "pyproject.toml").open("rb") as handle:
        declared = tomllib.load(handle)["project"]["optional-dependencies"]
    for platform in reqs.PLATFORMS.values():
        assert set(platform.extras) <= set(declared), platform.name

    # The Intel runtime publishes no macOS wheel; a file for it could never resolve.
    assert "intel" not in reqs.PLATFORMS["macos-arm64"].extras
    assert "intel" in reqs.PLATFORMS["linux-x86_64"].extras
