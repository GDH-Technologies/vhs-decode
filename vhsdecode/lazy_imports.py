"""CLI-only lazy imports (Python 3.15+, PEP 810). Fork-only.

The console scripts ``vhs-decode``, ``hifi-decode`` and ``cvbs-decode`` start
through the shims at the bottom of this module. A shim calls :func:`enable`
before importing the real ``main``, so the module-level imports of our own
packages are deferred while the CLI builds its parser. ``--help`` and argument
errors exit inside ``parse_args`` and never pay for scipy, numba and the rest.

Every ``main`` calls :func:`finish` right after ``parse_args``. It switches
Python back to eager imports and resolves every lazy name left in our modules.
That has to happen before any decode code runs, for two reasons:

* numba cannot compile an ``@njit`` function whose global is still an
  unresolved lazy import (type inference fails with "Untyped global name").
* The toolkit parses the ``Took ... FPS post-setup`` line, and its timer starts
  when the decoder is built. Imports resolved later would land inside it.

Library users, the test suite and multiprocessing children never go through a
shim, so they import eagerly as before. On Python < 3.15 every function here is
a no-op apart from the shims calling ``main``.

Set ``VHS_DECODE_EAGER_IMPORTS=1`` to turn this off for a run. Python's own
``PYTHON_LAZY_IMPORTS`` only accepts ``normal`` and ``all``, so it can't.
"""

import os
import sys
import types

# Only imports made *by* these packages are deferred. Third-party packages
# import eagerly as always: numba, for one, registers types at import time and
# breaks under a global PYTHON_LAZY_IMPORTS=all.
_PACKAGES = ("vhsdecode", "lddecode", "cvbsdecode")

_LazyImportType = getattr(types, "LazyImportType", None)

_enabled = False


def _from_our_packages(importer, _name, _fromlist):
    return importer.partition(".")[0] in _PACKAGES


def enable():
    """Defer module-level imports made by our packages. Returns True if enabled.

    Does nothing before Python 3.15, with ``VHS_DECODE_EAGER_IMPORTS`` set, or
    when the interpreter is already in another mode (``PYTHON_LAZY_IMPORTS=all``
    or ``-X lazy_imports=all``) or has a filter installed.
    """
    global _enabled
    if _LazyImportType is None or not hasattr(sys, "set_lazy_imports"):
        return False
    if os.environ.get("VHS_DECODE_EAGER_IMPORTS", "") not in ("", "0"):
        return False
    if sys.get_lazy_imports() != "normal" or sys.get_lazy_imports_filter() is not None:
        return False
    sys.set_lazy_imports_filter(_from_our_packages)
    sys.set_lazy_imports("all")
    _enabled = True
    return True


def _resolve_pass():
    """Resolve every lazy global in our loaded modules; return how many."""
    resolved = 0
    for modname, module in list(sys.modules.items()):
        if modname.partition(".")[0] not in _PACKAGES or module is None:
            continue
        namespace = getattr(module, "__dict__", None)
        if namespace is None:
            continue
        for attr, value in list(namespace.items()):
            if type(value) is _LazyImportType:
                # Attribute access on the module reifies the binding in place.
                getattr(module, attr)
                resolved += 1
    return resolved


def finish():
    """Return to eager imports and resolve everything deferred by :func:`enable`.

    Call it right after ``parse_args``. Resolving a name can load a module whose
    own imports were deferred, so passes repeat until one resolves nothing.
    A no-op unless :func:`enable` turned laziness on.
    """
    global _enabled
    if not _enabled:
        return
    _enabled = False
    sys.set_lazy_imports("normal")
    sys.set_lazy_imports_filter(None)
    while _resolve_pass():
        pass


def vhs_decode():
    enable()
    from vhsdecode.main import main

    return main()


def hifi_decode():
    enable()
    from vhsdecode.hifi.main import main

    return main()


def cvbs_decode():
    enable()
    from cvbsdecode.main import main

    return main()
