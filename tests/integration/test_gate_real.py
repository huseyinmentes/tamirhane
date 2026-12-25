"""The gate with real pytest runs in the Docker sandbox, on a tiny real Python project."""

import pytest

from tamirhane.envs import EnvStore
from tamirhane.gate import Gate
from tamirhane.sandbox import Sandbox
from tamirhane.testrun import BaselineStore, TestRunner
from tamirhane.tree import RepoCache

pytestmark = pytest.mark.docker


@pytest.fixture
def gate_kit(pyrepo):
    cache = RepoCache(pyrepo.settings)
    sandbox = Sandbox(pyrepo.settings)
    runner = TestRunner(pyrepo.settings, sandbox, EnvStore(pyrepo.settings, sandbox, cache))
    gate = Gate(pyrepo.settings, cache, runner, BaselineStore(pyrepo.settings, cache, runner))
    test_patch = cache.diff(pyrepo.recipe, pyrepo.base, pyrepo.fix, ["tests/test_calc.py"])
    fix_patch = cache.diff(pyrepo.recipe, pyrepo.base, pyrepo.fix, ["calc/__init__.py"])
    return gate, test_patch, fix_patch


def test_maintainer_fix_passes_the_gate(pyrepo, gate_kit):
    gate, test_patch, fix_patch = gate_kit
    report = gate.evaluate(pyrepo.recipe, pyrepo.base, test_patch, fix_patch)
    assert report.verdict == "pass", report.to_json()
    assert report.repro_tests == ["tests.test_calc::test_mul"]


def test_fix_that_does_not_fix_is_rejected(pyrepo, gate_kit):
    gate, test_patch, _ = gate_kit
    placebo = (
        "diff --git a/calc/__init__.py b/calc/__init__.py\n"
        "--- a/calc/__init__.py\n+++ b/calc/__init__.py\n"
        "@@ -4,3 +4,4 @@ def add(a, b):\n \n def mul(a, b):\n     return a * a\n+# fixed, promise\n"
    )
    report = gate.evaluate(pyrepo.recipe, pyrepo.base, test_patch, placebo)
    assert (report.verdict, report.first_failed) == ("fail", "passes_with_fix")
    failed = next(c for c in report.checks if c.id == "passes_with_fix")
    assert failed.reason == "repro_still_fails" and "assert 4 == 6" in failed.details["runs"][0]["log_tail"]
