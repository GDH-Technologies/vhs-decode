"""What vhs-decode does when its output disk is nearly full (fork-only).

Upstream pauses below 10 GB free and waits forever. With nobody at a terminal
that hung a deploy's warm-up decode on air0 (2026-12-31, issue 44). The rule
lives in ``vhsdecode/disk_space.py``: ``--low_disk auto`` pauses at a terminal
and otherwise stops with exit status 75.
"""

import io
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

import vhsdecode
from vhsdecode import disk_space

GIB = 1024**3


class _Stdin:
    def __init__(self, tty):
        self._tty = tty

    def isatty(self):
        return self._tty


class _ClosedStdin:
    def isatty(self):
        raise ValueError("I/O operation on closed file")


def _fake_disk(monkeypatch, frees):
    """Make shutil.disk_usage report each value of ``frees`` in turn.

    The last value repeats. An exception instance is raised instead.
    """
    remaining = list(frees)
    calls = []

    def disk_usage(path):
        calls.append(path)
        value = remaining.pop(0) if len(remaining) > 1 else remaining[0]
        if isinstance(value, Exception):
            raise value
        return types.SimpleNamespace(total=228 * GIB, used=0, free=value)

    monkeypatch.setattr(disk_space.shutil, "disk_usage", disk_usage)
    return calls


def test_the_threshold_and_status_are_the_documented_ones():
    # CLAUDE.md and the toolkit rely on both numbers.
    assert disk_space.LOW_DISK_BYTES == 10 * GIB
    assert disk_space.EXIT_LOW_DISK == 75


@pytest.mark.parametrize(
    "stdin, expected",
    [
        (_Stdin(True), "pause"),
        (_Stdin(False), "exit"),
        (_ClosedStdin(), "exit"),
        (object(), "exit"),  # no isatty at all
    ],
)
def test_auto_pauses_only_at_a_terminal(stdin, expected):
    assert disk_space.resolve_mode("auto", stdin) == expected


def test_auto_with_no_stdin_at_all_exits(monkeypatch):
    # pythonw and some service managers start Python with sys.stdin = None.
    monkeypatch.setattr(disk_space.sys, "stdin", None)
    assert disk_space.resolve_mode("auto") == "exit"


@pytest.mark.parametrize("mode", ["pause", "exit"])
@pytest.mark.parametrize("tty", [True, False])
def test_a_forced_mode_ignores_the_terminal(mode, tty):
    assert disk_space.resolve_mode(mode, _Stdin(tty)) == mode


def test_an_unknown_mode_is_refused():
    with pytest.raises(ValueError):
        disk_space.resolve_mode("wait", _Stdin(True))


@pytest.mark.parametrize("mode", ["pause", "exit"])
def test_enough_space_returns_at_once(monkeypatch, mode):
    calls = _fake_disk(monkeypatch, [10 * GIB])
    out = io.StringIO()

    disk_space.check("/out", mode, out=out, sleep=_no_sleep)

    assert calls == ["/out"]
    assert out.getvalue() == ""


def test_exit_mode_raises_with_the_free_space_and_folder(monkeypatch):
    _fake_disk(monkeypatch, [int(9.57 * GIB)])

    with pytest.raises(disk_space.LowDiskSpace) as excinfo:
        disk_space.check("/out", "exit", sleep=_no_sleep)

    assert excinfo.value.free == int(9.57 * GIB)
    assert excinfo.value.output_dir == "/out"
    message = str(excinfo.value)
    assert "Less than 10GB of free disk space" in message
    assert "9.57 GiB free on /out" in message


def test_pause_mode_waits_and_resumes_when_space_returns(monkeypatch):
    calls = _fake_disk(monkeypatch, [5 * GIB, 5 * GIB, 6 * GIB, 11 * GIB])
    out = io.StringIO()
    sleeps = []

    disk_space.check("/out", "pause", out=out, sleep=sleeps.append)

    # One read up front, then one per second waited.
    assert len(calls) == 4
    assert sleeps == [1, 1, 1]
    # Upstream's two messages, unchanged.
    assert out.getvalue() == (
        "\nLess than 10GB of free disk space is remaining, decoding paused."
        " Decoding will resume once there is more space, or press Ctrl+C to exit.\n"
        "\nDisk space available, resuming decode.\n"
    )


def test_pause_mode_lets_ctrl_c_through(monkeypatch):
    _fake_disk(monkeypatch, [5 * GIB])

    def interrupted(seconds):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        disk_space.check("/out", "pause", out=io.StringIO(), sleep=interrupted)


@pytest.mark.parametrize("mode", ["pause", "exit"])
def test_an_unreadable_disk_is_ignored(monkeypatch, mode):
    # Upstream's `except OSError: pass`: a disk that can't be measured never
    # stops a decode.
    _fake_disk(monkeypatch, [OSError("no such mount")])
    out = io.StringIO()

    disk_space.check("/out", mode, out=out, sleep=_no_sleep)

    assert out.getvalue() == ""


def test_a_disk_that_becomes_unreadable_ends_the_pause(monkeypatch):
    _fake_disk(monkeypatch, [5 * GIB, OSError("unmounted")])
    out = io.StringIO()
    sleeps = []

    disk_space.check("/out", "pause", out=out, sleep=sleeps.append)

    assert sleeps == [1]
    assert "resuming" not in out.getvalue()


def _no_sleep(seconds):
    raise AssertionError("check() slept although it had no reason to wait")


# ---------------------------------------------------------------------------
# The command itself
# ---------------------------------------------------------------------------

# Run vhs-decode's main() in a child with the disk faked at 5 GiB free. A child,
# because importing vhsdecode.main installs pyximport's import hook, which the
# rest of this test run should not inherit.
_DRIVER = (
    "import sys\n"
    "import vhsdecode.disk_space as d\n"
    "d.free_bytes = lambda output_dir: 5 * 1024 ** 3\n"
    "from vhsdecode.main import main\n"
    "main(sys.argv[1:])\n"
)


def _run_with_a_full_disk(tmp_path, *flags):
    source = tmp_path / "capture.flac"
    source.write_bytes(b"not read: the decode stops before it opens its input")
    env = dict(os.environ)
    # The child runs in tmp_path, so name the package's parent explicitly: the
    # source tree when the tests run from a checkout, site-packages otherwise.
    package_parent = str(Path(vhsdecode.__file__).resolve().parent.parent)
    env["PYTHONPATH"] = os.pathsep.join(
        [package_parent] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else [])
    )
    return subprocess.run(
        [sys.executable, "-c", _DRIVER, "--system", "NTSC", "--tf", "VHS", *flags,
         str(source), "out"],
        cwd=tmp_path,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )


def _outputs(tmp_path):
    return sorted(p.name for p in tmp_path.iterdir() if p.name != "capture.flac")


@pytest.mark.parametrize("flags", [(), ("--low_disk", "exit")])
def test_vhs_decode_without_a_terminal_stops_with_status_75(tmp_path, flags):
    result = _run_with_a_full_disk(tmp_path, *flags)

    assert result.returncode == disk_space.EXIT_LOW_DISK, result.stderr
    assert "Less than 10GB of free disk space is remaining (5.00 GiB free on" in result.stderr
    assert "--low_disk pause" in result.stderr
    # It stopped before opening an output, so there is nothing to clean up and
    # an earlier decode's files would still be whole.
    assert _outputs(tmp_path) == []


def test_vhs_decode_refuses_an_unknown_low_disk_mode(tmp_path):
    result = _run_with_a_full_disk(tmp_path, "--low_disk", "wait")

    assert result.returncode == 2
    assert "--low_disk" in result.stderr
