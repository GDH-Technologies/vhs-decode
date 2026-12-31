"""What a decode does when its output disk is nearly full. Fork-only.

Upstream pauses a decode while the output folder's disk has under 10 GB free
and waits, one second at a time, for the space to come back. With a person at
the terminal that is a prompt. With nobody there (a deploy's warm-up, a toolkit
job, a smoke test) it is a hang: no output, no error and no exit status.

``--low_disk`` picks the behaviour:

* ``pause``: upstream's wait, unchanged.
* ``exit``: stop with an error and exit status :data:`EXIT_LOW_DISK`.
* ``auto`` (the default): ``pause`` when stdin is a terminal, else ``exit``.

The test is on stdin because the toolkit runs a decode with stdin on
``/dev/null`` and stdout/stderr on a pty: stderr is a terminal there, and nobody
is at it.

This module imports nothing heavy, so its tests need no decoder.
"""

import shutil
import sys
import time

# Upstream's threshold: 500 fields need about 675 MB, and other things may be
# writing to the same disk between two checks.
LOW_DISK_BYTES = 10 * 1024 * 1024 * 1024

# sysexits' EX_TEMPFAIL: a temporary failure, try again later. Every other
# vhs-decode error exits 1, so a caller can tell a full disk from a crash.
EXIT_LOW_DISK = 75

MODES = ("auto", "pause", "exit")

# Upstream's two messages, word for word.
PAUSE_MESSAGE = (
    "\nLess than 10GB of free disk space is remaining, decoding paused."
    " Decoding will resume once there is more space, or press Ctrl+C to exit."
)
RESUME_MESSAGE = "\nDisk space available, resuming decode."


class LowDiskSpace(Exception):
    """The output disk is under the threshold and the decode must not wait."""

    def __init__(self, output_dir, free):
        self.output_dir = output_dir
        self.free = free
        super().__init__(
            f"Less than 10GB of free disk space is remaining"
            f" ({free / 1024 ** 3:.2f} GiB free on {output_dir}),"
            f" and no terminal is attached to wait at: stopping."
        )


def resolve_mode(mode, stdin=None):
    """Turn ``auto`` into ``pause`` or ``exit``; pass the other two through.

    ``stdin`` defaults to ``sys.stdin``. A missing or closed stdin is not a
    terminal.
    """
    if mode not in MODES:
        raise ValueError(f"unknown low-disk mode {mode!r}; expected one of {MODES}")
    if mode != "auto":
        return mode
    if stdin is None:
        stdin = sys.stdin
    try:
        interactive = bool(stdin is not None and stdin.isatty())
    except (AttributeError, ValueError, OSError):
        interactive = False
    return "pause" if interactive else "exit"


def free_bytes(output_dir):
    """Free bytes on ``output_dir``'s disk, or ``None`` when it can't be read."""
    try:
        return shutil.disk_usage(output_dir).free
    except OSError:
        return None


def check(output_dir, mode, out=None, sleep=time.sleep):
    """Return once ``output_dir``'s disk has room for the decode to go on.

    ``mode`` is ``pause`` or ``exit`` (see :func:`resolve_mode`). With room, or
    when the free space can't be read, it returns at once. Under the threshold
    it raises :class:`LowDiskSpace` in ``exit`` mode, and in ``pause`` mode it
    waits as upstream does. A ``KeyboardInterrupt`` during the wait is the
    caller's to handle.
    """
    free = free_bytes(output_dir)
    if free is None or free >= LOW_DISK_BYTES:
        return
    if mode == "exit":
        raise LowDiskSpace(output_dir, free)
    if out is None:
        out = sys.stderr
    print(PAUSE_MESSAGE, file=out)
    while True:
        sleep(1)
        free = free_bytes(output_dir)
        if free is None:
            # Upstream stops checking when the space can no longer be read.
            return
        if free >= LOW_DISK_BYTES:
            print(RESUME_MESSAGE, file=out)
            return
