"""CLI-only lazy imports (``vhsdecode/lazy_imports.py``, fork-only).

The console scripts defer our packages' imports until ``parse_args`` returns,
then ``finish()`` resolves everything. These tests pin both halves: what stays
unloaded while laziness is on, and that nothing lazy survives ``finish()``.
That second half matters because numba cannot compile an ``@njit`` function
whose global is still an unresolved lazy import.

Each case runs in a subprocess: the lazy-import mode is process-global.
"""

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

import vhsdecode

needs_315 = pytest.mark.skipif(
    not hasattr(sys, "set_lazy_imports"), reason="lazy imports need Python 3.15+"
)


def _run(tmp_path, code, **env_overrides):
    """Run ``code`` in a fresh interpreter that imports the same vhsdecode as we do."""
    env = dict(os.environ)
    env.pop("PYTHON_LAZY_IMPORTS", None)
    env["PYTHONPATH"] = str(Path(vhsdecode.__file__).resolve().parents[1])
    env.update(env_overrides)
    proc = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert proc.returncode == 0, f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr[-4000:]}"
    return proc.stdout


def test_decode_modules_do_not_import_matplotlib(tmp_path):
    # Any Python: pyplot is imported only inside the debug-plot functions.
    _run(
        tmp_path,
        """
        import sys
        import vhsdecode.field, vhsdecode.hifi.HiFiDecode
        assert "matplotlib.pyplot" not in sys.modules, "pyplot loaded at import"
        """,
    )


def test_helpers_are_noops_without_lazy_imports(tmp_path):
    out = _run(
        tmp_path,
        """
        import sys
        from vhsdecode import lazy_imports
        enabled = lazy_imports.enable()
        lazy_imports.finish()
        print(enabled, getattr(sys, "get_lazy_imports", lambda: "n/a")())
        """,
    )
    if hasattr(sys, "set_lazy_imports"):
        assert out.split() == ["True", "normal"]
    else:
        assert out.split() == ["False", "n/a"]


@needs_315
def test_enable_defers_our_imports(tmp_path):
    _run(
        tmp_path,
        """
        import sys
        from vhsdecode import lazy_imports
        assert lazy_imports.enable()
        import vhsdecode.main
        for heavy in ("scipy.signal", "matplotlib.pyplot", "vhsdecode.process"):
            assert heavy not in sys.modules, f"{heavy} loaded while lazy"
        """,
    )


@needs_315
def test_finish_resolves_everything_and_numba_compiles(tmp_path):
    _run(
        tmp_path,
        """
        import sys, types
        from vhsdecode import lazy_imports
        assert lazy_imports.enable()
        import vhsdecode.main

        # A module inside our package whose njit function reads a module-level
        # import: the exact shape numba fails on while that import is lazy.
        probe = types.ModuleType("vhsdecode._lazy_probe")
        sys.modules[probe.__name__] = probe
        exec(compile(
            "import math\\n"
            "import numba\\n"
            "@numba.njit\\n"
            "def root(x):\\n"
            "    return math.sqrt(x)\\n",
            "vhsdecode/_lazy_probe.py", "exec"), probe.__dict__)
        assert type(probe.__dict__["math"]) is types.LazyImportType

        lazy_imports.finish()

        assert sys.get_lazy_imports() == "normal"
        assert sys.get_lazy_imports_filter() is None
        left = [
            f"{name}.{attr}"
            for name, mod in list(sys.modules.items())
            if name.partition(".")[0] in ("vhsdecode", "lddecode", "cvbsdecode")
            for attr, value in vars(mod).items()
            if type(value) is types.LazyImportType
        ]
        assert not left, f"still lazy after finish(): {left}"
        assert "scipy.signal" in sys.modules
        assert "matplotlib.pyplot" not in sys.modules
        assert probe.root(4.0) == 2.0
        """,
    )


@needs_315
def test_eager_imports_env_turns_it_off(tmp_path):
    out = _run(
        tmp_path,
        """
        import sys
        from vhsdecode import lazy_imports
        print(lazy_imports.enable(), sys.get_lazy_imports())
        """,
        VHS_DECODE_EAGER_IMPORTS="1",
    )
    assert out.split() == ["False", "normal"]


@needs_315
def test_interpreter_mode_set_by_user_is_left_alone(tmp_path):
    out = _run(
        tmp_path,
        """
        import sys
        from vhsdecode import lazy_imports
        print(lazy_imports.enable(), sys.get_lazy_imports())
        """,
        PYTHON_LAZY_IMPORTS="all",
    )
    assert out.split() == ["False", "all"]
