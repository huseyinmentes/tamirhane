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


def test_a_file_that_a_command_is_told_to_keep_stays_as_the_command_wrote_it(ws):
    out = ws.run_command("mkdir -p tests/data && printf 'one\\014\\302\\240two\\n' > tests/data/odd.txt && ln -s /etc/passwd tests/data/link.txt && echo x > extra.txt",
                         keep=["tests/data/odd.txt", "tests/data/link.txt"])
    assert "[Kept in the repository: tests/data/odd.txt (1 line).]" in out
    assert "[Not kept: tests/data/link.txt (the command left no such file).]" in out and "gone: extra.txt (new), tests/data/link.txt (new)." in out
    assert (ws.root / "tests/data/odd.txt").read_bytes() == b"one\x0c\xc2\xa0two\n" and ws.tree.changed_files() == ["tests/data/odd.txt"]
    assert ws.run_command("wc -c < tests/data/odd.txt").splitlines()[1].strip() == "10"  # the next command starts with it


def test_what_a_command_leaves_in_tmp_is_there_for_the_next_one_and_only_in_the_sandbox(ws):
    assert "No such file" in ws.run_command("echo 1 > /tmp/kept.txt; true") + ws.run_command("cat /tmp/kept.txt")  # a folder of its own is needed for that
    ws.scratch = ws.tree.path.parent / "tmp-test"
    ws.run_command("cat > /tmp/try.py <<'EOF'\nimport calc\nprint(calc.add(20, 22))\nEOF")
    assert ws.run_command("PYTHONPATH=/work /env/bin/python /tmp/try.py").splitlines()[1] == "42"
    assert ws.run_command("echo x >> /tmp/try.py && rm /tmp/try.py && ls -A /tmp").splitlines()[1:] == []  # the files are the command's own
    assert ws.tree.changed_files() == []


def test_command_has_no_network(ws):
    out = ws.run_command("/env/bin/python -c \"import urllib.request; urllib.request.urlopen('https://pypi.org', timeout=5)\"")
    assert out.startswith("exit code 1") and "URLError" in out


def test_command_that_hangs_is_cut_off(ws):
    assert ws.run_command("sleep 60", timeout_s=2).startswith("timed out after 2 s")
