"""Each test module imports its OWN bare-named siblings (`preflight`, `script`, `policy`, …).

Action tests do ``sys.path.insert(0, here); import preflight``. Collected one dir at a time that
works; collected together (``brain_test.py`` runs ``actions/`` in one session) the second
``import preflight`` returns the first action's cached module and the test exercises the wrong code
(pro-backup 2026-10-21: 28 false failures). Two seams, both touching only names that clash with a
``*.py`` next to the test file (or next to its ``tests/`` parent) and were loaded from another file
under the rootdir (never stdlib/site-packages, never shared helpers without a clash):

* before a test module is imported, its own dir goes on ``sys.path`` (what pytest's default ``prepend``
  import mode does, and ``importlib`` mode does not), so a bare ``import day_rows`` of a helper
  beside the test resolves (``conftest`` stays unsupported); foreign cached modules are evicted;
* before each of its tests runs, the objects its module-level import bound go back into
  ``sys.modules`` and its own dirs move to the front of ``sys.path``, so an ``import preflight``
  inside a test or fixture gets the right module too.

Registered by ``brain_test.py`` via ``-p lib.sibling_modules``.
"""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path
from types import ModuleType

import pytest

_OWN = pytest.StashKey[dict[Path, dict[str, ModuleType]]]()


# Resolved per path, once per session: these run before every test (a 2000-test brain paid ~5 s for
# re-globbing the same dirs and re-resolving the same sys.path entries).
def _resolve(path: str) -> Path:
    return _resolve_abs(path) if Path(path).is_absolute() else Path(path).resolve()  # relative: cwd moves


@lru_cache(maxsize=None)
def _resolve_abs(path: str) -> Path:
    return Path(path).resolve()


@lru_cache(maxsize=None)
def _homes(test_file: Path) -> tuple[Path, ...]:
    """The test's own dirs, nearest first: its dir, plus the action dir above a `tests/` dir."""
    here = test_file.resolve().parent
    return (here, here.parent) if here.name == "tests" else (here,)


@lru_cache(maxsize=None)
def _siblings(test_file: Path) -> dict[str, frozenset[Path]]:
    """stem -> the test's own files with that name (a stem may exist both in `tests/` and above it)."""
    out: dict[str, set[Path]] = {}
    for home in _homes(test_file):
        for py in home.glob("*.py"):
            if py.stem != "conftest" and not py.stem.startswith(("test_", "__")):
                out.setdefault(py.stem, set()).add(py.resolve())
    return {stem: frozenset(paths) for stem, paths in out.items()}


def _origin(mod: ModuleType | None) -> Path | None:
    origin = getattr(mod, "__file__", None)
    return _resolve(origin) if origin else None


def evict_foreign_siblings(test_file: Path, root: Path) -> list[str]:
    """Drop cached top-level modules named like a sibling of `test_file` but loaded from another file
    under `root` (the brain)."""
    root, evicted = root.resolve(), []
    for stem, own in _siblings(test_file).items():
        origin = _origin(sys.modules.get(stem))
        if origin and origin not in own and origin.is_relative_to(root):
            del sys.modules[stem]
            evicted.append(stem)
    return evicted


def own_siblings(test_file: Path) -> dict[str, ModuleType]:
    """The sibling modules currently cached that were loaded from `test_file`'s own dirs."""
    return {stem: sys.modules[stem] for stem, own in _siblings(test_file).items()
            if _origin(sys.modules.get(stem)) in own}


def restore_siblings(test_file: Path, root: Path, own: dict[str, ModuleType]) -> None:
    """Make `test_file`'s siblings win again: evict foreign ones, put back the objects its module-level
    import bound, and move its own dirs (in their relative order) to the front of sys.path, so a deferred
    `import preflight` resolves to its own file instead of whichever action dir was inserted last."""
    evict_foreign_siblings(test_file, root)
    sys.modules.update(own)
    homes = set(_homes(test_file))
    mine = [p for p in sys.path if p and _resolve(p) in homes]  # keeps the test's own order
    sys.path[:] = [*mine, *(p for p in sys.path if p not in mine)]


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(collector: pytest.Collector):
    # Wraps the module's collect (= its import): evict before it, record what it bound after it.
    if not isinstance(collector, pytest.Module):
        return (yield)
    path = Path(str(collector.path))
    here = str(path.resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    evict_foreign_siblings(path, collector.config.rootpath)
    report = yield
    collector.config.stash.setdefault(_OWN, {})[path] = own_siblings(path)
    return report


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item: pytest.Item) -> None:
    path = Path(str(item.path))
    own = item.config.stash.setdefault(_OWN, {}).setdefault(path, {})
    restore_siblings(path, item.config.rootpath, own)
