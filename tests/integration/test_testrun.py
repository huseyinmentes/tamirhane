from dataclasses import replace

import pytest

from tamirhane.envs import EnvStore
from tamirhane.sandbox import Sandbox
from tamirhane.testrun import BaselineStore, TestRunner
from tamirhane.tree import RepoCache, temp_tree

pytestmark = pytest.mark.docker


@pytest.fixture
def parts(pyrepo):
    cache = RepoCache(pyrepo.settings)
    sandbox = Sandbox(pyrepo.settings)
    runner = TestRunner(pyrepo.settings, sandbox, EnvStore(pyrepo.settings, sandbox, cache))
    return cache, runner


def test_full_run_reports_every_test(pyrepo, parts):
    cache, runner = parts
    with temp_tree(cache, pyrepo.recipe, pyrepo.base, pyrepo.settings) as tree:
        run = runner.run(pyrepo.recipe, tree, pyrepo.base)
    assert run.status == "completed" and run.exit_code == 0
    assert run.results == {
        "tests.test_calc::test_add": "pass",
        "tests.test_calc::test_mul_identity": "pass",
        "tests.test_other::test_truth": "pass",
    }
    assert "3 passed" in run.log_tail
    assert "3 passed" in open(f"{run.run_dir}/out/output.log").read()


def test_selected_run_shows_the_maintainer_test_failing_on_the_base(pyrepo, parts):
    cache, runner = parts
    with temp_tree(cache, pyrepo.recipe, pyrepo.base, pyrepo.settings) as tree:
        tree.apply(cache.diff(pyrepo.recipe, pyrepo.base, pyrepo.fix, ["tests/test_calc.py"]))
        run = runner.run(pyrepo.recipe, tree, pyrepo.base, files=["tests/test_calc.py"])
    assert run.status == "completed" and run.exit_code != 0
    assert run.results == {
        "tests.test_calc::test_add": "pass",
        "tests.test_calc::test_mul_identity": "pass",
        "tests.test_calc::test_mul": "fail",
    }


def test_run_without_a_report_is_not_a_result(pyrepo, parts):
    cache, runner = parts
    recipe = replace(pyrepo.recipe, test_all="echo all good")
    with temp_tree(cache, recipe, pyrepo.base, pyrepo.settings) as tree:
        run = runner.run(recipe, tree, pyrepo.base)
    assert run.status == "no_report" and run.results == {}


def test_hanging_tests_time_out(pyrepo, parts):
    cache, runner = parts
    recipe = replace(pyrepo.recipe, test_all="sleep 60", timeout_s=3)
    with temp_tree(cache, recipe, pyrepo.base, pyrepo.settings) as tree:
        run = runner.run(recipe, tree, pyrepo.base)
    assert run.status == "timeout" and run.results == {}


def test_failed_build_is_reported_as_such(pyrepo, parts):
    cache, runner = parts
    recipe = replace(pyrepo.recipe, build_commands=("echo compiling", "exit 1"))
    with temp_tree(cache, recipe, pyrepo.base, pyrepo.settings) as tree:
        run = runner.run(recipe, tree, pyrepo.base)
    assert run.status == "build_failed" and "compiling" in run.log_tail


def test_sandboxed_code_cannot_touch_git_metadata(pyrepo, parts):
    cache, runner = parts
    recipe = replace(pyrepo.recipe, test_all="touch /work/.git/planted && echo PLANTED || echo REFUSED")
    with temp_tree(cache, recipe, pyrepo.base, pyrepo.settings) as tree:
        run = runner.run(recipe, tree, pyrepo.base)
        assert not (tree.path / ".git" / "planted").exists()
    assert "REFUSED" in run.log_tail


def test_baseline_is_computed_once(pyrepo, parts):
    cache, runner = parts
    store = BaselineStore(pyrepo.settings, cache, runner)
    first = store.get(pyrepo.recipe, pyrepo.base)
    second = store.get(pyrepo.recipe, pyrepo.base)
    assert first.status == "completed" and len(first.passed) == 3
    assert second.run_dir == first.run_dir  # came from the cache, not from a second run


def test_single_run_can_ask_for_a_shorter_time_limit(pyrepo, parts):
    cache, runner = parts
    recipe = replace(pyrepo.recipe, test_all="sleep 60", timeout_s=120)
    with temp_tree(cache, recipe, pyrepo.base, pyrepo.settings) as tree:
        run = runner.run(recipe, tree, pyrepo.base, timeout_s=3)
    assert run.status == "timeout" and run.duration_s < 30
