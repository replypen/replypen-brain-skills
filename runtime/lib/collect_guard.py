"""A test file that imports cleanly but yields 0 tests is a collection error, never a quiet pass.

A gate that counts tests it never ran is worse than no gate: dentai 2026-12-11 published for weeks
with 543 action-plane tests silently dropped (a failed import re-collected as an empty module). Any
``test_*.py`` / ``*_test.py`` module whose collection passed with no items now fails collection, so
pytest exits non-zero ("Interrupted: N errors during collection"). A module-level ``pytest.skip`` /
``pytest.importorskip`` stays a skip; ``-k`` / ``-m`` deselection happens after collection and is
unaffected. Registered by ``brain_test.py`` via ``-p lib.collect_guard``.
"""

from __future__ import annotations

import pytest


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(collector: pytest.Collector):
    report = yield
    if isinstance(collector, pytest.Module) and report.passed and not report.result:
        return pytest.CollectReport(
            collector.nodeid, "failed",
            f"{collector.nodeid}: collected 0 tests. A test file must define tests; a failed import or a "
            "missing helper on sys.path can hide them. Rename helpers so they don't match test_*.py, or "
            "skip explicitly with pytest.skip(..., allow_module_level=True).",
            [],
        )
    return report
