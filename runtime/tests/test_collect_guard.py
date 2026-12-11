"""`lib.collect_guard`: a test file that yields 0 tests fails collection instead of passing quietly."""

from __future__ import annotations

import pytest

pytest_plugins = ["pytester"]


def test_empty_test_file_is_a_collection_error(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(test_ok="def test_ok():\n    assert True\n", test_empty="HELPER = 1\n")
    pytester.runpytest().assert_outcomes(passed=1)
    result = pytester.runpytest("-p", "lib.collect_guard")
    result.assert_outcomes(passed=0, errors=1)
    result.stdout.fnmatch_lines(["*test_empty.py: collected 0 tests*"])
    assert result.ret != 0


def test_module_level_skip_and_deselection_stay_allowed(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(
        test_skipped="import pytest\npytest.skip('no mirror', allow_module_level=True)\n",
        test_live="import pytest\n\n@pytest.mark.live\ndef test_live():\n    assert True\n",
    )
    result = pytester.runpytest("-p", "lib.collect_guard", "-m", "not live")
    result.assert_outcomes(skipped=1, deselected=1)
