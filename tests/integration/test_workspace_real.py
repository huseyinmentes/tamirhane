"""The agent's tools for running things, against real Docker."""

import pytest

from tamirhane.runtime import build_runtime
from tamirhane.tree import Tree
from tamirhane.workspace import Workspace

pytestmark = pytest.mark.docker


@pytest.fixture
def ws(pyrepo, tmp_path):
    rt = build_runtime(pyrepo.settings)
    tree = Tree.create(rt.cache, pyrepo.recipe, pyrepo.base, pyrepo.settings.home / "jobs" / tmp_path.name / "tree")
    return Workspace(tree, pyrepo.recipe, pyrepo.base, rt)


def test_run_tests_names_the_failing_test_and_says_why(ws):
    ws.write_file("tests/test_mul.py", "from calc import mul\n\n\ndef test_mul():\n    assert mul(2, 3) == 6\n")
    report = ws.run_tests(["tests/test_mul.py"])
    assert report.splitlines()[0].endswith("1 tests, 0 passed, 1 failed")
    assert "- tests.test_mul::test_mul (new, or was not passing on the original code)" in report
    assert "assert 4 == 6" in report
    assert ws.tree.changed_files() == ["tests/test_mul.py"]


def test_run_tests_tells_a_broken_old_test_from_a_new_one(ws):
    ws.replace_in_file("calc/__init__.py", "return a + b", "return a - b")
    report = ws.run_tests()
    assert "- tests.test_calc::test_add (PASSED on the original code)" in report


def test_command_runs_in_the_sandbox_on_a_copy(ws):
    out = ws.run_command("/env/bin/python -c 'import calc; print(calc.add(20, 22))' && echo changed > calc/__init__.py && echo new > extra.txt && cat calc/__init__.py extra.txt")
    assert out.startswith("exit code 0") and out.splitlines()[1:4] == ["42", "changed", "new"]
    assert "gone: calc/__init__.py (changed), extra.txt (new)." in out.splitlines()[4]
    assert ws.tree.changed_files() == [] and "def add" in ws.read_file("calc/__init__.py")


def test_command_has_no_network(ws):
    out = ws.run_command("/env/bin/python -c \"import urllib.request; urllib.request.urlopen('https://pypi.org', timeout=5)\"")
    assert out.startswith("exit code 1") and "URLError" in out


def test_command_that_hangs_is_cut_off(ws):
    assert ws.run_command("sleep 60", timeout_s=2).startswith("timed out after 2 s")
